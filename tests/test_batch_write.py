import asyncio
import copy
import socket
import sys

import pytest
from fake_archicad import FakeArchicad, g
from mcp.server.mcpserver.exceptions import ToolError

from archicad_study_mcp import server
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.connection import MultiConnGateway
from archicad_study_mcp.server import _default_gateway, build_server
from archicad_study_mcp.tools import batch

ZONE, LOCKED, LINKED, PROP = g(1), g(2), g(3), g(50)


def model():
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.add_element(ZONE, "Zone", details={"height": 3.0}, props={PROP: "a"})
    gw.add_element(LOCKED, "Zone", details={"height": 3.0}, editable=False)
    gw.add_element(LINKED, "Zone", details={"height": 3.0}, hotlink=g(9))
    return gw


def height(guid, h):
    return {"command": "ModifyZones", "parameters": {"zonesWithDetails": [{"elementId": {"guid": guid}, "height": h}]}}


def prop(value):
    return {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": ZONE}, "propertyId": {"guid": PROP}, "propertyValue": {"value": value}}]}}


# A new element must name its story; the fake creates on story 0.
MORPH = {"command": "CreateMorphs", "parameters": {"morphsData": [{"x": 1, "floorIndex": 0}]}}
DELETE = {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": ZONE}}]}}


def test_allowed_commands_match_multiconn():
    from multiconn_archicad.models.tapir.types import BatchCommandName

    assert batch.BATCH_COMMANDS == {c.value for c in BatchCommandName}


def test_preview_changes_nothing_and_apply_reads_back():
    gw = model()
    cmds = [height(ZONE, 3.5), prop("b"), MORPH]
    p = batch.preview_command_batch_impl(gw, 1, cmds)
    assert p["success"] and p["plan_token"]
    assert p["property_changes"] == [{"guid": ZONE, "property_guid": PROP, "old": {"value": "a"}, "new": "b"}]
    assert gw.elements[ZONE]["details"]["height"] == 3.0 and len(gw.elements) == 3
    out = batch.apply_command_batch_impl(gw, 1, p["plan_token"])
    assert out["success"] and len(out["created"]) == 1
    assert gw.elements[ZONE]["details"]["height"] == 3.5 and gw.elements[ZONE]["props"][PROP] == "b"
    assert "dryRun" not in gw.batches[-1]


def test_failed_trial_gives_no_token():
    gw = model()
    p = batch.preview_command_batch_impl(gw, 1, [height(ZONE, 4), height(LOCKED, 4)])
    assert not p["success"] and p["plan_token"] is None and p["failure"]["commandIndex"] == 1
    assert gw.elements[ZONE]["details"]["height"] == 3.0


def test_apply_refuses_changed_model_or_commands():
    gw = model()
    token = batch.preview_command_batch_impl(gw, 1, [height(ZONE, 4)])["plan_token"]
    # Apply takes no commands, so other commands cannot be run on this token: the server refuses the call.
    with pytest.raises(ToolError, match="apply_command_batch does not take commands"):
        call_tool(build_server(lambda: gw), "apply_command_batch", port=1, plan_token=token,
                  commands=[height(ZONE, 5)])
    gw.elements[ZONE]["details"]["height"] = 2.8
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, token)
    assert len(gw.batches) == 1


def test_delete_needs_explicit_approval():
    gw = model()
    p = batch.preview_command_batch_impl(gw, 1, [DELETE])
    assert p["deletes"] == ["DeleteElements"] and ZONE in gw.elements
    with pytest.raises(ArchicadDataError, match="allow_delete"):
        batch.apply_command_batch_impl(gw, 1, p["plan_token"])
    assert batch.apply_command_batch_impl(gw, 1, p["plan_token"], allow_delete=True)["success"]
    assert ZONE not in gw.elements


@pytest.mark.parametrize("cmds, message", [
    ([], "1 to 50"),
    ([{"command": "PublishPublisherSet"}], "cannot run"),
    ([{"command": "DeleteElements", "parameters": {"elements": [], "dryRun": True}}], "dryRun"),
    ([height(LINKED, 4)], "hotlink"),
    ([height(g(77), 4)], "not found"),
])
def test_refused_before_anything_runs(cmds, message):
    gw = model()
    with pytest.raises(ArchicadDataError, match=message):
        batch.preview_command_batch_impl(gw, 1, cmds)
    assert not hasattr(gw, "batches")


def test_ignored_dry_run_and_broken_rollback_are_reported():
    gw = model()
    gw.ignore_dry_run = True
    with pytest.raises(ArchicadDataError, match="may have been applied"):
        batch.preview_command_batch_impl(gw, 1, [height(ZONE, 4)])
    for cmd in (height(ZONE, 4), MORPH):
        gw = model()
        gw.broken_rollback = True
        with pytest.raises(ArchicadDataError, match="rollback was not complete"):
            batch.preview_command_batch_impl(gw, 1, [cmd])


def test_dropped_writes_are_not_success():
    gw = model()
    cmds = [prop("b"), MORPH]
    token = batch.preview_command_batch_impl(gw, 1, cmds)["plan_token"]
    gw.silently_drop_writes = True
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and out["property_mismatch"] and out["created_but_missing"]


@pytest.mark.parametrize("value_type, sent, ok", [
    ("Boolean", "true", True), ("Boolean", "false", True), ("String", "true", False)])
def test_yes_no_values_match_whatever_the_case_but_text_does_not(value_type, sent, ok):
    gw = model()
    gw.add_property(PROP, "Test", "Flag", value_type=value_type)
    if value_type == "String":  # a text property that comes back in another case really differs
        gw._t_SetPropertyValuesOfElements = lambda p, real=gw._t_SetPropertyValuesOfElements: real(
            {**p, "elementPropertyValues": [{**i, "propertyValue": {"value": i["propertyValue"]["value"].capitalize()}}
                                            for i in p["elementPropertyValues"]]})
    token = batch.preview_command_batch_impl(gw, 1, [prop(sent)])["plan_token"]
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert gw.elements[ZONE]["props"][PROP] == sent.capitalize()
    assert out["success"] is ok and bool(out["property_mismatch"]) is not ok


def test_dropped_yes_no_write_is_still_a_mismatch():
    gw = model()
    gw.add_property(PROP, "Test", "Flag", value_type="Boolean")
    gw.elements[ZONE]["props"][PROP] = "False"
    token = batch.preview_command_batch_impl(gw, 1, [prop("true")])["plan_token"]
    gw.silently_drop_writes = True
    assert not batch.apply_command_batch_impl(gw, 1, token)["success"]


def test_yes_no_list_is_compared_with_letter_case():
    gw = model()
    gw.add_property(PROP, "Test", "Flags", value_type="Boolean", collection="List")
    token = batch.preview_command_batch_impl(gw, 1, [prop("true")])["plan_token"]
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert not out["success"] and out["property_mismatch"][0]["read_back"] == {"value": "True"}


def test_result_survives_when_the_property_types_cannot_be_read(monkeypatch):
    gw = model()
    gw.add_property(PROP, "Test", "Flag", value_type="Boolean")
    token = batch.preview_command_batch_impl(gw, 1, [prop("true"), MORPH])["plan_token"]
    execute = gw._t_ExecuteCommands

    def apply_then_lose_type(parameters):
        result = execute(parameters)
        gw.typed_unreadable.add(PROP)
        return result

    monkeypatch.setattr(gw, "_t_ExecuteCommands", apply_then_lose_type)
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert len(out["created"]) == 1 and not out["success"]
    assert out["property_mismatch"][0]["expected"] == "true"
    assert out["verification"] == "unverified"
    assert "no valid value" in out["property_mismatch"][0]["reason"]


def undefine(**extra):
    return {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": ZONE}, "propertyId": {"guid": PROP}, "valueStatus": "UserUndefined", **extra}]}}


def test_setting_a_property_to_undefined_matches_when_archicad_confirms_it():
    gw = model()
    token = batch.preview_command_batch_impl(gw, 1, [undefine()])["plan_token"]
    out = batch.apply_command_batch_impl(gw, 1, token)
    assert gw.elements[ZONE]["props"][PROP] is None and out["success"] and out["property_mismatch"] == []


def test_undefined_that_did_not_arrive_or_cannot_be_confirmed_is_a_mismatch():
    # still the old value; a text that only looks undefined; a status that cannot be read
    for left, unreadable in (("a", False), ("<Undefined>", False), (None, True)):
        gw = model()
        token = batch.preview_command_batch_impl(gw, 1, [undefine()])["plan_token"]
        gw.silently_drop_writes = left is not None
        real = gw._t_ExecuteCommands
        def apply(p):
            result = real(p)
            gw.elements[ZONE]["props"][PROP] = left
            if unreadable:
                gw.typed_unreadable.add(PROP)
            return result

        gw._t_ExecuteCommands = apply
        out = batch.apply_command_batch_impl(gw, 1, token)
        assert not out["success"] and out["property_mismatch"][0]["expected_status"] == "userUndefined"
        assert out["property_mismatch"][0]["reason"]


def recording(gw):
    """Record every call that reaches Archicad, reads included."""
    calls = []
    for route in ("tapir", "official"):
        real = getattr(gw, route)
        setattr(gw, route, lambda port, cmd, params=None, real=real: (calls.append(cmd), real(port, cmd, params))[1])
    return calls


@pytest.mark.parametrize("status", ["Default", "UserUndefined"])
@pytest.mark.parametrize("value", [{"value": "b"}, {"value": "a"}, {"value": ""}, {}, None])
def test_a_value_archicad_would_ignore_is_refused_before_any_call(status, value):
    gw = model()
    good = [height(ZONE, 3.5), undefine(valueStatus=status)]
    token = batch.preview_command_batch_impl(gw, 1, good)["plan_token"]
    calls, bad = recording(gw), [height(ZONE, 3.5), undefine(valueStatus=status, propertyValue=value)]
    sent = copy.deepcopy(bad)
    with pytest.raises(ArchicadDataError) as e:
        batch.preview_command_batch_impl(gw, 1, bad)
    for part in ("Command 1 (SetPropertyValuesOfElements)", "elementPropertyValues[0]", ZONE, PROP, status,
                 "remove propertyValue", "Nothing was run"):
        assert part in str(e.value)
    # Apply takes no commands, so the contradiction cannot be sent with the token of the good batch either.
    with pytest.raises(ToolError, match="apply_command_batch does not take commands"):
        call_tool(build_server(lambda: gw), "apply_command_batch", port=1, plan_token=token, commands=bad,
                  allow_delete=True)
    assert calls == [] and bad == sent
    assert gw.elements[ZONE]["props"][PROP] == "a" and gw.elements[ZONE]["details"]["height"] == 3.0


def test_refusal_names_every_contradicting_entry_even_without_a_guid():
    entries = prop("b")["parameters"]["elementPropertyValues"] + [
        {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}, "propertyId": {"guid": PROP},
         "propertyValue": {"value": "x"}, "valueStatus": "Default"}]
    cmds = [MORPH, {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": entries}},
            undefine(propertyValue={"value": "y"})]
    with pytest.raises(ArchicadDataError) as e:
        batch.preview_command_batch_impl(model(), 1, cmds)
    text = str(e.value)
    assert "Command 1 (SetPropertyValuesOfElements), elementPropertyValues[1]" in text and "resultOf" in text
    assert "Command 2 (SetPropertyValuesOfElements), elementPropertyValues[0]" in text
    assert "elementPropertyValues[0]: element" in text
    assert "Command 0" not in text and "Command 1 (SetPropertyValuesOfElements), elementPropertyValues[0]" not in text


def unchanged_batches():
    explicit = prop("b")
    explicit["parameters"]["elementPropertyValues"][0]["valueStatus"] = "Value"
    return {"value": [prop("b")], "empty text": [prop("")], "explicit Value": [explicit], "undefined": [undefine()],
            "default": [undefine(valueStatus="Default")], "mixed": [height(ZONE, 3.5), prop("b"), undefine(), MORPH],
            "delete": [DELETE]}


@pytest.mark.parametrize("name", list(unchanged_batches()))
def test_batches_without_a_contradiction_still_preview(name):
    gw, cmds = model(), unchanged_batches()[name]
    p = batch.preview_command_batch_impl(gw, 1, cmds)
    assert p["success"] and p["plan_token"]
    assert gw.batches[-1]["commands"] == cmds


def test_a_later_value_in_the_batch_replaces_the_undefined():
    gw = model()
    cmds = [undefine(), prop("b")]
    token = batch.preview_command_batch_impl(gw, 1, cmds)["plan_token"]
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]


def test_real_text_with_the_undefined_mark_is_a_mismatch_only_when_it_differs():
    gw = model()
    token = batch.preview_command_batch_impl(gw, 1, [prop("<Undefined>")])["plan_token"]
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]


