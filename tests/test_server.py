import asyncio

import pytest

from archicad_study_mcp.connection import InstanceInfo
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import instances
from archicad_study_mcp.tools.registry import TOOL_POLICY


class FakeGateway:
    def __init__(self, infos):
        self.infos = infos

    def discover(self):
        return self.infos

    def tapir(self, port, command, parameters=None):
        raise AssertionError("not used")

    def official(self, port, command, parameters=None):
        raise AssertionError("not used")


def test_every_registered_tool_has_policy_and_annotations():
    server = build_server(lambda: FakeGateway([]))
    tools = asyncio.run(server.list_tools())
    names = {t.name for t in tools}
    assert names == set(TOOL_POLICY)
    for t in tools:
        assert t.title
        assert t.description
        assert t.annotations.read_only_hint == (TOOL_POLICY[t.name] == "read")
        assert t.annotations.destructive_hint == (TOOL_POLICY[t.name] == "write")


def test_list_instances_reports_support_and_old_tapir():
    gw = FakeGateway([
        InstanceInfo(port=19723, ready=True, archicad_version=28, tapir_version="3.0.0", project_name="A"),
        InstanceInfo(port=19724, ready=True, archicad_version=24, tapir_version="2.2.0", project_name="B"),
        InstanceInfo(port=19725, ready=False, problem="missing_tapir", archicad_version=29),
    ])
    out = instances.list_archicad_instances_impl(gw)
    rows = {r["port"]: r for r in out["instances"]}
    assert out["ready_count"] == 2
    assert rows[19723]["support"] == "supported" and "tapir_warning" not in rows[19723]
    assert rows[19724]["support"] == "unsupported" and "tapir_warning" in rows[19724]
    assert rows[19725]["problem"] == "missing_tapir"


def test_unregistered_policy_fails(monkeypatch):
    monkeypatch.delitem(TOOL_POLICY, "get_version_support")
    with pytest.raises(RuntimeError, match="TOOL_POLICY"):
        build_server(lambda: FakeGateway([]))


def _write_tools():
    return sorted(name for name, access in TOOL_POLICY.items() if access == "write")


def test_only_write_tools_refuse_undeclared_arguments():
    server = build_server(lambda: FakeGateway([]))
    closed = {t.name for t in asyncio.run(server.list_tools()) if t.input_schema.get("additionalProperties") is False}
    assert closed == set(_write_tools())


@pytest.mark.parametrize("tool", _write_tools())
def test_write_tool_names_the_undeclared_argument_before_reaching_archicad(tool):
    """MCP drops an argument a tool does not declare. A write tool has to refuse it: the gateway here fails on any use."""
    server = build_server(lambda: FakeGateway([]))
    with pytest.raises(Exception) as caught:
        asyncio.run(server.call_tool(tool, {"port": 1, "plan_token": "x", "story": "1F"}))
    text = str(caught.value)
    assert f"{tool} does not take story" in text and "preview again" in text
    assert "not used" not in text
