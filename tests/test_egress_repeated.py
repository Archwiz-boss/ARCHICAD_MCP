"""Repeated walking distance to two stairs in check_walking_distance, on plans that can be worked out by hand.

Cells are 0.25 m and separation_m is 2.0 m unless said otherwise. Expected values are the walk up to the fork plus
the 2.0 m that still counts after it, read along grid moves plus one cell diagonal (0.354 m)."""

import math
import random
from types import SimpleNamespace

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import egress, egress_repeat
from fake_archicad import FakeArchicad, g


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


class Plan:
    """Zones by name; walls by their two ends; doors on a wall at a point, related to the zones named."""

    def __init__(self):
        self.m = FakeArchicad()
        self.m.add_story(0, "1F", 0.0)
        self.zones, self.walls, self.n = {}, {}, 0

    def guid(self):
        self.n += 1
        return g(self.n)

    def zone(self, name, *box, holes=()):
        self.zones[name] = self.guid()
        self.m.add_element(self.zones[name], "Zone", 0, {"numberStr": "", "name": name, "polygonOutline": rect(*box),
                                                         "holes": [{"polygonOutline": rect(*h)} for h in holes]})

    def wall(self, x0, y0, x1, y1):
        guid = self.guid()
        self.walls[guid] = (x0, y0, x1, y1)
        self.m.add_element(guid, "Wall", 0, {"begCoordinate": {"x": x0, "y": y0},
                                             "endCoordinate": {"x": x1, "y": y1}, "begThickness": 0.2})
        return guid

    def door(self, eid, wall, offset, *zones, width=0.9):
        guid = self.guid()
        self.m.add_element(guid, "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wall},
                                             "width": width, "centerOffset": offset}, eid=eid)
        self.m.relations[guid] = {"openingRelations": {k: {"guid": self.zones[z]}
                                                       for k, z in zip(("fromRoom", "toRoom"), zones)}}
        return guid

    def run(self, **kw):
        return egress.check_walking_distance_impl(self.m, 1, "1F", repeated_distance=kw.pop("repeated_distance", True),
                                                  **kw)


def row(out, zone):
    return next(r for r in out["zones"] if r["zone"] == zone)


def repeated(out, zone):
    return row(out, zone)["repeated"]


def corridor_plan(west_stair="西梯間", east_stair="東梯間"):
    """A corridor 0 <= y <= 2 from x = -10 to 10 with a stair at each end, doors in the end walls."""
    p = Plan()
    p.zone("走廊", -10, 0, 10, 2)
    p.zone(west_stair, -13, 0, -10.2, 2)
    p.zone(east_stair, 10.2, 0, 13, 2)
    p.door("D-W", p.wall(-10.1, 0, -10.1, 2), 1.0, "走廊", west_stair)
    p.door("D-E", p.wall(10.1, 0, 10.1, 2), 1.0, "走廊", east_stair)
    return p


def room_between(p, name="房間", x=0.0):
    """A room 6 m wide on the north side of the corridor, its door in the middle."""
    p.zone(name, x - 3, 2.2, x + 3, 6)
    p.door(f"D-{name}", p.wall(x - 3, 2.1, x + 3, 2.1), 3.0, name, "走廊")
    return p


def dead_end_plan():
    """A room at the end of a 12 m dead-end corridor that meets the main corridor, stairs at both ends of the latter."""
    p = corridor_plan()
    p.zone("支廊", -1, 2, 1, 14)
    p.zone("房間", -2, 14.2, 2, 18)
    p.door("D-R", p.wall(-2, 14.1, 2, 14.1), 2.0, "房間", "支廊")
    return p


def test_long_dead_end_corridor_room_plus_corridor_to_the_fork():
    """Far corner (+-2, 18) to the door (0, 14.1) is about 4.4 m. The two shortest paths stay together down the dead
    end until about y = 3, where they head for the two inner corners at (+-1, 2): about 11 m. Then 2 m more count and
    the cell allowance is added: about 18 m."""
    out = dead_end_plan().run()
    r = repeated(out, "房間")
    assert r["status"] == "computed" and 17.5 < r["max_repeated_m"] < 19.5
    assert sorted(r["stairs"]) == ["東梯間", "西梯間"]
    assert r["start_point"]["y"] > 17.5 and abs(r["start_point"]["x"]) > 1.5
    # Both paths leave the dead end near the main corridor, one to each side, about 2 m from each other's way.
    xs = sorted(pt["x"] for pt in r["separates_at"])
    assert -3 < xs[0] < -0.5 and 0.5 < xs[1] < 3 and all(pt["y"] < 2 for pt in r["separates_at"])
    assert min(r["path_lengths_m"]) > r["max_repeated_m"] + 5
    assert repeated(out, "支廊")["max_repeated_m"] < r["max_repeated_m"]


