"""Exercise the opt-in runner with the fake gateway and fake process inventory."""

import base64
import json
from importlib.util import find_spec
from pathlib import Path, PureWindowsPath

import pytest
from fake_archicad import FakeArchicad, text_details
from fake_archicad import g as plain_g

from archicad_study_mcp.connection import InstanceInfo
from archicad_study_mcp.tools.greenmaterial import SLOTS, SUMMARY_FIELDS
from archicad_study_mcp.tools.registry import TOOL_POLICY
from archicad_study_mcp.versions import LIVE_TOOLS

# The console-script pytest entry point only adds src/ and tests/ to its import path.
with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from live_tests import runner
    from live_tests.__main__ import main
    from live_tests.report import FAILED, MATCH, MISMATCH, SKIPPED, compare, write_report
    from live_tests.runner import ALL_CASES, DEFERRED, SCENARIOS, run
    from live_tests.scenarios import STORY, STORY_2, STORY_3, STORY_4, ZONE
    from live_tests.writes import REJECTIONS, WRITE_CASES


def g(n):
    """The fake's GUID with letters in every one: the live cases compare identifiers, and only a GUID with letters
    shows a difference of letter case."""
    return plain_g((0xABCDEF00 << 96) | n)


def pt(x, y):
    return {"x": x, "y": y}


def box(x0, y0, x1, y1):
    return [pt(x0, y0), pt(x1, y0), pt(x1, y1), pt(x0, y1)]


def straight(start, end, height=3.0):
    return {"geometryType": "Straight", "begCoordinate": pt(*start), "endCoordinate": pt(*end), "begThickness": 0.2,
            "height": height, "bottomOffset": 0.0}


class LiveFixture(FakeArchicad):
    def __init__(self):
        super().__init__()
        self.project_location = "Fixtures/MCP測試.pln"
        self.instances = [InstanceInfo(19723, True, 28, 3001, "3.2.0", project_type="solo")]
        self.commands = []

    def _new(self):
        self._n += 1
        return g(self._n)

    def discover(self):
        self.commands.append("discover")
        return self.instances

    def tapir(self, port, command, parameters=None):
        self.commands.append(command)
        return super().tapir(port, command, parameters)

    def _created(self, etype, extra=None, floor=0):
        """Keep the story and Element ID a creation command names; the base fake keeps the story of columns and beams only."""
        made = super()._created(etype, extra, floor)
        element = self.elements.get(made["elementId"]["guid"])
        if element is not None:
            element["floorIndex"] = (extra or {}).get("floorIndex", 0)
            element["id"] = (extra or {}).get("id", "")
        return made

    def _t_CreateMorphs(self, p):
        answer = super()._t_CreateMorphs(p)
        self.boxes3d = getattr(self, "boxes3d", {})
        for made, d in zip(answer["elements"], p["morphsData"]):
            base, size = d["basePoint"], d["size"]
            xs = (base["x"], base["x"] + size["x"] * d["xAxis"]["x"] + size["y"] * d["yAxis"]["x"])
            ys = (base["y"], base["y"] + size["x"] * d["xAxis"]["y"] + size["y"] * d["yAxis"]["y"])
            guid = made["elementId"]["guid"]
            self.boxes3d[guid] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys),
                                  "zMin": base["z"], "zMax": base["z"] + size["z"]}
            if guid in self.elements:  # a Morph has no floorIndex in the request; it goes to the story at its height
                self.elements[guid]["floorIndex"] = 3
        return answer

    def _t_Get3DBoundingBoxes(self, p):
        rows = []
        for item in p["elements"]:
            guid = item["elementId"]["guid"]
            element = self.elements[guid]
            if element["type"] == "Beam":
                top = self.stories[element["floorIndex"]]["level"] + element["details"]["level"]
                rows.append({"boundingBox3D": {"xMin": 21, "xMax": 27, "yMin": 11.85, "yMax": 12.15,
                                               "zMin": top - 0.6, "zMax": top}})
            elif element["type"] == "Wall" and guid not in self.boxes3d:
                bottom = self.stories[element["floorIndex"]]["level"] + element["details"]["bottomOffset"]
                rows.append({"boundingBox3D": {"xMin": 0, "xMax": 1, "yMin": 0, "yMax": 1, "zMin": bottom,
                                               "zMax": bottom + element["details"]["height"]}})
            else:
                rows.append({"boundingBox3D": self.boxes3d[guid]})
        return {"boundingBoxes3D": rows}


