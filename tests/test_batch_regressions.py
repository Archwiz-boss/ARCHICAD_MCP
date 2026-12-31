import math
from concurrent.futures import ThreadPoolExecutor
from importlib import reload
from threading import Event

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch, write_previews
from fake_archicad import g
from test_batch_write import MORPH, PROP, ZONE, model, prop, undefine


def preview(gw, commands):
    return batch.preview_command_batch_impl(gw, 1, commands)


@pytest.mark.parametrize("helper", ["_exists", "_state", "_project"])
def test_post_trial_read_failure_warns_that_rollback_is_unconfirmed(monkeypatch, helper):
    gw = model()
    original = getattr(batch, helper)
    cause = ArchicadDataError("Could not read the trial state. Nothing was written.")

    def fail_after_trial(*args):
        if getattr(gw, "batches", []):
            raise cause
        return original(*args)

    def unexpected_token(*args, **kwargs):
        pytest.fail("A preview token requires a verified rollback")

    monkeypatch.setattr(batch, helper, fail_after_trial)
    monkeypatch.setattr(batch, "issue_preview", unexpected_token)
    with pytest.raises(ArchicadDataError) as error:
        preview(gw, [MORPH])

    assert len(gw.batches) == 1 and gw.batches[0]["dryRun"] is True
    message = str(error.value)
    assert "trial run was sent" in message
    assert "could not confirm" in message
    assert "Check the model" in message and "Ctrl+Z" in message
    assert "Do not apply this batch" in message
    assert "Could not read the trial state" in message
    assert "Nothing was written" not in message
    assert error.value.__cause__ is cause


def test_a_creation_preview_is_single_use():
    gw = model()
    token = preview(gw, [MORPH])["plan_token"]
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, token)
    assert len(gw.batches) == 2


def test_evicted_preview_explains_why_to_preview_again(monkeypatch):
    monkeypatch.setattr(batch, "_previews", write_previews.PreviewTokens())
    gw = model()
    commands = [MORPH]
    oldest = preview(gw, commands)["plan_token"]
    for _ in range(256):
        latest = preview(gw, commands)["plan_token"]
    with pytest.raises(ArchicadDataError, match="older preview.*evicted.*preview again"):
        batch.apply_command_batch_impl(gw, 1, oldest)
    assert all(entry.get("dryRun") for entry in gw.batches)
    assert batch.apply_command_batch_impl(gw, 1, latest)["success"]


def test_parallel_apply_consumes_token_before_dispatch(monkeypatch):
    gw = model()
    token = preview(gw, [MORPH])["plan_token"]
    dispatched, finish = Event(), Event()
    execute = gw._t_ExecuteCommands

    def apply_blocked(parameters):
        if not dispatched.is_set():
            dispatched.set()
            assert finish.wait(5)
        return execute(parameters)

    monkeypatch.setattr(gw, "_t_ExecuteCommands", apply_blocked)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(batch.apply_command_batch_impl, gw, 1, token)
        try:
            assert dispatched.wait(5)
            with pytest.raises(ArchicadDataError, match="plan_token"):
                batch.apply_command_batch_impl(gw, 1, token)
        finally:
            finish.set()
        assert first.result()["success"]
    assert len(gw.batches) == 2


def test_timeout_after_dispatch_consumes_preview(monkeypatch):
    gw = model()
    token = preview(gw, [MORPH])["plan_token"]
    execute = gw._t_ExecuteCommands

    def apply_then_timeout(parameters):
        execute(parameters)
        raise TimeoutError("No reply")

    monkeypatch.setattr(gw, "_t_ExecuteCommands", apply_then_timeout)
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["written"] is None
    assert "check the model" in result["note"].lower()
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, token)
    assert len(gw.batches) == 2


@pytest.mark.parametrize("boundary", ["port", "project", "restart"])
def test_preview_cannot_cross_boundary(boundary):
    gw = model()
    token = preview(gw, [MORPH])["plan_token"]
    port = 1
    if boundary == "port":
        port = 2
    elif boundary == "project":
        gw.project_location = "Other/Fictional.pln"
    elif boundary == "restart":
        reload(batch)
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, port, token)
    assert len(gw.batches) == 1


