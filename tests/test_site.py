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


def test_readme_images_exist():
    import re

    text = (ROOT / "README.md").read_text(encoding="utf-8")
    images = re.findall(r'<img src="(docs/[^"]+)"', text)
    assert images and all((ROOT / i).exists() for i in images)
