"""Repeated walking distance to two stairs in check_walking_distance, on plans that can be worked out by hand.

Cells are 0.25 m and separation_m is 2.0 m unless said otherwise. Routes are straight where the line is free and turn
at corners; lengths and repeated lengths have one cell diagonal (0.354 m) added. Offline tests."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import egress, egress_repeat
from fake_archicad import FakeArchicad, g
from plane_reference import Room, random_case

MARGIN = 0.25 * math.sqrt(2)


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


def pair(out, zone, which="least_repeated_pair"):
    """The figures of one of the two pairs of stairs reported for a zone."""
    r = repeated(out, zone)
    found = r[which]
    return r["least_repeated_pair"] if found == {"same_as_least_repeated_pair": True} else found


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
    """The far corner cell (-1.875, 17.875) walks to the door jamb (-0.45, 14.2): 3.94 m, then straight to the corner of
    the dead end (1, 2): 12.29 m. The routes are 2 m apart there and part for the two stairs.
    3.94 + 12.29 + 0.354 = 16.58 m."""
    out = dead_end_plan().run()
    r = pair(out, "房間")
    assert r["status"] == "computed" and r["max_repeated_m"] == pytest.approx(16.58, abs=0.35)
    assert sorted(r["stairs"]) == ["東梯間", "西梯間"]
    assert r["start_point"]["y"] > 17.5 and abs(r["start_point"]["x"]) > 1.5
    # Both paths leave the dead end near the main corridor, one to each side.
    xs = sorted(pt["x"] for pt in r["separates_at"])
    assert -3 < xs[0] < -0.5 and 0.5 < xs[1] < 3 and all(pt["y"] <= 2.1 for pt in r["separates_at"])
    assert min(r["path_lengths_m"]) > r["max_repeated_m"] + 5
    assert pair(out, "支廊")["max_repeated_m"] < r["max_repeated_m"]


def test_room_between_two_stairs_repeats_only_near_its_door():
    """From a corner (+-3, 6) to the door (0, 2.1) is about 5 m, into the corridor about 1 m, then 2 m count."""
    out = room_between(corridor_plan()).run()
    r = pair(out, "房間")
    assert 6.0 < r["max_repeated_m"] < 9.0 and min(r["path_lengths_m"]) > 14
    assert all(abs(pt["x"]) < 4 for pt in r["separates_at"])
    # In the corridor the two ways part at once; near a stair door the short way itself adds to the 2 m.
    corridor = pair(out, "走廊")
    assert corridor["status"] == "computed" and corridor["max_repeated_m"] < 4.5


def test_suite_through_another_room_adds_that_room():
    p = room_between(corridor_plan(), "臥室")
    p.zone("浴室", -3, 6.2, 3, 9)
    p.door("D-B", p.wall(-3, 6.1, 3, 6.1), 3.0, "浴室", "臥室")
    out = p.run()
    bath, bedroom = pair(out, "浴室")["max_repeated_m"], pair(out, "臥室")["max_repeated_m"]
    assert bedroom < 8.0 < bath and 2.4 < bath - bedroom < 3.5  # the bathroom and its door come on top


def test_room_with_two_doors_has_two_ways_out():
    one, two = corridor_plan(), corridor_plan()
    for p in (one, two):
        p.zone("大房", -6, 2.2, 6, 6)
    one.door("D-1", one.wall(-6, 2.1, 6, 2.1), 6.0, "大房", "走廊")
    wall = two.wall(-6, 2.1, 6, 2.1)
    two.door("D-1", wall, 0.8, "大房", "走廊")
    two.door("D-2", wall, 11.2, "大房", "走廊")
    single = pair(one.run(), "大房")["max_repeated_m"]
    both = pair(two.run(), "大房")["max_repeated_m"]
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
    assert r["points_with_one_stair"] == r["sample_points"] and "least_repeated_pair" not in r
    assert "max_repeated_m" not in str(r)
    assert out["repeated_distance"]["status"] == "one_stair"
    assert out["repeated_distance"]["stairs"][0]["doors"] == ["D-1", "D-2"]
    assert row(out, "走廊")["max_walking_m"] is not None


def three_stairs():
    """A room near the west end: two stairs there, the end of the corridor and a door on the south wall beside it, share
    the whole corridor to the west; either of them and the east stair share only the way out of the room."""
    p = corridor_plan()
    room_between(p, x=-4.0)
    p.zone("南梯間", -10, -3, -8, -0.2)
    p.door("D-S", p.wall(-10, -0.1, -8, -0.1), 1.0, "走廊", "南梯間")
    return p


def test_three_stairs_reports_the_least_repeated_and_the_nearest_pair():
    """By hand, from the start point (-1.125, 5.875). The room wall fills 2.0 <= y <= 2.2, its door -4.45 <= x <= -3.55.
    Both west routes turn once, at the corner (-4.45, 2.0): 5.11 m. The east route turns at (-3.55, 2.2) and
    (-3.55, 2.0): 4.61 m.
    Least repeating pair (east and west): the west route is 2 m from the east jamb 1.10 m past its corner:
    5.11 + 1.10 = 6.21 m.
    Two nearest stairs (west end and south): the west leg ends at (-10.1, 1.45), the south leg at (-8.55, -0.1) on the
    wall line. The west leg is 2 m from the whole south route 5.35 m past the corner: 5.11 + 5.35 = 10.46 m.
    The tool adds one cell diagonal and must not fall below these."""
    out = three_stairs().run()
    least, nearest = pair(out, "房間"), pair(out, "房間", "nearest_pair")
    assert "東梯間" in least["stairs"] and 6.21 <= least["max_repeated_m"] <= 6.21 + MARGIN + 0.05
    assert sorted(nearest["stairs"]) == ["南梯間", "西梯間"]
    assert 10.46 <= nearest["max_repeated_m"] <= 10.46 + MARGIN + 0.05
    assert nearest["path_lengths_m"] == pytest.approx([10.1, 11.25], abs=0.5) and max(least["path_lengths_m"]) > 18
    assert len(out["repeated_distance"]["stairs"]) == 3
    # With a walking limit the far stair is out of reach: the two near stairs are both readings.
    limited = repeated(three_stairs().run(limit_m=13.0), "房間")
    assert sorted(limited["least_repeated_pair"]["stairs"]) == ["南梯間", "西梯間"]
    assert limited["nearest_pair"] == {"same_as_least_repeated_pair": True}
    assert limited["least_repeated_pair"]["over_limit_by_m"] == pytest.approx(
        limited["least_repeated_pair"]["max_repeated_m"] - 6.5, abs=0.011)


def open_plan(same_side: bool):
    p = Plan()
    p.zone("大辦公室", -10, 0, 10, 10)
    p.zone("甲梯間", -13, 3, -10.2, 7) if not same_side else p.zone("甲梯間", 10.2, 0, 13, 3)
    p.zone("乙梯間", 10.2, 3, 13, 7) if not same_side else p.zone("乙梯間", 10.2, 7, 13, 10)
    west, east = p.wall(-10.1, 0, -10.1, 10), p.wall(10.1, 0, 10.1, 10)
    p.door("D-A", west if not same_side else east, 5.0 if not same_side else 1.5, "大辦公室", "甲梯間")
    p.door("D-B", east, 5.0 if not same_side else 8.5, "大辦公室", "乙梯間")
    return p


def test_open_room_with_both_stair_doors_on_one_wall_matches_the_straight_lines():
    """20 x 10 m, two stair doors 7 m apart in the east wall (openings y 1.05 to 1.95 and 8.05 to 8.95, x = 10.1).
    A person walks straight to the nearest point of each door, so two routes leave the start at an angle a and are
    2 m apart after 2 / sin(a) m. The angle is smallest on the far wall level with the inner edge of a door:
    from (-10, 1.95), a = atan(6.1 / 20.1) = 16.89 degrees and 2 / sin(a) = 6.89 m.
    From the cell centres the worst is (-9.875, 2.125): a = atan(5.925 / 19.975) + atan(0.175 / 19.975) = 17.02
    degrees, 6.83 m, plus 0.354 m = 7.19 m. Allowed error: not under 6.89 m and at most 0.4 m over it.
    The grid paths used before reported 19.3 m here."""
    out = open_plan(True).run()
    r = pair(out, "大辦公室")
    assert 6.89 <= r["max_repeated_m"] <= 7.29
    assert r["max_repeated_m"] == pytest.approx(7.19, abs=0.02) and r["rejoined_m"] == 0
    assert r["start_point"]["x"] < -9.5 and r["path_lengths_m"] == pytest.approx([21.19, 20.33], abs=0.05)
    opposite = pair(open_plan(False).run(), "大辦公室")
    assert 2.0 < opposite["max_repeated_m"] < 2.6  # straight opposite ways are 2 m apart after about 2 m


def moved(p, degrees, dx, dy):
    """The same plan turned about the origin and then shifted."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))

    def at(q):
        return {**q, "x": q["x"] * c - q["y"] * s + dx, "y": q["x"] * s + q["y"] * c + dy}

    for element in p.m.elements.values():
        d = element["details"]
        for key in ("begCoordinate", "endCoordinate"):
            if key in d:
                d[key] = at(d[key])
        if "polygonOutline" in d:
            d["polygonOutline"] = [at(q) for q in d["polygonOutline"]]
    return p


