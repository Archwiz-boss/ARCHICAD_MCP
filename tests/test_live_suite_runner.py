"""Exercise the opt-in runner with the fake gateway and fake process inventory."""

import base64
import json
from pathlib import Path, PureWindowsPath

import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.connection import InstanceInfo
from archicad_study_mcp.tools.registry import TOOL_POLICY

# The console-script pytest entry point only adds src/ and tests/ to its import path.
with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from live_tests import runner
    from live_tests.__main__ import main
    from live_tests.report import FAILED, MATCH, MISMATCH, SKIPPED, compare, write_report
    from live_tests.runner import DEFERRED, SCENARIOS, run
    from live_tests.scenarios import STORY, ZONE


class LiveFixture(FakeArchicad):
    def __init__(self):
        super().__init__()
        self.project_location = "Fixtures/MCP測試.pln"
        self.instances = [InstanceInfo(19723, True, 28, 3001, "3.2.0", project_type="solo")]
        self.commands = []

    def discover(self):
        self.commands.append("discover")
        return self.instances

    def tapir(self, port, command, parameters=None):
        self.commands.append(command)
        return super().tapir(port, command, parameters)


@pytest.fixture
def model():
    ac = LiveFixture()
    ac.add_story(0, STORY)
    ac.add_element(g(1), "Zone", details={"name": ZONE, "numberStr": "101", "height": 3.0,
                   "polygonOutline": [{"x": x, "y": y} for x, y in [(0, 0), (6, 0), (6, 4), (0, 4)]]},
                   eid="MCP-LIVE-ZONE-ID", props={g(110): "24.0", g(111): "23.5"})
    ac.add_property(g(110), "MCP-LIVE", "Area A", value_type="Real", measure="Area")
    ac.add_property(g(111), "MCP-LIVE", "Area B", value_type="Real", measure="Area")
    for num, height in [(1, 7.0), (2, 3.0)]:
        ac.add_element(g(num + 1), "Wall", eid=f"MCP-LIVE-W{num}", details={"height": height,
                       "geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0},
                       "endCoordinate": {"x": 6, "y": 0}})
    ac.zone_related = {g(1): [g(2)]}
    ac.relations = {g(1): {"zoneRelations": {"wallParts": [{"elementId": {"guid": g(2)}}]}}}
    ac.add_element(g(4), "Text", eid="MCP-LIVE-TEXT-ID", details={"text": "MCP-LIVE-TEXT-OLD"})
    ac.add_element(g(5), "Morph", ifc="IfcBeam")
    ac.add_element(g(6), "Object", details={"libPart": {"name": "MCP-LIVE-PARKING"},
                                          "dimensions": {"x": 5.5, "y": 2.4}})
    for gid, part, name, point in [(7, "DETECTOR", "D1", (0.3, 2)), (8, "DETECTOR", "D2", (7, 2)),
                                    (9, "OUTLET", "O1", (1.3, 2))]:
        ac.add_element(g(gid), "Object", eid=name,
                       details={"origin": dict(zip("xy", point)), "libPart": {"name": f"MCP-LIVE-{part}"}})
    ac.grids = [{"elementId": {"guid": g(12)}, "floorIndex": 0, "pos": {"x": 0, "y": 10}, "length": 6, "angle": 0}]
    ac.attributes = {
        "BuildingMaterial": [{"attributeId": {"guid": g(50)}, "name": "MCP-LIVE-MATERIAL"}],
        "Profile": [{"attributeId": {"guid": g(51)}, "name": "MCP-LIVE-PROFILE", "index": 3}],
    }
    ac.materials = [ac.attributes["BuildingMaterial"][0] | {"id": "LIVE-MAT", "connPriority": 321}]
    ac.previews = {g(51): {"image": {"content": base64.b64encode(b"\x89PNG\r\n\x1a\nfixture").decode()}}}
    ac.unused_attrs = [{"type": "layer", "unusedAttributes": [{"name": "MCP-LIVE-UNUSED"}, {"name": "Other"}]}]
    ac.mep_tables = {"Piping": {"tables": [{"name": "MCP-LIVE-PIPE", "rows": [
        {"index": 0, "diameter": 0.025, "isValid": True}, {"index": 1, "diameter": 0.05, "isValid": True}]}]}}
    ac.attribute_folders = {"Layer": {"name": "Root", "subfolders": [{"attributeFolder": {
        "name": "MCP-LIVE-FOLDER", "attributes": [{"attribute": {"name": "MCP-LIVE-LAYER"}}],
        "subfolders": [{"attributeFolder": {"name": "MCP-LIVE-EMPTY"}}],
    }}]}}
    ac.classification_systems = [{"name": "MCP-LIVE-CLASS", "classificationSystemId": {"guid": g(52)}}]
    ac.classification_items = {g(52): [{"classificationItem": {"name": "Parent", "id": "A", "children": [
        {"classificationItem": {"name": "Child", "id": "B"}},
    ]}}]}
    subset = ac.add_nav("LayoutBook", "SubSetItem", "MCP-LIVE-SHEETS")
    ac.add_nav("LayoutBook", "LayoutItem", "MCP-LIVE-LAYOUT", "LIVE-01", parent=subset)
    views = ac.add_nav("PublicViewMap", "FolderItem", "MCP-LIVE-VIEWS")
    ac.add_nav("PublicViewMap", "StoryItem", "MCP-LIVE-PLAN", "LIVE", parent=views)
    return ac


