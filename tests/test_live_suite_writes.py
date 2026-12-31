"""The write and rejection cases against the fake gateway, and every way they have to stop."""

import json
import re

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import base
from test_live_suite_runner import (  # noqa: F401 - model is a fixture
    FAILED, MATCH, MISMATCH, REJECTIONS, SKIPPED, STORY_2, STORY_4, WRITE_CASES, WRITE_COMMANDS, model, run_fake,
    assert_matches, runner, scenario, write_report, STORY, g,
)

from live_tests.safety import Approval, GuardedGateway, StopRun  # noqa: E402 - on sys.path after the import above

STOPPED = "寫入結果未確認"
WRITE_IDS = [case.id for case in WRITE_CASES]


def run_writes(ac, confirm=lambda *_: True, switch=True, **kwargs):
    """A write run in which the operator approves and, when asked, shows the story the batch needs."""
    asked = []

    def pause(message):
        asked.append(message)
        if switch:
            ac.shown_story = next(s["index"] for s in ac.stories if s["name"] in message)
        return switch

    report = run_fake(ac, write=True, confirm=confirm, pause=pause, **kwargs)
    return report, asked


def statuses(report, ids):
    return [scenario(report, name)["status"] for name in ids]


def test_every_case_passes_on_the_fixture_model(model, tmp_path):
    report, asked = run_writes(model)
    assert report["stop_reason"] is None
    for row in report["scenarios"]:
        assert_matches(row)
    assert len(asked) == 1 and STORY_2 in asked[0]
    assert [row["id"] for row in report["scenarios"] if row["wrote"]] == WRITE_IDS
    assert not {"SaveProject", "OpenProject", "Quit", "DeleteElements"}.intersection(model.commands)

    write_report(tmp_path, "result", report)
    text = "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-", text), "no element identifiers in a report"
    assert model.project_location not in text
    restore = text.split("## 復原與殘留")[1].split("## 沒測")[0]
    listed = re.findall(r"^\d+\. `(\w+)`", restore, re.MULTILINE)
    assert listed == WRITE_IDS[::-1], "undo in the reverse order of the writes"
    assert "空的工作圖 MCP-LIVE-TABLE 會留下" in restore
    assert json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["schema_version"] == 2


def test_each_write_case_has_a_cleanup_and_a_hand_computation():
    for case in WRITE_CASES:
        assert case.cleanup and case.oracle and case.expected["before"] != case.expected["after"], case.id


def test_green_replacement_live_case_checks_numeric_undefined(model):
    report, _ = run_writes(model)
    row = scenario(report, "apply_green_material_replacement")
    assert row["status"] == MATCH
    assert row["observed"]["after"]["tvoc"] == {"status": "userUndefined", "value": None, "is_default": False}


def test_declining_every_preview_writes_nothing(model):
    report, _ = run_writes(model, confirm=lambda *_: False)
    assert report["stop_reason"] is None
    assert statuses(report, WRITE_IDS) == [SKIPPED] * len(WRITE_IDS)
    # The three property tools and the batch preview through a trial run; nothing else reaches a write command.
    assert set(model.commands) & WRITE_COMMANDS == {"SetPropertyValuesOfElements", "ExecuteCommands"}
    assert model.batches and all(batch["dryRun"] is True for batch in model.batches)
    assert not any(row["wrote"] for row in report["scenarios"])


def test_dropped_write_fails_and_stops_the_other_writes(model):
    model.silently_drop_writes = True
    report, _ = run_writes(model)
    row = scenario(report, "apply_zone_heights")
    assert row["status"] == MISMATCH and row["observed"]["after"] == {"height_m": 3.0}
    assert STOPPED in report["stop_reason"]
    assert statuses(report, WRITE_IDS[1:]) == [SKIPPED] * (len(WRITE_IDS) - 1)
    assert model.commands.count("ModifyZones") == 1 and "ModifyTexts" not in model.commands


def test_a_later_failure_keeps_earlier_results_and_stops_the_rest(model, monkeypatch):
    monkeypatch.setattr(model, "_t_ModifyTexts", lambda p: {"executionResults": [{"success": True}]})
    report, _ = run_writes(model)
    assert statuses(report, WRITE_IDS[:3]) == [MATCH, MISMATCH, SKIPPED]
    assert STOPPED in report["stop_reason"]
    assert model.writes == []  # property writes; the trial run of a refused preview is none
    assert [row["id"] for row in report["scenarios"] if row["wrote"]] == WRITE_IDS[:2]