def test_room_between_two_stairs_repeats_only_near_its_door():
    """From a corner (+-3, 6) to the door (0, 2.1) is about 5.2 m, into the corridor about 1 m, then 2 m count."""
    out = room_between(corridor_plan()).run()
    r = repeated(out, "房間")
    assert 6.0 < r["max_repeated_m"] < 10.0 and min(r["path_lengths_m"]) > 14
    assert all(abs(pt["x"]) < 4 for pt in r["separates_at"])
    # In the corridor the two ways part at once; near a stair door the short way itself adds to the 2 m.
    corridor = repeated(out, "走廊")
    assert corridor["status"] == "computed" and corridor["max_repeated_m"] < 4.5


def test_suite_through_another_room_adds_that_room():
    p = room_between(corridor_plan(), "臥室")
    p.zone("浴室", -3, 6.2, 3, 9)
    p.door("D-B", p.wall(-3, 6.1, 3, 6.1), 3.0, "浴室", "臥室")
    out = p.run()
    bath, bedroom = repeated(out, "浴室")["max_repeated_m"], repeated(out, "臥室")["max_repeated_m"]
    assert bedroom < 10.0 < bath and 2.5 < bath - bedroom < 5.0  # the bathroom and its door come on top


def test_room_with_two_doors_has_two_ways_out():
    one, two = corridor_plan(), corridor_plan()
    for p in (one, two):
        p.zone("大房", -6, 2.2, 6, 6)
    one.door("D-1", one.wall(-6, 2.1, 6, 2.1), 6.0, "大房", "走廊")
    wall = two.wall(-6, 2.1, 6, 2.1)
    two.door("D-1", wall, 0.8, "大房", "走廊")
    two.door("D-2", wall, 11.2, "大房", "走廊")
    single = repeated(one.run(), "大房")["max_repeated_m"]
    both = repeated(two.run(), "大房")["max_repeated_m"]
    assert single > 7.5 and both < single - 2.0


def test_one_stair_with_two_doors_is_one_stair():
    p = Plan()
    p.zone("走廊", -10, 0, 10, 2)
    p.zone("安全梯", 10.2, 0, 14, 2)
    wall = p.wall(10.1, 0, 10.1, 2)
    p.door("D-1", wall, 0.5, "走廊", "安全梯", width=0.7)
    p.door("D-2", wall, 1.5, "走廊", "安全梯", width=0.7)
    out = p.run(limit_m=50)
    r = repeated(out, "走廊")
    assert r["status"] == "one_stair" and "not a pass" in r["reason"]
    assert "max_repeated_m" not in r and "over_limit_by_m" not in r
    assert out["repeated_distance"]["status"] == "one_stair"
    assert out["repeated_distance"]["stairs"][0]["doors"] == ["D-1", "D-2"]
    assert row(out, "走廊")["max_walking_m"] is not None


def test_three_stairs_takes_the_pair_that_repeats_least_within_the_walking_limit():
    """A room near the west end: two stairs there (the end of the corridor and a door on the south wall beside it) share
    the whole corridor to the west; either of them and the east stair share only the way out of the room."""
    p = corridor_plan()
    room_between(p, x=-4.0)
    p.zone("南梯間", -10, -3, -8, -0.2)
    p.door("D-S", p.wall(-10, -0.1, -8, -0.1), 1.0, "走廊", "南梯間")
    out = p.run()
    r = repeated(out, "房間")
    assert "東梯間" in r["stairs"] and r["max_repeated_m"] < 11.0
    assert len(out["repeated_distance"]["stairs"]) == 3
    # With a walking limit the far stair is out of reach, so the two near stairs are all there is to choose from.
    limited = repeated(p.run(limit_m=13.0), "房間")
    assert sorted(limited["stairs"]) == ["南梯間", "西梯間"] and limited["max_repeated_m"] > r["max_repeated_m"] + 1
    assert limited["over_limit_by_m"] == pytest.approx(limited["max_repeated_m"] - 6.5, abs=0.011)
    # A limit that leaves fewer than two stairs: all stairs are compared and the long path is reported.
    short = repeated(p.run(limit_m=3.0), "房間")
    assert "東梯間" in short["stairs"] and short["longer_path_over_walking_limit_by_m"] > 0