@pytest.fixture
def model():
    ac = LiveFixture()
    for index, name in enumerate([STORY, STORY_2, STORY_3, STORY_4]):
        ac.add_story(index, name, 3.0 * index)
    ac.add_element(g(1), "Zone", details={"name": ZONE, "numberStr": "101", "height": 3.0,
                   "polygonOutline": [{"x": x, "y": y} for x, y in [(0, 0), (6, 0), (6, 4), (0, 4)]]},
                   eid="MCP-LIVE-ZONE-ID", props={g(110): "24.0", g(111): "23.5"})
    ac.add_property(g(110), "MCP-LIVE", "Area A", value_type="Real", measure="Area")
    ac.add_property(g(111), "MCP-LIVE", "Area B", value_type="Real", measure="Area")
    for num, height in [(1, 7.0), (2, 3.0)]:
        ac.add_element(g(num + 1), "Wall", eid=f"MCP-LIVE-W{num}", details={"height": height,
                       "geometryType": "Straight", "bottomOffset": 0.0, "begCoordinate": {"x": 0, "y": 0},
                       "endCoordinate": {"x": 6, "y": 0}})
    ac.add_property(g(127), "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    ac.elements[g(1)]["props"][g(127)] = "3.0"
    ac.zone_related = {g(1): [g(2)]}
    ac.relations = {g(1): {"zoneRelations": {"wallParts": [{"elementId": {"guid": g(2)}}]}}}
    ac.add_element(g(4), "Text", details={"text": "MCP-LIVE-TEXT-OLD"})  # Archicad 28 Text has no Element ID
    ac.add_element(g(5), "Morph", ifc="IfcBeam")
    ac.boxes3d = {g(5): {"xMin": 0, "xMax": 1, "yMin": 0, "yMax": 1, "zMin": 0, "zMax": 1}}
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
    layout = ac.add_nav("LayoutBook", "LayoutItem", "MCP-LIVE-LAYOUT", "LIVE-01", parent=subset)
    ac.databases[layout["navigatorItemId"]["guid"]] = g(700)
    ac.dbs = [{"type": "Layout", "databaseId": {"guid": g(700)}, "name": "MCP-LIVE-LAYOUT", "referenceId": "LIVE-01"}]
    texts = iter(range(710, 730))
    for n, (map_id, item_type, name, number, kind, rows) in enumerate([
            ("LayoutBook", "LayoutItem", "MCP-LIVE-TEXT-A", "LIVE-11", "Layout", [
                ("MCP-LIVE-PAGE-OLD", 0.1, 0.1), ("MCP-LIVE-BOTH-1", 0.1, 0.12), ("MCP-LIVE-WRAP-1", 0.1, 0.14),
                ("MCP-LIVE-WRAP-2", 0.1, 0.16)]),
            ("LayoutBook", "LayoutItem", "MCP-LIVE-TEXT-B", "LIVE-12", "Layout", [("MCP-LIVE-BOTH-2", 0.1, 0.1)]),
            ("ProjectMap", "WorksheetDrawingItem", "MCP-LIVE-NOTES", "LIVE-N1", "Worksheet", [
                ("MCP-LIVE-NOTE-OLD", 1.0, 1.0), ("MCP-LIVE-BOTH-3", 1.0, 2.0)])]):
        item = ac.add_nav(map_id, item_type, name, number, parent=subset if map_id == "LayoutBook" else None)
        ac.databases[item["navigatorItemId"]["guid"]] = g(701 + n)
        ac.dbs.append({"type": kind, "databaseId": {"guid": g(701 + n)}, "name": name, "referenceId": number})
        for text, x, y in rows:
            wrap = {"width": 60.0} if text == "MCP-LIVE-WRAP-1" else {}
            guid = g(next(texts))
            ac.add_element(guid, "Text", 0, text_details(text, x, y, **wrap))
            ac.elements[guid]["database"] = g(701 + n)
            ac.elements[guid]["details"]["style"]["nonBreaking"] = not wrap
    views = ac.add_nav("PublicViewMap", "FolderItem", "MCP-LIVE-VIEWS")
    ac.add_nav("PublicViewMap", "StoryItem", "MCP-LIVE-PLAN", "LIVE", parent=views)
    ac.add_property(g(124), "ID", "Element ID", builtin="General_ElementID")
    for n, (mark, width) in enumerate([("MCP-LIVE-D1", 1.0), ("mcp-live-d 1", 1.2), ("MCP-LIVE-D2", 0.8),
                                       ("MCP-LIVE-D2", 0.8)]):
        ac.add_element(g(91 + n), "Window", 0, {"libPart": {"name": "Window"}, "ownerElementId": {"guid": g(3)},
                                                "width": width, "height": 1.0}, eid=mark, props={g(124): mark})
    add_write_fixtures(ac)
    return ac


def add_write_fixtures(ac):
    """What the write cases, the walking distance and the long previews need, as OPERATING.md describes it."""
    ac.add_property(g(120), "Zone", "Zone Number", builtin="Zone_ZoneNumber")
    ac.add_property(g(121), "MCP-LIVE", "Finish")
    ac.add_property(g(122), "GreenMaterial", "GreenMaterial_Certified", value_type="Boolean")
    ac.add_property(g(123), "MCP-LIVE", "Wall Finish")
    ac.add_property(g(125), "GreenMaterial", "GreenMaterial_Mat1_CertNo")
    ac.add_property(g(126), "GreenMaterial", "GreenMaterial_Mat1_ValidUntil")
    ac.add_property(g(3999), "GreenMaterial", "GreenMaterial_Mat1_TVOC", value_type="Real")
    gm_query_fields = [f"GreenMaterial_{slot}_{field}" for slot in SLOTS for field in SUMMARY_FIELDS
                       if (slot, field) not in {("Mat1", "CertNo"), ("Mat1", "ValidUntil")}]
    gm_empty = {}
    for index, name in enumerate(gm_query_fields, start=3000):
        ac.add_property(g(index), "GreenMaterial", name)
        gm_empty[g(index)] = None

    zones = [("ZA", "901", "F01", box(0, 6, 4, 9)), ("ZB", "902", "F02", box(5, 6, 9, 9)),
             ("ZC", "903", "F01", box(0, 0, 4, 3))]
    for n, (name, number, finish, outline) in enumerate(zones):
        ac.add_element(g(20 + n), "Zone", 1, {"name": f"MCP-LIVE-{name}", "numberStr": number, "height": 3.0,
                                              "polygonOutline": outline}, eid=f"MCP-LIVE-{name}",
                       props={"num": number, g(121): finish, g(110): "1.0", g(111): "1.0",
                              g(123): ("W01+W02", "W 04", "W05")[n]})
    ac.add_element(g(30), "Zone", 2, {"name": "MCP-LIVE-WALK", "numberStr": "301", "height": 3.0,
                                      "polygonOutline": box(0, 0, 10, 4)}, props={g(110): "1.0", g(111): "1.0"})
    ac.add_element(g(3500), "Hatch", 2, {"coordinates": box(-5, -6, 15, 0), "arcs": [], "holes": []}, eid="MCP-LIVE-ROAD")
    ac.add_element(g(31), "Wall", 2, straight((-0.2, 0), (-0.2, 4)), eid="MCP-LIVE-WW")
    ac.add_element(g(33), "Wall", 2, straight((10.2, 0), (10.2, 4)), eid="MCP-LIVE-WE")
    for n, x, face in [(31, -0.2, 0.0), (33, 10.0, 10.0)]:  # the reference line is on the side away from the Zone
        ac.elements[g(n)]["details"]["referenceLineLocation"] = "Outside"
        ac.elements[g(n)]["faces"] = {10: (-0.2 if n == 31 else 10.2, 0.0), 20: (face, 0.0)}
        ac.boxes3d[g(n)] = {"xMin": x, "xMax": x + 0.2, "yMin": 0, "yMax": 4, "zMin": 6, "zMax": 9}
    for n, x in [(37, 5.2), (38, 8.8)]:
        ac.add_element(g(n), "Column", 1, {"origin": pt(x, 7.5), "width": 0.4, "depth": 0.4, "height": 3.0,
                                           "bottomOffset": 0.0, "circleBased": False, "isSlanted": False,
                                           "segments": [{"structureType": "Basic", "width": 0.4, "depth": 0.4,
                                                         "circleBased": False}]},
                       eid=f"MCP-LIVE-RC{n - 36}")
        ac.elements[g(n)]["snaps"] = [(x + dx, 7.5 + dy) for dx, dy in ((-.2, -.2), (.2, -.2), (.2, .2), (-.2, .2))]
        ac.boxes3d[g(n)] = {"xMin": x - 0.2, "xMax": x + 0.2, "yMin": 7.3, "yMax": 7.7, "zMin": 3, "zMax": 6}
    # The west door's name is inside the east door's: only the east one can be picked out by its whole name.
    for n, wall, libpart, offset, eid in [(32, 31, "Door 28", 1.5, "MCP-LIVE-EXIT"),
                                          (34, 33, "Double Door 28", 3.0, "MCP-LIVE-EXT")]:
        ac.add_element(g(n), "Door", 2, {"libPart": {"name": libpart}, "ownerElementId": {"guid": g(wall)},
                                         "width": 1.0, "height": 2.1, "centerOffset": offset}, eid=eid)
        ac.elements[g(n)]["details"]["sillHeight"] = 0.0
        ac.relations[g(n)] = {"openingRelations": {"toRoom": {"guid": g(30)}}}
    ac.relations[g(30)] = {"zoneRelations": {"wallParts": [
        {"elementId": {"guid": g(w)}, "begDistance": 0.0, "endDistance": 4.0} for w in (31, 33)]}}
    ac.elements[g(30)]["details"] |= {"bottomOffset": 0.0, "floorThickness": 0.0}
    ac.elements[g(30)]["props"][g(127)] = "3.0"
    for n, wall, libpart, offset, eid in [(35, 31, "MCP-LIVE-橫拉窗", 3.0, "MCP-LIVE-SF1"),
                                          (36, 33, "MCP-LIVE-橫拉固定組合窗", 1.0, "MCP-LIVE-SF2")]:
        ac.add_element(g(n), "Window", 2, {"libPart": {"name": libpart}, "ownerElementId": {"guid": g(wall)},
                                           "width": 1.0, "height": 1.2, "sillHeight": 1.0, "centerOffset": offset},
                       eid=eid, props={g(124): eid})
        ac.relations[g(n)] = {"openingRelations": {"toRoom": {"guid": g(30)}}}

    for n, name, number, outline in [(130, "MCP-LIVE-ROOM", "401", box(40, 0, 46, 4)),
                                     (131, "MCP-LIVE-陽台", "402", box(40, 4.2, 46, 5.7))]:
        ac.add_element(g(n), "Zone", 3, {"name": name, "numberStr": number, "height": 3.0, "bottomOffset": 0.0,
                                         "polygonOutline": outline}, props={g(110): "1.0", g(111): "1.0", g(127): "3.0"})
    ac.add_element(g(132), "Wall", 3, straight((40, 4), (46, 4)), eid="MCP-LIVE-BALWALL")
    ac.add_element(g(133), "Window", 3, {"libPart": {"name": "Window"}, "ownerElementId": {"guid": g(132)},
                                         "width": 2.0, "height": 2.1, "sillHeight": 0.0}, eid="MCP-LIVE-BALWIN",
                   props={g(124): "MCP-LIVE-BALWIN"})
    for n in (130, 131):
        ac.relations[g(n)] = {"zoneRelations": {"wallParts": [
            {"elementId": {"guid": g(132)}, "begDistance": 0.0, "endDistance": 6.0}]}}
    ac.relations[g(133)] = {"openingRelations": {"fromRoom": {"guid": g(130)}, "toRoom": {"guid": g(131)}}}

    for n, name, y, arc in [(40, "BEAM", 12, 0.0), (42, "BEAM-FLUSH", 22, 0.0), (43, "BEAM-STEP", 32, 0.0),
                            (44, "BEAM-ARC", 40, 1.0)]:
        ac.add_element(g(n), "Beam", 1, {"begCoordinate": pt(21, y), "endCoordinate": pt(27, y), "level": 2.5,
                                         "zCoordinate": 5.5, "anchorPoint": "TopCenter", "isSlanted": False,
                                         "isFlipped": False, "offset": 0.0, "arcAngle": arc, "width": 0.3, "height": 0.6},
                       eid=f"MCP-LIVE-{name}")
    for n, name, y0, y1, top, thickness, function in [
            (41, "SLAB", 10, 14, 6.0, 0.2, "load_bearing"), (45, "FIN-1", 10, 14, 6.05, 0.05, "non_load_bearing"),
            (46, "SF-N", 22.15, 26, 5.9, 0.2, "load_bearing"), (47, "SF-S", 18, 21.85, 5.9, 0.2, "load_bearing"),
            (48, "FIN-2", 18, 26, 5.95, 0.05, "non_load_bearing"), (49, "SS-N", 32.15, 36, 5.9, 0.2, "load_bearing"),
            (53, "SS-S", 28, 31.85, 5.7, 0.2, "load_bearing"), (54, "SA", 38, 44, 6.0, 0.2, "load_bearing")]:
        ac.add_element(g(n), "Slab", 2, {"polygonOutline": box(20, y0, 28, y1), "level": top - 6.0, "offsetFromTop": 0.0,
                                         "thickness": thickness, "zCoordinate": top}, eid=f"MCP-LIVE-{name}")
        ac.elements[g(n)]["function"] = function
        ac.boxes3d[g(n)] = {"xMin": 20, "xMax": 28, "yMin": y0, "yMax": y1, "zMin": top - thickness, "zMax": top}

    ac.add_element(g(60), "Wall", 3, straight((0, 20), (6, 20)), eid="MCP-LIVE-SW")
    ac.add_element(g(61), "Door", 3, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": g(60)}, "width": 0.9,
                                      "height": 2.1, "centerOffset": 3.0}, eid="MCP-LIVE-SW-DOOR")
    ac.add_element(g(62), "Wall", 3, straight((0, 24), (6, 24)), eid="MCP-LIVE-DIM", props={g(122): "False"})
    ac.add_element(g(63), "Wall", 3, straight((0, 28), (4, 28)), eid="MCP-LIVE-FW",
                   props=gm_empty | {g(122): "False", g(125): "MCP-LIVE-GBM", g(126): "民國109年1月1日", g(3999): "0.05"})

    ac.panel_class_names = {1: "Glass", 2: "Solid"}
    panels = []
    for col in range(4):
        for row in range(2):
            guid = g(80 + len(panels))
            ac.add_element(guid, "CurtainWallPanel", 3, {
                "centroid": {"x": 0.5 + col, "y": 32, "z": 9.5 + row}, "className": "Glass", "classIndex": 1,
                "isHidden": False, "segmentIndex": 0, "polygonCoordinates": [], "at": (col, row)})
            panels.append(guid)
    pattern = {"sizes": [1.0], "logic": "FixedSizes", "origin": "StartWithPattern", "flexibleIndices": [0]}
    ac.add_element(g(79), "CurtainWall", 3, {
        "referenceLine": [pt(0, 32), pt(4, 32)], "primaryPattern": pattern, "secondaryPattern": dict(pattern),
        "cells": [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 1}],
        "panelClasses": [{"classIndex": 1, "className": "Glass"}, {"classIndex": 2, "className": "Solid"}]},
        eid="MCP-LIVE-CW")
    ac.elements[g(79)]["panels"] = panels

    ac.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i + 1, "name": name, "isHidden": False,
                  "isLocked": False} for i, name in enumerate(["Base", "MCP-LIVE-HIDE"])]
    ac.attributes["Layer"] = [{k: row[k] for k in ("attributeId", "index", "name")} for row in ac.layers]


