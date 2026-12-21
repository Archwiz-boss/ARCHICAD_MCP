import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gen_site", ROOT / "scripts" / "gen_site.py")
gen_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen_site)


def test_site_pages_match_sources():
    for name, content in gen_site.render().items():
        path = ROOT / "docs" / name
        assert path.exists(), f"{name} missing; run python scripts/gen_site.py"
        assert path.read_text(encoding="utf-8") == content, f"{name} is stale; run python scripts/gen_site.py"


def test_every_tool_and_concept_has_a_card():
    from archicad_study_mcp.tools.registry import TOOL_POLICY

    pages = gen_site.render()
    for name in TOOL_POLICY:
        assert f'id="{name}"' in pages["tools.html"]
    for root, page in ((ROOT / "domain", "domain.html"), (ROOT / "principles", "principles.html")):
        for p in root.glob("*.md"):
            if p.name in ("index.md", "log.md", "README.md"):
                continue
            assert p.relative_to(ROOT).as_posix() in pages[page], p
