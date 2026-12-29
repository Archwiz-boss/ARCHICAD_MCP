import importlib.util
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("markdown")

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gen_site", ROOT / "scripts" / "gen_site.py")
gen_site = importlib.util.module_from_spec(spec)
sys.modules["gen_site"] = gen_site
spec.loader.exec_module(gen_site)


@pytest.fixture(scope="module")
def pages():
    return gen_site.render()


def test_generated_site_is_complete_and_written_as_rendered(pages, tmp_path):
    assert gen_site.problems(pages) == []
    assert set(gen_site.expected_pages()) == {name for name in pages if not name.startswith(gen_site.COMMITTED)}

    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "no-source-any-more.html").write_text("old", encoding="utf-8")
    assert gen_site.write(pages, tmp_path) == ["d/no-source-any-more.html"]
    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert written == set(pages)
    for name, content in pages.items():
        assert (tmp_path / name).read_text(encoding="utf-8") == content, name
    assert gen_site.orphans(pages, tmp_path) == []


def test_committed_readme_images_match_sources(pages):
    committed = [name for name in pages if name.startswith(gen_site.COMMITTED)]
    assert committed
    for name in committed:
        path = ROOT / "docs" / name
        assert path.exists(), f"{name} missing; run python scripts/gen_site.py"
        assert path.read_text(encoding="utf-8") == pages[name], f"{name} is stale; run python scripts/gen_site.py"


def test_site_pages_are_not_committed(pages):
    import shutil
    import subprocess

    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("needs a git checkout")
    site_files = [f"docs/{name}" for name in pages if not name.startswith(gen_site.COMMITTED)]
    tracked = subprocess.run(["git", "ls-files", "--", *site_files], cwd=ROOT, capture_output=True, text=True, check=True)
    assert tracked.stdout.split() == [], "generated site pages are committed; git rm --cached them"
    ignored = subprocess.run(["git", "check-ignore", "--no-index", "--", *site_files], cwd=ROOT, capture_output=True, text=True)
    assert set(ignored.stdout.split()) == set(site_files), "a generated site page is missing from .gitignore"
    kept = subprocess.run(["git", "check-ignore", "--no-index", "--", "docs/install.md", "docs/img/platform/hero.webp",
                           "docs/img/readme/btn-install.svg", "docs/img/icon/archwiz-bridge-512.png"],
                          cwd=ROOT, capture_output=True, text=True)
    assert kept.stdout.split() == [], "a hand-written file or an image is ignored by git"


def test_check_reports_what_is_wrong(pages, tmp_path):
    broken = dict(pages)
    del broken["install.html"]
    broken["tools.html"] = pages["tools.html"].replace("</html>", "")
    broken["domain.html"] = pages["domain.html"].replace("</body>", '<a href="index.html#no-such-section">x</a></body>')
    broken["platform.html"] = pages["platform.html"].replace("img/platform/hero.webp", "img/platform/gone.webp")
    broken["img/readme/btn-install.svg"] = "<svg/>"
    found = "\n".join(gen_site.problems(broken))
    assert "missing page install.html" in found
    assert "links to missing install.html" in found
    assert "tools.html is empty or cut off" in found
    assert "domain.html: no section no-such-section in index.html" in found
    assert "platform.html shows missing image img/platform/gone.webp" in found
    assert "img/readme/btn-install.svg is stale" in found
    assert f"{len(pages) - 1 - len([n for n in pages if n.startswith(gen_site.COMMITTED)])} site files rendered" in found


def test_ci_checks_the_site_on_pull_requests_and_only_main_deploys():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "pull_request:" in ci and "scripts/gen_site.py --check" in ci
    assert "deploy-pages" not in ci and "upload-pages-artifact" not in ci
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "pull_request" not in workflow and "branches: [main]" in workflow
    assert workflow.index("scripts/gen_site.py\n") < workflow.index("upload-pages-artifact"), \
        "the pages workflow must generate the site before it uploads it"
    copied = workflow[workflow.index("mkdir _site"):workflow.index("upload-pages-artifact")]
    for part in ("docs/*.html", "docs/site.css", "docs/.nojekyll", "docs/d", "docs/s", "docs/p", "docs/en", "docs/img"):
        assert part in copied, f"the pages workflow does not upload {part}"


def test_every_tool_and_concept_has_a_card_and_a_page(pages):
    from archicad_study_mcp.tools.registry import TOOL_POLICY

    for name in TOOL_POLICY:
        assert f'id="{name}"' in pages["tools.html"]
    for root, listing, prefix in ((ROOT / "domain", "domain.html", "d"), (ROOT / "principles", "principles.html", "p")):
        for p in root.glob("*.md"):
            if p.name in ("index.md", "log.md", "README.md"):
                continue
            page = f"{prefix}/{p.stem}.html"
            assert page in pages, p
            assert f'href="{page}"' in pages[listing], p
    for p in (ROOT / ".claude" / "skills").glob("*/SKILL.md"):
        page = f"s/{p.parent.name}.html"
        assert page in pages and f'href="{page}"' in pages["skills.html"], p