def open_plan(same_side: bool):
    p = Plan()
    p.zone("大辦公室", -10, 0, 10, 10)
    p.zone("甲梯間", -13, 3, -10.2, 7) if not same_side else p.zone("甲梯間", 10.2, 0, 13, 3)
    p.zone("乙梯間", 10.2, 3, 13, 7) if not same_side else p.zone("乙梯間", 10.2, 7, 13, 10)
    west, east = p.wall(-10.1, 0, -10.1, 10), p.wall(10.1, 0, 10.1, 10)
    p.door("D-A", west if not same_side else east, 5.0 if not same_side else 1.5, "大辦公室", "甲梯間")
    p.door("D-B", east, 5.0 if not same_side else 8.5, "大辦公室", "乙梯間")
    return p


def test_open_space_with_stairs_on_opposite_sides_and_on_one_side():
    opposite = repeated(open_plan(False).run(), "大辦公室")
    assert 2.0 < opposite["max_repeated_m"] < 7.0
    # Stairs in the same direction: from the far side the ways run together for most of the room.
    same = repeated(open_plan(True).run(), "大辦公室")
    assert 10.0 < same["max_repeated_m"] < 20.0


def test_separation_m_counts_near_parallel_ways_and_never_reports_zero():
    p = room_between(corridor_plan())
    near = repeated(p.run(repeat_separation_m=0.25), "房間")["max_repeated_m"]
    usual = repeated(p.run(), "房間")["max_repeated_m"]
    wide = repeated(p.run(repeat_separation_m=4.0), "房間")["max_repeated_m"]
    assert 0 < near < usual < wide and usual - near == pytest.approx(1.75, abs=0.5)


def test_ways_that_part_and_come_together_again_count_both_times():
    """A core in a ring: from the west side one stair is nearer going south of the core and the other going north, and
    their doors on the east side are 1.2 m apart."""
    p = Plan()
    p.zone("環廊", 0, 0, 14, 8, holes=[(1.5, 1.5, 12, 6.5)])
    p.zone("起點", 0, 3.75, 1.5, 4.25)
    p.zone("南梯間", 14.2, 0, 17, 3.9)
    p.zone("北梯間", 14.2, 4.1, 17, 8)
    p.wall(14.2, 4, 17, 4)
    wall = p.wall(14.1, 0, 14.1, 8)
    p.door("D-S", wall, 3.4, "環廊", "南梯間")
    p.door("D-N", wall, 4.6, "環廊", "北梯間")
    r = repeated(p.run(exclude_zone_keywords=["環廊"]), "起點")
    # About 2 m and the cell allowance at the start, then what comes within 2 m again near the two doors, on top.
    assert r["rejoined_m"] > 0.5 and r["max_repeated_m"] - r["rejoined_m"] > 2.3
    assert r["max_repeated_m"] < 8.0 and min(r["path_lengths_m"]) > 14
    tight = repeated(p.run(exclude_zone_keywords=["環廊"], repeat_separation_m=0.5), "起點")
    assert tight["rejoined_m"] == 0 and tight["max_repeated_m"] < r["max_repeated_m"]


def test_two_stair_doors_side_by_side_never_separate():
    p = Plan()
    p.zone("走廊", 0, 0, 10, 2)
    p.zone("甲梯間", 10.2, 0, 13, 0.9)
    p.zone("乙梯間", 10.2, 1.1, 13, 2)
    p.wall(10.2, 1, 13, 1)
    wall = p.wall(10.1, 0, 10.1, 2)
    p.door("D-1", wall, 0.45, "走廊", "甲梯間", width=0.7)
    p.door("D-2", wall, 1.55, "走廊", "乙梯間", width=0.7)
    r = repeated(p.run(), "走廊")
    assert r["status"] == "no_separate_route" and "not a second route" in r["reason"]
    # Both ways are about 10 m and run side by side to the end, so one of them counts in full.
    assert min(r["path_lengths_m"]) - 0.3 < r["max_repeated_m"] <= max(r["path_lengths_m"])
    assert r["separates_at"] == [None, None]