@pytest.mark.parametrize("degrees, dx, dy", [(0, 123.4, -56.7), (0, 0.11, 0.07), (45, 0, 0), (30, 5.3, 2.1),
                                             (17, 0, 0), (90, 0, 0)])
def test_the_open_room_turned_or_shifted_stays_within_the_margin(degrees, dx, dy):
    r = pair(moved(open_plan(True), degrees, dx, dy).run(), "大辦公室")
    assert r["max_repeated_m"] == pytest.approx(7.19, abs=MARGIN)


def test_separation_m_counts_near_parallel_ways_and_is_reported_with_its_source():
    p = room_between(corridor_plan())
    near = pair(p.run(repeat_separation_m=0.25), "房間")["max_repeated_m"]
    usual = pair(p.run(), "房間")["max_repeated_m"]
    wide = pair(p.run(repeat_separation_m=4.0), "房間")["max_repeated_m"]
    assert 0 < near < usual - 1 and usual < wide - 1
    default = open_plan(True).run()["repeated_distance"]
    assert default["separation_m"] == 2.0 and "專案預設" in default["separation_basis"]
    assert "條文沒有規定" in default["separation_basis"]


def test_separation_m_of_1_2_changes_the_result_and_is_reported():
    """The open room above with 1.2 m: 1.2 / sin(17.02 degrees) + 0.354 = 4.45 m."""
    out = open_plan(True).run(repeat_separation_m=1.2)
    assert out["repeated_distance"]["separation_m"] == 1.2
    assert "使用者指定" in out["repeated_distance"]["separation_basis"]
    assert pair(out, "大辦公室")["max_repeated_m"] == pytest.approx(4.45, abs=0.1)