def test_status_rows_on_each_domain_skill_and_tool_page(pages):
    for name, content in pages.items():
        page = name.removeprefix("en/")
        if not (page.startswith(("d/", "s/")) or page == "tools.html"):
            continue
        labels = ("Tool status", "Method status") if name.startswith("en/") else ("工具狀態", "方法狀態")
        panel = re.search(r'<dl class="status-panel">(.*?)</dl>', content, re.S)[1]
        assert re.findall(r"<dt>([^<]+)</dt>", panel) == list(labels), name
        scope = re.search(r'<p class="status-scope">(.*?)</p>', content, re.S)[1]
        assert all(word in scope for word in ("Archicad 28", "Windows", "macOS")), name
        assert ("offline tests only" if name.startswith("en/") else "只有離線測試") in scope, name


def test_domain_tool_associations_use_explicit_method_sources(pages):
    manual = pages["d/building-code-lookup-tw.html"]
    assert '<dd>沒有對應的工具</dd>' in manual
    assert '<dd>No associated tools</dd>' in pages["en/d/building-code-lookup-tw.html"]
    assert "尚未經建築師確認" in manual
    # The Domain has no registered tool identifier, but the Skill names it as its method.
    assert 'href="../tools.html#preview_curtain_panel_pattern"' in pages["d/curtain-wall-pattern-archicad.html"]
    # This tool is named directly in the Domain body.
    assert 'href="../tools.html#get_layout_book"' in pages["d/pdf-drawing-diff-archicad.html"]


def test_tool_status_changes_with_live_tools(monkeypatch):
    from archicad_study_mcp import versions

    monkeypatch.setitem(versions.LIVE_TOOLS, 28, {
        "get_stories": "retest", "find_elements": "ran", "get_element_table": "passed",
    })
    changed = gen_site.render()
    for prefix, labels in (
        ("", ("待重測", "可執行但數值未核對", "通過", "只有離線測試")),
        ("en/", ("Needs retesting", "Ran, values unchecked", "Passed", "Offline tests only")),
    ):
        for name, code, label in zip(("get_stories", "find_elements", "get_element_table", "list_properties"),
                                     ("retest", "ran", "passed", "offline"), labels, strict=True):
            badge = f'<span class="tag live-{code}">{label}</span>'
            for page in ("d/element-query.html", "s/element-query.html"):
                assert f'#{name}">{name}</a>{badge}' in changed[prefix + page]
            card = re.search(rf'<article class="card tool" id="{name}".*?</article>', changed[prefix + "tools.html"], re.S)
            assert badge in card[0]
            if code != "offline":
                assert f'<span class="tag live-{code}">{label} 1</span>' in changed[prefix + "tools.html"]
        method_row = re.search(r'<div class="method-status">.*?</div>', changed[prefix + "d/element-query.html"])[0]
        assert ("Awaiting architect review" if prefix else "尚未經建築師確認") in method_row


def test_method_review_uses_current_human_evidence():
    concept = gen_site.Concept("domain", Path("method.md"), {
        "status": "stable",
        "generated": {"at": "2026-12-28T00:00:00Z"},
        "verified": [
            {"by": "automation", "at": "2026-12-29T00:00:00Z"},
            {"by": "human:example", "at": "2026-12-27T00:00:00Z"},
        ],
    }, "", "d/method.html", "A-100", "")
    pending = gen_site.domain_method_status(concept, "zh-Hant")
    assert "穩定" in pending and "尚未經建築師確認" in pending
    concept.fm["verified"] = {"by": "human:example", "at": "2026-12-29T00:00:00Z"}
    assert "建築師已確認" in gen_site.domain_method_status(concept, "zh-Hant")
    assert "Architect reviewed" in gen_site.domain_method_status(concept, "en")


def test_tools_page_method_row_counts_domain_reviews(pages, monkeypatch):
    total = len(list((ROOT / "domain").glob("*.md"))) - 3  # README, index, log
    row = re.compile(r'<div class="method-status">.*?</div>')
    assert f"尚未經建築師確認 {total} 份，建築師已確認 0 份" in row.search(pages["tools.html"])[0]
    monkeypatch.setattr(gen_site, "method_confirmed", lambda c: c.page == "d/element-query.html")
    changed = gen_site.render()
    assert f"尚未經建築師確認 {total - 1} 份，建築師已確認 1 份" in row.search(changed["tools.html"])[0]
    assert f"{total - 1} awaiting architect review, 1 architect reviewed" in row.search(changed["en/tools.html"])[0]


def test_status_page_language_switch_keeps_the_same_topic(pages):
    for name in ("d/zone-numbering.html", "s/zone-numbering.html", "tools.html"):
        up = "../" * name.count("/")
        assert f'href="{up}en/{name}" lang="en" hreflang="en"' in pages[name]
        assert f'href="../{up}{name}" lang="zh-Hant" hreflang="zh-Hant"' in pages["en/" + name]


