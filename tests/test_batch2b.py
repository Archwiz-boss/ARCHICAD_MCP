import math

import pytest

from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import takeoff
from fake_archicad import FakeArchicad, g

COMP = g(9201)


def rect(x, y, w, h):
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


def test_polygon_rect_hole_and_arc():
    p = geo.polygon(rect(0, 0, 4, 3), holes=[{"polygonOutline": rect(1, 1, 1, 1)}])
    assert p["area_m2"] == pytest.approx(11) and p["perimeter_m"] == pytest.approx(18)
    # 2x2 square whose top edge (2->3, right-to-left) bulges outward as a half circle: arc on the right side
    sq = rect(0, 0, 2, 2)
    p = geo.polygon(sq, arcs=[{"begIndex": 2, "endIndex": 3, "arcAngle": math.pi}])
    assert p["area_m2"] == pytest.approx(4 + math.pi / 2)
    assert p["perimeter_m"] == pytest.approx(6 + math.pi)
    # same arc clockwise ring, closing point repeated
    cw = list(reversed(sq)) + [sq[-1]]
    a, per = geo.ring(cw, [{"begIndex": 0, "endIndex": 1, "arcAngle": -math.pi}])
    assert a == pytest.approx(4 + math.pi / 2) and per == pytest.approx(6 + math.pi)


def test_shared_area_is_exact():
    edges = lambda outline, **kw: geo.region_edges({"polygonOutline": outline, **kw})
    sq = edges(rect(0, 0, 4, 4))
    assert geo.shared_area(sq, edges(rect(4, 0, 2, 4))) == 0  # neighbours that only touch
    assert geo.shared_area(sq, edges(rect(3, 1, 4, 2))) == pytest.approx(2)
    assert geo.shared_area(sq, sq) == pytest.approx(16)
    diamond = [{"x": 4, "y": 2}, {"x": 6, "y": 4}, {"x": 4, "y": 6}, {"x": 2, "y": 4}]
    assert geo.shared_area(sq, edges(diamond)) == pytest.approx(2)
    ell = [{"x": 0, "y": 0}, {"x": 4, "y": 0}, {"x": 4, "y": 1}, {"x": 1, "y": 1}, {"x": 1, "y": 4}, {"x": 0, "y": 4}]
    assert geo.shared_area(edges(ell), edges(rect(0, 0, 3, 3))) == pytest.approx(5)
    # A zone that fills the hole of another one does not overlap it.
    ring = edges(rect(0, 0, 4, 4), holes=[{"polygonOutline": rect(1, 1, 2, 2)}])
    assert geo.shared_area(ring, edges(rect(1, 1, 2, 2))) == pytest.approx(0)
    assert geo.shared_area(ring, sq) == pytest.approx(12)
    # The top edge bulges outward as a half circle, or inward with the opposite angle.
    for sign in (1, -1):
        bulge = edges(rect(0, 0, 2, 2), polygonArcs=[{"begIndex": 2, "endIndex": 3, "arcAngle": sign * math.pi}])
        assert geo.shared_area(bulge, edges(rect(-1, -1, 5, 5))) == pytest.approx(4 + sign * math.pi / 2, abs=0.01)