def test_refused_batch_switch_skips_only_the_batch(model):
    report, _ = run_writes(model, switch=False)
    assert scenario(report, "apply_command_batch")["status"] == SKIPPED
    # The wall batch needs no switch: the cases before it leave its story in front.
    assert [c["command"] for batch in model.batches for c in batch["commands"]] == [
        "SetPropertyValuesOfElements", "CreateWalls", "CreateWalls"]
    assert scenario(report, "apply_beam_slab_alignment")["status"] == MATCH
    assert report["stop_reason"] is None


def test_target_with_other_starting_values_is_skipped(model):
    model.elements[g(62)]["details"]["height"] = 2.8
    report, _ = run_writes(model)
    assert statuses(report, ["apply_green_material_write", "apply_wall_thickness_dimensions"]) == [SKIPPED, SKIPPED]
    assert scenario(report, "apply_wall_sections")["status"] == MATCH and report["stop_reason"] is None


TEXT_CASES = ["reject_other_tool_token", "apply_text_edits"]


def remove_the_text(ac):
    del ac.elements[g(4)]


def add_a_second_text(ac):
    ac.add_element(g(900), "Text", details={"text": "MCP-LIVE-TEXT-OLD"})


def move_the_text_to_another_story(ac):
    ac.elements[g(4)]["floorIndex"] = 1


def put_the_text_in_a_hotlink(ac):
    ac.elements[g(4)]["hotlink"] = g(901)


@pytest.mark.parametrize("change", [remove_the_text, add_a_second_text, move_the_text_to_another_story,
                                    put_the_text_in_a_hotlink])
def test_the_text_cases_need_exactly_one_text_with_this_content_on_their_story(model, change):
    change(model)
    report, _ = run_writes(model, selected=["preview_text_edits"])
    assert statuses(report, TEXT_CASES) == [SKIPPED] * 2 and report["stop_reason"] is None
    for name in TEXT_CASES:
        assert "內容完全等於 MCP-LIVE-TEXT-OLD" in scenario(report, name)["reason"]
    assert "ModifyTexts" not in model.commands


@pytest.mark.parametrize("floor, text", [(1, "MCP-LIVE-TEXT-OLD"), (0, "MCP-LIVE-TEXT-OLDER"),
                                         (0, "mcp-live-text-old")])
def test_other_texts_do_not_hide_the_target(model, floor, text):
    """The same content on another story, or content that only resembles it, is not a second target."""
    model.add_element(g(900), "Text", floor, {"text": text})
    guard = GuardedGateway(lambda: model, lambda: [99])
    guard.open()
    guid, _ = runner.Reader(guard).one_text(STORY, "MCP-LIVE-TEXT-OLD")
    assert guid == g(4)


def test_the_text_case_passes_with_the_same_content_on_another_story(model):
    model.add_element(g(900), "Text", 1, {"text": "MCP-LIVE-TEXT-OLD"})
    report, _ = run_writes(model, selected=["preview_text_edits"])
    assert statuses(report, TEXT_CASES) == [MATCH] * 2
    assert model.elements[g(900)]["details"]["text"] == "MCP-LIVE-TEXT-OLD"


@pytest.mark.parametrize("answer", [
    {"stories_checked": 0, "story_mismatch": [], "story_unreadable": []},
    {"stories_checked": 1, "story_mismatch": [{"item": 0}], "story_unreadable": []},
    {"stories_checked": 1, "story_mismatch": [], "story_unreadable": [{"item": 0}]},
    {},
])
def test_batch_with_another_story_read_back_is_a_mismatch(model, monkeypatch, answer):
    real = runner.TOOLS["apply_command_batch"]

    def changed(*args, **kwargs):
        result = real(*args, **kwargs)
        for key in ("stories_checked", "story_mismatch", "story_unreadable"):
            del result[key]
        return result | answer

    monkeypatch.setitem(runner.TOOLS, "apply_command_batch", changed)
    report, _ = run_writes(model, selected=["apply_command_batch"], cases=WRITE_CASES)
    assert scenario(report, "apply_command_batch")["status"] == MISMATCH
    assert STOPPED in report["stop_reason"]