def walled_hall(wall, doors):
    """A start zone west of a 14 x 6 m hall, two stairs east of it and a thin wall along the middle of the hall."""
    p = Plan()
    p.zone("大廳", 0, 0, 14, 6)
    p.zone("起點", -3, 2.75, -0.2, 3.25)
    p.door("D-0", p.wall(-0.1, 0, -0.1, 6), 3.0, "起點", "大廳")
    p.zone("甲梯間", 14.2, 0, 17, 2.9)
    p.zone("乙梯間", 14.2, 3.1, 17, 6)
    p.wall(14.2, 3, 17, 3)
    east = p.wall(14.1, 0, 14.1, 6)
    p.door("D-A", east, doors[0], "大廳", "甲梯間")
    p.door("D-B", east, doors[1], "大廳", "乙梯間")
    if wall:
        p.wall(wall[0], 3, wall[1], 3)
    return p


def test_ways_on_both_sides_of_a_short_wall_in_an_open_room_are_not_repeated_there():
    """Doors near the two corners, a wall from x = 1 to 11: the routes go round its west end to either side. Without
    the wall they stay within 2 m until far into the room."""
    open_hall = pair(walled_hall(None, (0.6, 5.4)).run(), "起點")
    r = pair(walled_hall((1, 11), (0.6, 5.4)).run(), "起點")
    assert r["max_repeated_m"] < open_hall["max_repeated_m"] - 2.5 and r["rejoined_m"] == 0
    a, b = r["separates_at"]
    assert max(a["x"], b["x"]) < 3.5 and min(a["y"], b["y"]) < 3 < max(a["y"], b["y"])