def test_wall_length_straight_and_curved():
    assert geo.wall_length({"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 3, "y": 4}}) == 5
    semi = geo.wall_length({"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 2, "y": 0}, "arcAngle": math.pi})
    assert semi == pytest.approx(math.pi)


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_property(COMP, "牆", "複合結構")
    wall = lambda x1, y1, x2, y2, h=3.0: {"geometryType": "Straight", "begCoordinate": {"x": x1, "y": y1},
                                          "endCoordinate": {"x": x2, "y": y2}, "height": h, "begThickness": 0.1}
    m.add_element(g(1), "Wall", 0, wall(0, 0, 4, 0), {COMP: "TYPE A 輕隔間"}, eid="W1")
    m.add_element(g(2), "Wall", 0, wall(4, 0, 4, 3), {COMP: "RC 200"}, eid="W2")
    m.add_element(g(3), "Wall", 0, wall(0, 3, 4, 3, 2.8), {COMP: "TYPE B 輕隔間"}, eid="W3")
    m.add_element(g(4), "Wall", 0, wall(0, 0, 0, 3), {COMP: "TYPE A 輕隔間"}, eid="HW", hotlink=g(999))
    door = lambda owner, w, h, lib="單開門": {"width": w, "height": h, "libPart": {"name": lib},
                                            "ownerElementId": {"guid": owner}}
    m.add_element(g(20), "Door", 0, door(g(1), 0.9, 2.1), eid="D1")
    m.add_element(g(21), "Window", 0, door(g(3), 0.6, 0.6, "圓窗"), eid="RW")
    m.add_element(g(22), "Door", 0, door(g(2), 1.0, 2.1), eid="D2")      # on W2, which does not bound Z1
    m.add_element(g(30), "Zone", 0, {"name": "辦公室", "numberStr": "101", "polygonOutline": rect(0, 0, 4, 3),
                                     "height": 2.7})
    m.add_element(g(31), "Zone", 0, {"name": "機房", "numberStr": "102", "polygonOutline": rect(4, 0, 2, 3),
                                     "height": 3.0})
    part = lambda w, L: {"elementId": {"guid": w}, "begDistance": 0.0, "endDistance": L}
    m.relations.update({
        g(30): {"zoneRelations": {"elementsGroupedByType": [], "wallParts": [part(g(1), 4), part(g(3), 4)],
                                  "beamParts": [], "curtainWallSegmentParts": []}},
        g(31): {"zoneRelations": {"elementsGroupedByType": [], "wallParts": [part(g(2), 3)],
                                  "beamParts": [], "curtainWallSegmentParts": []}},
        g(20): {"openingRelations": {"fromRoom": {"guid": g(30)}}},
        g(21): {"openingRelations": {"fromRoom": {"guid": g(30)}}},
        g(22): {"openingRelations": {"fromRoom": {"guid": g(30)}, "toRoom": {"guid": g(31)}}},
    })
    return m


def test_zone_takeoff_boundary_rule_and_formulas(model):
    out = takeoff.get_zone_takeoff_impl(model, 1, "1F", exclude_zone_keywords=["機房"])
    assert [e["zone"] for e in out["excluded"]] == ["102 機房"]
    z = out["zones"][0]
    assert z["polygon_area_m2"] == pytest.approx(12) and z["perimeter_m"] == pytest.approx(14)
    assert z["boundary_wall_length_m"] == pytest.approx(8)
    assert {o["id"] for o in z["openings_on_boundary"]} == {"D1", "RW"}
    assert [o["id"] for o in z["openings_not_on_boundary"]] == ["D2"]
    assert z["baseboard_m"] == pytest.approx(14 - 0.9)
    rw = next(o for o in z["openings_on_boundary"] if o["id"] == "RW")
    assert rw["area_m2"] == pytest.approx(math.pi * 0.36 / 4)
    assert z["wall_finish_m2"] == pytest.approx(14 * 2.7 - 0.9 * 2.1 - math.pi * 0.36 / 4)
    assert z["volume_m3"] == pytest.approx(12 * 2.7)
    assert "not ceiling" in z["height_source"]
    assert z["extent_m"] == {"x_m": 4, "y_m": 3}


def test_wall_takeoff_filter_group_and_hosted(model):
    out = takeoff.get_wall_takeoff_impl(model, 1, "1F", filter_property="牆/複合結構", include_keywords=["TYPE"],
                                        group_property="牆/複合結構")
    ids = {w["id"]: w for w in out["walls"]}
    assert set(ids) == {"W1", "W3"}
    assert {s["reason"] for s in out["skipped"]} >= {"hotlinked"}
    assert ids["W1"]["net_area_m2"] == pytest.approx(12 - 0.9 * 2.1)
    assert ids["W3"]["opening_area_m2"] == pytest.approx(math.pi * 0.36 / 4)
    assert out["groups"]["TYPE A 輕隔間"]["walls"] == 1
    with pytest.raises(ArchicadDataError):
        takeoff.get_wall_takeoff_impl(model, 1, "1F", include_keywords=["TYPE"])
