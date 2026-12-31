"""Repeated walking distance to two stairs in check_walking_distance, on plans that can be worked out by hand.

Cells are 0.25 m and separation_m is 2.0 m unless said otherwise. Routes are straight where the line is free and turn
at corners; lengths and repeated lengths have one cell diagonal (0.354 m) added. Offline tests."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import egress, egress_repeat, egress_routes, egress_space
from fake_archicad import FakeArchicad, g
from plane_reference import Room, corridor_case, corridor_room, random_case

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
    Two nearest stairs (west end and south): the west leg ends at (-10.1, 1.45), the south leg turns again at the jamb
    (-8.55, 0.0) on the face of the corridor and ends at (-8.55, -0.1). The west leg is 2 m from that jamb 5.49 m past
    the first corner: 5.11 + 5.49 = 10.60 m from this start; the worst start gives 10.58 m.
    The tool adds one cell diagonal and must not fall below these."""
    out = three_stairs().run()
    least, nearest = pair(out, "房間"), pair(out, "房間", "nearest_pair")
    assert "東梯間" in least["stairs"] and 6.21 <= least["max_repeated_m"] <= 6.21 + MARGIN + 0.05
    assert sorted(nearest["stairs"]) == ["南梯間", "西梯間"]
    assert 10.58 <= nearest["max_repeated_m"] <= 10.58 + MARGIN + 0.05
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
    A person walks straight to the nearest jamb of each door on the room face (x = 10.0), so two routes leave the start
    at an angle a and are 2 m apart after 2 / sin(a) m. The angle is smallest on the far wall level with the inner edge
    of a door. From the cell centres the worst is (-9.875, 2.125):
    a = atan(5.925 / 19.875) + atan(0.175 / 19.875) = 17.10 degrees, 6.80 m, plus 0.354 m = 7.15 m.
    The grid paths used before reported 19.3 m here."""
    out = open_plan(True).run()
    r = pair(out, "大辦公室")
    assert r["max_repeated_m"] == pytest.approx(7.15, abs=0.02) and r["rejoined_m"] == 0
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
    assert r["max_repeated_m"] == pytest.approx(7.15, abs=MARGIN)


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
    """The open room above with 1.2 m: 1.2 / sin(17.10 degrees) + 0.354 = 4.43 m."""
    out = open_plan(True).run(repeat_separation_m=1.2)
    assert out["repeated_distance"]["separation_m"] == 1.2
    assert "使用者指定" in out["repeated_distance"]["separation_basis"]
    assert pair(out, "大辦公室")["max_repeated_m"] == pytest.approx(4.43, abs=0.02)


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
    (-2.875, 2.875) - corner of the start zone (-0.2, 3.25) - wall end (7, 5) - jamb (14.0, 3.95) - door, 17.28 m, and
    the other one is its mirror image below. The two legs behind the start corner part at 13.66 degrees either side, so
    a point on one is 3 m from the other where they are 3 / cos(13.66) = 3.09 m apart in y, at x = 5.12:
    2.70 + 5.48 = 8.18 m. Behind the wall they are 4 m apart at its ends and 1.9 m at the doors, and come within 3 m
    again for the last 3.92 m (from an independent solver in the continuous plane: 12.11 m in all).
    8.18 + 3.92 + 0.354 = 12.45 m."""
    p = walled_hall(None, (2.5, 3.5))
    p.wall(7, 1, 7, 5)
    r = pair(p.run(repeat_separation_m=3.0), "起點")
    assert r["rejoined_m"] == pytest.approx(3.92, abs=0.05)
    assert r["max_repeated_m"] == pytest.approx(12.45, abs=0.05)
    assert r["max_repeated_m"] - r["rejoined_m"] == pytest.approx(8.18 + MARGIN, abs=0.05)
    assert max(pt["x"] for pt in r["separates_at"]) == pytest.approx(5.12, abs=0.1)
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
    plan, room, starts = random_room(seed)
    found = pair(plan.run(), "房間")
    reference = room.repeated(starts)
    assert reference <= found["max_repeated_m"] <= reference + 2.5


def random_room(seed):
    """The plan of random_case, the same room for plane_reference and the start points both use."""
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
    room = Room(width, height, walls, [(width + 0.1, c - 0.45, c + 0.45) for c in centres])
    return p, room, [((i + 0.5) / 4, (j + 0.5) / 4) for i in range(4 * width) for j in range(4 * height)]


