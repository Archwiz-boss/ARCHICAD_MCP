"""Applying one preview cancels the pending previews with the same tool, port, project and plan."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Barrier

import pytest
from fake_archicad import FakeArchicad, g
from mcp.server.mcpserver.exceptions import ToolError

import test_batch_write
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch, write_previews
from test_write_tool_contract import CASES, CONSENT, EVERY_WRITE_TOOL, WRITES, Case, Run, _module_of, call

SAME = "(?s)identical preview was applied first.*this call wrote nothing.*preview again.*confirmation"
WRITTEN = "The first one has been written"
STOPPED = "stopped before anything was sent to Archicad, so it wrote nothing either"
UNKNOWN = "Sending the first one was started, but its result is unknown: it may or may not have been written"
GENERIC = "plan_token is used, unknown"
# Runs one apply at a time by itself: the second call cannot rebuild its plan before the first one is done.
ONE_AT_A_TIME = {"apply_room_clear_dimensions"}
DATA_WRITES = WRITES - {"ChangeWindow"}


def store_of(tool):
    return batch._previews if tool == "apply_command_batch" else write_previews._dedicated_previews


def approval(tool):
    return dict.fromkeys(CONSENT.get(tool, ()), True)


def preview_again(run, **changed):
    return call(run.gw, run.tool.replace("apply_", "preview_", 1), {"port": 1} | run.case.args | changed)["plan_token"]


def apply(run, token):
    return call(run.gw, run.tool, {"port": 1, "plan_token": token} | approval(run.tool))


def refused(run, token, match=SAME):
    sent = list(run.sent)
    with pytest.raises(ToolError, match=match):
        apply(run, token)
    assert run.sent == sent


# ---- every write tool -----------------------------------------------------

@EVERY_WRITE_TOOL
def test_one_after_the_other_writes_once_and_says_why(tool, monkeypatch):
    run = Run(tool, monkeypatch)
    others = [preview_again(run), preview_again(run)]
    assert len({run.token, *others}) == 3
    assert apply(run, others[0])["success"] is True
    for _ in range(2):  # the reason does not change when the token is tried again
        refused(run, run.token, WRITTEN)
        refused(run, others[1], WRITTEN)
    refused(run, others[0], GENERIC)
    assert run.case.written(run.sent, run.gw) == run.case.planned(run.preview)


@EVERY_WRITE_TOOL
def test_at_once_writes_once(tool, monkeypatch):
    """Both calls have rebuilt and compared their plan before either claims its preview."""
    run = Run(tool, monkeypatch)
    tokens = [run.token, preview_again(run)]
    both_ready, consume = Barrier(2, timeout=10), write_previews.PreviewApplication.consume

    def wait_for_the_other(self, *args, **kwargs):
        if tool not in ONE_AT_A_TIME:
            both_ready.wait()
        return consume(self, *args, **kwargs)

    monkeypatch.setattr(write_previews.PreviewApplication, "consume", wait_for_the_other)
    impl = getattr(_module_of(tool), f"{tool}_impl")

    def one(token):
        try:
            return impl(run.gw, 1, token, **approval(tool))
        except ArchicadDataError as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(one, tokens))
    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1 and "identical preview was applied first" in str(errors[0])
    assert next(r for r in results if r is not errors[0])["success"] is True
    assert run.case.written(run.sent, run.gw) == run.case.planned(run.preview)


@EVERY_WRITE_TOOL
def test_another_plan_project_port_or_tool_is_not_cancelled(tool, monkeypatch):
    run, store = Run(tool, monkeypatch), store_of(tool)
    stored = store.require(run.token)
    same = store.issue(stored)
    different = [store.issue(replace(stored, **change)) for change in (
        {"plan": ["another plan"]}, {"project": (False, "Other/Test.pln", None, "Other")}, {"port": 2},
        {"tool": "another_tool"})]
    assert apply(run, run.token)["success"] is True
    for token in different:
        store.require(token)
        store.discard(token)
    with pytest.raises(ArchicadDataError, match=SAME):
        store.require(same)


@EVERY_WRITE_TOOL
def test_refusal_for_a_changed_model_cancels_nothing(tool, monkeypatch):
    run = Run(tool, monkeypatch)
    other = preview_again(run)
    run.case.change(run.gw)
    refused(run, run.token, "(?i)preview again")
    store_of(tool).require(other)
    assert not run.sent


@EVERY_WRITE_TOOL
def test_a_lost_reply_cancels_too(tool, monkeypatch):
    """The write may have reached Archicad, so an identical preview must not repeat it."""
    run = Run(tool, monkeypatch)
    other, tapir = preview_again(run), run.gw.tapir

    def lose_the_reply(port, name, params=None):
        reply = tapir(port, name, params)
        if name in DATA_WRITES and not (params or {}).get("dryRun"):
            raise TimeoutError("No reply")
        return reply

    monkeypatch.setattr(run.gw, "tapir", lose_the_reply)
    try:
        assert apply(run, run.token)["success"] is False  # the batch tool reports it instead of raising
    except ToolError as error:
        assert "did not complete" in str(error)
    assert run.sent
    monkeypatch.setattr(run.gw, "tapir", tapir)
    # A worksheet that lost its reply has 1 item sent of many; every other tool lost its first batch.
    refused(run, other, UNKNOWN)


@EVERY_WRITE_TOOL
def test_an_apply_stopped_before_sending_is_not_called_written(tool, monkeypatch):
    """The other project is opened after the first token was claimed and before its write goes out."""
    if tool == "apply_command_batch":  # a batch that only changes elements reads nothing more once it is claimed
        monkeypatch.setitem(CASES, tool, creating_batch)
    run = Run(tool, monkeypatch)
    other, consume = preview_again(run), write_previews.PreviewTokens.consume

    def claim_then_switch(*args, **kwargs):
        consume(*args, **kwargs)
        run.gw.project_location = "Other/Test.pln"

    monkeypatch.setattr(write_previews.PreviewTokens, "consume", claim_then_switch)
    with pytest.raises(ToolError):
        apply(run, run.token)
    assert not data_writes(run)
    run.gw.project_location = "Fixtures/Test.pln"
    refused(run, other, STOPPED)


def test_a_batch_stopped_by_a_changed_story_is_not_called_written(monkeypatch):
    """The story is compared after the token was claimed and the project was checked for the last time."""
    monkeypatch.setitem(CASES, "apply_command_batch", creating_batch)
    run = Run("apply_command_batch", monkeypatch)
    other, consume = preview_again(run), write_previews.PreviewTokens.consume

    def claim_then_raise(*args, **kwargs):
        consume(*args, **kwargs)
        run.gw.stories[0]["level"] = 0.5
        run.gw.stories[0]["index"] = 5

    monkeypatch.setattr(write_previews.PreviewTokens, "consume", claim_then_raise)
    with pytest.raises(ToolError):
        apply(run, run.token)
    assert not data_writes(run)
    refused(run, other, STOPPED)


def test_nothing_to_change_is_not_called_written(monkeypatch):
    run = Run("apply_layer_visibility", monkeypatch)
    first, other = (preview_again(run, hide_keywords=["Notes"], show_keywords=None) for _ in range(2))
    assert apply(run, first)["attempted"] == 0
    refused(run, other, "had nothing to change, so nothing was sent")
    assert not run.sent


@pytest.mark.parametrize("answers, reason", [
    ([False, False], "Archicad confirmed none of it as written"),
    ([True, False], "Only 1 of 2 item.s. of the first one are confirmed as written")])
def test_refused_items_are_told_apart(answers, reason, monkeypatch):
    run = Run("apply_layer_visibility", monkeypatch)
    other = preview_again(run)
    monkeypatch.setattr(run.gw, "_t_ModifyLayers", lambda params: {"executionResults": [
        {"success": True} if ok else {"success": False, "error": {"message": "refused"}} for ok in answers]})
    assert apply(run, run.token)["success"] is False
    refused(run, other, reason)


@pytest.mark.parametrize("reply, reason", [
    ({"success": False, "rolledBack": True}, "Archicad confirmed none of it as written"), ({"success": False}, UNKNOWN)])
def test_a_batch_that_archicad_refuses_is_told_apart(reply, reason, monkeypatch):
    run = Run("apply_command_batch", monkeypatch)
    other, execute = preview_again(run), run.gw._t_ExecuteCommands
    monkeypatch.setattr(run.gw, "_t_ExecuteCommands", lambda p: execute(p) if p.get("dryRun") else reply)
    assert apply(run, run.token)["success"] is False
    refused(run, other, reason)


@pytest.mark.parametrize("tool, command", [("apply_zone_heights", "ModifyZones"),
                                           ("apply_command_batch", "ExecuteCommands")])
def test_a_write_the_gateway_could_not_deliver_is_not_called_sent(tool, command, monkeypatch):
    """The connection is gone when the gateway looks it up, so nothing reaches Archicad. The tool cannot know that."""
    run = Run(tool, monkeypatch)
    other, tapir = preview_again(run), run.gw.tapir

    def disconnected(port, name, params=None):
        if name == command and not (params or {}).get("dryRun"):
            raise LookupError("No Archicad on this port")
        return tapir(port, name, params)

    monkeypatch.setattr(run.gw, "tapir", disconnected)
    try:
        assert apply(run, run.token)["success"] is False
    except ToolError as error:
        assert "did not complete" in str(error)
    assert not run.sent
    monkeypatch.setattr(run.gw, "tapir", tapir)
    with pytest.raises(ToolError) as caught:
        apply(run, other)
    assert "was sent" not in str(caught.value) and UNKNOWN in str(caught.value)


def test_a_write_that_is_still_running_is_not_called_finished(monkeypatch):
    run = Run("apply_zone_heights", monkeypatch)
    other, modify, seen = preview_again(run), run.gw._t_ModifyZones, []
    impl = _module_of(run.tool).apply_zone_heights_impl

    def meanwhile(params):
        with pytest.raises(ArchicadDataError) as caught:
            impl(run.gw, 1, other)
        seen.append(str(caught.value))
        return modify(params)

    monkeypatch.setattr(run.gw, "_t_ModifyZones", meanwhile)
    assert apply(run, run.token)["success"] is True
    assert len(seen) == 1 and "still running and part of it may have been written" in seen[0]
    refused(run, other, WRITTEN)


# ---- approval that is missing ----------------------------------------------

def test_missing_deletion_approval_cancels_nothing(monkeypatch):
    monkeypatch.setitem(CASES, "apply_command_batch", lambda: Case(
        test_batch_write.model(), {"commands": [test_batch_write.DELETE]}, None, None, None))
    run = Run("apply_command_batch", monkeypatch)
    other = preview_again(run)
    run.refused(match="approve the deletion")
    assert apply(run, other)["success"] is True
    refused(run, run.token)


def test_missing_approval_of_expired_licences_cancels_nothing(monkeypatch):
    run = Run("apply_green_material_write", monkeypatch)
    for n, name in ((9101, "Mat1_ValidUntil"), (9102, "Mat1_CertNo")):
        run.gw.add_property(g(n), "Green Material", f"GreenMaterial_{name}")
        for guid in run.case.args["element_guids"]:
            run.gw.elements[guid]["props"][g(n)] = ""
    expired = {"slots": {"Mat1": {"CertNo": "GBM0001", "ValidUntil": "2020-01-01"}}}
    first, second = preview_again(run, **expired), preview_again(run, **expired)
    with pytest.raises(ToolError, match="allow_expired=true"):
        call(run.gw, run.tool, {"port": 1, "plan_token": first})
    assert not run.sent
    assert apply(run, second)["success"] is True
    refused(run, first)


# ---- layer visibility belongs to one window -----------------------------------

class Windows:
    """Two windows of one type, each with its own layer states, as layouts and worksheets have in Archicad."""

    def __init__(self, monkeypatch, window="Layout"):
        self.run = Run("apply_layer_visibility", monkeypatch)
        self.gw, self.window = self.run.gw, window
        self.layers = {name: deepcopy(self.gw.layers) for name in ("A", "B")}

    def show(self, name, database=...):
        self.gw.window, self.gw.layers = self.window, self.layers[name]
        self.gw.window_databases[self.window] = f"DB-{name}" if database is ... else database

    def hidden(self, name):
        return self.layers[name][0]["isHidden"]


@pytest.mark.parametrize("window", ["Layout", "Worksheet", "Section"])
def test_layers_of_two_windows_of_one_type_are_both_changed(window, monkeypatch):
    windows, tokens = Windows(monkeypatch, window), {}
    for name in ("A", "B"):
        windows.show(name)
        tokens[name] = preview_again(windows.run)
    for name in ("A", "B"):
        windows.show(name)
        assert apply(windows.run, tokens[name])["success"] is True and windows.hidden(name)


def test_layers_are_not_changed_in_another_window_of_the_same_type(monkeypatch):
    windows = Windows(monkeypatch)
    windows.show("A")
    token = preview_again(windows.run)
    windows.show("B")
    refused(windows.run, token, "window in front changed.*Preview again")
    assert not windows.run.sent and not windows.hidden("A") and not windows.hidden("B")


@pytest.mark.parametrize("window", ["Layout", "Worksheet", "Section", "Unknown"])
def test_a_window_that_cannot_be_identified_gets_no_token(window, monkeypatch):
    windows = Windows(monkeypatch, window)
    windows.show("A", database=None)
    out = call(windows.gw, "preview_layer_visibility", {"port": 1} | windows.run.case.args)
    assert out["plan_token"] is None and out["window_database"] is None and out["plan"]
    assert "cannot be applied" in out["note"] and "single-use" not in out["note"]


def test_layers_are_not_changed_when_the_window_switches_during_the_apply(monkeypatch):
    """The other layout comes to the front while the project is read for the last time, after the plan was compared."""
    windows = Windows(monkeypatch)
    run = windows.run
    windows.show("A")
    token, other = preview_again(run), preview_again(run)
    tapir, claimed, asked = run.gw.tapir, [], []
    consume = write_previews.PreviewTokens.consume

    def claim(*args, **kwargs):
        consume(*args, **kwargs)
        claimed.append(True)

    def switch(port, name, params=None):
        if claimed:
            asked.append(name)
            if name == "GetProjectInfo":
                windows.show("B")
        return tapir(port, name, params)

    monkeypatch.setattr(write_previews.PreviewTokens, "consume", claim)
    monkeypatch.setattr(run.gw, "tapir", switch)
    refused(run, token, "window in front changed just before the write")
    assert asked == ["GetProjectInfo", "GetCurrentWindowType"]
    assert not run.sent and not windows.hidden("A") and not windows.hidden("B")
    monkeypatch.setattr(run.gw, "tapir", tapir)
    windows.show("A")
    refused(run, other, STOPPED)


def test_the_window_is_the_last_thing_read_before_layers_are_changed(monkeypatch):
    run = Run("apply_layer_visibility", monkeypatch)
    assert apply(run, run.token)["success"] is True
    at = run.asked.index("ModifyLayers")
    assert run.asked[at - 2:at] == ["GetProjectInfo", "GetCurrentWindowType"]


@pytest.mark.parametrize("zeros", ["00000000-0000-0000-0000-000000000000", "{00000000-0000-0000-0000-000000000000}"])
def test_a_database_of_zeros_does_not_identify_a_window(zeros, monkeypatch):
    windows = Windows(monkeypatch)
    windows.show("A", database=zeros)
    out = call(windows.gw, "preview_layer_visibility", {"port": 1} | windows.run.case.args)
    assert out["plan_token"] is None and out["window_database"] is None


def test_a_window_that_cannot_be_identified_any_more_is_refused(monkeypatch):
    windows = Windows(monkeypatch)
    windows.show("A")
    token = preview_again(windows.run)
    windows.show("A", database=None)
    refused(windows.run, token, "window in front changed.*Preview again")


@pytest.mark.parametrize("window", ["FloorPlan", "3DModel"])
def test_the_floor_plan_and_3d_window_work_without_a_database(window, monkeypatch):
    windows = Windows(monkeypatch, window)
    windows.show("A", database=None)
    first, same = preview_again(windows.run), preview_again(windows.run)
    assert apply(windows.run, first)["success"] is True and windows.hidden("A")
    refused(windows.run, same)


# ---- writes that add up when repeated ----------------------------------------

def moving_batch():
    gw = test_batch_write.model()
    gw.add_element(g(70), "Column", 0, {"origin": {"x": 0.0, "y": 0.0}})

    def move(params):
        for row in params["elementsWithMoveVectors"]:
            origin = gw.elements[row["elementId"]["guid"]]["details"]["origin"]
            gw.elements[row["elementId"]["guid"]]["details"]["origin"] = origin | {
                "x": origin["x"] + row["moveVector"]["x"]}
        return {"executionResults": [{"success": True} for _ in params["elementsWithMoveVectors"]]}

    gw._t_MoveElements = move
    return Case(gw, {"commands": [{"command": "MoveElements", "parameters": {"elementsWithMoveVectors": [
        {"elementId": {"guid": g(70)}, "moveVector": {"x": 1, "y": 0, "z": 0}}]}}]}, None, None, None)


def creating_batch():
    return Case(test_batch_write.model(), {"commands": [{"command": "CreateColumns", "parameters": {"columnsData": [{
        "coordinates": {"x": 0, "y": 0, "z": 0}, "floorIndex": 0, "height": 3, "width": 0.4, "depth": 0.4,
        "axisRotationAngle": 0, "circleBased": False}]}}]}, None, None, None)


def data_writes(run):
    return [name for name, _ in run.sent if name in DATA_WRITES]


ADDING = {name: (name, CASES[name]) for name in ("apply_wall_thickness_dimensions",)}
ADDING |= {"batch relative move": ("apply_command_batch", moving_batch),
           "batch create": ("apply_command_batch", creating_batch)}


@pytest.mark.parametrize("name", ADDING)
def test_a_new_preview_after_the_write_can_do_it_once_more(name, monkeypatch):
    tool, build = ADDING[name]
    monkeypatch.setitem(CASES, tool, build)
    run = Run(tool, monkeypatch)
    old = preview_again(run)
    assert apply(run, run.token)["success"] is True
    once = data_writes(run)
    refused(run, old)
    if name == "batch relative move":
        assert run.gw.elements[g(70)]["details"]["origin"]["x"] == 1
    assert apply(run, preview_again(run))["success"] is True
    assert once and data_writes(run) == once * 2
    if name == "batch relative move":
        assert run.gw.elements[g(70)]["details"]["origin"]["x"] == 2


@pytest.mark.parametrize("tool", ["apply_create_grids", "apply_facade_panels",
                                  "apply_create_columns", "apply_create_beams"])
def test_cancelling_works_together_with_the_check_for_duplicates(tool, monkeypatch):
    """The cancelled preview is refused as cancelled. A new one finds what was built, and builds it again only when the
    user names every duplicate."""
    run = Run(tool, monkeypatch)
    same = preview_again(run)
    assert apply(run, run.token)["success"] is True
    once = data_writes(run)
    refused(run, same, WRITTEN)
    again = call(run.gw, tool.replace("apply_", "preview_", 1), {"port": 1} | run.case.args)
    assert again["plan_token"] is None and again["to_create"] == 0
    assert again["not_created"] == len(again["duplicates"]) == len(run.case.planned(run.preview))
    assert once and data_writes(run) == once
    approved = preview_again(run, approved_duplicates=[row["approval_id"] for row in again["duplicates"]])
    assert apply(run, approved)["success"] is True
    assert data_writes(run) == once * 2


def test_previews_of_different_columns_are_both_applied(monkeypatch):
    run = Run("apply_create_columns", monkeypatch)
    other = preview_again(run, height_m=4.0, dx_m=100.0)  # elsewhere: at the same place they would be duplicates
    for token in (run.token, other):
        assert apply(run, token)["success"] is True
    assert [row["height"] for name, params in run.sent if name == "CreateColumns" for row in params["columnsData"]] == (
        [3.0] * 3 + [4.0] * 3)


def test_the_same_copy_previewed_on_another_story_is_not_cancelled():
    """A copy goes to the current story. The batch plan leaves that story out of its comparison, although the two
    previews write to different stories."""
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.add_story(1, "2F", 3.0)
    gw.add_element(g(70), "Column", 0, {"origin": {"x": 0.0, "y": 0.0}})
    gw._t_MoveElements = lambda params: {"executionResults": [{"success": True}]}
    commands = [{"command": "MoveElements", "parameters": {"elementsWithMoveVectors": [
        {"elementId": {"guid": g(70)}, "moveVector": {"x": 1.0, "y": 0.0}, "copy": True}]}}]
    tokens = {}
    for story in (0, 1):
        gw.shown_story = story
        tokens[story] = batch.preview_command_batch_impl(gw, 1, commands)["plan_token"]
    for story in (0, 1):
        gw.shown_story = story
        assert batch.apply_command_batch_impl(gw, 1, tokens[story])["written"] is True


# ---- the record of cancelled previews ------------------------------------------

def test_the_record_is_bounded_and_the_oldest_get_the_general_message(monkeypatch):
    monkeypatch.setattr(write_previews, "MAX_CANCELLED_PREVIEWS", 3)
    store = write_previews.PreviewTokens()
    preview = write_previews.StoredPreview("tool", 1, ("project",), (), {"plan": [1]})
    for _ in range(3):
        first, *others = [store.issue(preview) for _ in range(6)]
        store.consume(first, store.require(first), write_previews.WriteOutcome())
        assert len(store._cancelled) == 3 and not store._pending
        for token in others[:2]:
            with pytest.raises(ArchicadDataError, match=GENERIC):
                store.require(token)
        for token in others[2:]:
            with pytest.raises(ArchicadDataError, match=SAME):
                store.require(token)


def test_the_domain_gives_the_limits_of_each_store():
    """The batch tool and the dedicated tools keep their previews apart, each with its own limits."""
    stores = [write_previews.PreviewTokens() for _ in range(2)]
    preview = write_previews.StoredPreview("tool", 1, ("project",), (), {"plan": [1]})
    for store in stores:
        for _ in range(2):
            first, *_ = [store.issue(preview) for _ in range(write_previews.MAX_PENDING_PREVIEWS)]
            store.consume(first, store.require(first), write_previews.WriteOutcome())
        for _ in range(write_previews.MAX_PENDING_PREVIEWS + 1):
            store.issue(preview)
        assert len(store._pending) == write_previews.MAX_PENDING_PREVIEWS
        assert len(store._cancelled) == write_previews.MAX_CANCELLED_PREVIEWS
    assert batch._previews is not write_previews._dedicated_previews
    text = (Path(__file__).parents[1] / "domain" / "write-preview-archicad.md").read_text(encoding="utf-8")
    assert "批次寫入一區，其他專用寫入工具共用另一區" in text
    assert f"每區最多保留 {write_previews.MAX_PENDING_PREVIEWS} 份待套用預覽" in text
    assert f"每區另外最多記 {write_previews.MAX_CANCELLED_PREVIEWS} 筆作廢原因" in text


def test_the_reason_is_given_when_the_other_apply_changed_the_model_first(monkeypatch):
    """The second apply had its preview already when the first one wrote, and then finds a changed model."""
    run = Run("apply_zone_heights", monkeypatch)
    other = preview_again(run)
    with pytest.raises(ArchicadDataError, match=SAME):
        with write_previews.apply_preview(run.gw, 1, other, "zone_heights"):
            assert apply(run, run.token)["success"] is True
            raise ArchicadDataError(write_previews.STALE_PREVIEW)
