"""Every write tool applies a stored preview and nothing else.

The cases are keyed by the tool names in TOOL_POLICY and every test runs for every write tool there, so a new write
tool without a case fails here. The tools are called through the MCP server, as a client calls them."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Barrier, Event
from typing import Callable

import pytest
from fake_archicad import g
from mcp.server.mcpserver.exceptions import ToolError

import test_batch_write
import test_room_clear_dimensions as rooms
import test_undo_notes as models
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import batch, design, edits, write_previews
from archicad_study_mcp.tools.registry import TOOL_POLICY

WRITE_TOOLS = sorted(name for name, access in TOOL_POLICY.items() if access == "write")
# The only arguments an apply takes besides port and plan_token: the user's explicit approval, given when applying.
CONSENT = {"apply_green_material_write": {"allow_expired"}, "apply_command_batch": {"allow_delete"}}
# Commands that change the model. ChangeWindow is here because an apply that is refused must not switch the story.
WRITES = {"SetPropertyValuesOfElements", "SetDetailsOfElements", "ModifyZones", "ModifyTexts", "ModifyBeams", "CreateColumns", "CreateBeams",
          "CreateMorphs", "CreateDrawings", "CreateSections", "CreateGridElements", "ModifyCurtainWalls",
          "ModifyLayers", "CreateWorksheets", "CreateLineElements", "CreateTexts", "CreateHatches", "CreateWallThicknessDimensions",
          "CreateAssociativeDimensions", "ExecuteCommands", "ChangeWindow"}

_gateway = {}
_server = build_server(lambda: _gateway["now"])


def call(gw, name, arguments) -> dict:
    _gateway["now"] = gw
    return json.loads(asyncio.run(_server.call_tool(name, arguments)).content[0].text)


def schema(name) -> dict:
    return next(t.input_schema for t in asyncio.run(_server.list_tools()) if t.name == name)


@dataclass
class Case:
    gw: object
    args: dict                              # the settings of the preview
    change: Callable[[object], None]        # changes the model so that the plan is another one
    planned: Callable[[dict], list]         # what the preview shows will be written
    written: Callable[[list, object], list]  # the same, read from the commands sent or from the model afterwards


def values(sent, command, key, row):
    return [row(item) for name, params in sent if name == command for item in params[key]]


def property_rows(sent, gw):
    return values(sent, "SetPropertyValuesOfElements", "elementPropertyValues", lambda i: (
        i["elementId"]["guid"], i["propertyId"]["guid"], i["propertyValue"]["value"]))


def from_builder(build, change, planned, written):
    gw, _, _, args = build(3)
    return Case(gw, args, change, planned, written)


def detail(guid, key, value):
    def change(gw):
        gw.elements[guid]["details"][key] = value
    return change


def raise_story(gw):
    gw.stories[0]["level"] = 0.5


def zone_numbering():
    def renumber(gw):
        gw.elements[g(100)]["props"]["num"] = "changed"
    return from_builder(
        models.numbering, renumber,
        lambda p: [(r["guid"], models.PROP, r["new_number"]) for r in p["plan"] if r["new_number"] != r["old_number"]],
        property_rows)


def zone_heights():
    return from_builder(
        models.heights, detail(g(100), "height", 2.9),
        lambda p: [(r["guid"], r["new_height_m"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "ModifyZones", "zonesWithDetails", lambda i: (i["elementId"]["guid"], i["height"])))


def text_edits():
    return from_builder(
        models.texts, detail(g(100), "text", "old and more"),
        lambda p: [(r["guid"], r.get("new_text"), r.get("new_position")) for r in p["plan"]],
        lambda sent, gw: values(sent, "ModifyTexts", "textsWithDetails", lambda i: (
            i["elementId"]["guid"], i.get("text"), i.get("position"))))


def beam_slab_alignment():
    return from_builder(
        models.alignment, detail(g(100), "level", 3.1),
        lambda p: [(r["guid"], r["new_level_m"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "ModifyBeams", "beamsWithDetails", lambda i: (i["elementId"]["guid"], i["level"])))


def finish_code_remap():
    def recode(gw):
        gw.elements[g(100)]["props"][models.CODE] = "F03"
    return from_builder(models.remap, recode,
                        lambda p: [(r["guid"], r["property_guid"], r["new"]) for r in p["plan"]], property_rows)


def green_material_write():
    def lock(gw):
        gw.elements[g(100)]["editable"] = False
    gw, _, _, args = models.green(3)
    # The preview gives the fields and the number of elements; the elements are those the user named. Archicad takes
    # the value of this property as text.
    return Case(gw, args, lock,
                lambda p: sorted((guid, models.PROP, str(f["value"]).lower()) for guid in args["element_guids"]
                                 for f in p["fields"]),
                lambda sent, gw: sorted(property_rows(sent, gw)))


def place_views():
    def replace_view(gw):
        gw.project_item("PublicViewMap")["children"][0]["navigatorItem"]["navigatorItemId"] = {"guid": g(9098)}
    return from_builder(
        models.views, replace_view,
        lambda p: [(r["navigator_guid"], p["layout"]["database_guid"], r["position_m"], p["scale"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "CreateDrawings", "drawingsData", lambda i: (
            i["navigatorItemId"]["guid"], i["layoutDatabaseId"]["guid"], i["position"], i.get("scale"))))


def wall_sections():
    return from_builder(
        models.sections, detail(g(100), "endCoordinate", {"x": 5, "y": 0}),
        lambda p: [(r["name"], r["start"], r["end"], r["depth_m"], p["story"]["index"], r["bottom_m"], r["top_m"])
                   for r in p["plan"]],
        lambda sent, gw: values(sent, "CreateSections", "sectionsData", lambda i: (
            i["name"], i["startCoordinate"], i["endCoordinate"], i["depth"], i["floorIndex"],
            i["details"]["verticalRangeMin"], i["details"]["verticalRangeMax"])))


def wall_thickness_dimensions():
    gw = models.model()
    for n in range(3):
        models.wall(gw, g(100 + n), n, name=f"W{n}")
    return Case(gw, {"story": "1F", "favorite_name": "Thickness"}, detail(g(100), "endCoordinate", {"x": 5, "y": 0}),
                lambda p: [(r["wall_guid"], r["reference_point"], r["direction"], p["favorite_name"])
                           for r in p["plan"]],
                lambda sent, gw: values(sent, "CreateWallThicknessDimensions", "dimensionsData", lambda i: (
                    i["wallId"]["guid"], i["referencePoint"], i["direction"], i.get("favoriteName"))))


def room_clear_dimensions():
    return Case(rooms.room_model(), {"story": "1F", "face": "finish", "favorite_name": "Clear"},
                detail(g(12), "structureType", "Composite"),
                lambda p: [(r["reference_point"], r["direction"], r["witness_points"], p["story"]["index"],
                            p["favorite_name"]) for r in p["plan"]],
                lambda sent, gw: values(sent, "CreateAssociativeDimensions", "dimensionsData", lambda i: (
                    i["referencePoint"], i["direction"], i["witnessPoints"], i["floorIndex"], i.get("favoriteName"))))


def create_columns():
    return from_builder(
        models.columns, raise_story,
        lambda p: [({"x": r["x"], "y": r["y"], "z": p["story"]["level_m"]}, p["story"]["index"], p["height_m"],
                    r["width"], r["depth"], r["angle"], r["round"], r["id"], p["favorite_name"],
                    p["building_material"]["guid"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "CreateColumns", "columnsData", lambda i: (
            i["coordinates"], i["floorIndex"], i["height"], i["width"], i["depth"], i["axisRotationAngle"],
            i["circleBased"], i.get("id"), i.get("favoriteName"), i["buildingMaterialId"]["guid"])))


def create_beams():
    return from_builder(
        models.beams, raise_story,
        lambda p: [(r["start"], r["end"], p["story"]["index"], p["reference_line_m"], r["width"], r["height"],
                    r["id"], p["favorite_name"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "CreateBeams", "beamsData", lambda i: (
            i["begCoordinate"], i["endCoordinate"], i["floorIndex"], i["zCoordinate"], i["width"], i["height"],
            i.get("id"), i.get("favoriteName"))))


def create_grids():
    gw = models.model()
    gw.add_story(1, "2F", 3.0)

    def reindex(gw):
        gw.stories[0]["index"], gw.stories[1]["index"] = 1, 0
    return Case(gw, {"x_spacings_m": [6], "y_spacings_m": [8], "story": "2F", "label_parameter": "Label"}, reindex,
                lambda p: [(r["start"], r["end"], p["story_index"], [{"name": p["label_parameter"], "value": r["label"]}])
                           for r in p["plan"]],
                lambda sent, gw: values(sent, "CreateGridElements", "gridElements", lambda i: (
                    i["begCoordinate"], i["endCoordinate"], i["floorIndex"], i["parameters"])))


def facade_panels():
    return from_builder(
        models.panels, detail(g(1), "endCoordinate", {"x": 2, "y": 0}),
        lambda p: [(r["base"], r["size"], p["favorite_name"], p["layer_index"]) for r in p["plan"]],
        lambda sent, gw: values(sent, "CreateMorphs", "morphsData", lambda i: (
            i["basePoint"], i["size"], i.get("favoriteName"), i.get("layerIndex"))))


def curtain_panel_pattern():
    gw = models.model()
    gw.panel_class_names = {1: "Glass", 2: "Solid"}
    pattern = {"logic": "FixedSizes", "origin": "StartWithPattern"}
    gw.add_element(g(2), "CurtainWallPanel", 0, {"centroid": {"x": 0.5, "y": 0, "z": 0.5}, "className": "Glass",
                                                 "classIndex": 1, "isHidden": False, "segmentIndex": 0, "at": (0, 0)})
    gw.add_element(g(1), "CurtainWall", 0, {
        "referenceLine": [{"x": 0, "y": 0}, {"x": 1, "y": 0}], "primaryPattern": pattern | {"sizes": [1.0]},
        "secondaryPattern": pattern | {"sizes": [1.0]},
        "cells": [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 1}],
        "panelClasses": [{"classIndex": 1, "className": "Glass"}, {"classIndex": 2, "className": "Solid"},
                         {"classIndex": 3, "className": "Louvre"}]})
    gw.elements[g(1)]["panels"] = [g(2)]
    gw.panel_class_names[3] = "Louvre"

    def other_class(gw):
        gw.elements[g(2)]["details"] |= {"classIndex": 3, "className": "Louvre"}

    def panels_now(sent, gw):  # Archicad rebuilds the panels from the pattern, so the result is read from the model
        grid = design.get_curtain_wall_panels_impl(gw, 1, g(1))["grid_top_down"]
        return [(row, col, name) for row, names in enumerate(grid) for col, name in enumerate(names)]
    return Case(gw, {"cw_guid": g(1), "pattern": [["Solid"]]}, other_class,
                lambda p: [(r["row"], r["col"], r["new_class"]) for r in p["plan"]], panels_now)


def layer_visibility():
    gw = models.model()
    names = {"Plants": False, "Furniture": False, "Notes": True}
    gw.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i + 1, "name": n, "isHidden": hidden, "isLocked": False}
                 for i, (n, hidden) in enumerate(names.items())]
    gw.attributes["Layer"] = [{k: r[k] for k in ("attributeId", "index", "name")} for r in gw.layers]

    def other_window(gw):
        gw.window = "Worksheet"
    return Case(gw, {"hide_keywords": ["Plants"], "show_keywords": ["Notes"]}, other_window,
                lambda p: [(r["guid"], r["hide"]) for r in p["plan"]],
                lambda sent, gw: values(sent, "ModifyLayers", "layers", lambda i: (
                    i["attributeId"]["guid"], i["isHidden"])))


def table_worksheet():
    gw = models.model()
    gw.layers = [{"attributeId": {"guid": g(500)}, "index": 7, "name": "Tables", "isHidden": False, "isLocked": False}]
    gw.attributes["Layer"] = [{k: r[k] for k in ("attributeId", "index", "name")} for r in gw.layers]
    rows = [["Story", "Area"], ["1F", "120.5"], ["2F", ""]]

    def name_taken(gw):
        gw.dbs = [{"type": "Worksheet", "databaseId": {"guid": g(600)}, "name": "Areas", "referenceId": "T-09"}]

    def planned(p):  # the preview gives the worksheet, the layer and the counts; the cells are the rows it was given
        return [p["worksheet"], p["lines"], sorted(cell for row in rows for cell in row if cell), p["layer"]["index"]]

    def written(sent, gw):
        sheet, = values(sent, "CreateWorksheets", "worksheetsData", lambda i: i)
        lines = values(sent, "CreateLineElements", "linesData", lambda i: i["layerIndex"])
        texts = values(sent, "CreateTexts", "textsData", lambda i: (i["text"], i["layerIndex"]))
        layers_used, = {*lines, *(layer for _, layer in texts)}
        return [{"name": sheet["name"], "reference_id": sheet["referenceId"]}, len(lines),
                sorted(text for text, _ in texts), layers_used]
    return Case(gw, {"name": "Areas", "reference_id": "T-01", "rows": rows, "col_widths_m": [0.03, 0.02],
                     "row_height_m": 0.008, "layer_index": 7}, name_taken, planned, written)


def height_ratio_drawings():
    gw = models.model()

    def rect(x1, y1, x2, y2):
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    review = {"site": {"points": rect(0, 0, 20, 30)}, "volume_control": True, "method_15": "both", "ratio": 1.5,
              "roads": [{"name": "S", "points": rect(-10, -8, 30, 0), "legal_width": 8}], "roads_confirmed": True,
              "parts": [{"name": "A", "points": rect(5, 4, 15, 14), "height_m": 36}]}

    def name_taken(gw):
        gw.dbs = [{"type": "Worksheet", "databaseId": {"guid": g(600)}, "name": "Height", "referenceId": "H-09"}]

    def written(sent, gw):
        sheet, = values(sent, "CreateWorksheets", "worksheetsData", lambda i: i)
        return [{"name": sheet["name"], "reference_id": sheet["referenceId"]},
                len(values(sent, "CreateHatches", "hatchesData", lambda i: i)),
                len(values(sent, "CreateLineElements", "linesData", lambda i: i)),
                sorted(values(sent, "CreateTexts", "textsData", lambda i: i["text"]))]
    return Case(gw, {"name": "Height", "reference_id": "H-01"} | review, name_taken,
                lambda p: [p["worksheet"], p["fills"], p["lines"], sorted(p["texts_on_drawing"])], written)


def command_batch():
    gw = test_batch_write.model()
    commands = [test_batch_write.height(test_batch_write.ZONE, 3.5), test_batch_write.prop("b")]
    return Case(gw, {"commands": commands, "undo_name": "Contract test"},
                detail(test_batch_write.ZONE, "height", 2.8),
                lambda p: [(commands, p["undo_name"])],
                lambda sent, gw: [(params["commands"], params["undoName"]) for name, params in sent
                                  if name == "ExecuteCommands"])


CASES = {
    "apply_zone_numbering": zone_numbering, "apply_zone_heights": zone_heights, "apply_text_edits": text_edits,
    "apply_place_views": place_views, "apply_wall_sections": wall_sections,
    "apply_wall_thickness_dimensions": wall_thickness_dimensions, "apply_finish_code_remap": finish_code_remap,
    "apply_room_clear_dimensions": room_clear_dimensions,
    "apply_beam_slab_alignment": beam_slab_alignment, "apply_create_grids": create_grids,
    "apply_green_material_write": green_material_write, "apply_curtain_panel_pattern": curtain_panel_pattern,
    "apply_facade_panels": facade_panels, "apply_layer_visibility": layer_visibility,
    "apply_table_worksheet": table_worksheet, "apply_height_ratio_drawings": height_ratio_drawings, "apply_create_columns": create_columns,
    "apply_create_beams": create_beams, "apply_command_batch": command_batch,
}
EVERY_WRITE_TOOL = pytest.mark.parametrize("tool", WRITE_TOOLS)


class Run:
    """One case with its preview, and a record of everything sent to Archicad."""

    def __init__(self, tool, monkeypatch, hook=None):
        self.tool, self.case = tool, CASES[tool]()
        self.gw, self.sent, self.asked = self.case.gw, [], []
        tapir, official = self.gw.tapir, self.gw.official

        def dispatch(port, name, params=None):
            self.asked.append(name)
            if name in WRITES and not (params or {}).get("dryRun"):
                self.sent.append((name, params))
                if hook:
                    hook()
            return tapir(port, name, params)

        monkeypatch.setattr(self.gw, "tapir", dispatch)
        monkeypatch.setattr(self.gw, "official", lambda port, name, params=None: (
            self.asked.append(name), official(port, name, params))[1])
        self.preview = call(self.gw, tool.replace("apply_", "preview_", 1), {"port": 1} | self.case.args)
        self.token = self.preview["plan_token"]
        assert isinstance(self.token, str) and self.token and not self.sent

    def apply(self, **arguments):
        return call(self.gw, self.tool, {"port": 1, "plan_token": self.token} | arguments)

    def refused(self, match="(?i)preview again", **arguments):
        sent = list(self.sent)
        with pytest.raises(ToolError, match=match):
            self.apply(**arguments)
        assert self.sent == sent


def test_every_write_tool_has_a_case_and_a_preview():
    assert set(CASES) == set(WRITE_TOOLS)
    assert all(name.startswith("apply_") and name.replace("apply_", "preview_", 1) in TOOL_POLICY for name in CASES)
    assert set(CONSENT) <= set(WRITE_TOOLS)


@EVERY_WRITE_TOOL
def test_apply_takes_port_token_and_the_users_approval_only(tool):
    """An argument beyond these would be a setting the user did not see in the preview."""
    params = schema(tool)
    per_row = {"approved_unparsed_validity"} if tool == "apply_green_material_write" else set()
    assert set(params["properties"]) == {"port", "plan_token"} | CONSENT.get(tool, set()) | per_row
    assert set(params["required"]) == {"port", "plan_token"} and params["additionalProperties"] is False
    for name in CONSENT.get(tool, ()):
        assert params["properties"][name] == {"default": False, "type": "boolean"}
    if per_row:
        assert params["properties"]["approved_unparsed_validity"] == {
            "anyOf": [{"items": {"type": "string"}, "type": "array"}, {"type": "null"}], "default": None}


@EVERY_WRITE_TOOL
def test_token_alone_writes_what_the_preview_showed(tool, monkeypatch):
    run = Run(tool, monkeypatch)
    planned = run.case.planned(run.preview)
    assert planned
    out = run.apply(**dict.fromkeys(CONSENT.get(tool, ()), True))
    assert out["success"] is True and run.sent
    assert run.case.written(run.sent, run.gw) == planned


@EVERY_WRITE_TOOL
def test_token_is_used_up_by_the_first_apply(tool, monkeypatch):
    run = Run(tool, monkeypatch)
    assert run.apply(**dict.fromkeys(CONSENT.get(tool, ()), True))["success"] is True
    run.refused(match="plan_token is used")
    run.refused(match="plan_token is used", **dict.fromkeys(CONSENT.get(tool, ()), True))


@EVERY_WRITE_TOOL
def test_preview_in_teamwork_warns_and_changes_nothing_else(tool, monkeypatch):
    solo = Run(tool, monkeypatch)
    assert "teamwork" not in json.dumps(solo.preview).lower()
    build = CASES[tool]

    def in_teamwork():
        case = build()
        case.gw.teamwork = True
        return case

    monkeypatch.setitem(CASES, tool, in_teamwork)
    run = Run(tool, monkeypatch)
    assert next(iter(run.preview)) == "teamwork_warning"  # first, so that a long plan cannot hide it
    assert run.preview.pop("teamwork_warning") == write_previews.TEAMWORK_WARNING
    assert run.asked == solo.asked
    assert run.preview | {"plan_token": None} == solo.preview | {"plan_token": None}
    # The warning does not stop the write or loosen it: the same token rules apply.
    out = run.apply(**dict.fromkeys(CONSENT.get(tool, ()), True))
    assert out["success"] is True and "teamwork_warning" not in out
    assert run.case.written(run.sent, run.gw) == run.case.planned(run.preview)
    run.refused(match="plan_token is used")


@pytest.mark.parametrize("teamwork", [True, False])
def test_preview_without_a_token_warns_in_teamwork_too(teamwork):
    gw = beam_slab_alignment().gw
    gw.teamwork = teamwork
    out = call(gw, "preview_beam_slab_alignment", {"port": 1, "story": "1F"})
    assert out["plan_token"] is None and out["needs_choice"]
    assert out.get("teamwork_warning") == (write_previews.TEAMWORK_WARNING if teamwork else None)


def test_warning_follows_the_project_of_each_preview():
    case = zone_heights()
    for teamwork in (True, False, True):
        case.gw.teamwork = teamwork
        out = call(case.gw, "preview_zone_heights", {"port": 1} | case.args)
        assert ("teamwork_warning" in out) is teamwork


def test_warnings_of_two_projects_previewed_at_once_do_not_mix(monkeypatch):
    """Port 1 is a Teamwork project and port 2 a solo one. Both previews have read their project and finished before
    either result gets its warning, so a flag shared by the two calls would give both the same answer."""
    cases = {1: zone_heights(), 2: zone_heights()}
    cases[1].gw.teamwork = True

    class TwoPorts:
        def tapir(self, port, name, params=None):
            return cases[port].gw.tapir(port, name, params)

        def official(self, port, name, params=None):
            return cases[port].gw.official(port, name, params)

    both_done, preview = Barrier(2, timeout=10), edits.preview_zone_heights_impl

    def wait_for_the_other(*args, **kwargs):
        result = preview(*args, **kwargs)
        both_done.wait()
        return result

    monkeypatch.setattr(edits, "preview_zone_heights_impl", wait_for_the_other)
    monkeypatch.setitem(_gateway, "now", TwoPorts())

    async def at_once():
        return await asyncio.gather(*(_server.call_tool("preview_zone_heights", {"port": port} | case.args)
                                      for port, case in cases.items()))

    teamwork, solo = (json.loads(answer.content[0].text) for answer in asyncio.run(at_once()))
    assert teamwork["teamwork_warning"] == write_previews.TEAMWORK_WARNING
    assert "teamwork_warning" not in solo


def test_warning_says_what_the_user_has_to_know():
    text = write_previews.TEAMWORK_WARNING
    for part in ("not been tested live in a Teamwork project", "reserved by someone else, or not reserved",
                 "make sure the elements to change are reserved", "before sending", "tell the user"):
        assert part in text


def no_preview(run, monkeypatch):
    run.token = "0" * 32


def other_port(run, monkeypatch):
    run.apply_arguments = {"port": 2}


def other_project(run, monkeypatch):
    run.gw.project_location = "Other/Test.pln"


def changed_model(run, monkeypatch):
    run.case.change(run.gw)


def restarted_server(run, monkeypatch):
    monkeypatch.setattr(write_previews, "_dedicated_previews", write_previews.PreviewTokens())
    monkeypatch.setattr(batch, "_previews", write_previews.PreviewTokens())


def token_of_another_tool(run, monkeypatch):
    other = Run("apply_text_edits" if run.tool != "apply_text_edits" else "apply_zone_heights", monkeypatch)
    assert other.gw.project_location == run.gw.project_location
    run.token = other.token


REFUSALS = [no_preview, other_port, other_project, changed_model, restarted_server, token_of_another_tool]


@EVERY_WRITE_TOOL
@pytest.mark.parametrize("situation", REFUSALS, ids=lambda f: f.__name__)
def test_apply_is_refused_without_writing(tool, situation, monkeypatch):
    run = Run(tool, monkeypatch)
    situation(run, monkeypatch)
    arguments = dict.fromkeys(CONSENT.get(tool, ()), True) | getattr(run, "apply_arguments", {})
    run.refused(**arguments)
    assert not run.sent


@EVERY_WRITE_TOOL
def test_restart_is_named_as_a_reason_to_preview_again(tool, monkeypatch):
    run = Run(tool, monkeypatch)
    restarted_server(run, monkeypatch)
    run.refused(match="(?s)server restart.*preview again")


@EVERY_WRITE_TOOL
def test_settings_sent_with_apply_are_refused_by_name(tool, monkeypatch):
    """The old way of applying. MCP would drop these arguments without a word, and the caller would believe that
    they were used. Nothing is asked of Archicad, and the token stays good for the preview it belongs to."""
    run = Run(tool, monkeypatch)
    asked = list(run.asked)
    for name, value in run.case.args.items():
        run.refused(match=f"{tool} does not take {name}", **{name: value})
    run.refused(match=f"{tool} does not take {', '.join(sorted(run.case.args))}", **run.case.args)
    assert run.asked == asked
    assert run.apply(**dict.fromkeys(CONSENT.get(tool, ()), True))["success"] is True
    assert run.case.written(run.sent, run.gw) == run.case.planned(run.preview)


@EVERY_WRITE_TOOL
def test_two_applies_at_once_write_once(tool, monkeypatch):
    entered, release = Event(), Event()

    def pause():
        if not entered.is_set():
            entered.set()
            assert release.wait(10)

    run = Run(tool, monkeypatch, hook=pause)
    approval = dict.fromkeys(CONSENT.get(tool, ()), True)
    with ThreadPoolExecutor(max_workers=1) as pool:
        # The second call needs a server of its own: one event loop cannot run both.
        first = pool.submit(lambda: getattr(_module_of(tool), f"{tool}_impl")(run.gw, 1, run.token, **approval))
        try:
            assert entered.wait(10)
            sent = list(run.sent)
            with pytest.raises(ToolError, match="plan_token is used"):
                run.apply(**approval)
            assert run.sent == sent
        finally:
            release.set()
        assert first.result()["success"] is True
    assert run.case.written(run.sent, run.gw) == run.case.planned(run.preview)


def _module_of(tool):
    from archicad_study_mcp import server
    return next(module for module in server.MODULES if hasattr(module, f"{tool}_impl"))