@pytest.mark.parametrize("plan", [dead_end_plan, three_stairs, lambda: open_plan(True),
                                  lambda: walled_hall((3, 11), (2.4, 3.6))])
def test_screening_the_start_points_finds_the_same_worst_as_working_out_every_one(plan, monkeypatch):
    screened = plan().run(cell_m=0.5)
    bound = egress_repeat._Solver.bound

    def every_one(self, cell, pairs, pick, rough=False):
        # What lets a start be skipped must never be below what working it out gives.
        if rough:
            assert bound(self, cell, pairs, pick, True) >= bound(self, cell, pairs, pick) - 1e-9
        else:
            assert bound(self, cell, pairs, pick) >= self.value(cell, pairs, pick)["repeated"] - 1e-9
        return math.inf

    monkeypatch.setattr(egress_repeat._Solver, "bound", every_one)
    every = plan().run(cell_m=0.5)
    assert [r["repeated"] for r in screened["zones"]] == [r["repeated"] for r in every["zones"]]


def test_ways_round_a_core_part_and_come_together_again():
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
    r = pair(p.run(exclude_zone_keywords=["環廊"], repeat_separation_m=2.5), "起點")
    # About 2.5 m and the cell allowance at the start, then what comes within 2.5 m again near the doors, on top.
    assert r["rejoined_m"] > 0.5 and r["max_repeated_m"] - r["rejoined_m"] > 2.3
    assert r["max_repeated_m"] < 8.0 and min(r["path_lengths_m"]) > 14
    tight = pair(p.run(exclude_zone_keywords=["環廊"], repeat_separation_m=0.5), "起點")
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
    r = pair(p.run(), "走廊")
    assert r["status"] == "no_separate_route" and "not a second route" in r["reason"]
    # Both ways are about 10 m and run side by side to the end, so one of them counts in full.
    assert min(r["path_lengths_m"]) - 0.3 < r["max_repeated_m"] <= max(r["path_lengths_m"])
    assert r["separates_at"] == [None, None]


def test_a_stair_next_to_the_start_is_not_called_the_same_way():
    """From beside one stair door the way to it lies wholly within 2 m of the start; the other way leads far off."""
    r = pair(corridor_plan().run(), "走廊")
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
    assert r["status"] == "one_stair" and "least_repeated_pair" not in r and "max_repeated_m" not in str(r)


def test_a_zone_that_reaches_no_stair_has_no_length():
    p = corridor_plan()
    p.zone("儲藏", 20, 0, 22, 2)
    r = repeated(p.run(), "儲藏")
    assert r["status"] == "no_stair" and "least_repeated_pair" not in r and "max_repeated_m" not in str(r)


def test_a_zone_partly_without_two_stairs_is_incomplete():
    """A partition without a door cuts the east end of a room off."""
    p = room_between(corridor_plan())
    p.wall(1.5, 2.2, 1.5, 6)
    r = repeated(p.run(), "房間")
    assert r["status"] == "incomplete" and "not a pass" in r["reason"]
    assert r["points_with_no_stair"] > 0 and r["no_stair_points"]["no_path"]["at"]["x"] > 1.5
    assert r["least_repeated_pair"]["max_repeated_m"] > 5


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
    assert r["status"] == "undetermined" and "stair_groups" in r["reason"] and "max_repeated_m" not in str(r)
    assert out["repeated_distance"]["status"] == "undetermined"
    assert [e["id"] for e in out["repeated_distance"]["exits_not_identified_as_stair"]] == ["D-E", "D-W"]

    two = p.run(exit_doors=["D-W", "D-E"], stair_groups=[{"name": "A梯", "doors": ["D-W"]},
                                                          {"name": "B梯", "doors": ["D-E"]}])
    assert repeated(two, "走廊")["status"] == "computed" and pair(two, "走廊")["stairs"] == ["A梯", "B梯"]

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
    assert repeated(out, "走廊")["status"] == "computed" and pair(out, "走廊")["stairs"] == ["A", "B"]
    assert [s["passages"] for s in out["repeated_distance"]["stairs"]] == [[0], [1]]


