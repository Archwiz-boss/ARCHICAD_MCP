import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import design, egress
from fake_archicad import FakeArchicad, g


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


@pytest.fixture
def cw():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.panel_class_names = {1: "Glass", 2: "Solid"}
    panels = []
    n = 100
    for col in range(3):
        for row in range(2):
            n += 1
            m.add_element(g(n), "CurtainWallPanel", 0, {"centroid": {"x": 0.75 + 1.5 * col, "y": 0, "z": 1 + 2 * row},
                                                        "className": "Glass", "classIndex": 1, "isHidden": False,
                                                        "segmentIndex": 0, "polygonCoordinates": [], "at": (col, row)})
            panels.append(g(n))
    m.add_element(g(1), "CurtainWall", 0, {"referenceLine": [{"x": 0, "y": 0}, {"x": 4.5, "y": 0}],
                                           "primaryPattern": {"sizes": [1.5], "logic": "BestDivision",
                                                              "origin": "StartWithPattern", "flexibleIndices": [0]},
                                           "secondaryPattern": {"sizes": [2.0], "logic": "FixedSizes",
                                                                "origin": "StartWithPattern", "flexibleIndices": [0]},
                                           "cells": [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 1,
                                                      "leftFrameClassIndex": 1}],
                                           "panelClasses": [{"classIndex": 1, "className": "Glass", "thickness": 0.02},
                                                            {"classIndex": 2, "className": "Solid", "thickness": 0.1}]},
                  eid="CW1")
    m.elements[g(1)]["panels"] = panels
    m.add_element(g(2), "Wall", 0, {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0},
                                    "endCoordinate": {"x": 6, "y": 0}, "begThickness": 0.2, "height": 3.0,
                                    "bottomOffset": 0.0}, eid="W1")
    return m


def test_curtain_wall(cw):
    out = design.get_curtain_wall_panels_impl(cw, 1, g(1))
    assert out["rows"] == 2 and out["cols"] == 3 and out["grid_top_down"][0] == ["Glass"] * 3
    p = design.preview_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass", "Solid"], ["Solid"]])
    assert {(r["row"], r["col"]) for r in p["plan"]} == {(0, 1), (1, 0), (1, 1), (1, 2)} and p["unchanged"] == 2
    res = design.apply_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass", "Solid"], ["Solid"]], p["plan_token"])
    assert res["success"] and res["method"] == "whole wall" and not res["grid_changed"]
    sent = cw.writes[-1]["ModifyCurtainWalls"]
    assert sent["primaryPattern"] == {"sizes": [1.5] * 3, "logic": "BestDivision", "origin": "StartWithPattern",
                                      "flexibleIndices": [0, 1, 2]}
    assert all(c["leftFrameClassIndex"] == 1 for c in sent["cells"]) and len(sent["cells"]) == 6
    assert design.get_curtain_wall_panels_impl(cw, 1, g(1))["grid_top_down"] == [["Glass", "Solid", "Glass"],
                                                                                 ["Solid", "Solid", "Solid"]]
    with pytest.raises(ArchicadDataError, match="not on this curtain wall"):
        design.preview_curtain_panel_pattern_impl(cw, 1, g(1), [["Steel"]])


def test_curtain_wall_whole_unit_and_refusals(cw):
    p = design.preview_curtain_panel_pattern_impl(cw, 1, g(1), [["Solid"]])
    assert p["method"] == "pattern unit" and p["blocked"] is None and not [k for k in p if k[0] == "_"]
    assert design.apply_curtain_panel_pattern_impl(cw, 1, g(1), [["Solid"]], p["plan_token"])["success"]
    assert cw.writes[-1]["ModifyCurtainWalls"]["cells"] == [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 2}]
    cw.silently_drop_writes = True
    p = design.preview_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass"]])
    out = design.apply_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass"]], p["plan_token"])
    assert not out["success"] and len(out["read_back_mismatch"]) == 6
    del cw.elements[g(1)]["details"]["primaryPattern"]
    p = design.preview_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass"]])
    with pytest.raises(ArchicadDataError, match="does not return the pattern"):
        design.apply_curtain_panel_pattern_impl(cw, 1, g(1), [["Glass"]], p["plan_token"])