def test_ways_that_part_and_come_together_again_count_both_stretches():
    """A 4 m wall stands across the hall at x = 7, so the routes go round its two ends and close in again on two doors
    1 m apart. With separation_m 3, from (-2.875, 2.875) the route to the upper stair is
    (-2.875, 2.875) - door jambs (-0.2, 3.45), (0, 3.45) - wall end (7, 5) - door edge (14.1, 3.95), 17.28 m, and the
    other one is its mirror image below. The legs behind the start door are 3 m apart up to x = 4.9: 7.96 m. Behind
    the wall they are 4 m apart at its ends and 1.9 m at the doors, 3 m apart again from x = 10.7: 3.87 m.
    7.96 + 3.87 + 0.354 = 12.18 m."""
    p = walled_hall(None, (2.5, 3.5))
    p.wall(7, 1, 7, 5)
    r = pair(p.run(repeat_separation_m=3.0), "起點")
    assert r["rejoined_m"] == pytest.approx(3.87, abs=0.1)
    assert r["max_repeated_m"] == pytest.approx(12.18, abs=0.1)
    assert r["max_repeated_m"] - r["rejoined_m"] == pytest.approx(7.96 + MARGIN, abs=0.1)
    assert max(pt["x"] for pt in r["separates_at"]) == pytest.approx(4.9, abs=0.2)
    assert r["path_lengths_m"] == pytest.approx([17.28 + MARGIN] * 2, abs=0.1)


def test_a_second_stair_beyond_the_walking_limit_is_not_one_of_the_two():
    """Corridor cells at x = -9.875 ... 9.875, 8 rows. The far stair door is at x = +-10.1, so with 15 m of walking
    both stairs are within reach where |x| + 10.1 + 0.354 <= 15, |x| <= 4.546: 36 columns, 288 points. The other 44
    columns, 352 points, have one stair. The farthest second stair is from a corner cell: 20.33 m, 5.33 m over."""
    out = corridor_plan().run(limit_m=15.0)
    r = repeated(out, "走廊")
    assert (r["sample_points"], r["points_with_two_stairs"], r["points_with_one_stair"]) == (640, 288, 352)
    assert r["status"] == "incomplete" and "352 have only one stair" in r["reason"]
    far = r["one_stair_points"]["second_over_limit"]
    assert far["points"] == 352 and {far["nearest_stair"], far["second_stair"]} == {"西梯間", "東梯間"}
    assert far["second_walking_m"] == pytest.approx(20.33, abs=0.02)
    assert far["second_over_limit_by_m"] == pytest.approx(5.33, abs=0.02)
    assert out["repeated_distance"]["zones_lacking_a_second_stair"] == ["走廊"]
    assert max(r["least_repeated_pair"]["path_lengths_m"]) <= 15.0