WRITE_COMMANDS = {"SetDetailsOfElements", "ModifyZones", "ModifyTexts", "ModifyBeams", "ModifyLayers", "ModifyCurtainWalls",
                  "SetPropertyValuesOfElements", "ExecuteCommands", "CreateWorksheets", "CreateLineElements",
                  "CreateTexts", "CreateColumns", "CreateBeams", "CreateGridElements", "CreateMorphs",
                  "CreateDrawings", "CreateSections", "CreateWallThicknessDimensions",
                  "CreateAssociativeDimensions", "ChangeWindow"}


def run_fake(ac, pids=lambda: [99], **kwargs):
    return run(lambda: ac, pids, date="2026-12-29T00:00:00+00:00", commit="a" * 40, **kwargs)


def scenario(report, name):
    return next(row for row in report["scenarios"] if row["id"] == name)


def assert_matches(row):
    if row["id"].startswith("read_dxf_") and find_spec("ezdxf") is None:  # an optional package, not installed in CI
        assert row["status"] == SKIPPED and "ezdxf" in row["reason"], row
    else:
        assert row["status"] == MATCH, row


def test_catalog_exercises_every_read_case_and_keeps_writes_opt_in(model):
    case_tools = {tool for case in ALL_CASES for tool in case.tools}
    assert case_tools | DEFERRED.keys() == TOOL_POLICY.keys()
    assert len({case.id for case in ALL_CASES}) == len(ALL_CASES)
    report = run_fake(model)
    assert report["stop_reason"] is None
    for case in SCENARIOS:
        assert_matches(scenario(report, case.id))
    for case in (*REJECTIONS, *WRITE_CASES):
        assert scenario(report, case.id)["status"] == SKIPPED
    assert not WRITE_COMMANDS.intersection(model.commands)