WALL_BATCH = "apply_command_batch_wall"
WALL_CASE = [case for case in WRITE_CASES if case.id == WALL_BATCH]


def test_the_batch_wall_case_reads_the_bottom_itself(model):
    report, asked = run_writes(model, cases=WALL_CASE)
    row = scenario(report, WALL_BATCH)
    assert row["status"] == MATCH and len(asked) == 1 and STORY_4 in asked[0]
    assert row["observed"]["preview"]["wall_elevations"]["walls"][0]["bottom_elevation_m"] == 9.5
    assert row["observed"]["after"] == {"walls": [{"floorIndex": 3, "bottom_m": 9.5}]}
    assert [b.get("dryRun", False) for b in model.batches] == [True, False]


@pytest.mark.parametrize("bottom_offset", [9.5, -8.5])  # one story level too high; taken as an absolute elevation
def test_a_batch_wall_at_another_height_is_a_mismatch_even_if_the_tool_says_success(model, monkeypatch, bottom_offset):
    real, create = runner.TOOLS["apply_command_batch"], model._t_CreateWalls

    def elsewhere(p):
        out = create(p)
        for made in out["elements"]:
            model.elements[made["elementId"]["guid"]]["details"]["bottomOffset"] = bottom_offset
        return out

    monkeypatch.setattr(model, "_t_CreateWalls", elsewhere)
    monkeypatch.setitem(runner.TOOLS, "apply_command_batch", lambda *a, **k: real(*a, **k) | {
        "success": True, "wall_elevations_checked": 1, "wall_elevation_mismatch": []})
    report, _ = run_writes(model, cases=WALL_CASE)
    row = scenario(report, WALL_BATCH)
    assert row["status"] == MISMATCH and row["observed"]["after"]["walls"][0]["bottom_m"] == 9.0 + bottom_offset
    assert STOPPED in report["stop_reason"]


@pytest.mark.parametrize("key, value", [("wall_elevations_checked", 0), ("wall_elevation_mismatch", [{"item": 0}]),
                                        ("wall_elevation_unverified", [{"item": 0}])])
def test_a_batch_wall_the_tool_did_not_check_is_a_mismatch(model, monkeypatch, key, value):
    real = runner.TOOLS["apply_command_batch"]
    monkeypatch.setitem(runner.TOOLS, "apply_command_batch", lambda *a, **k: real(*a, **k) | {key: value})
    report, _ = run_writes(model, cases=WALL_CASE)
    assert scenario(report, WALL_BATCH)["status"] == MISMATCH


UNKNOWN_STORY = "reject_batch_unknown_story"
UNKNOWN_STORY_CASE = [case for case in REJECTIONS if case.id == UNKNOWN_STORY]


def test_an_unknown_story_is_refused_without_a_trial_run(model):
    report, _ = run_writes(model, cases=UNKNOWN_STORY_CASE)
    row = scenario(report, UNKNOWN_STORY)
    assert row["status"] == MATCH and not row["wrote"] and not hasattr(model, "batches")
    assert not WRITE_COMMANDS.intersection(model.commands)


def test_a_preview_that_tries_an_unknown_story_is_stopped_at_the_gateway(model, monkeypatch):
    from archicad_study_mcp.tools import batch
    monkeypatch.setattr(batch, "_refuse_unknown_stories", lambda *_: None)
    report, _ = run_writes(model, cases=UNKNOWN_STORY_CASE)
    assert scenario(report, UNKNOWN_STORY)["status"] != MATCH and STOPPED in report["stop_reason"]
    assert "ExecuteCommands" not in model.commands


def test_a_refusal_for_another_reason_does_not_count(model, monkeypatch):
    def other_reason(*_, **__):
        raise ArchicadDataError("Could not read the stories of the project. Preview again.")

    monkeypatch.setitem(runner.TOOLS, "preview_command_batch", other_reason)
    report, _ = run_writes(model, cases=UNKNOWN_STORY_CASE)
    row = scenario(report, UNKNOWN_STORY)
    assert row["status"] == MISMATCH and row["observed"]["refused"] is False