@pytest.mark.parametrize("old, changed", [(None, "<Undefined>"), ("<Undefined>", None)])
def test_undefined_status_change_invalidates_preview(old, changed):
    gw = model()
    gw.elements[ZONE]["props"][PROP] = old
    commands = [prop("replacement")]
    token = preview(gw, commands)["plan_token"]
    gw.elements[ZONE]["props"][PROP] = changed
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, token)
    gw.elements[ZONE]["props"][PROP] = old
    with pytest.raises(ArchicadDataError, match="plan_token"):
        batch.apply_command_batch_impl(gw, 1, token)
    assert len(gw.batches) == 1


def test_untitled_project_without_stable_identity_cannot_issue_a_preview():
    gw = model()
    gw.project_location = None
    with pytest.raises(ArchicadDataError, match="stable project identity"):
        preview(gw, [MORPH])
    assert not hasattr(gw, "batches")


def test_rollback_detects_undefined_changed_to_literal():
    gw = model()
    gw.elements[ZONE]["props"][PROP] = None
    gw.broken_rollback = True
    with pytest.raises(ArchicadDataError, match="rollback was not complete"):
        preview(gw, [prop("<Undefined>")])


def test_literal_undefined_write_requires_literal_read_back():
    gw = model()
    gw.elements[ZONE]["props"][PROP] = None
    commands = [prop("<Undefined>")]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["property_mismatch"]


@pytest.mark.parametrize("kind, success", [("String", False), ("Integer", True)])
def test_numeric_looking_spelling_depends_on_property_type(kind, success):
    gw = model()
    gw.add_property(PROP, "Test", "Value", value_type=kind)
    gw.elements[ZONE]["props"][PROP] = "1"
    commands = [prop("001")]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert result["success"] is success


def test_angle_property_is_written_in_degrees_and_typed_read_back_is_in_radians():
    gw = model()
    gw.add_property(PROP, "Test", "Angle", value_type="Real", measure="Angle")
    gw.elements[ZONE]["props"][PROP] = "45"
    commands = [prop("90")]
    token = preview(gw, commands)["plan_token"]
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]


@pytest.mark.parametrize("sent, display, kind, typed, success", [
    ("30", "29.999999999999996", "angle", 0.523598776, True),
    ("28.93", "28.929999999999993", "angle", round(math.radians(28.93), 9), True),
    ("90", str(math.nextafter(90, math.inf, steps=4)), "angle", 1.570796327, True),
    ("90", str(math.nextafter(90, math.inf, steps=5)), "angle", 1.570796327, False),
    ("90", "90.00000001", "angle", math.radians(90.00000001), False),
    ("0", "0", "angle", 1e-20, False),
    ("0", "1e-20", "angle", 0.0, False),
    ("1e-300", "1e-300", "angle", 0.0, False),
    ("5e-324", "0", "angle", 1e-10, False),
    ("360", "0", "angle", 0.0, False),
    ("90", "90", "angle", 1.5707963267949, True),
    ("90", "90", "angle", 1.570796327, True),
    ("1.2", "1.2", "length", math.nextafter(1.2, math.inf), True),
    ("1.2", "1.2", "length", math.nextafter(1.2, math.inf, steps=2), False),
    ("1e3;2", "1000; 2", "numberList", [1000, 2], True),
    ("1.0", "1", "integer", 1, True),
    (".5", "0.5", "number", 0.5, True),
    ("1.1", "1", "integer", 1, False),
    ("1.2", "1.2", "length", 1.3, False),
    ("1000000001", "1000000000", "number", 1000000000, False),
])
def test_numeric_variants_against_si_and_typed_read_back(monkeypatch, sent, display, kind, typed, success):
    gw = model()
    commands = [prop(sent)]
    token = preview(gw, commands)["plan_token"]
    execute = gw._t_ExecuteCommands

    def apply_then_read_back(parameters):
        answer = execute(parameters)
        gw.elements[ZONE]["props"][PROP] = display
        gw._t_GetTypedPropertyValuesOfElements = lambda _: {"propertyValuesForElements": [
            {"propertyValues": [{"propertyValue": {"status": "normal", "type": kind, "value": typed},
                                 "isDefault": False}]}]}
        return answer

    monkeypatch.setattr(gw, "_t_ExecuteCommands", apply_then_read_back)
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert result["success"] is success