def test_a_stair_next_to_the_start_is_not_called_the_same_way():
    """From beside one stair door the way to it lies wholly within 2 m of the start; the other way leads far off."""
    r = repeated(corridor_plan().run(), "走廊")
    assert r["status"] == "computed" and r["separates_at"].count(None) == 1 and min(r["path_lengths_m"]) < 2.5


def test_a_dead_end_that_reaches_only_one_stair_is_not_zero():
    """The second stair lies behind the first: every way to it goes through the first one."""
    p = Plan()
    p.zone("走廊", 0, 0, 10, 2)
    p.zone("甲梯間", 10.2, 0, 13, 2)
    p.zone("乙梯間", 13.2, 0, 16, 2)
    p.door("D-1", p.wall(10.1, 0, 10.1, 2), 1.0, "走廊", "甲梯間")
    p.door("D-2", p.wall(13.1, 0, 13.1, 2), 1.0, "甲梯間", "乙梯間")
    out = p.run(stair_groups=[{"name": "甲", "zones": ["甲梯間"]}, {"name": "乙", "zones": ["乙梯間"]}])
    r = repeated(out, "走廊")
    assert r["status"] == "one_stair" and "max_repeated_m" not in r


def test_a_zone_that_reaches_no_stair_has_no_length():
    p = corridor_plan()
    p.zone("儲藏", 20, 0, 22, 2)
    r = repeated(p.run(), "儲藏")
    assert r["status"] == "no_stair" and "max_repeated_m" not in r


def test_a_zone_partly_without_two_stairs_is_incomplete():
    """A partition without a door cuts the east end of a room off."""
    p = room_between(corridor_plan())
    p.wall(1.5, 2.2, 1.5, 6)
    r = repeated(p.run(), "房間")
    assert r["status"] == "incomplete" and "not a pass" in r["reason"]
    assert r["cells_without_two_stairs"] > 0 and r["point_without_two_stairs"]["x"] > 1.5
    assert r["max_repeated_m"] > 5


def exit_doors_only():
    """No stair zones: the two ends of the corridor are doors the user designates."""
    p = Plan()
    p.zone("走廊", -10, 0, 10, 2)
    p.door("D-W", p.wall(-10.1, 0, -10.1, 2), 1.0, "走廊")
    p.door("D-E", p.wall(10.1, 0, 10.1, 2), 1.0, "走廊")
    return p


def test_designated_exits_are_not_taken_for_two_stairs_until_grouped():
    p = exit_doors_only()
    out = p.run(exit_doors=["D-W", "D-E"], limit_m=50)
    r = repeated(out, "走廊")
    assert r["status"] == "undetermined" and "stair_groups" in r["reason"] and "max_repeated_m" not in r
    assert [e["id"] for e in out["repeated_distance"]["exits_not_identified_as_stair"]] == ["D-E", "D-W"]

    two = p.run(exit_doors=["D-W", "D-E"], stair_groups=[{"name": "A梯", "doors": ["D-W"]},
                                                          {"name": "B梯", "doors": ["D-E"]}])
    assert repeated(two, "走廊")["status"] == "computed" and repeated(two, "走廊")["stairs"] == ["A梯", "B梯"]

    same = p.run(exit_doors=["D-W", "D-E"], stair_groups=[{"name": "A梯", "doors": ["D-W", "D-E"]}])
    assert repeated(same, "走廊")["status"] == "one_stair"


def test_passages_are_grouped_by_their_index():
    p = Plan()
    p.zone("走廊", -10, 0, 10, 2)
    p.wall(-10.1, 0, -10.1, 2)
    p.wall(10.1, 0, 10.1, 2)
    ways = [{"x": x, "y": 1, "width_m": 1.0, "exit": True} for x in (-10.1, 10.1)]
    assert repeated(p.run(passages=ways), "走廊")["status"] == "undetermined"
    out = p.run(passages=ways, stair_groups=[{"name": "A", "passages": [0]}, {"name": "B", "passages": [1]}])
    assert repeated(out, "走廊")["status"] == "computed"
    assert [s["passages"] for s in out["repeated_distance"]["stairs"]] == [[0], [1]]