def test_a_project_that_has_the_story_skips_the_unknown_story_case(model):
    model.add_story(99, "Far up", 300.0)
    report, _ = run_writes(model, cases=UNKNOWN_STORY_CASE)
    assert scenario(report, UNKNOWN_STORY)["status"] == SKIPPED and report["stop_reason"] is None


def test_older_tapir_skips_the_facade_write(model):
    model.instances[0] = type(model.instances[0])(19723, True, 28, 3001, "3.1.0", project_type="solo")
    model.tapir_version = "3.1.0"
    report, _ = run_writes(model, selected=["apply_facade_panels"])
    assert scenario(report, "apply_facade_panels")["status"] == SKIPPED
    assert "CreateMorphs" not in model.commands


def intercept(monkeypatch, tool, before):
    real = runner.TOOLS[tool]

    def wrapped(gw, port, *args, **kwargs):
        before(gw, port)
        return real(gw, port, *args, **kwargs)

    monkeypatch.setitem(runner.TOOLS, tool, wrapped)


def test_a_request_nobody_approved_is_not_sent_and_stops_the_run(model, monkeypatch):
    intercept(monkeypatch, "apply_text_edits", lambda gw, port: gw.tapir(port, "ModifyZones", {
        "zonesWithDetails": [{"elementId": {"guid": g(1)}, "height": 9.0}]}))
    report, _ = run_writes(model, selected=["apply_text_edits", "apply_zone_numbering"])
    assert scenario(report, "apply_text_edits")["status"] == FAILED
    assert STOPPED in report["stop_reason"]
    assert not {"ModifyZones", "ModifyTexts"}.intersection(model.commands)
    assert scenario(report, "apply_zone_numbering")["status"] == SKIPPED


def test_an_approved_command_with_other_values_is_not_sent(model, monkeypatch):
    seen = []

    def send_other_text(gw, port):
        seen.append(gw)
        take = gw._take
        monkeypatch.setattr(gw, "_take", lambda command, parameters: take(command, {
            "textsWithDetails": [{"elementId": {"guid": g(4)}, "text": "Something else"}]}))

    intercept(monkeypatch, "apply_text_edits", send_other_text)
    report, _ = run_writes(model, selected=["apply_text_edits"], cases=WRITE_CASES)
    assert scenario(report, "apply_text_edits")["status"] == FAILED and seen[0].blocked == 1
    assert "ModifyTexts" not in model.commands


def test_a_preview_that_writes_is_stopped(model, monkeypatch):
    intercept(monkeypatch, "preview_text_edits", lambda gw, port: gw.tapir(port, "ModifyTexts", {
        "textsWithDetails": [{"elementId": {"guid": g(4)}, "text": "Early"}]}))
    report, _ = run_writes(model, selected=["apply_text_edits", "apply_zone_numbering"])
    assert scenario(report, "apply_text_edits")["status"] != MATCH
    assert STOPPED in report["stop_reason"] and "ModifyTexts" not in model.commands


def test_a_preview_that_changes_the_model_stops_the_run(model, monkeypatch):
    intercept(monkeypatch, "preview_text_edits",
              lambda gw, port: model.elements[g(4)]["details"].update(text="Changed by preview"))
    report, _ = run_writes(model, selected=["apply_text_edits", "apply_zone_numbering"])
    assert scenario(report, "apply_text_edits")["status"] == MISMATCH
    assert STOPPED in report["stop_reason"]
    assert scenario(report, "apply_zone_numbering")["status"] == SKIPPED


def accept_after(monkeypatch, tool, refusals):
    """The tool answers success, instead of refusing, from its (refusals + 1)th call on."""
    real, calls = runner.TOOLS[tool], []

    def wrapped(*args, **kwargs):
        calls.append(1)
        if len(calls) <= refusals:
            return real(*args, **kwargs)
        return {"success": True}

    monkeypatch.setitem(runner.TOOLS, tool, wrapped)


@pytest.mark.parametrize("accepted_from, observed", [(1, "token_reuse_refused"), (2, "stale_token_refused")])
def test_a_token_that_is_not_refused_is_a_mismatch(model, monkeypatch, accepted_from, observed):
    accept_after(monkeypatch, "apply_zone_heights", accepted_from)
    # The first call of this tool in a full run belongs to a rejection case, so only the write case is selected.
    report, _ = run_writes(model, selected=["apply_zone_heights"], cases=WRITE_CASES)
    row = scenario(report, "apply_zone_heights")
    assert row["status"] == MISMATCH and row["observed"][observed] is False
    assert STOPPED in report["stop_reason"]