def test_an_extra_designated_exit_is_not_counted_as_a_second_stair():
    p = corridor_plan()
    p.zone("房間", -3, 2.2, 3, 6)
    p.door("D-R", p.wall(-3, 2.1, 3, 2.1), 3.0, "房間", "走廊")
    p.door("D-OUT", p.wall(-3, 6.1, 3, 6.1), 3.0, "房間")
    plain = pair(room_between(corridor_plan()).run(), "房間")["max_repeated_m"]
    out = p.run(exit_doors=["D-OUT"])
    assert pair(out, "房間")["max_repeated_m"] == pytest.approx(plain, abs=0.3)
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
    assert [s["name"] for s in split["repeated_distance"]["stairs"]] == ["甲", "乙"]
    # Two stairs then, but the second is only reached through the first: nothing to compare.
    assert split["repeated_distance"]["status"] == repeated(split, "走廊")["status"] == "one_stair"


@pytest.mark.parametrize("option", [False, True])
def test_a_stair_keyword_may_read_stair_groups(option):
    out = corridor_plan("stair_groups", "Stair B").run(stair_zone_keywords=["stair_groups", "stair"],
                                                       repeated_distance=option)
    found = {e["zone"]: e for e in out["exits"] if e["kind"] == "stair_zone"}
    assert {k: found["stair_groups"][k] for k in ("basis", "matched_keyword", "auto_detected")} == {
        "basis": "stair_zone_keywords", "matched_keyword": "stair_groups", "auto_detected": False}


def test_the_story_is_not_computed_when_no_zone_has_two_stairs():
    out = room_between(corridor_plan(), x=-6.0).run(limit_m=0.5)  # no sample point is that near a stair
    assert out["repeated_distance"]["status"] == "no_stair" and "not a pass" in out["repeated_distance"]["reason"]
    one = corridor_plan().run(limit_m=10.0)  # no point of the corridor reaches both ends within 10 m
    assert repeated(one, "走廊")["status"] == "one_stair"
    assert one["repeated_distance"]["status"] == "one_stair" and "not a pass" in one["repeated_distance"]["reason"]


def test_a_zone_smaller_than_a_cell_is_listed_as_lacking_a_second_stair():
    p = corridor_plan()
    p.zone("管道間", 0.3, 2.3, 0.35, 2.35)
    out = p.run()
    assert repeated(out, "管道間")["status"] == "undetermined" and repeated(out, "管道間")["sample_points"] == 0
    assert out["repeated_distance"]["zones_lacking_a_second_stair"] == ["管道間"]
    assert out["repeated_distance"]["status"] == "incomplete"


@pytest.mark.parametrize("leave_out", [["走廊"], ["走廊", "儲藏"]])
def test_the_story_is_undetermined_when_every_zone_is_left_out(leave_out):
    p = corridor_plan()
    if len(leave_out) > 1:
        p.zone("儲藏", 20, 0, 22, 2)
    out = p.run(exclude_zone_keywords=leave_out)
    whole = out["repeated_distance"]
    assert out["zones"] == [] and whole["status"] == "undetermined" and "No zone was checked" in whole["reason"]


def test_the_story_has_no_stair_where_the_room_cannot_reach_the_only_one():
    p = Plan()
    p.zone("房間", 0, 0, 2, 2)
    p.zone("梯間", 5, 0, 7, 2)
    out = p.run()
    assert repeated(out, "房間")["status"] == out["repeated_distance"]["status"] == "no_stair"
    # With a corridor beside the stair the zones differ: the story is not better than its worst zone.
    p.zone("走廊", 5, 2.2, 7, 4)
    p.door("D-1", p.wall(5, 2.1, 7, 2.1), 1.0, "走廊", "梯間")
    out = p.run()
    assert {r["zone"]: r["repeated"]["status"] for r in out["zones"]} == {"房間": "no_stair", "走廊": "one_stair"}
    assert out["repeated_distance"]["status"] == "no_stair"
    assert "At least one zone" in out["repeated_distance"]["reason"]


def test_the_story_is_incomplete_when_one_zone_is():
    p = corridor_plan()
    p.zone("儲藏", 20, 0, 22, 2)
    out = p.run()
    assert repeated(out, "走廊")["status"] == "computed" and repeated(out, "儲藏")["status"] == "no_stair"
    whole = out["repeated_distance"]
    assert whole["status"] == "incomplete" and "Not a pass" in whole["reason"]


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