def run_fake(ac, pids=lambda: [99], **kwargs):
    return run(lambda: ac, pids, date="2026-12-29T00:00:00+00:00", commit="a" * 40, **kwargs)


def scenario(report, name):
    return next(row for row in report["scenarios"] if row["id"] == name)


def test_catalog_exercises_every_read_case_and_keeps_writes_opt_in(model):
    case_tools = {tool for case in SCENARIOS for tool in case.tools}
    assert case_tools | DEFERRED.keys() == TOOL_POLICY.keys()
    report = run_fake(model)
    assert report["stop_reason"] is None
    for case in SCENARIOS:
        row = scenario(report, case.tool)
        assert row["status"] == (SKIPPED if case.preview else MATCH), row
    assert {"ModifyZones", "ModifyTexts"}.isdisjoint(model.commands)


def test_wrong_project_name_stops_even_if_directory_has_marker(model):
    model.project_location = "MCP測試/Ordinary.pln"
    report = run_fake(model, write=True)
    assert "專案檔名" in report["stop_reason"]
    assert set(model.commands) == {"discover", "GetProjectInfo"}
    assert all(row["status"] == SKIPPED for row in report["scenarios"])


def test_multiple_processes_stop_before_discovery(model):
    report = run_fake(model, pids=lambda: [99, 100], write=True)
    assert "多個 Archicad" in report["stop_reason"]
    assert not model.commands


def test_multiple_connections_stop_before_project_read(model):
    model.instances += [InstanceInfo(19724, False)]
    report = run_fake(model, write=True)
    assert report["stop_reason"]
    assert model.commands == ["discover"]


def test_selected_read_exposes_mismatch_and_records_not_run(model, tmp_path):
    model.elements[g(2)]["details"]["height"] = 6.5
    model.elements[g(2)]["id"] = "MCP-LIVE-W" + str(PureWindowsPath("P:/", "people", "private-name", "wall.pln"))
    report = run_fake(model, selected=["find_tall_walls"])
    row = scenario(report, "find_tall_walls")
    assert row["status"] == MISMATCH
    assert row["observed"]["walls"][0] == {"id": "（已隱去模型文字）", "height_m": 6.5, "length_m": 6.0}
    assert scenario(report, "get_grids")["reason"] == "本次未選擇此案例。"
    write_report(tmp_path, "result", report)
    combined = "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    assert "private-name" not in combined and model.project_location not in combined
    saved = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert saved["environment"] == {"archicad": 28, "build": 3001, "tapir": "3.2.0"}
    assert saved["commit"] == "a" * 40
    assert "find_tall_walls · 不符" in combined and "## 待補工具" in combined


def test_api_failure_keeps_detail_private_and_marks_execution_failed(model):
    model.failing.add("GetGridElements")
    report = run_fake(model, selected=["get_grids"])
    row = scenario(report, "get_grids")
    assert row["status"] == FAILED
    assert "GetGridElements failed" not in row["reason"]


def test_no_write_when_confirmation_is_declined(model):
    report = run_fake(model, selected=["apply_text_edits"], write=True, confirm=lambda *_: False)
    assert scenario(report, "apply_text_edits")["status"] == SKIPPED
    assert "ModifyTexts" not in model.commands