def test_a_tool_that_writes_with_another_tools_token_is_caught(model, monkeypatch):
    def writes_anyway(gw, port, token):
        try:
            gw.tapir(port, "ModifyZones", {"zonesWithDetails": [{"elementId": {"guid": g(1)}, "height": 9.0}]})
        except StopRun:
            pass
        raise ArchicadDataError("The plan_token no longer matches.")  # even a matching message must not hide it

    monkeypatch.setitem(runner.TOOLS, "apply_zone_heights", writes_anyway)
    report, _ = run_writes(model, cases=REJECTIONS[1:2])
    row = scenario(report, "reject_other_tool_token")
    assert row["status"] == MISMATCH and row["observed"]["refused"] is False and row["observed"]["writes_sent"] == 1
    assert STOPPED in report["stop_reason"] and "ModifyZones" not in model.commands


def test_a_server_that_drops_extra_settings_is_caught(model, monkeypatch):
    monkeypatch.setattr(base, "_refuse_undeclared_arguments", lambda *_: None)
    report, _ = run_writes(model, cases=REJECTIONS[:1])
    row = scenario(report, "reject_extra_settings")
    assert row["status"] == MISMATCH and row["observed"]["refused"] is False
    assert row["observed"]["writes_sent"] == 1 and "ModifyZones" not in model.commands
    assert STOPPED in report["stop_reason"]


def test_approvals_are_used_once_and_in_order(model):
    guard = GuardedGateway(lambda: model, lambda: [99])
    guard.open()
    first = {"textsWithDetails": [{"elementId": {"guid": g(4)}, "text": "One"}]}
    with guard.approved([Approval("ModifyTexts", first)]):
        assert guard.pending == ["ModifyTexts"]
        guard.tapir(guard.port, "ModifyTexts", first)
        assert not guard.pending and guard.write_dispatched
        with pytest.raises(StopRun):
            guard.tapir(guard.port, "ModifyTexts", first)
    with pytest.raises(StopRun):  # outside an approved block
        guard.tapir(guard.port, "ModifyTexts", first)
    assert guard.blocked == 2 and model.commands.count("ModifyTexts") == 1


@pytest.mark.parametrize("command", ["SaveProject", "DeleteElements", "OpenProject", "Quit"])
def test_commands_outside_the_lists_are_never_sent(model, command):
    guard = GuardedGateway(lambda: model, lambda: [99])
    guard.open()
    with guard.approved([Approval(command, {})]), pytest.raises(StopRun):
        guard.tapir(guard.port, command, {})
    assert command not in model.commands


PAGE_CASE = "apply_text_edits_layout"


@pytest.mark.parametrize("other", ["MCP-LIVE-BOTH-2", "MCP-LIVE-NOTE-OLD", "MCP-LIVE-TEXT-OLD"])
def test_a_page_case_sees_a_change_on_another_page_or_in_the_model(model, other):
    guid = next(k for k, e in model.elements.items() if e["details"].get("text") == other)
    real = model._t_SetDetailsOfElements

    def write(p):
        model.elements[guid]["details"]["position"] = {"x": 9.0, "y": 9.0}
        return real(p)

    model._t_SetDetailsOfElements = write
    cases = [case for case in WRITE_CASES if case.id == PAGE_CASE]
    report, _ = run_writes(model, cases=cases)
    row = scenario(report, PAGE_CASE)
    assert row["status"] == MISMATCH
    assert row["observed"]["after"]["model_texts_unchanged"] is (other != "MCP-LIVE-TEXT-OLD")


def test_a_page_never_opened_skips_the_case(model):
    model.unopened = {next(e["database"] for e in model.elements.values() if e["details"].get("text") == "MCP-LIVE-NOTE-OLD")}
    report, _ = run_writes(model, cases=[case for case in WRITE_CASES if case.id == PAGE_CASE])
    assert scenario(report, PAGE_CASE)["status"] == SKIPPED and "SetDetailsOfElements" not in model.commands