def test_every_retest_and_unverified_tool_has_a_case():
    """versions.py is the list: a tool waiting for a retest or only known to run needs a case here."""
    live = LIVE_TOOLS[28]
    covered = {tool for case in ALL_CASES for tool in case.tools}
    assert {name for name, result in live.items() if result in ("retest", "ran")} <= covered


def test_green_query_live_case_checks_the_original_date_text(model):
    model.elements[g(63)]["props"][g(126)] = "2020-01-01"
    row = scenario(run_fake(model), "get_green_material_info")
    assert row["status"] == MISMATCH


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
        prompts.append((case.id, preview))
        return True

    report = run_fake(model, write=True, selected=["apply_zone_heights", "apply_text_edits"], confirm=approve)
    ran = [name for name, _ in prompts]
    pages = [f"apply_text_edits_{name}" for name in ("layout", "two_layouts", "worksheet", "layout_wrapped", "layout_move")]
    assert ran == ["apply_zone_heights", "apply_text_edits", "apply_text_edits_all_stories", *pages]
    for name, preview in prompts:
        row = scenario(report, name)
        assert row["status"] == MATCH and row["observed"] == row["expected"], row
        assert row["observed"]["preview"] == preview
        assert row["observed"]["token_reuse_refused"] is True
        assert row["observed"]["stale_token_refused"] is True
        assert row["wrote"] and row["cleanup"]
    assert (model.commands.count("ModifyZones"), model.commands.count("ModifyTexts")) == (1, 2)
    assert model.commands.count("SetDetailsOfElements") == len(pages)
    assert not {"ChangeWindow", "SaveProject", "Quit"}.intersection(model.commands)


