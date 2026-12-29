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


def test_site_pages_match_sources(pages):
    for name, content in pages.items():
        path = ROOT / "docs" / name
        assert path.exists(), f"{name} missing; run python scripts/gen_site.py"
        assert path.read_text(encoding="utf-8") == content, f"{name} is stale; run python scripts/gen_site.py"
    assert gen_site.orphans(pages) == [], "generated pages without a source; run python scripts/gen_site.py"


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