def test_a_room_where_no_point_has_two_stairs_in_reach_gets_no_length_at_all():
    out = room_between(corridor_plan(), x=-6.0).run(limit_m=15.0)
    r = repeated(out, "房間")
    assert r["status"] == "one_stair" and "not a pass" in r["reason"]
    assert "least_repeated_pair" not in r and "nearest_pair" not in r and "max_repeated_m" not in str(r)
    assert r["one_stair_points"]["second_over_limit"]["second_stair"] == "東梯間"
    assert "房間" in out["repeated_distance"]["zones_lacking_a_second_stair"]
    # With no stair in reach the points are counted apart from those with one.
    none = repeated(room_between(corridor_plan(), x=-6.0).run(limit_m=3.0), "房間")
    assert none["status"] == "no_stair" and none["points_with_one_stair"] == 0
    assert none["points_with_no_stair"] == none["sample_points"] == none["no_stair_points"]["all_over_limit"]["points"]


def test_a_second_stair_exactly_at_the_walking_limit_is_within_it():
    """From the cell (-4.375, 1.125) the east door (x = 10.1) is straight ahead: 14.475 m + 0.354 m. With that as the
    limit the cells level with the door openings (4 rows) of the outer two columns are still within: 34 full columns
    of 8 and 2 columns of 4 = 280 points; 1 mm less and they are not: 272."""
    exact = 14.475 + MARGIN
    assert repeated(corridor_plan().run(limit_m=exact), "走廊")["points_with_two_stairs"] == 280
    assert repeated(corridor_plan().run(limit_m=exact - 0.001), "走廊")["points_with_two_stairs"] == 272


def test_without_a_walking_limit_the_result_says_the_second_stair_was_not_checked():
    out = corridor_plan().run()
    assert "沒有給上限，未檢查第二座是否在距離內" in out["repeated_distance"]["walking_limit_check"]
    assert repeated(out, "走廊")["points_with_two_stairs"] == 640
    assert "沒有給上限" not in corridor_plan().run(limit_m=15.0)["repeated_distance"]["walking_limit_check"]


@pytest.mark.parametrize("seed", [*range(24), 35, 95, 324, 574])
def test_never_shorter_than_an_independent_answer_on_small_random_rooms(seed):
    """plane_reference works in the continuous plane. The tool may be longer, mainly where two ways round a wall are
    almost equally long and it takes the one that repeats more; never shorter."""
    width, height, walls, centres = random_case(seed)
    p = Plan()
    p.zone("房間", 0, 0, width, height)
    between = sum(centres) / 2
    p.zone("甲梯間", width + 0.2, 0, width + 3, between - 0.1)
    p.zone("乙梯間", width + 0.2, between + 0.1, width + 3, height)
    p.wall(width + 0.2, between, width + 3, between)
    east = p.wall(width + 0.1, 0, width + 0.1, height)
    p.door("D-A", east, centres[0], "房間", "甲梯間")
    p.door("D-B", east, centres[1], "房間", "乙梯間")
    for a, b in walls:
        p.wall(*a, *b)
    found = pair(p.run(), "房間")
    room = Room(width, height, walls, [(width + 0.1, c - 0.45, c + 0.45) for c in centres])
    reference = room.repeated([((i + 0.5) / 4, (j + 0.5) / 4) for i in range(4 * width) for j in range(4 * height)])
    assert reference <= found["max_repeated_m"] <= reference + 2.5


@pytest.mark.parametrize("plan", [dead_end_plan, three_stairs, lambda: open_plan(True),
                                  lambda: walled_hall((3, 11), (2.4, 3.6))])
def test_screening_the_start_points_finds_the_same_worst_as_working_out_every_one(plan, monkeypatch):
    screened = plan().run()
    monkeypatch.setattr(egress_repeat._Solver, "bound", lambda self, cell, pairs, pick: math.inf)
    every = plan().run()
    assert [r["repeated"] for r in screened["zones"]] == [r["repeated"] for r in every["zones"]]
