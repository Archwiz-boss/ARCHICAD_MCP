"""check_walking_distance: which zone names the stair keywords take for a stair. Offline tests."""

import pytest

from archicad_study_mcp.tools import egress
from fake_archicad import FakeArchicad, g


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


def corridor(east, west="安全梯"):
    """A corridor with a zone behind a door at each end."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    boxes = {"走廊": (-10, 0, 10, 2), west: (-13, 0, -10.2, 2), east: (10.2, 0, 13, 2)}
    for n, (name, box) in enumerate(boxes.items(), 1):
        m.add_element(g(n), "Zone", 0, {"numberStr": "", "name": name, "holes": [], "polygonOutline": rect(*box)})
    for n, (x, other) in enumerate(((-10.1, west), (10.1, east)), 1):
        m.add_element(g(10 + n), "Wall", 0, {"begCoordinate": {"x": x, "y": 0}, "endCoordinate": {"x": x, "y": 2},
                                             "begThickness": 0.2})
        m.add_element(g(20 + n), "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": g(10 + n)},
                                             "width": 0.9, "centerOffset": 1.0}, eid=f"D{n}")
        m.relations[g(20 + n)] = {"openingRelations": {"fromRoom": {"guid": g(1)}, "toRoom": {"guid": g(1 + n)}}}
    return m


def run(model, **kw):
    return egress.check_walking_distance_impl(model, 1, "1F", **kw)


@pytest.mark.parametrize("name", ["電梯間", "電梯廳", "升降機間", "昇降機梯廳", "Elevator hall", "LIFT LOBBY"])
def test_a_lift_is_not_a_stair_by_the_default_keywords(name):
    out = run(corridor(name), limit_m=50)
    assert out["stair_zones"] == ["安全梯"]
    assert next(r for r in out["zones"] if r["zone"] == "走廊")["max_walking_m"] > 15


@pytest.mark.parametrize("name", ["樓梯電梯間", "電梯樓梯", "安全梯及電梯", "Lift stair", "特別安全梯"])
def test_a_stair_named_together_with_a_lift_is_still_a_stair(name):
    assert sorted(run(corridor(name))["stair_zones"]) == sorted(["安全梯", name])


def test_the_zones_left_out_are_named_in_warnings():
    text = " ".join(run(corridor("電梯間"))["warnings"])
    assert "電梯間" in text and "stair_zone_keywords" in text and "stair_groups" in text
    assert "lift" not in " ".join(run(corridor("東梯間"))["warnings"])


def test_keywords_the_user_gives_are_matched_as_written():
    out = run(corridor("電梯間"), stair_zone_keywords=["梯間", "安全梯"])
    assert sorted(out["stair_zones"]) == ["安全梯", "電梯間"] and not out["warnings"]


def test_stair_groups_may_name_a_zone_left_out_for_being_a_lift():
    out = run(corridor("電梯間"), repeated_distance=True, stair_groups=[{"name": "B梯", "zones": ["電梯間"]}])
    assert sorted(out["stair_zones"]) == ["安全梯", "電梯間"] and not out["warnings"]
    assert sorted(s["name"] for s in out["repeated_distance"]["stairs"]) == ["B梯", "安全梯"]
    assert next(e for e in out["exits"] if e.get("zone") == "電梯間")["basis"] == "stair_groups"


def test_one_stair_and_a_lift_give_no_repeated_length():
    out = run(corridor("電梯間"), repeated_distance=True, limit_m=50)
    row = next(r for r in out["zones"] if r["zone"] == "走廊")
    assert row["repeated"]["status"] != "computed" and "least_repeated_pair" not in row["repeated"]
    assert "走廊" in out["repeated_distance"]["zones_lacking_a_second_stair"]