def test_facade_panels(cw):
    p = design.preview_facade_panels_impl(cw, 1, g(2), 1.0, 1.4, gap_m=0.2, depths_m=[0.05, 0.15])
    assert p["grid"] == {"rows": 2, "cols": 5} and p["panel_count"] == 10
    first = p["plan"][0]
    assert first["base"] == {"x": 0.1, "y": -0.22, "z": 0.0} and first["size"]["y"] == 0.05
    assert p["plan"][1]["depth_m"] == 0.15
    out = design.apply_facade_panels_impl(cw, 1, g(2), 1.0, 1.4, p["plan_token"], gap_m=0.2, depths_m=[0.05, 0.15])
    assert out["success"] and out["created"] == 10
    assert cw.writes[-1]["CreateMorphs"]["morphsData"][0]["yAxis"] == {"x": 0.0, "y": -1.0, "z": 0.0}
    with pytest.raises(ArchicadDataError):
        design.preview_facade_panels_impl(cw, 1, g(2), 10, 10)


@pytest.fixture
def plan():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    zone = lambda num, name, poly: {"numberStr": num, "name": name, "polygonOutline": poly}
    # corridor 0..20 x 0..2 ; room 0..8 x 2.2..8 ; stair 20.2..24 x 0..4 ; isolated 30..32
    m.add_element(g(1), "Zone", 0, zone("100", "走廊", rect(0, 0, 20, 2)))
    m.add_element(g(2), "Zone", 0, zone("101", "辦公室", rect(0, 2.2, 8, 8)))
    m.add_element(g(3), "Zone", 0, zone("S1", "樓梯間", rect(20.2, 0, 24, 4)))
    m.add_element(g(4), "Zone", 0, zone("102", "倉庫", rect(30, 0, 32, 2)))
    wall = lambda x0, y0, x1, y1: {"begCoordinate": {"x": x0, "y": y0}, "endCoordinate": {"x": x1, "y": y1},
                                   "begThickness": 0.2}
    m.add_element(g(10), "Wall", 0, wall(0, 2.1, 20, 2.1))
    m.add_element(g(11), "Wall", 0, wall(20.1, 0, 20.1, 4))
    door = lambda owner, c: {"libPart": {"name": "Door"}, "ownerElementId": {"guid": owner}, "width": 0.9,
                             "centerOffset": c}
    m.add_element(g(20), "Door", 0, door(g(10), 1.0))   # room -> corridor at x=1
    m.add_element(g(21), "Door", 0, door(g(11), 1.0))   # corridor -> stair at y=1
    m.relations.update({g(20): {"openingRelations": {"fromRoom": {"guid": g(2)}, "toRoom": {"guid": g(1)}}},
                        g(21): {"openingRelations": {"fromRoom": {"guid": g(1)}, "toRoom": {"guid": g(3)}}}})
    return m


def test_walking_distance(plan):
    out = egress.check_walking_distance_impl(plan, 1, "1F", cell_m=0.25, limit_m=25)
    z = {r["zone"]: r for r in out["zones"]}
    assert out["stair_zones"] == ["S1 樓梯間"]
    room = z["101 辦公室"]["max_walking_m"]
    # farthest corner (8,8) -> door (1,2.1) -> along corridor -> stair door (20.1,1): roughly 9.3 + 19.1
    assert 26 < room < 29 and z["101 辦公室"]["over_limit_by_m"] > 0
    assert z["100 走廊"]["max_walking_m"] < 21
    assert z["102 倉庫"]["warning"].startswith("no path")
    assert out["status"].startswith("pending")
    with pytest.raises(ArchicadDataError):
        egress.check_walking_distance_impl(plan, 1, "1F", stair_zone_keywords=["電梯"])