def test_wrong_preview_never_reaches_confirmation_or_apply(model, monkeypatch):
    original = runner.TOOLS["preview_text_edits"]

    def wrong_preview(*args, **kwargs):
        result = original(*args, **kwargs)
        result["plan"][0]["new_text"] = "Unexpected"
        return result

    monkeypatch.setitem(runner.TOOLS, "preview_text_edits", wrong_preview)
    prompts = []
    report = run_fake(model, selected=["apply_text_edits"], write=True, confirm=lambda *args: prompts.append(args))
    assert scenario(report, "apply_text_edits")["status"] == MISMATCH
    assert not prompts and "ModifyTexts" not in model.commands


def test_switching_project_during_confirmation_prevents_apply(model):
    def switch(*_):
        model.project_location = "Fixtures/Other-MCP測試.pln"
        return True

    report = run_fake(model, selected=["apply_text_edits"], write=True, confirm=switch)
    assert "專案已變更" in report["stop_reason"]
    assert "ModifyTexts" not in model.commands


def test_confirmed_writes_read_back_independently(model):
    prompts = []

    def approve(case, preview):
        prompts.append((case.tool, preview))
        return True

    report = run_fake(model, write=True, selected=["apply_zone_heights", "apply_text_edits"], confirm=approve)
    assert [name for name, _ in prompts] == ["apply_zone_heights", "apply_text_edits"]
    for name, preview in prompts:
        row = scenario(report, name)
        assert row["status"] == MATCH and row["observed"] == row["expected"]
        assert row["observed"]["preview"] == preview
        assert row["observed"]["token_reuse_refused"] is True
    assert model.commands.count("ModifyZones") == model.commands.count("ModifyTexts") == 1
    assert not {"ChangeWindow", "SaveProject", "Quit"}.intersection(model.commands)


def test_apply_takes_the_token_only(model, monkeypatch):
    """The runner hands an apply tool the port and the token: the settings must come from the stored preview."""
    seen = []
    for name in ("apply_zone_heights", "apply_text_edits"):
        real = runner.TOOLS[name]
        monkeypatch.setitem(runner.TOOLS, name, lambda *args, real=real, **kwargs: (
            seen.append((len(args), kwargs)), real(*args, **kwargs))[1])
    report = run_fake(model, write=True, selected=["apply_zone_heights", "apply_text_edits"], confirm=lambda *_: True)
    assert [scenario(report, name)["status"] for name in ("apply_zone_heights", "apply_text_edits")] == [MATCH, MATCH]
    assert seen == [(3, {})] * 4  # gateway, port and token; each case applies once and tries the token once more


def test_reusable_token_is_a_mismatch_and_cannot_write_twice(model, monkeypatch):
    """A tool that accepted its token a second time would try to write again. The gateway has no approval left for
    that, so the run stops there; a tool that answers without an error is reported as a mismatch."""
    real, calls = runner.TOOLS["apply_zone_heights"], []

    def accepts_again(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs) if len(calls) == 1 else {"success": True, "attempted": 1}

    monkeypatch.setitem(runner.TOOLS, "apply_zone_heights", accepts_again)
    report = run_fake(model, write=True, selected=["apply_zone_heights"], confirm=lambda *_: True)
    row = scenario(report, "apply_zone_heights")
    assert row["status"] == MISMATCH and row["observed"]["token_reuse_refused"] is False
    assert model.commands.count("ModifyZones") == 1 and report["stop_reason"]


def test_success_response_cannot_hide_dropped_write(model):
    model.silently_drop_writes = True
    report = run_fake(model, write=True, confirm=lambda *_: True)
    row = scenario(report, "apply_zone_heights")
    assert row["status"] == MISMATCH and row["observed"]["after"] == 3.0
    assert scenario(report, "apply_text_edits")["status"] == SKIPPED
    assert "ModifyZones" in model.commands and "ModifyTexts" not in model.commands


def test_comparison_preserves_types_shape_and_absolute_tolerance():
    assert compare({"value": [100.0, 1, "01"]}, {"value": [100.0005, 1, "01"]}, 0.001)
    assert not compare(100.0, 100.01, 0.001)
    assert not compare(0.0, float("nan"), 0.001)
    assert not compare(True, 1)
    assert not compare([1], [1, 2])
    assert not compare({"value": 1}, {})


def test_list_mode_never_contacts_archicad(capsys):
    assert main(["--list", "--tool", "get_grids"]) == 0
    assert capsys.readouterr().out.startswith("get_grids")