def test_an_extra_designated_exit_is_not_counted_as_a_second_stair():
    p = corridor_plan()
    p.zone("房間", -3, 2.2, 3, 6)
    p.door("D-R", p.wall(-3, 2.1, 3, 2.1), 3.0, "房間", "走廊")
    p.door("D-OUT", p.wall(-3, 6.1, 3, 6.1), 3.0, "房間")
    plain = repeated(room_between(corridor_plan()).run(), "房間")["max_repeated_m"]
    out = p.run(exit_doors=["D-OUT"])
    assert repeated(out, "房間")["max_repeated_m"] == pytest.approx(plain, abs=0.3)
    assert "too long" in out["repeated_distance"]["warning"]


def test_stair_zones_that_open_into_each_other_are_undetermined():
    """A lobby that also matches the stair keywords must not make one stair count twice."""
    p = Plan()
    p.zone("走廊", 0, 0, 10, 2)
    p.zone("梯間前室", 10.2, 0, 12, 2)
    p.zone("安全梯", 12.2, 0, 15, 2)
    p.door("D-1", p.wall(10.1, 0, 10.1, 2), 1.0, "走廊", "梯間前室")
    p.door("D-2", p.wall(12.1, 0, 12.1, 2), 1.0, "梯間前室", "安全梯")
    out = p.run()
    assert repeated(out, "走廊")["status"] == "undetermined"
    assert [s["identity"] for s in out["repeated_distance"]["stairs"]] == ["linked_stair_zones"]
    split = p.run(stair_groups=[{"name": "甲", "zones": ["梯間前室"]}, {"name": "乙", "zones": ["安全梯"]}])
    assert split["repeated_distance"]["status"] == "computed"


def test_limits_lengths_only_half_of_walking_or_given():
    p = dead_end_plan()
    none = p.run()
    assert none["repeated_distance"]["limit_m"] is None and "over_limit_by_m" not in repeated(none, "房間")
    half = p.run(limit_m=36.0)
    assert half["repeated_distance"]["limit_m"] == 18.0 and "第 95 條第 2 項" in half["repeated_distance"]["limit_basis"]
    r = repeated(half, "房間")
    assert r["over_limit_by_m"] == pytest.approx(r["max_repeated_m"] - 18.0, abs=0.011)
    own = p.run(limit_m=36.0, repeat_limit_m=30.0)
    assert own["repeated_distance"]["limit_m"] == 30.0 and "given" in own["repeated_distance"]["limit_basis"]
    assert "over_limit_by_m" not in repeated(own, "房間")
    assert "compliant" not in str(own).lower() and own["status"].startswith("pending")


def test_walking_results_do_not_change():
    p = dead_end_plan()
    plain = p.run(repeated_distance=False, limit_m=20)
    with_it = p.run(limit_m=20)
    assert "repeated_distance" not in plain and all("repeated" not in r for r in plain["zones"])
    assert plain["zones"] == [{k: v for k, v in r.items() if k != "repeated"} for r in with_it["zones"]]
    assert {k: v for k, v in with_it.items() if k not in ("zones", "repeated_distance")} == \
        {k: v for k, v in plain.items() if k != "zones"}


def test_result_does_not_depend_on_the_order_elements_are_read_in():
    for p in (dead_end_plan(), open_plan(True)):
        first = p.run()
        p.m.elements = dict(reversed(list(p.m.elements.items())))
        again = p.run()
        assert {r["zone"]: r["repeated"] for r in first["zones"]} == {r["zone"]: r["repeated"] for r in again["zones"]}


def test_a_floor_too_large_for_the_comparison_is_refused_only_with_it(monkeypatch):
    monkeypatch.setattr(egress, "MAX_REPEAT_CELLS", 100)
    with pytest.raises(ArchicadDataError, match="larger cell_m"):
        corridor_plan().run()
    assert corridor_plan().run(repeated_distance=False)["zones"]


