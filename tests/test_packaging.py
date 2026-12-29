"""Names and packages that users' settings and the listing depend on."""

import importlib
import importlib.util
import json
import shutil
import struct
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def test_new_command_and_old_alias_start_the_same_server():
    from archicad_study_mcp.server import main

    assert PROJECT["name"] == "archwiz-bridge"
    assert set(PROJECT["scripts"]) == {"archwiz-bridge", "archicad-study-mcp"}
    for target in PROJECT["scripts"].values():
        module, _, function = target.partition(":")
        assert getattr(importlib.import_module(module), function) is main


def test_server_reports_the_product_name():
    from archicad_study_mcp.server import build_server

    server = build_server(lambda: None)
    assert (server.name, server.title) == ("archwiz-bridge", "Archwiz Bridge")


def test_tools_with_generic_names_say_which_project_they_belong_to():
    import asyncio

    from archicad_study_mcp.server import build_server

    tools = {t.name: t.description for t in asyncio.run(build_server(lambda: None).list_tools())}
    for name in ("list_archicad_instances", "get_element_table", "get_model_summary", "get_layout_book", "clear_highlight"):
        assert tools[name].startswith("Open-source Archwiz Bridge tool"), name


def test_repo_mcp_config_keeps_the_key_and_command_of_existing_users():
    servers = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert servers == {"archicad-study": {"command": "uv", "args": ["run", "archicad-study-mcp"]}}


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def test_listing_files_agree_on_version_and_names():
    from archicad_study_mcp import __version__

    manifest, listing = read_json("mcpb/manifest.json"), read_json("server.json")
    assert {PROJECT["version"], manifest["version"], listing["version"]} == {__version__}
    assert manifest["name"] == PROJECT["name"]
    assert manifest["display_name"] == listing["title"] == "Archwiz Bridge"
    assert manifest["compatibility"]["runtimes"]["python"].replace(" ", "") == PROJECT["requires-python"].replace(" ", "")
    assert listing["name"] == "net.archwiz/bridge"
    assert len(listing["description"]) <= 100  # limit of the registry schema


def test_test_counts_in_the_bundle_text_match_the_live_results():
    from collections import Counter

    from archicad_study_mcp.tools.registry import TOOL_POLICY
    from archicad_study_mcp.versions import LIVE_TOOLS

    n = Counter(LIVE_TOOLS[28].values())
    text = read_json("mcpb/manifest.json")["long_description"]
    passed, ran = f"{n['passed']} of {len(TOOL_POLICY)} tools passed live testing", f"{n['ran']} ran with values still to be checked"
    if n["retest"]:
        retest_verb = "needs" if n["retest"] == 1 else "need"
        assert f"{passed}, {ran} and {n['retest']} {retest_verb} retesting." in text
    else:
        assert f"{passed} and {ran}." in text
        assert "retest" not in text


def test_mcpb_bundle_holds_only_what_the_server_needs(tmp_path):
    spec = importlib.util.spec_from_file_location("build_mcpb", ROOT / "scripts" / "build_mcpb.py")
    build_mcpb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_mcpb)
    with zipfile.ZipFile(build_mcpb.build(tmp_path)) as z:
        names = set(z.namelist())
        manifest = json.loads(z.read("manifest.json"))
        icon = z.read(manifest["icon"])
    top = {n for n in names if not n.startswith("src/archicad_study_mcp/")}
    assert top == {"manifest.json", "icon.png", "run_server.py", "pyproject.toml", "uv.lock", "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md"}
    assert all(n.endswith(".py") for n in names - top)
    assert icon == (ROOT / "mcpb" / "icon.png").read_bytes()  # not altered by the line ending clean-up
    assert manifest["server"]["entry_point"] in names
    assert "src/archicad_study_mcp/server.py" in names


def png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_icon_is_512_square_and_the_registry_uses_the_published_copy():
    icon = (ROOT / "mcpb" / "icon.png").read_bytes()
    assert png_size(icon) == (512, 512)
    (entry,) = read_json("server.json")["icons"]
    site = "https://mcp.archwiz.net/"
    assert entry["src"].startswith(site) and entry["sizes"] == ["512x512"] and entry["mimeType"] == "image/png"
    assert (ROOT / "docs" / entry["src"].removeprefix(site)).read_bytes() == icon


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv to build")
def test_source_archive_holds_only_what_the_package_needs(tmp_path):
    subprocess.run(["uv", "build", "--sdist", "--out-dir", str(tmp_path), str(ROOT)], check=True, capture_output=True)
    with tarfile.open(next(tmp_path.glob("*.tar.gz"))) as t:
        names = {n.partition("/")[2] for n in t.getnames()}
    top = {n for n in names if not n.startswith("src/archicad_study_mcp/")}
    assert top == {".gitignore", "LICENSE", "PKG-INFO", "README.md", "THIRD_PARTY_NOTICES.md", "pyproject.toml"}
    assert "src/archicad_study_mcp/server.py" in names


@pytest.mark.skipif(shutil.which("uv") is None, reason="needs uv to build")
def test_wheel_carries_the_license_and_the_third_party_notices(tmp_path):
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(ROOT)], check=True, capture_output=True)
    with zipfile.ZipFile(next(tmp_path.glob("*.whl"))) as z:
        assert not any(n.startswith("plugin/") for n in z.namelist())
        licenses = {n.partition(".dist-info/licenses/")[2]: z.read(n) for n in z.namelist() if ".dist-info/licenses/" in n}
    assert licenses == {n: (ROOT / n).read_bytes() for n in ("LICENSE", "THIRD_PARTY_NOTICES.md")}