def test_preview_identifiers_match_in_any_letter_case(model):
    """Archicad and the fake write GUIDs in upper case; the batch preview lists them in lower case."""
    def show_story_2(_):
        model.shown_story = 1  # the operator switches the story the batch needs
        return True

    report = run_fake(model, write=True, selected=["apply_command_batch"], confirm=lambda *_: True, pause=show_story_2)
    row = scenario(report, "apply_command_batch")
    assert row["status"] == MATCH and row["wrote"], row


def test_table_text_outside_its_cell_is_a_mismatch(model, monkeypatch):
    real = model._t_CreateTexts

    def keep_tool_default(p):  # the texts say the right thing but are not where the preview put them
        return real(p | {"textsData": [{k: v for k, v in d.items() if k != "style"} for d in p["textsData"]]})

    monkeypatch.setattr(model, "_t_CreateTexts", keep_tool_default)
    report = run_fake(model, write=True, selected=["apply_table_worksheet"], confirm=lambda *_: True)
    row = scenario(report, "apply_table_worksheet")
    assert row["status"] == MISMATCH, row
    after = row["observed"]["after"]["texts"]
    assert [(t["text"], t["anchor"]) for t in after] == [("1", "LeftTop"), ("A", "LeftTop"), ("B", "LeftTop")]