def test_limits_lengths_only_half_of_walking_or_given():
    p = dead_end_plan()
    none = p.run()
    assert none["repeated_distance"]["limit_m"] is None and "over_limit_by_m" not in pair(none, "房間")
    half = p.run(limit_m=36.0)
    assert half["repeated_distance"]["limit_m"] == 18.0 and "第 95 條第 2 項" in half["repeated_distance"]["limit_basis"]
    own = p.run(limit_m=36.0, repeat_limit_m=10.0)
    assert own["repeated_distance"]["limit_m"] == 10.0 and "given" in own["repeated_distance"]["limit_basis"]
    r = pair(own, "房間")
    assert r["over_limit_by_m"] == pytest.approx(r["max_repeated_m"] - 10.0, abs=0.011)
    loose = p.run(limit_m=36.0, repeat_limit_m=30.0)
    assert "over_limit_by_m" not in pair(loose, "房間")
    assert "compliant" not in str(loose).lower() and loose["status"].startswith("pending")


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
    r = pair(p.run(), "房間")
    assert r["status"] == "computed" and r["max_repeated_m"] < 6.0 and r["rejoined_m"] == 0
    assert min(r["path_lengths_m"]) > 15


def slanted_wall_hall():
    """A start zone west of a 12 x 6 m hall with a slanted wall, two stair doors in its east wall."""
    p = Plan()
    p.zone("起點", -3, 3.0, -0.2, 4.6)
    p.zone("大廳", 0, 0, 12, 6)
    p.zone("甲梯間", 12.2, 0, 15, 2.9)
    p.zone("乙梯間", 12.2, 3.1, 15, 6)
    p.wall(12.2, 3, 15, 3)
    p.door("D-0", p.wall(-0.1, 0, -0.1, 6), 3.8, "起點", "大廳")
    east = p.wall(12.1, 0, 12.1, 6)
    p.door("D-A", east, 1.8, "大廳", "甲梯間")
    p.door("D-B", east, 3.9, "大廳", "乙梯間")
    p.wall(6.8, 0.9, 5.4, 5.1)
    return p


def test_two_ways_round_a_slanted_wall_of_almost_equal_length_keep_the_more_repeated_one():
    """From (-2.125, 4.375) the way to the lower door over the top of the wall is 1 cm shorter than under it, and it is
    the one that shares nearly the whole way with the other stair: 14.49 m (independent solver in the continuous plane).
    Turn points rounded to the walking grid once picked the other side and reported 5.96 m."""
    r = pair(slanted_wall_hall().run(), "起點")
    assert r["max_repeated_m"] >= 14.48 + MARGIN


def test_a_route_turns_at_the_edge_of_the_doorway_not_at_the_grid():
    """A room over a corridor, the stair doors in the west end and the south wall of the corridor. From (5.375, 7.625)
    to the room door's edge (8.35, 2.6) is 5.84 m, through the wall 0.2 m, then about 6.93 m in the corridor:
    12.97 m, plus 0.354 m. A turn point rounded into the wall once gave 12.72 m."""
    p = Plan()
    p.zone("走廊", 0, 0, 11.2, 2.4)
    p.zone("房間", 5.3, 2.6, 11.2, 7.7)
    p.door("D-R", p.wall(5.3, 2.5, 11.2, 2.5), 3.5, "房間", "走廊")
    p.zone("甲梯間", -3, 0, -0.2, 2.4)
    p.zone("乙梯間", 0.3, -4, 3, -0.2)
    p.door("D-A", p.wall(-0.1, 0, -0.1, 2.4), 1.2, "走廊", "甲梯間")
    p.door("D-B", p.wall(0, -0.1, 11.2, -0.1), 1.9, "走廊", "乙梯間")
    assert pair(p.run(), "房間")["max_repeated_m"] == pytest.approx(12.98 + MARGIN, abs=0.02)


def test_a_screen_in_front_of_the_room_door_is_walked_round():
    """A wall 0.4 m clear of the door wall stands across the door: both ways go round one of its ends."""
    p = Plan()
    p.zone("房間", 0, 0, 8, 6)
    p.zone("走廊", 0, -2.2, 8, -0.2)
    p.door("D-R", p.wall(0, -0.1, 8, -0.1), 4.0, "房間", "走廊")
    p.zone("甲梯間", -3, -2.2, -0.2, -0.2)
    p.zone("乙梯間", 8.2, -2.2, 11, -0.2)
    p.door("D-A", p.wall(-0.1, -2.2, -0.1, -0.2), 1.0, "走廊", "甲梯間")
    p.door("D-B", p.wall(8.1, -2.2, 8.1, -0.2), 1.0, "走廊", "乙梯間")
    p.wall(1.5, 0.5, 6.5, 0.5)
    # 0.5 m from the door wall is narrower than people pass by default (test_egress_repeated_floor).
    r = pair(p.run(repeat_min_clear_m=0.4), "房間")
    # Independent solver in the continuous plane: routes 11.67 and 12.39 m, 9.80 m repeated.
    assert sorted(r["path_lengths_m"]) == pytest.approx([11.67 + MARGIN, 12.39 + MARGIN], abs=0.03)
    assert r["max_repeated_m"] == pytest.approx(9.80 + MARGIN, abs=0.03)


