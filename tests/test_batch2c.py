import math

import pytest

from archicad_study_mcp.tools import review
from fake_archicad import FakeArchicad, g

USE, TOP = g(9301), g(9302)


def rect(x, y, w, h):
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(-1, "B1F", -3.0)
    m.add_property(USE, "停車", "車位類別")
    m.add_property(TOP, "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    wall = {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 5, "y": 0},
            "height": 3.0, "bottomOffset": 0.0}
    m.add_element(g(1), "Wall", 0, wall, eid="EXT")     # bounds only the living room
    m.add_element(g(2), "Wall", 0, wall, eid="INT")     # between two zones
    m.add_element(g(10), "Zone", 0, {"name": "客廳", "numberStr": "101", "polygonOutline": rect(0, 0, 5, 4),
                                     "height": 2.8, "bottomOffset": 0.0}, {TOP: "2.8"})
    m.add_element(g(11), "Zone", 0, {"name": "臥室", "numberStr": "102", "polygonOutline": rect(5, 0, 3, 4),
                                     "height": 2.8, "bottomOffset": 0.0}, {TOP: "2.8"})
    m.add_element(g(12), "Zone", 0, {"name": "陽台", "numberStr": "103", "polygonOutline": rect(0, 4, 5, 1),
                                     "height": 2.8, "bottomOffset": 0.0}, {TOP: "2.8"})
    win = lambda owner, w, h, sill: {"width": w, "height": h, "sillHeight": sill, "libPart": {"name": "窗"},
                                     "ownerElementId": {"guid": owner}}
    m.add_element(g(20), "Window", 0, win(g(1), 2.0, 1.5, 0.9), eid="W1")   # exterior
    m.add_element(g(21), "Window", 0, win(g(2), 1.0, 1.0, 1.0), eid="W2")   # interior window
    m.add_element(g(22), "Door", 0, win(g(2), 0.9, 2.1, 0.0), eid="D1")     # interior door
    part = lambda w: {"elementId": {"guid": w}, "begDistance": 0, "endDistance": 5}
    zr = lambda *ws: {"zoneRelations": {"elementsGroupedByType": [], "wallParts": [part(w) for w in ws],
                                        "beamParts": [], "curtainWallSegmentParts": []}}
    m.relations.update({
        g(10): zr(g(1), g(2)), g(11): zr(g(2)), g(12): zr(),
        g(20): {"openingRelations": {"fromRoom": {"guid": g(10)}}},
        g(21): {"openingRelations": {"fromRoom": {"guid": g(10)}, "toRoom": {"guid": g(11)}}},
        g(22): {"openingRelations": {"fromRoom": {"guid": g(10)}, "toRoom": {"guid": g(11)}}},
    })
    obj = lambda x, y, lib: {"libPart": {"name": lib}, "dimensions": {"x": x, "y": y, "z": 0}}
    m.add_element(g(30), "Object", -1, obj(2.5, 5.5, "停車位"), {USE: "法定"}, eid="P1")
    m.add_element(g(31), "Object", -1, obj(5.5, 2.4, "停車位"), {USE: "法定"}, eid="P2")
    m.add_element(g(32), "Object", -1, obj(3.3, 5.5, "無障礙停車位"), {USE: "無障礙"}, eid="P3")
    m.add_element(g(33), "Object", -1, obj(1, 1, "椅子"), eid="X")
    return m


def test_exterior_openings_ratio_and_band(model):
    out = review.get_exterior_openings_by_zone_impl(model, 1, "1F", exclude_zone_keywords=["陽台"],
                                                    required_ratio=1 / 8, band_below_top_m=0.8)
    assert out["status"].startswith("pending")
    zones = {z["number"]: z for z in out["zones"]}
    assert "103" not in zones
    lr = zones["101"]
    assert [o["id"] for o in lr["openings"]] == ["W1"]
    assert lr["opening_area_m2"] == pytest.approx(3.0)
    assert lr["ratio"] == pytest.approx(3.0 / 20) and lr["below_required"] is False
    # window 0.9–2.4, band 2.0–2.8 -> 0.4 m × 2.0 m
    assert lr["band_area_m2"] == pytest.approx(0.8)
    assert zones["102"]["openings"] == [] and zones["102"]["below_required"] is True
    assert out["interior_openings_skipped"] == 2