def test_apply_takes_the_token_only(model, monkeypatch):
    """The runner hands an apply tool the port and the token: the settings must come from the stored preview."""
    seen = []
    real = runner.TOOLS["apply_text_edits"]
    monkeypatch.setitem(runner.TOOLS, "apply_text_edits", lambda *args, **kwargs: (
        seen.append((len(args), kwargs)), real(*args, **kwargs))[1])
    report = run_fake(model, write=True, selected=["apply_text_edits"], confirm=lambda *_: True)
    assert scenario(report, "apply_text_edits")["status"] == MATCH
    assert seen and set((n, tuple(kwargs)) for n, kwargs in seen) == {(3, ())}  # gateway, port and token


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


WALK_CASES = [case for case in SCENARIOS if case.tool == "check_walking_distance"]


def test_walking_cases_cover_designation_and_refusals(model):
    report = run_fake(model, selected=["check_walking_distance"])
    rows = {case.id: scenario(report, case.id) for case in WALK_CASES}
    assert set(rows) == {"check_walking_distance"} | {f"check_walking_distance:{name}" for name in (
        "exit_by_guid", "exit_by_keyword", "two_exits", "no_designated_exit", "door_on_other_story", "door_not_found",
        "repeated_two_stairs", "repeated_not_grouped")}
    assert all(row["status"] == MATCH for row in rows.values()), rows
    saved = json.dumps(report, ensure_ascii=False)
    assert "Door 28" not in saved and g(34) not in saved and g(61) not in saved


