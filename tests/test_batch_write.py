import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch

ZONE, LOCKED, LINKED, PROP = g(1), g(2), g(3), g(50)


def model():
    gw = FakeArchicad()
    gw.add_element(ZONE, "Zone", details={"height": 3.0}, props={PROP: "a"})
    gw.add_element(LOCKED, "Zone", details={"height": 3.0}, editable=False)
    gw.add_element(LINKED, "Zone", details={"height": 3.0}, hotlink=g(9))
    return gw


def height(guid, h):
    return {"command": "ModifyZones", "parameters": {"zonesWithDetails": [{"elementId": {"guid": guid}, "height": h}]}}


def prop(value):
    return {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": ZONE}, "propertyId": {"guid": PROP}, "propertyValue": {"value": value}}]}}


MORPH = {"command": "CreateMorphs", "parameters": {"morphsData": [{"x": 1}]}}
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
    out = batch.apply_command_batch_impl(gw, 1, cmds, p["plan_token"])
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
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, [height(ZONE, 5)], token)
    gw.elements[ZONE]["details"]["height"] = 2.8
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, [height(ZONE, 4)], token)
    assert len(gw.batches) == 1


def test_delete_needs_explicit_approval():
    gw = model()
    p = batch.preview_command_batch_impl(gw, 1, [DELETE])
    assert p["deletes"] == ["DeleteElements"] and ZONE in gw.elements
    with pytest.raises(ArchicadDataError, match="allow_delete"):
        batch.apply_command_batch_impl(gw, 1, [DELETE], p["plan_token"])
    assert batch.apply_command_batch_impl(gw, 1, [DELETE], p["plan_token"], allow_delete=True)["success"]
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
    out = batch.apply_command_batch_impl(gw, 1, cmds, token)
    assert not out["success"] and out["property_mismatch"] and out["created_but_missing"]