def test_internal_links_resolve(pages):
    import posixpath
    import re

    for name, content in pages.items():
        if not name.endswith(".html"):
            continue
        for href in re.findall(r'href="([^"#:]+)(?:#[^"]*)?"', content):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), href))
            assert target in pages, f"{name} links to missing {href}"


def test_links_to_a_section_find_it(pages):
    import html
    import posixpath
    from urllib.parse import unquote

    ids = {n: set(re.findall(r'\bid="([^"]+)"', c)) for n, c in pages.items() if n.endswith(".html")}
    for name in ids:
        for href, anchor in re.findall(r'href="([^"#:]*)#([^"]+)"', pages[name]):
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), href)) if href else name
            if target in ids:
                assert unquote(html.unescape(anchor)) in ids[target], f"{name}: no section {anchor} in {target}"


def test_no_unexpanded_regex_references(pages):
    bad = [name for name, content in pages.items() if name.endswith(".html") and re.search(r"\\\d", re.sub(r"(?s)<(pre|code)\b.*?</\1>", "", content))]
    assert not bad


def test_platform_page_images_exist_and_are_all_used(pages):
    used = set(re.findall(r'(?:src|srcset)="(img/platform/[^"]+)"', pages["platform.html"]))
    on_disk = {p.relative_to(ROOT / "docs").as_posix() for p in (ROOT / "docs" / "img" / "platform").iterdir()}
    assert used == on_disk


def test_platform_page_stays_low_key(pages):
    external = set(re.findall(r'href="(https?://[^"]+)"', (ROOT / "site" / "platform" / "body.html").read_text(encoding="utf-8")))
    assert external == {"https://archwiz.net"}
    assert "即將推出" in pages["platform.html"]


def test_every_page_carries_the_trademark_notice(pages):
    for name, content in pages.items():
        if name.endswith(".html"):
            assert "Graphisoft SE" in content and "privacy.html" in content, name


def test_readme_images_exist():
    used: set[str] = set()
    for readme in ("README.md", "README.en.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        images = re.findall(r'<img src="(docs/[^"]+)"', text)
        assert images, f"{readme} has no local images"
        for img in images:
            assert (ROOT / img).exists(), f"{readme} references missing image {img}"
        used.update(images)
    on_disk = {f"docs/img/readme/{p.name}" for p in (ROOT / "docs" / "img" / "readme").iterdir()}
    assert used == on_disk


def test_readme_local_links_resolve():
    from markdown.extensions.toc import slugify_unicode

    headings_by_file: dict[str, set[str]] = {}
    for readme in ("README.md", "README.en.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        body = re.sub(r"(?s)```.*?```", "", text)
        headings_by_file[readme] = {
            slugify_unicode(m.group(1).strip(), "-")
            for m in re.finditer(r"^#{1,6}\s+(.+)$", body, re.M)
        }

    for readme in ("README.md", "README.en.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        body = re.sub(r"(?s)```.*?```", "", text)
        targets = re.findall(r'\[[^\]]+\]\(([^)]+)\)', body) + re.findall(r'<a href="([^"]+)"', body)
        for target in targets:
            if target.startswith(("http://", "https://")):
                continue
            path_part, _, anchor = target.partition("#")
            if path_part:
                assert (ROOT / path_part).exists(), f"{readme} links to missing {target}"
                if anchor and path_part in headings_by_file:
                    assert anchor in headings_by_file[path_part], f"{readme} anchor #{anchor} missing in {path_part}"
            elif anchor:
                assert anchor in headings_by_file[readme], f"{readme} anchor #{anchor} missing"


def test_readme_tool_tables_match_policy():
    from archicad_study_mcp.tools.registry import TOOL_POLICY

    row_re = re.compile(r"^\| `([a-z0-9_]+)` \| (\*\*write\*\*|read|visual) \| [^|]+ \| ([^|]+) \|$", re.M)
    parsed: dict[str, list[tuple[str, str, list[str]]]] = {}
    for readme in ("README.md", "README.en.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        rows = [
            (name, access.strip("*"), [s.strip(" `") for s in re.split(r"[、,]", skills)])
            for name, access, skills in row_re.findall(text)
        ]
        names = [name for name, _, _ in rows]
        assert len(names) == len(set(names)), f"duplicate tool in {readme}"
        assert {name: access for name, access, _ in rows} == TOOL_POLICY, f"{readme} tool table out of sync with TOOL_POLICY"
        parsed[readme] = rows

    assert parsed["README.md"] == parsed["README.en.md"]


def test_bilingual_homepage_switch_and_deploy(pages):
    assert "en/index.html" in pages
    assert '<html lang="en">' in pages["en/index.html"]
    assert 'href="en/index.html"' in pages["index.html"]
    assert 'href="../index.html"' in pages["en/index.html"]
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "docs/en" in workflow