# ---- through the MCP tools: a contradiction is refused before a gateway exists ----

CONTRADICTION = [height(ZONE, 3.5), undefine(propertyValue={"value": "b"})]
# Apply takes no commands. Sending them is refused as early as a contradiction in the preview: before a gateway exists.
NO_COMMANDS = "apply_command_batch does not take commands"
CALLS = [("preview_command_batch", {}, r"elementPropertyValues\[0\].*Nothing was run"),
         ("apply_command_batch", {"plan_token": "x", "allow_delete": True}, NO_COMMANDS)]


def call_tool(mcp_server, name, **args):
    return asyncio.run(mcp_server.call_tool(name, args))


@pytest.mark.parametrize("tool, extra, message", CALLS)
def test_contradiction_is_refused_before_the_gateway_is_asked_for(tool, extra, message):
    asked = []
    mcp_server = build_server(lambda: (asked.append(1), model())[1])
    with pytest.raises(ToolError, match=message):
        call_tool(mcp_server, tool, port=1, commands=CONTRADICTION, **extra)
    assert asked == []


@pytest.mark.parametrize("commands, connects", [(CONTRADICTION, False), ([height(ZONE, 3.5)], True)])
@pytest.mark.parametrize("tool, extra, message", CALLS)
def test_first_call_with_a_port_argument_connects_only_without_a_contradiction(
        monkeypatch, tool, extra, message, commands, connects):
    """The real, not yet created gateway of a server started with --port. The valid batch shows that the traps work.
    Commands sent with an apply never connect: valid or not, the call is refused first."""
    connects = connects and tool == "preview_command_batch"
    from multiconn_archicad.orchestration.system import cli_parser

    port, tried, created = 19743, [], []

    def trap(name):
        real = getattr(socket.socket, name)

        def connect(self, address):
            if isinstance(address, tuple) and address[1] in range(19723, 19744):
                tried.append(address[1])
                raise ConnectionRefusedError("no Archicad in this test")
            return real(self, address)
        monkeypatch.setattr(socket.socket, name, connect)

    trap("connect")
    trap("connect_ex")
    monkeypatch.setattr(server, "MultiConnGateway", lambda: (created.append(1), MultiConnGateway())[1])
    monkeypatch.setattr(sys, "argv", ["archwiz-bridge", "--port", str(port)])
    monkeypatch.setattr(cli_parser, "_parsed_cli_args_cache", None)
    _default_gateway.cache_clear()
    try:
        refused = "Nothing was run" if tool == "preview_command_batch" else NO_COMMANDS
        with pytest.raises(ToolError, match="19743 is closed" if connects else refused):
            call_tool(build_server(), tool, port=port, commands=commands, **extra)
        assert bool(created) == connects and bool(tried) == connects
    finally:
        _default_gateway.cache_clear()