def test_parking_counts_and_minimums(model):
    out = review.check_parking_spaces_impl(model, 1, story="B1F", group_property="停車/車位類別")
    assert out["total"] == 3 and out["groups"] == {"法定": 2, "無障礙": 1}
    below = {s["id"]: s for s in out["below_minimum"]}
    assert set(below) == {"P2", "P3"}           # 2.4 wide; accessible needs 3.5
    assert below["P3"]["required"]["width_m"] == 3.5
    out = review.check_parking_spaces_impl(model, 1)
    assert out["groups"] == {"accessible": 1, "standard": 2}


def add_space(model, n, x, y, lib="無障礙停車位"):
    model.add_element(g(n), "Object", -1, {"libPart": {"name": lib}, "dimensions": {"x": x, "y": y, "z": 0}},
                      eid=f"P{n}")


def below_minimum(model, **kwargs):
    out = review.check_parking_spaces_impl(model, 1, story="B1F", **kwargs)
    return out, {s["id"]: s for s in out["below_minimum"]}


def test_parking_accessible_length_has_its_own_default(model):
    add_space(model, 40, 3.5, 5.5)                      # long enough for a standard space only
    add_space(model, 41, 6.0, 3.5)                      # exactly the accessible minimums, drawn sideways
    out, below = below_minimum(model)
    assert below["P40"]["required"] == {"width_m": 3.5, "length_m": 6.0}
    assert "P41" not in below and "P1" not in below     # P1: standard 2.5 x 5.5 stays enough
    assert out["rules"]["accessible_min_length_m"] == 6.0 and out["rules"]["min_length_m"] == 5.5
    assert "804.1" in out["rules"]["thresholds"]["accessible"]["length_source"]
    assert "第 60 條" in out["rules"]["thresholds"]["standard"]["length_source"]


def test_parking_standard_length_does_not_apply_to_accessible(model):
    add_space(model, 40, 3.5, 5.5)
    out, below = below_minimum(model, min_length_m=5.0)
    assert below["P40"]["required"]["length_m"] == 6.0
    assert out["rules"]["thresholds"]["standard"]["length_source"] == "given in this call"
    assert "804.1" in out["rules"]["thresholds"]["accessible"]["length_source"]


def test_parking_given_accessible_values_win(model):
    add_space(model, 40, 3.5, 5.5)
    out, below = below_minimum(model, accessible_min_length_m=5.5, accessible_min_width_m=3.3)
    assert "P40" not in below and "P3" not in below
    assert out["rules"]["thresholds"]["accessible"] == {
        "min_width_m": 3.3, "width_source": "given in this call",
        "min_length_m": 5.5, "length_source": "given in this call"}


@pytest.mark.parametrize("unmeasured", [None, float("nan"), float("inf")])
def test_parking_unmeasured_length_is_listed_apart(model, unmeasured):
    add_space(model, 40, 3.5, unmeasured)
    out, below = below_minimum(model)
    assert [s["id"] for s in out["size_unknown"]] == ["P40"] and "P40" not in below


@pytest.mark.parametrize("bad_height", [float("nan"), float("inf")])
def test_exterior_openings_non_finite_height_is_missing(model, bad_height):
    model.add_element(g(40), "Window", 0,
                      {"width": 2.0, "height": bad_height, "sillHeight": 0.9, "libPart": {"name": "窗"},
                       "ownerElementId": {"guid": g(1)}}, eid="W3")
    model.relations[g(40)] = {"openingRelations": {"fromRoom": {"guid": g(10)}}}
    out = review.get_exterior_openings_by_zone_impl(model, 1, "1F", band_below_top_m=0.8)
    lr = {z["number"]: z for z in out["zones"]}["101"]
    rows = {o["id"]: o for o in lr["openings"]}
    assert rows["W3"]["area_m2"] is None and rows["W3"]["band_area_m2"] is None
    assert any("W3: size missing" in w for w in lr["warnings"])
    assert not math.isnan(lr["opening_area_m2"]) and not math.isinf(lr["opening_area_m2"])
    assert lr["opening_area_m2"] == pytest.approx(3.0)
    assert lr["band_area_m2"] is None