def test_walking_cases_show_a_door_treated_differently(model):
    """A second Zone beyond the east wall gives the east door two sides, so it is no longer an undesignated exterior
    door: the cases that expect it blocked or listed as a candidate must not match."""
    model.relations[g(34)] = {"openingRelations": {"fromRoom": {"guid": g(30)}, "toRoom": {"guid": g(30)}}}
    report = run_fake(model, selected=["check_walking_distance"])
    for name in ("check_walking_distance", "check_walking_distance:no_designated_exit"):
        assert scenario(report, name)["status"] == MISMATCH


@pytest.mark.parametrize("libpart", ["Door 28", "Door", ""])
def test_keyword_cases_need_a_name_that_picks_one_door(model, libpart):
    model.elements[g(34)]["details"]["libPart"]["name"] = libpart
    report = run_fake(model, selected=["check_walking_distance"])
    for name in ("exit_by_keyword", "two_exits"):
        row = scenario(report, f"check_walking_distance:{name}")
        assert row["status"] == SKIPPED and "圖庫元件名稱" in row["reason"]
    assert scenario(report, "check_walking_distance:exit_by_guid")["status"] == MATCH


@pytest.mark.parametrize("change", [
    lambda model: model.elements.pop(g(34)),
    lambda model: model.elements[g(34)]["details"].update(centerOffset=1.5),
    lambda model: model.elements[g(33)].update(id="Other"),
])
def test_walking_cases_need_the_described_model(model, change):
    change(model)
    report = run_fake(model, selected=["check_walking_distance"])
    assert all(scenario(report, case.id)["status"] == SKIPPED for case in WALK_CASES)
