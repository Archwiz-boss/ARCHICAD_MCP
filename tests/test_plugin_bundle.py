"""Check the committed bundle against its sources and Claude's directory rules."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import unquote, urlsplit

import markdown
import yaml

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
IMAGE_SUFFIXES = {".gif", ".ico", ".jpeg", ".jpg", ".png", ".svg", ".webp"}
SKILL_NAME = re.compile(r"[a-z0-9-]{1,64}")
REFERENCE = re.compile(r"\breferences/([\w./-]+\.md)\b")
DOMAIN_REFERENCE = re.compile(r"\bdomain/[\w./-]+\.md\b")


def test_committed_bundle_matches_the_builder():
    result = subprocess.run(
        [sys.executable, "scripts/build_plugin.py", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_plugin_manifest_uses_the_project_name_and_version():
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "archwiz-bridge"
    assert manifest["version"] == PROJECT["version"]
    assert "archicad" not in manifest["displayName"].lower()


def test_plugin_manifest_declares_local_archicad_and_locked_package_hosts():
    manifest = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    lock = tomllib.loads((PLUGIN / "uv.lock").read_text(encoding="utf-8"))
    package_hosts = set()
    for package in lock["package"]:
        if registry := package["source"].get("registry"):
            package_hosts.add(urlsplit(registry).hostname)
        for artifact in [*package.get("wheels", []), package.get("sdist", {})]:
            if url := artifact.get("url"):
                package_hosts.add(urlsplit(url).hostname)
    assert set(manifest["network"]["hosts"]) == {"127.0.0.1"} | package_hosts


def test_every_skill_folder_matches_its_frontmatter_name():
    skills = sorted((PLUGIN / "skills").iterdir())
    assert len(skills) == len(list((ROOT / ".claude/skills").glob("*/SKILL.md")))
    for skill in skills:
        content = (skill / "SKILL.md").read_text(encoding="utf-8")
        opening, frontmatter, _ = content.split("---\n", 2)
        assert not opening, skill.name
        assert SKILL_NAME.fullmatch(skill.name), skill.name
        assert yaml.safe_load(frontmatter)["name"] == skill.name
        assert not re.search(r"\bGM_(?:inject|query)\b", content), skill.name


def test_skill_references_point_to_unchanged_local_domain_copies():
    for skill in sorted((PLUGIN / "skills").glob("*/SKILL.md")):
        content = skill.read_text(encoding="utf-8")
        assert not DOMAIN_REFERENCE.search(content), skill.parent.name
        references = skill.parent / "references"
        for link in REFERENCE.findall(content):
            reference = references / link
            assert reference.resolve().is_relative_to(references.resolve()), link
            assert reference.is_file(), link
            assert reference.read_bytes() == (ROOT / "domain" / link).read_bytes(), link


def test_domain_copies_keep_all_local_relative_links():
    for references in (PLUGIN / "skills").glob("*/references"):
        for reference in references.rglob("*.md"):
            assert reference.read_bytes() == (ROOT / "domain" / reference.relative_to(references)).read_bytes()
            _, _, body = reference.read_text(encoding="utf-8").split("---\n", 2)
            html = markdown.markdown(body)
            for link in re.findall(r'\bhref="([^"]+)"', html):
                destination = urlsplit(link)
                if destination.scheme or destination.netloc or not destination.path or destination.path.startswith("/"):
                    continue
                target = (reference.parent / unquote(destination.path)).resolve()
                assert target.is_relative_to(references), (reference, link)
                assert target.is_file(), (reference, link)


def test_uv_uses_only_the_bundled_runtime_project_and_official_arguments():
    config = tomllib.loads((PLUGIN / "pyproject.toml").read_text(encoding="utf-8"))
    assert set(config) == {"project"}
    assert config["project"] == {
        "name": PROJECT["name"],
        "version": PROJECT["version"],
        "requires-python": PROJECT["requires-python"],
        "dependencies": PROJECT["dependencies"] + PROJECT["optional-dependencies"]["dxf"],
    }
    mcp = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp == {
        "mcpServers": {
            "archwiz-bridge": {
                "command": "uv",
                "args": [
                    "run",
                    "--directory", "${CLAUDE_PLUGIN_ROOT}",
                    "--project", "${CLAUDE_PLUGIN_ROOT}",
                    "--frozen", "--isolated", "--no-dev", "--no-build", "--no-config", "--no-python-downloads",
                    "${CLAUDE_PLUGIN_ROOT}/server.py",
                ],
            }
        }
    }


def test_bundle_fits_directory_limits_and_contains_no_links():
    paths = list(PLUGIN.rglob("*"))
    assert not PLUGIN.is_symlink() and not PLUGIN.is_junction()
    assert not [p.relative_to(PLUGIN) for p in paths if p.is_symlink() or p.is_junction()]
    files = [path for path in paths if path.is_file()]
    assert len(files) <= 512
    assert not [
        p.relative_to(PLUGIN) for p in files
        if p.suffix.lower() not in IMAGE_SUFFIXES and p.stat().st_size > 256 * 1024
    ]