def test_numeric_list_uses_typed_items():
    gw = model()
    gw.add_property(PROP, "Test", "Numbers", value_type="Integer", collection="List")
    gw.elements[ZONE]["props"][PROP] = "1; 2"
    commands = [prop("001;2")]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    assert batch.apply_command_batch_impl(gw, 1, token)["success"]


def test_different_large_real_values_are_not_equal():
    gw = model()
    gw.add_property(PROP, "Test", "Number", value_type="Real")
    gw.elements[ZONE]["props"][PROP] = "1000000000"
    commands = [prop("1000000001")]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    assert not batch.apply_command_batch_impl(gw, 1, token)["success"]


def reset_to_default():
    command = undefine()
    command["parameters"]["elementPropertyValues"][0]["valueStatus"] = "Default"
    return command


def test_default_has_its_own_preview_status_and_can_be_verified():
    gw = model()
    commands = [reset_to_default()]
    p = preview(gw, commands)
    assert p["property_changes"][0]["new_status"] == "Default"
    assert preview(gw, [undefine()])["property_changes"][0]["new_status"] == "UserUndefined"
    assert batch.apply_command_batch_impl(gw, 1, p["plan_token"])["success"]


def test_matching_default_value_requires_is_default():
    gw = model()
    gw.elements[ZONE]["props"][PROP] = "default"
    commands = [reset_to_default()]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    assert not batch.apply_command_batch_impl(gw, 1, token)["success"]


def test_matching_value_does_not_confirm_an_override_of_a_default():
    gw = model()
    gw.add_property(PROP, "Test", "Flag", value_type="Boolean")
    gw.elements[ZONE]["props"][PROP] = "True"
    gw.elements[ZONE]["default_props"].add(PROP)
    commands = [prop("true")]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["verification"] == "mismatch"
    assert "still uses its default" in result["property_mismatch"][0]["reason"]


def test_missing_default_flag_is_unverified(monkeypatch):
    gw = model()
    commands = [reset_to_default()]
    token = preview(gw, commands)["plan_token"]
    read = gw._t_GetTypedPropertyValuesOfElements

    def partial_response(parameters):
        answer = read(parameters)
        if PROP in gw.elements[ZONE]["default_props"]:
            answer["propertyValuesForElements"][0]["propertyValues"][0].pop("isDefault")
        return answer

    monkeypatch.setattr(gw, "_t_GetTypedPropertyValuesOfElements", partial_response)
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["verification"] == "unverified"
    assert "isDefault" in result["property_mismatch"][0]["reason"]


def test_raw_cell_error_is_kept_even_when_typed_read_says_undefined(monkeypatch):
    gw = model()
    commands = [undefine()]
    token = preview(gw, commands)["plan_token"]
    read = gw._t_GetPropertyValuesOfElements

    def partial_response(parameters):
        if gw.elements[ZONE]["props"][PROP] is None:
            return {"propertyValuesForElements": [{"propertyValues": [
                {"error": {"code": -2130313215, "message": "Cell unavailable"}}]}]}
        return read(parameters)

    monkeypatch.setattr(gw, "_t_GetPropertyValuesOfElements", partial_response)
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["verification"] == "unverified"
    assert "Cell unavailable" in result["property_mismatch"][0]["reason"]


def test_undefined_default_does_not_confirm_an_explicit_undefined_write():
    gw = model()
    gw.elements[ZONE]["props"][PROP] = None
    gw.elements[ZONE]["default_props"].add(PROP)
    commands = [undefine()]
    token = preview(gw, commands)["plan_token"]
    gw.silently_drop_writes = True
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["verification"] == "mismatch"
    assert result["property_mismatch"][0]["expected_status"] == "userUndefined"


@pytest.mark.parametrize("failed_read", ["GetDetailsOfElements", "GetTypedPropertyValuesOfElements",
                                        "GetPropertyValuesOfElements"])
def test_read_back_failure_retains_the_batch_response(monkeypatch, failed_read):
    gw = model()
    commands = [prop("b"), MORPH]
    token = preview(gw, commands)["plan_token"]
    execute = gw._t_ExecuteCommands
    response = {}

    def apply_then_fail(parameters):
        response.update(execute(parameters))
        gw.failing.add(failed_read)
        return response

    monkeypatch.setattr(gw, "_t_ExecuteCommands", apply_then_fail)
    result = batch.apply_command_batch_impl(gw, 1, token)
    assert not result["success"] and result["written"] is True
    assert result["verification"] == "unverified" and result["batch_response"] == response
    assert "Ctrl+Z" in result["note"]


