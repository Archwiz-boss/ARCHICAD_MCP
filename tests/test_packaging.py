"""Names and packages that users' settings and the listing depend on."""

import importlib
import json
import tomllib
from pathlib import Path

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