def test_of_two_equally_near_stairs_the_one_that_repeats_more_makes_the_nearest_pair():
    """A start of one cell on the middle line of a hall. 西梯 is nearest, up and to the left; 北梯 and 南梯 are equally
    near, straight up and straight down to the right. With 西梯 the northern one shares more of the way."""
    p = Plan()
    p.zone("起點", -0.25, 3.0, 0, 3.25)
    p.zone("大廳", 0, 0, 10, 6.25)
    p.zone("西梯間", -3, 4.0, -0.2, 5.0)
    p.zone("北梯間", 3, 6.45, 5, 9)
    p.zone("南梯間", 3, -2.75, 5, -0.2)
    p.door("D-W", p.wall(-0.1, 3.5, -0.1, 6.25), 1.0, "大廳", "西梯間")
    p.door("D-N", p.wall(0, 6.35, 10, 6.35), 4.0, "大廳", "北梯間")
    p.door("D-S", p.wall(0, -0.1, 10, -0.1), 4.0, "大廳", "南梯間")
    assert sorted(pair(p.run(), "起點", "nearest_pair")["stairs"]) == ["北梯間", "西梯間"]


@pytest.mark.parametrize("seed", [3, 5, 10, 11, 14, 15, 17, 22, 27, 34])
def test_close_to_an_independent_answer_with_an_inner_door_a_corridor_and_a_slanted_wall(seed):
    """plane_reference in the continuous plane, with the inner wall drawn as its faces and jambs; no size is a multiple
    of the cell. The tool is one cell diagonal longer, plus a little where routes of about equal length exist."""
    plan, room, starts = inner_door_room(seed)
    found = pair(plan.run(), "房間")
    reference = room.repeated(starts)
    assert reference + 0.33 <= found["max_repeated_m"] <= reference + 0.6


def inner_door_room(seed):
    """The plan of corridor_case, the same for plane_reference and the start points both use."""
    case = corridor_case(seed)
    width, split, height = case["width"], case["split"], case["height"]
    p = Plan()
    p.zone("走廊", 0, 0, width, split)
    p.zone("房間", 0, split + 0.2, width, height)
    p.door("D-R", p.wall(0, split + 0.1, width, split + 0.1), case["door"], "房間", "走廊", width=case["door_width"])
    between = sum(case["exits"]) / 2
    p.zone("甲梯間", width + 0.2, 0, width + 3, between - 0.1)
    p.zone("乙梯間", width + 0.2, between + 0.1, width + 3, split)
    p.wall(width + 0.2, between, width + 3, between)
    east = p.wall(width + 0.1, 0, width + 0.1, split)
    p.door("D-A", east, case["exits"][0], "走廊", "甲梯間")
    p.door("D-B", east, case["exits"][1], "走廊", "乙梯間")
    p.wall(*case["slant"][0], *case["slant"][1])
    starts = [((i + 0.5) / 4, (j + 0.5) / 4) for i in range(int(4 * width + 0.5)) for j in range(int(4 * height + 0.5))]
    return p, corridor_room(case), [(x, y) for x, y in starts if x < width and split + 0.2 < y < height]


def test_the_wide_corridor_example_of_the_note_and_the_method():
    """6 x 20 m corridor, two stair doors 5 m apart in the end wall: the figures quoted to the user."""
    p = Plan()
    p.zone("走廊", 0, 0, 20, 6)
    p.zone("甲梯間", 20.2, 0, 23, 2.9)
    p.zone("乙梯間", 20.2, 3.1, 23, 6)
    p.wall(20.2, 3, 23, 3)
    wall = p.wall(20.1, 0, 20.1, 6)
    p.door("D-A", wall, 0.5, "走廊", "甲梯間")
    p.door("D-B", wall, 5.5, "走廊", "乙梯間")
    assert pair(p.run(), "走廊")["max_repeated_m"] == pytest.approx(10.2, abs=0.05)
    assert pair(p.run(repeat_separation_m=6.0), "走廊")["max_repeated_m"] == pytest.approx(20.8, abs=0.05)
    assert "10.2 m with separation_m 2 and 20.8 m with 6" in p.run()["repeated_distance"]["note"]