def test_creation_followed_by_deletion_is_not_missing():
    delete = {"command": "DeleteElements", "parameters": {"elements": [
        {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}}]}}
    gw = model()
    commands = [MORPH, delete]
    token = preview(gw, commands)["plan_token"]
    result = batch.apply_command_batch_impl(gw, 1, token, allow_delete=True)
    assert result["success"] and result["created_but_missing"] == []
    assert len(gw.elements) == 3


def test_unsupported_result_of_path_explains_accepted_syntax():
    gw = model()
    delete = {"command": "DeleteElements", "parameters": {"elements": [
        {"elementId": {"resultOf": {"commandIndex": 0, "path": ".elements[0].elementId"}}}]}}
    with pytest.raises(ArchicadDataError, match=r"dot-separated keys.*elements\[0\]\.elementId"):
        preview(gw, [MORPH, delete])
    assert len(gw.batches) == 1 and gw.batches[0]["dryRun"]


def test_rejected_result_of_target_explains_accepted_syntax():
    gw = model()
    delete = {"command": "DeleteElements", "parameters": {"elements": [
        {"elementId": {"resultOf": {"commandIndex": 0, "path": "elements[99].elementId"}}}]}}
    result = preview(gw, [MORPH, delete])
    assert not result["success"] and result["plan_token"] is None
    assert "dot-separated keys" in result["note"] and "elements[0].elementId" in result["note"]


@pytest.mark.parametrize("count", [0, 100, 102])
def test_preview_counts_property_changes_and_explains_omissions(count):
    gw = model()
    items = []
    for i in range(count):
        guid = g(100 + i)
        gw.add_element(guid, "Zone", props={PROP: "old"})
        items.append({"elementId": {"guid": guid}, "propertyId": {"guid": PROP},
                      "propertyValue": {"value": "new"}})
    commands = ([{"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": items}}]
                if items else [MORPH])
    result = preview(gw, commands)
    omitted = max(0, count - 100)
    assert result["success"] and result["plan_token"] and gw.batches[-1]["dryRun"]
    assert result["property_changes_total"] == count
    assert result["property_changes_omitted"] == omitted
    assert len(result["property_changes"]) == count - omitted
    if omitted:
        assert f"{omitted} property changes are omitted" in result["note"]
        assert "before confirming" in result["note"]
        assert "original commands input parameter" in result["note"]
        assert "returned commands list contains only command names" in result["note"]
        assert "list the omitted items" in result["note"]
        assert "split into batches of at most 100" in result["note"]


@pytest.mark.parametrize("count", [100, 120])
def test_delete_preview_discloses_every_omitted_element_before_approval(count):
    gw = model()
    elements = []
    for i in range(count):
        guid = g(300 + i)
        gw.add_element(guid, "Morph")
        elements.append({"elementId": {"guid": guid}})
    commands = [{"command": "DeleteElements", "parameters": {"elements": elements}}]
    result = preview(gw, commands)
    assert result["success"] and result["plan_token"] and result["deletes"] == ["DeleteElements"]
    assert result["elements_involved"] == count and result["elements_omitted"] == count - 100
    assert result["commands"] == ["DeleteElements"] and len(result["elements"]) == 100
    if count > 100:
        assert f"{count - 100} elements are omitted" in result["note"]
        assert "original commands input parameter" in result["note"]
        assert "show the full list of deletion targets" in result["note"]
        assert "before asking for explicit deletion approval" in result["note"]
    assert all(g(300 + i) in gw.elements for i in range(count))
    assert all(entry.get("dryRun") for entry in gw.batches)


@pytest.mark.parametrize("status", ["Default", "UserUndefined"])
def test_preview_distinguishes_status_of_a_property_on_a_new_element(status):
    gw = model()
    command = undefine(valueStatus=status)
    command["parameters"]["elementPropertyValues"][0]["elementId"] = {
        "resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}
    commands = [MORPH, command]
    result = preview(gw, commands)
    change, = result["property_changes"]
    assert "guid" not in change and change["trial_guid"] not in gw.elements
    assert change["old"] is None and change["new_status"] == status
    assert batch.apply_command_batch_impl(gw, 1, result["plan_token"])["success"]
