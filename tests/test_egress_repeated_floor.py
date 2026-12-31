"""The repeated distance and the floor it is worked out on: bodies of walls, gaps that are closed, doors that are not in
line, and points for which no length may be given. Offline tests; helpers and conventions as in test_egress_repeated."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import egress_repeat, egress_routes, egress_space
from test_egress_repeated import MARGIN, Plan, corridor_plan, moved, pair, repeated, room_between, row


class Solid(Plan):
    """Walls are given by the middle of their body. ref puts the reference line on the left face (1), in the middle (0)
    or on the right face (-1), start to end; the body stays where it is."""

    def __init__(self, ref=0):
        super().__init__()
        self.ref, self.m.boxes3d = ref, {}

    def wall(self, x0, y0, x1, y1, thickness=0.2, ref=None):
        ref = self.ref if ref is None else ref
        size = math.dist((x0, y0), (x1, y1))
        nx, ny = -(y1 - y0) / size * thickness / 2, (x1 - x0) / size * thickness / 2
        guid = super().wall(x0 + nx * ref, y0 + ny * ref, x1 + nx * ref, y1 + ny * ref)
        self.m.elements[guid]["details"].update(begThickness=thickness, offset=0.0,
                                                referenceLineLocation="Outside" if ref else "Center")
        xs, ys = [x + s * nx for x in (x0, x1) for s in (1, -1)], [y + s * ny for y in (y0, y1) for s in (1, -1)]
        self.m.boxes3d[guid] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": 0, "zMax": 3}
        return guid


def ends_of_corridor(p, long, wide):
    """A corridor from x = 0 with a stair at each end."""
    p.zone("走廊", 0, 0, long, wide)
    p.zone("甲梯間", -3, 0, -0.2, wide)
    p.zone("乙梯間", long + 0.2, 0, long + 3, wide)
    p.door("D-A", p.wall(-0.1, 0, -0.1, wide), wide / 2, "走廊", "甲梯間")
    p.door("D-B", p.wall(long + 0.1, 0, long + 0.1, wide), wide / 2, "走廊", "乙梯間")
    return p


def screen(clear, **kw):
    """A room whose door has a 5 m wall in front of it; clear is the width left between the two."""
    p = Solid(**kw)
    p.zone("房間", 0, 0, 8, 6)
    p.zone("走廊", 0, -2.2, 8, -0.2)
    p.door("D-R", p.wall(0, -0.1, 8, -0.1), 4.0, "房間", "走廊")
    p.zone("甲梯間", -3, -2.2, -0.2, -0.2)
    p.zone("乙梯間", 8.2, -2.2, 11, -0.2)
    p.door("D-A", p.wall(-0.1, -2.2, -0.1, -0.2), 1.0, "走廊", "甲梯間")
    p.door("D-B", p.wall(8.1, -2.2, 8.1, -0.2), 1.0, "走廊", "乙梯間")
    p.wall(1.5, clear + 0.05, 6.5, clear + 0.05, 0.1)
    return p


@pytest.mark.parametrize("clear, shut", [(0.01, True), (0.1, True), (0.4, True), (0.59, True), (0.6, False), (0.61, False)])
def test_a_room_behind_a_gap_too_narrow_to_pass_has_no_length_and_says_where(clear, shut):
    """The door itself is never closed for being narrow, but the gap between it and a wall in front is one like any
    other. The walking distance still goes through; the zone says so and how to change the threshold."""
    out = screen(clear).run()
    r = repeated(out, "房間")
    assert out["repeated_distance"]["min_clear_m"] == 0.6 and "條文沒有規定" in out["repeated_distance"]["min_clear_basis"]
    if not shut:
        assert r["status"] == "computed" and "closed_gaps_in_the_way" not in r
        assert out["repeated_distance"]["closed_gaps"]["count"] == 0
        return
    assert r["status"] in ("no_stair", "incomplete") and r["points_with_no_stair"] > 0.9 * r["sample_points"]
    told = r["closed_gaps_in_the_way"]
    assert told["places"] and all(g["clear_m"] == pytest.approx(clear, abs=0.002) for g in told["places"])
    assert "repeat_min_clear_m" in told["note"] and "max_walking_m still goes through" in told["note"]
    assert out["repeated_distance"]["closed_gaps"]["count"] == 2


def test_with_a_smaller_threshold_the_way_round_the_wall_in_front_of_the_door_is_exact():
    """0.4 m clear, bodies known: from (4.875, 5.875) round the right end of the wall, whose room side is y = 0.5."""
    r = pair(screen(0.4).run(repeat_min_clear_m=0.3), "房間")
    x, y = r["start_point"]["x"], r["start_point"]["y"]
    s = 1 if x > 4 else -1
    corners = [(4 + s * 2.5, 0.5), (4 + s * 2.5, 0.4), (4 + s * 0.45, 0.0), (4 + s * 0.45, -0.2)]
    near = [(4.125 + 0.125 * round((x - 4.125) / 0.125), y), *corners, (4 + s * 4, -0.75)]
    length = sum(math.dist(a, b) for a, b in zip(near, near[1:])) + 0.1
    assert min(r["path_lengths_m"]) == pytest.approx(length + MARGIN, abs=0.05)
    given = screen(0.4).run(repeat_min_clear_m=0.3)["repeated_distance"]
    assert given["min_clear_m"] == 0.3 and "使用者指定" in given["min_clear_basis"]


def test_a_door_narrower_than_the_threshold_stays_open():
    p = ends_of_corridor(Solid(), 10, 2)
    p.zone("房間", 2, 2.2, 8, 6)
    p.door("D-R", p.wall(2, 2.1, 8, 2.1), 3.0, "房間", "走廊", width=0.5)
    r = repeated(p.run(repeat_min_clear_m=0.9), "房間")
    assert r["status"] == "computed" and r["points_with_two_stairs"] == r["sample_points"]


@pytest.mark.parametrize("value, message", [(-0.1, "0 \\(close nothing\\) or more"), (float("nan"), "or more")])
def test_the_threshold_is_checked(value, message):
    with pytest.raises(ArchicadDataError, match=message):
        corridor_plan().run(repeat_min_clear_m=value)
    with pytest.raises(ArchicadDataError, match="set repeated_distance"):
        corridor_plan().run(repeated_distance=False, repeat_min_clear_m=0.5)


@pytest.mark.parametrize("beside", ["wall", "arc", "nothing"])
@pytest.mark.parametrize("gap", [0, 0.01, 0.05, 0.3])
def test_nobody_walks_through_a_gap_beside_the_end_of_a_wall(gap, beside):
    """A wall across a hall, its south end a hair off the edge of the zone, where a straight wall, a curved one or none
    that the tool sees stands. The way round leads over the north end, 13.03 m repeated; through the gap it was 10.76."""
    p = Plan()
    p.zone("大廳", 0, 0, 12, 7)
    p.wall(6, gap, 6, 6)
    if beside != "nothing":
        edge = p.wall(0, -0.1, 12, -0.1)
        if beside == "arc":
            p.m.elements[edge]["details"]["arcAngle"] = 0.05
    p.zone("甲梯間", 12.2, 0, 15, 2.9)
    p.zone("乙梯間", 12.2, 3.1, 15, 7)
    p.wall(12.2, 3, 15, 3)
    east = p.wall(12.1, 0, 12.1, 7)
    p.door("D-A", east, 1.0, "大廳", "甲梯間")
    p.door("D-B", east, 4.5, "大廳", "乙梯間")
    r = pair(p.run(), "大廳")
    assert r["max_repeated_m"] == pytest.approx(13.03, abs=0.02)
    assert r["path_lengths_m"] == pytest.approx([14.85, 16.29], abs=0.02)


def wide_door_room(ref, width, off, top, long=12.82, wide=2.21, left=1.79, thickness=0.25, door=2.89):
    p = Solid(ref)
    ends_of_corridor(p, long, wide)
    p.zone("房間", left, wide + thickness, long, top)
    p.door("D-R", p.wall(left, wide + thickness / 2, long, wide + thickness / 2, thickness), off, "房間", "走廊",
           width=door)
    return p


@pytest.mark.parametrize("ref", [-1, 0, 1])
@pytest.mark.parametrize("degrees", [0, 21.7])
def test_the_body_of_a_wall_blocks_wherever_its_reference_line_is(ref, degrees):
    """Rooms with a door wider than separation_m, so that both routes turn at a jamb. 12.62 m from an independent
    solver in the continuous plane, plus the cell diagonal. With the body of the wall taken for floor it was 12.18."""
    p = wide_door_room(ref, 2.0, 2.53, 12.71)
    if degrees:
        for guid, (x0, y0, x1, y1) in p.walls.items():  # the 3D boxes turn with the walls
            t = p.m.elements[guid]["details"]["begThickness"]
            size = math.dist((x0, y0), (x1, y1))
            nx, ny = -(y1 - y0) / size * t / 2, (x1 - x0) / size * t / 2
            c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
            body = [(x - nx * ref + k * nx, y - ny * ref + k * ny) for x, y in ((x0, y0), (x1, y1)) for k in (1, -1)]
            xs, ys = [x * c - y * s for x, y in body], [x * s + y * c for x, y in body]
            p.m.boxes3d[guid] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": 0, "zMax": 3}
        moved(p, degrees, 0, 0)
    out = p.run()
    assert out["repeated_distance"]["walls_by_reference_line"]["count"] == 0
    # Turned, the start points lie elsewhere in the room, up to a cell further from or nearer to its corner.
    assert pair(out, "房間")["max_repeated_m"] == pytest.approx(12.62 + MARGIN, abs=0.35 if degrees else 0.04)


@pytest.mark.parametrize("known", [True, False])
def test_doors_out_of_line_in_two_layers_of_wall_leave_only_where_both_are_open(known):
    """Two walls back to back, 0.2 and 0.1 m, their 0.9 m doors 0.3 m out of line. Everyone turns at the two inner
    jambs; the floor of one door does not go through the body of the other wall, read or not."""
    p = Solid()
    ends_of_corridor(p, 12, 2)
    p.zone("房間", 2, 2.3, 12, 7)
    outer, inner = p.wall(2, 2.1, 12, 2.1, 0.2), p.wall(2, 2.25, 12, 2.25, 0.1)
    p.door("D-1", outer, 4.0, "走廊", "房間")
    p.door("D-2", inner, 4.3, "走廊", "房間")
    if not known:
        for guid in (outer, inner):
            p.m.elements[guid]["details"].pop("referenceLineLocation")
            p.m.boxes3d.pop(guid)
    out = p.run()
    assert out["repeated_distance"]["walls_by_reference_line"]["count"] == (0 if known else 2)
    r = pair(out, "房間")
    # Both doors are open for 5.85 <= x <= 6.45. From the far corner the way west turns at the left jamb of the inner
    # door and at the one of the outer door, the way east at the right jamb of the outer door.
    start = (11.875, 6.875)
    west = math.dist(start, (5.85, 2.2)) + math.dist((5.85, 2.2), (5.55, 2)) + math.dist((5.55, 2), (0, 1.45)) + 0.1
    east = math.dist(start, (6.45, 2.2)) + 0.2 + math.dist((6.45, 2), (12, 1.45)) + 0.1
    assert (r["start_point"]["x"], r["start_point"]["y"]) == pytest.approx(start, abs=0.01)
    assert r["path_lengths_m"][r["stairs"].index("甲梯間")] == pytest.approx(west + MARGIN, abs=0.01)
    assert r["path_lengths_m"][r["stairs"].index("乙梯間")] == pytest.approx(east + MARGIN, abs=0.01)


def staggered(count):
    """A room 4 m high with partitions 1.5 m apart that leave 1 m open at the top and the bottom in turn."""
    p = Plan()
    width = 1.5 * (count + 1) + 3
    p.zone("房間", 0, 0, width, 4)
    p.zone("甲梯間", width + 0.2, 0, width + 3, 1.9)
    p.zone("乙梯間", width + 0.2, 2.1, width + 3, 4)
    p.wall(width + 0.2, 2, width + 3, 2)
    east = p.wall(width + 0.1, 0, width + 0.1, 4)
    p.door("D-A", east, 0.7, "房間", "甲梯間")
    p.door("D-B", east, 3.3, "房間", "乙梯間")
    for k in range(count):
        x = 1.5 * (k + 1) + 0.01
        p.wall(x, 0, x, 3) if k % 2 else p.wall(x, 1, x, 4)
    return p


@pytest.mark.parametrize("count, exact", [(3, (13.16, 12.79)), (6, (20.66, 20.30)), (10, (30.68, 30.31))])
def test_many_turns_are_pulled_straight(count, exact):
    """The lengths of an independent solver in the continuous plane, plus the cell diagonal: no error adds up."""
    r = pair(staggered(count).run(), "房間")
    assert sorted(r["path_lengths_m"]) == pytest.approx(sorted(x + MARGIN for x in exact), abs=0.04)


def test_a_limit_just_above_the_straight_length_finds_both_stairs_everywhere():
    """Six partitions: the farthest second stair is 20.66 + 0.354 m away. The grid path is over 21.5 m."""
    r = repeated(staggered(6).run(limit_m=21.5), "房間")
    assert r["points_with_two_stairs"] == r["sample_points"]


def test_ways_on_the_two_sides_of_a_long_wall_are_two_ways():
    """The start zone faces the end of an 8 m wall; north and south of it are equally long within half a cell. The
    pair of ways on the same side counts, 17.33 m, not the one with the wall between, 12.32 m."""
    p = Plan()
    p.zone("起點", -3, 2.95, -0.2, 3.59)
    p.zone("大廳", 0, 0, 14, 6)
    p.door("D-0", p.wall(-0.1, 0, -0.1, 6), 3.27, "起點", "大廳", width=0.62)
    p.zone("甲梯間", 14.2, 2.05, 17, 4)
    p.zone("乙梯間", 14.2, -1, 17, 1.95)
    p.wall(14.2, 2, 17, 2)
    east = p.wall(14.1, 0, 14.1, 6)
    p.door("D-A", east, 3.27, "大廳", "甲梯間")
    p.door("D-B", east, 1.4, "大廳", "乙梯間")
    p.wall(3, 3, 11, 3)
    assert pair(p.run(), "起點")["max_repeated_m"] >= 17.3


def test_a_thin_lining_needs_its_own_opening_and_a_passage_in_it_is_enough():
    """A 0.2 m wall with the door and a 0.02 m lining on the room side."""
    p = ends_of_corridor(Solid(), 10, 2)
    p.zone("房間", 4, 2.22, 10, 6)
    p.door("D-R", p.wall(4, 2.1, 10, 2.1), 3.0, "房間", "走廊")
    p.wall(4, 2.21, 10, 2.21, 0.02)
    assert repeated(p.run(), "房間")["status"] == "no_stair"
    out = p.run(passages=[{"x": 7, "y": 2.21, "width_m": 0.9}])
    assert repeated(out, "房間")["status"] == "computed"


def test_a_route_does_not_go_through_another_stair():
    """The short way to the far stair leads through the other one, which has a door on either side."""
    p = Plan()
    p.zone("起點", 0, 0, 4, 6)
    p.zone("外圍", 4.2, 3.2, 10, 6)
    p.zone("東室", 10.2, 0, 13, 6)
    p.zone("乙梯間", 4.2, 0, 10, 3)
    p.zone("甲梯間", 13.2, 0, 16, 6)
    a, b, c = p.wall(4.1, 0, 4.1, 6), p.wall(10.1, 0, 10.1, 6), p.wall(13.1, 0, 13.1, 6)
    p.wall(4.1, 3.1, 10.1, 3.1)
    p.door("D-1", a, 1.5, "起點", "乙梯間")
    p.door("D-2", b, 1.5, "乙梯間", "東室")
    p.door("D-3", a, 5.0, "起點", "外圍")
    p.door("D-4", b, 5.0, "外圍", "東室")
    p.door("D-5", c, 1.5, "東室", "甲梯間")
    r = pair(p.run(), "起點")
    # From (0.125, 4.625) straight through the upper doors to the jamb (10.2, 4.55), then to the jamb (13.0, 1.95).
    assert (r["start_point"]["x"], r["start_point"]["y"]) == pytest.approx((0.125, 4.625), abs=0.01)
    length = math.dist((0.125, 4.625), (10.2, 4.55)) + math.dist((10.2, 4.55), (13, 1.95)) + 0.1
    assert r["path_lengths_m"][r["stairs"].index("甲梯間")] == pytest.approx(length + MARGIN, abs=0.01)
    assert r["max_repeated_m"] == pytest.approx(3.91, abs=0.02)  # through the other stair it was 7.46


def beside(kind):
    """A corridor and a room 0.1 m apart with no door: what stands between is a curved wall, a polygonal one, a
    curtain wall or nothing. The walking grid steps over 0.1 m."""
    p = corridor_plan()
    p.zone("房間", -3, 2.1, 3, 6)
    box = {"xMin": -3, "xMax": 3, "yMin": 2, "yMax": 2.1, "zMin": 0, "zMax": 3}
    p.m.boxes3d = {}
    if kind in ("arc", "polygon"):
        guid = p.wall(-3, 2.05, 3, 2.05)
        p.m.elements[guid]["details"].update({"arcAngle": 0.02} if kind == "arc" else {"geometryType": "Polygonal"})
        p.m.boxes3d[guid] = box
    elif kind == "curtain":
        guid = p.guid()
        p.m.add_element(guid, "CurtainWall", 0, {})
        p.m.boxes3d[guid] = box
    return p


@pytest.mark.parametrize("what, kind", [("arc", "curved_or_polygonal_wall"), ("polygon", "curved_or_polygonal_wall"),
                                        ("curtain", "curtain_wall"), ("nothing", "gap_between_zones")])
def test_points_that_only_the_walking_grid_connects_are_counted_with_the_reason(what, kind):
    out = beside(what).run()
    r = repeated(out, "房間")
    assert row(out, "房間")["max_walking_m"] is not None and r["status"] == "no_stair"
    only = r["only_on_walking_grid"]
    assert only["points"] == r["sample_points"] and [p["kind"] for p in only["places"]] == [kind]
    assert only["places"][0]["between"] == ["房間", "走廊"] and only["places"][0]["y"] == pytest.approx(2.0, abs=0.13)
    # What it advises works: a passage does not (it has to lie on a straight wall), zones that meet do.
    assert "passages cannot help" in only["note"] and "extend the outline of one zone" in only["note"]
    joined = beside(what)
    outline = joined.m.elements[joined.zones["房間"]]["details"]["polygonOutline"]
    outline[:2] = [{"x": -3, "y": 2.1}, {"x": -0.5, "y": 2.1}, {"x": -0.5, "y": 2.0}, {"x": 0.5, "y": 2.0},
                   {"x": 0.5, "y": 2.1}, {"x": 3, "y": 2.1}]
    after = joined.run()
    # With the wall still standing there no length is given.
    assert repeated(after, "房間")["status"] == ("computed" if what == "nothing" else "undetermined")
    assert after["repeated_distance"]["zones_joined_without_door"] == [["走廊", "房間"]]


def test_a_zone_cut_off_on_the_walking_grid_too_names_no_place():
    p = corridor_plan()
    p.zone("儲藏", 20, 0, 22, 2)
    assert "only_on_walking_grid" not in repeated(p.run(), "儲藏")


@pytest.mark.parametrize("apart, joined", [(0.0, True), (0.009, True), (0.02, False)])
def test_zones_that_meet_with_no_wall_between_are_connected_and_listed(apart, joined):
    p = corridor_plan()
    p.zone("凹室", -3, 2 + apart, 3, 5)
    out = p.run()
    assert out["repeated_distance"]["zones_joined_without_door"] == ([["走廊", "凹室"]] if joined else [])
    assert (repeated(out, "凹室")["status"] == "computed") == joined
    assert "have the user confirm" in out["repeated_distance"]["note"]


def test_start_points_inside_a_wall_are_counted_apart():
    """The room zone runs to the middle of its south wall: its first row of cells stands in the body."""
    p = Solid()
    ends_of_corridor(p, 10, 2)
    p.zone("房間", 2, 2.1, 8, 6)
    p.door("D-R", p.wall(2, 2.1, 8, 2.1, 0.2), 3.0, "房間", "走廊")
    r = repeated(p.run(), "房間")
    # Cells at y = 2.125 stand in the wall but for the 0.9 m of the door: 24 - 4 of them (x = 4.625 ... 5.375).
    assert r["points_inside_walls"] == 20 and r["sample_points"] + 20 == 24 * 16
    assert r["status"] == "computed" and r["points_with_two_stairs"] == r["sample_points"]


def test_a_zone_with_every_start_point_inside_a_wall_is_undetermined():
    p = Solid()
    ends_of_corridor(p, 10, 2)
    p.zone("牆裡", 2, 2.0, 8, 2.2)
    p.wall(2, 2.1, 8, 2.1)
    out = p.run()
    r = repeated(out, "牆裡")
    assert r["status"] == "undetermined" and "not a pass" in r["reason"] and r["sample_points"] == 0
    assert r["points_inside_walls"] == 24 and "max_repeated_m" not in str(r)
    assert "牆裡" in out["repeated_distance"]["zones_lacking_a_second_stair"]


def pillars(count):
    """Short walls one after the other in the middle of a hall: past each the way leads left or right, equally long."""
    p = Plan()
    width = 3 * count + 3
    p.zone("大廳", 0, 0, width, 6)
    p.zone("甲梯間", width + 0.2, 0, width + 3, 2.9)
    p.zone("乙梯間", width + 0.2, 3.1, width + 3, 6)
    p.wall(width + 0.2, 3, width + 3, 3)
    east = p.wall(width + 0.1, 0, width + 0.1, 6)
    p.door("D-A", east, 2.4, "大廳", "甲梯間")
    p.door("D-B", east, 3.6, "大廳", "乙梯間")
    for k in range(count):
        p.wall(3 * k + 3, 2.9, 3 * k + 3, 3.1)
    return p


def two_door_rooms(count, east=True):
    """Rooms along a corridor, each with two doors to it: every room can be walked through or past."""
    p = Plan()
    p.zone("走廊", 0, 0, 4 * count, 2.2)
    p.zone("甲梯間", -3, 0, -0.2, 2.2)
    p.door("D-A", p.wall(-0.1, 0, -0.1, 2.2), 1.1, "走廊", "甲梯間")
    if east:
        p.zone("乙梯間", 4 * count + 0.2, 0, 4 * count + 3, 2.2)
        p.door("D-B", p.wall(4 * count + 0.1, 0, 4 * count + 0.1, 2.2), 1.1, "走廊", "乙梯間")
    else:
        p.zone("乙梯間", 0.3, -4, 3, -0.2)
        p.door("D-B", p.wall(0, -0.1, 4 * count, -0.1), 1.5, "走廊", "乙梯間")
    south = p.wall(0, 2.3, 4 * count, 2.3)
    for i in range(count):
        p.zone(f"房{i}", 4 * i + 0.1, 2.4, 4 * i + 3.9, 7)
        p.door(f"D-{i}1", south, 4 * i + 0.7, f"房{i}", "走廊")
        p.door(f"D-{i}2", south, 4 * i + 3.3, f"房{i}", "走廊")
        p.wall(4 * i + 4, 2.3, 4 * i + 4, 7)
    return p


@pytest.mark.parametrize("plan", [lambda: pillars(5), lambda: two_door_rooms(5), lambda: two_door_rooms(5, False)])
def test_many_ways_of_about_equal_length_taken_together_agree_with_listing_them(plan, monkeypatch):
    """Past each short wall and through or past each room there are two ways, so their number multiplies. Above
    MAX_WAYS they are not listed one by one; the length is then up to half a cell more, never less."""
    monkeypatch.setattr(egress_routes, "MAX_WAYS", 1)
    together = plan().run(cell_m=0.5)
    assert together["repeated_distance"]["points_with_many_ways"] > 20
    monkeypatch.setattr(egress_routes, "MAX_WAYS", 1000)
    listed = plan().run(cell_m=0.5)
    assert listed["repeated_distance"]["points_with_many_ways"] == 0
    for a, b in zip(together["zones"], listed["zones"]):
        assert "points_not_determined" not in a["repeated"] and a["repeated"]["status"] == b["repeated"]["status"]
        most, exact = (z["repeated"]["least_repeated_pair"]["max_repeated_m"] for z in (a, b))
        assert exact - 0.01 <= most <= exact + 0.25


def test_points_where_the_longest_of_many_ways_is_not_known_get_no_length(monkeypatch):
    """Where the best pair found and the most any pair could have are further apart than half a cell, there is no
    figure, and the zone says for how many points."""
    monkeypatch.setattr(egress_routes, "MAX_WAYS", 1)
    best = egress_routes.Comparison.best_pair

    def run(more, calls=math.inf):
        left = [calls]

        def loose(self, a, b):
            most, one, other = best(self, a, b)
            left[0] -= 1
            return most + (more if left[0] >= 0 else 0), one, other
        monkeypatch.setattr(egress_routes.Comparison, "best_pair", loose)
        out = two_door_rooms(5).run(cell_m=0.5)
        return out, repeated(out, "房0")

    (_, exact), (_, near) = run(0), run(0.15)
    assert "points_not_determined" not in near
    assert near["least_repeated_pair"]["max_repeated_m"] == pytest.approx(
        exact["least_repeated_pair"]["max_repeated_m"] + 0.15, abs=0.02)
    out, _ = run(0.5, 1)
    (r,) = [z["repeated"] for z in out["zones"] if "points_not_determined" in z["repeated"]]
    assert r["status"] == "incomplete" and r["points_not_determined"] == 1
    assert r["points_with_two_stairs"] == r["sample_points"] - 1
    assert len(out["repeated_distance"]["zones_with_points_not_determined"]) == 1
    assert out["repeated_distance"]["zones_lacking_a_second_stair"] == []
    assert "At 1 more" in r["reason"] and "No repeated length is given there" in r["reason"]
    _, r = run(0.5)
    assert r["status"] == "undetermined" and r["points_not_determined"] == r["sample_points"]
    assert "least_repeated_pair" not in r and "not a pass" in r["reason"]


def test_a_floor_that_cannot_be_worked_out_gives_no_figures_and_names_the_place():
    p = room_between(corridor_plan())
    p.wall(1, 1, 1, 1)
    p.m.elements[list(p.walls)[-1]]["id"] = "W-9"
    out = p.run()
    whole = out["repeated_distance"]
    assert whole["status"] == "undetermined" and "has no length" in whole["reason"] and "near x=1, y=1." in whole["reason"]
    assert list(p.walls)[-1] in whole["reason"] and "not a pass" in whole["reason"]
    for zone in ("走廊", "房間"):
        r = repeated(out, zone)
        assert r["status"] == "undetermined" and r["points_not_determined"] == r["sample_points"] > 0
        assert "max_repeated_m" not in str(r) and row(out, zone)["max_walking_m"] is not None
    assert whole["zones_with_points_not_determined"] and not whole["zones_lacking_a_second_stair"]


def test_a_broken_floor_is_never_passed_over(monkeypatch):
    def fails(*_):
        raise egress_space.SpaceError("the outlines do not close")
    monkeypatch.setattr(egress_space, "Space", fails)
    out = corridor_plan().run()
    assert out["repeated_distance"]["status"] == "undetermined" and "do not close" in out["repeated_distance"]["reason"]


def test_walls_that_block_by_their_reference_line_only_are_listed():
    p = room_between(corridor_plan())
    told = p.run()["repeated_distance"]["walls_by_reference_line"]
    assert told["count"] == len(p.walls) and {w["guid"] for w in told["walls"]} == set(p.walls)
    assert ends_of_corridor(Solid(1), 10, 2).run()["repeated_distance"]["walls_by_reference_line"] == \
        {"count": 0, "walls": []}


def test_equally_near_stairs_are_all_among_the_two_nearest():
    """One stair nearest and two others equally far behind it: either may be the second, and the pair that repeats
    more is reported."""
    assert egress_repeat._nearest_pairs([(5.0, 0), (8.0, 1), (8.0, 2), (9.0, 3)]) == [(0, 1), (0, 2)]
    assert egress_repeat._nearest_pairs([(5.0, 2), (5.0, 0), (5.0, 1)]) == [(0, 1), (0, 2), (1, 2)]
    assert egress_repeat._nearest_pairs([(5.0, 1), (6.0, 0), (8.0, 2)]) == [(0, 1)]


def test_what_the_jamb_hides_does_not_count_as_repeated():
    """A 10 x 4 m room with a stair door in either end wall. From (1.125, 3.625) the way west turns at the jamb (0, 2)
    after 1.976 m. The next 0.041 m are still within 2 m of the start, but the wall stands between, so 2 m is the most
    that counts from any start."""
    p = Plan()
    p.zone("房間", 0, 0, 10, 4)
    p.zone("西梯間", -3, 0, -0.2, 4)
    p.zone("東梯間", 10.2, 0, 13, 4)
    p.door("D-W", p.wall(-0.1, 0, -0.1, 4), 1.5, "房間", "西梯間", width=1.0)
    p.door("D-E", p.wall(10.1, 0, 10.1, 4), 3.0, "房間", "東梯間", width=1.0)
    assert pair(p.run(), "房間")["max_repeated_m"] == pytest.approx(2.354, abs=0.008)