@pytest.mark.parametrize("kw, message", [
    ({"repeated_distance": False, "repeat_limit_m": 10}, "set repeated_distance"),
    ({"repeated_distance": False, "stair_groups": []}, "set repeated_distance"),
    ({"repeat_limit_m": 0}, "greater than 0"),
    ({"repeat_separation_m": 0.1}, "at least cell_m"),
    ({"stair_groups": [{"name": "A", "zone": ["東梯間"]}]}, "takes name"),
    ({"stair_groups": [{"name": "A"}]}, "has no zones"),
    ({"stair_groups": [{"zones": ["走廊"]}]}, "not a stair zone"),
    ({"stair_groups": [{"doors": ["D-NONE"]}]}, "not a designated exit door"),
    ({"stair_groups": [{"passages": [0]}]}, "not the index"),
    ({"stair_groups": [{"zones": ["東梯間"]}, {"zones": ["東梯間"]}]}, "two groups"),
    ({"stair_groups": [{"zones": ["東梯間"]}, {"doors": ["D-E"]}]}, "another group"),
    ({"stair_groups": [{"name": "A", "zones": ["東梯間"]}, {"name": "A", "zones": ["西梯間"]}]}, "same name"),
])
def test_refusals(kw, message):
    with pytest.raises(ArchicadDataError, match=message):
        corridor_plan().run(**kw)


def test_ways_on_two_sides_of_a_wall_are_not_the_same_way():
    """Two 1.2 m corridors with a wall between them lead from one room to the two stairs: 1.4 m apart, never shared."""
    p = Plan()
    p.zone("房間", 0, 0, 3, 2.6)
    p.zone("南廊", 3.2, 0, 15, 1.2)
    p.zone("北廊", 3.2, 1.4, 15, 2.6)
    p.zone("南梯間", 15.2, 0, 18, 1.2)
    p.zone("北梯間", 15.2, 1.4, 18, 2.6)
    p.wall(3.2, 1.3, 18, 1.3)
    near, far = p.wall(3.1, 0, 3.1, 2.6), p.wall(15.1, 0, 15.1, 2.6)
    p.door("D-1", near, 0.6, "房間", "南廊")
    p.door("D-2", near, 2.0, "房間", "北廊")
    p.door("D-3", far, 0.6, "南廊", "南梯間")
    p.door("D-4", far, 2.0, "北廊", "北梯間")
    r = repeated(p.run(), "房間")
    assert r["status"] == "computed" and r["max_repeated_m"] < 6.0 and r["rejoined_m"] == 0
    assert min(r["path_lengths_m"]) > 15


def test_stair_zones_that_touch_with_no_wall_between_are_undetermined():
    p = Plan()
    p.zone("走廊", 0, 0, 10, 2)
    p.zone("安全梯", 10.2, 0, 13, 1)
    p.zone("梯間", 10.2, 1, 13, 2)
    wall = p.wall(10.1, 0, 10.1, 2)
    p.door("D-1", wall, 0.5, "走廊", "安全梯", width=0.7)
    p.door("D-2", wall, 1.5, "走廊", "梯間", width=0.7)
    out = p.run()
    assert repeated(out, "走廊")["status"] == "undetermined" and len(out["repeated_distance"]["stairs"]) == 1


def test_skipping_far_cells_finds_the_same_near_cells_as_comparing_all():
    rng = random.Random(95)
    owner = {(x, y): "z" for x in range(60) for y in range(60)}
    blocked = {((29, y), (30, y)) for y in range(40)} | {((30, y), (29, y)) for y in range(40)}
    grid = egress_repeat.Grid(0.25, 0, 0, owner, {}, blocked, {}, lambda node: [])

    def walk():
        x, y = rng.randrange(60), rng.randrange(60)
        cells = [(x, y)]
        dx, dy = rng.choice((-1, 0, 1)), rng.choice((-1, 1))
        for _ in range(80):
            if rng.random() < 0.15:
                dx, dy = rng.choice((-1, 0, 1)), rng.choice((-1, 0, 1))
            x, y = min(max(x + dx, 0), 59), min(max(y + dy, 0), 59)
            cells.append((x, y))
        return cells

    for reach in (1.0, 4.0, 8.0):
        pair = SimpleNamespace(s=SimpleNamespace(grid=grid, reach=reach))
        for _ in range(150):
            a, b = walk(), walk()
            expected = [any(math.dist(c, v) <= reach and grid.clear(c, v) for v in b) for c in a]
            assert egress_repeat._Pair._near(pair, a, b) == expected
