"""The walkable space of the repeated distance: what is floor, what a door opens, which gaps are closed."""
import math
import random

import pytest

from archicad_study_mcp.tools import egress_space
from archicad_study_mcp.tools.egress_space import Opening, Space, SpaceError, Wall

W = 0.2


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def turned(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return lambda p: (p[0] * c - p[1] * s + 30.013, p[0] * s + p[1] * c + 30.027)


def build(zones, walls, doors, degrees=0.0, clear=0.6):
    """zones {name: rings}; walls [(x0, y0, x1, y1, thickness, centre)]; doors [(wall, along, width, opens)]."""
    at = turned(degrees)
    made = [Wall(at(w[:2]), at(w[2:4]), w[4], w[5]) for w in walls]
    openings = []
    for n, (wall, s, width, opens) in enumerate(doors):
        w = made[wall]
        size = math.dist(w.begin, w.end)
        u = ((w.end[0] - w.begin[0]) / size, (w.end[1] - w.begin[1]) / size)
        openings.append(Opening((w.begin[0] + u[0] * s, w.begin[1] + u[1] * s), u, width, w.thickness, w.centre,
                                frozenset(opens), f"door {n}"))
    space = Space({z: [[at(p) for p in ring] for ring in rings] for z, rings in zones.items()}, made, openings, 0.5,
                  clear)
    return space, at


def closed(space, p, q):
    """Whether a closed gap lies across the line between two points."""
    return not egress_space.Sight([egress_space.beyond(a, b, 1e-3) for a, b, _ in space.gaps]).sees(p, q)


def area(space):
    return sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for r in space.rings for i in range(len(r))) / 2


ROOMS = {"corridor": [rect(0, 0, 10, 2)], "room": [rect(0, 2.2, 10, 8)]}


@pytest.mark.parametrize("degrees", [0, 33.3])
@pytest.mark.parametrize("gap, shut", [(0.01, True), (0.1, True), (0.4, True), (0.59, True), (0.6, False), (0.61, False)])
def test_the_gap_between_a_door_and_a_wall_in_front_of_it(gap, shut, degrees):
    """The doorway is only what lies in its own wall. A wall in front of it leaves a gap like any other."""
    space, at = build(ROOMS, [(0, 2.1, 10, 2.1, W, 0.0), (1.5, 2.25 + gap, 8.5, 2.25 + gap, 0.1, 0.0)],
                      [(0, 5, 0.9, {0})], degrees)
    door, left, right = (at((x, 2.2 + gap / 2)) for x in (5, 3, 7))
    assert space.free(*door) and space.free(*left)
    assert (closed(space, door, left), closed(space, door, right)) == (shut, shut)
    assert all(abs(size - gap) < 1e-3 for _, _, size in space.gaps) and bool(space.gaps) == shut


def test_with_only_a_reference_line_to_go_by_the_gap_is_measured_from_the_line():
    walls = [(0, 2.1, 10, 2.1, W, 0.0), (1.5, 2.65, 8.5, 2.65, 0.3, None)]  # the body could start at 2.35 or at 2.65
    space, _ = build(ROOMS, walls, [(0, 5, 0.9, {0})])
    assert {round(size, 2) for _, _, size in space.gaps} == {0.45}
    walls[1] = (*walls[1][:5], 0.0)
    space, _ = build(ROOMS, walls, [(0, 5, 0.9, {0})])
    assert {round(size, 2) for _, _, size in space.gaps} == {0.3}


@pytest.mark.parametrize("centre", [0.0, 0.1, -0.1, None])
@pytest.mark.parametrize("room_from", [2.2, 2.25])
def test_a_narrow_door_stays_open(centre, room_from):
    """0.5 m wide, less than the clear width asked for; also where the zone does not quite reach the wall."""
    line = 2.1 - (centre or 0.0)
    space, at = build({**ROOMS, "room": [rect(0, room_from, 10, 8)]}, [(0, line, 10, line, W, centre)],
                      [(0, 5, 0.5, {0})])
    assert space.gaps == [] and space.outline.sees(at((5, 1)), at((5, 3)))


@pytest.mark.parametrize("centre", [0.0, 0.1, -0.1])
def test_a_door_opens_its_width_and_no_more_wherever_the_reference_line_lies(centre):
    line = 2.1 - centre
    space, at = build(ROOMS, [(0, line, 10, line, W, centre)], [(0, 5, 2.4, {0})], 17)
    for x, free in ((3.79, False), (3.81, True), (6.19, True), (6.21, False)):
        for y in (2.01, 2.1, 2.19):
            assert space.free(*at((x, y))) is free
    assert len(space.corners) == 4  # the four edges of the doorway, at their true place
    for x in (3.8, 6.2):
        for y in (2.0, 2.2):
            assert min(math.dist(c.at, at((x, y))) for c in space.corners) < 2e-4


def test_a_door_in_one_layer_leaves_the_other_layer_standing_beside_its_own_door():
    zones = {"corridor": [rect(0, 0, 10, 2)], "room": [rect(0, 2.3, 10, 8)]}
    walls = [(0, 2.1, 10, 2.1, 0.2, 0.0), (0, 2.25, 10, 2.25, 0.1, 0.0)]
    space, at = build(zones, walls, [(0, 5, 0.9, {0}), (1, 5.2, 0.9, {1})])
    assert not space.free(*at((4.6, 2.25))) and space.free(*at((4.6, 2.1)))
    assert not space.free(*at((5.6, 2.1))) and space.free(*at((5.6, 2.25)))
    assert space.outline.sees(at((5.1, 1)), at((5.1, 3))) and space.gaps == []
    one, at = build(zones, walls, [(0, 5, 0.9, {0})])
    assert not one.outline.sees(at((5, 1)), at((5, 3)))
    both, at = build(zones, walls, [(0, 5, 0.9, {0}), (1, 5, 0.9, {1})])  # a passage given in the thin lining
    assert both.outline.sees(at((5, 1)), at((5, 3)))


@pytest.mark.parametrize("gap", [0.0, 0.01, 0.05, 0.3, 0.59])
def test_a_slit_past_the_end_of_a_wall_is_closed(gap):
    """The outer wall there is curved or a curtain wall, so only the edge of the zone bounds the slit."""
    space, at = build({"hall": [rect(0, 0, 12, 7)]}, [(6, gap, 6, 6, W, 0.0)], [])
    p, q = at((5, gap / 2)), at((7, gap / 2))
    assert closed(space, p, q) or not space.outline.sees(p, q)
    assert not closed(space, at((5, 6.5)), at((7, 6.5)))


@pytest.mark.parametrize("gap", [2e-5, 6e-5, 7.5e-5, 9e-5, 1.1e-4, 1.9e-4, 2.5e-4, 3.5e-4, 1e-3])
def test_a_hair_between_a_wall_and_the_edge_of_the_zone_is_closed(gap):
    for degrees in (0, 27):
        space, at = build({"hall": [rect(0, 0, 12, 7)]}, [(6, gap, 6, 7, W, 0.0)], [], degrees)
        assert closed(space, at((5, 0)), at((7, 0))) or not space.outline.sees(at((5, 0)), at((7, 0)))


def test_the_clear_width_can_be_changed():
    walls = [(6, 0.5, 6, 6, W, 0.0)]
    hall = {"hall": [rect(0, 0, 12, 7)]}
    assert [round(g[2], 3) for g in build(hall, walls, [])[0].gaps] == [0.5]
    assert build(hall, walls, [], clear=0.5)[0].gaps == []
    assert build(hall, walls, [], clear=0.0)[0].gaps == []


def test_a_niche_keeps_its_mouth_open_but_a_slit_is_no_way_through():
    niche = [(0, 0), (6, 0), (6, 4), (3.5, 4), (3.5, 5.5), (3, 5.5), (3, 4), (0, 4)]
    space, _ = build({"room": [niche]}, [], [])
    assert space.gaps == []
    slit = [(0, 0), (6, 0), (6, 4), (3.5, 4), (3.5, 5.5), (6, 5.5), (6, 9), (0, 9), (0, 5.5), (3, 5.5), (3, 4), (0, 4)]
    space, at = build({"room": [slit]}, [], [])
    assert len(space.gaps) == 1 and abs(space.gaps[0][2] - 0.5) < 1e-3
    assert closed(space, at((3.25, 3)), at((3.25, 6)))


def test_zones_that_touch_are_joined_and_others_are_not():
    for apart, joined in ((0.0, True), (0.005, True), (0.009, True), (0.02, False), (0.2, False)):
        space, at = build({"living": [rect(0, 0, 5, 4)], "dining": [rect(5 + apart, 1, 9, 6)]}, [], [])
        assert space.outline.sees(at((4, 2)), at((6, 2))) is joined
        assert space.touching_zones() == ([("dining", "living")] if joined else [])
    space, at = build({"living": [rect(0, 0, 5, 4)], "dining": [rect(5, 1, 9, 6)]}, [(5, 0, 5, 6, W, 0.0)], [])
    assert space.touching_zones() == [] and not space.outline.sees(at((4, 2)), at((6, 2)))


def test_a_wall_that_stops_just_short_of_another_one_reaches_it():
    space, at = build({"hall": [rect(0, 0, 10, 6)]}, [(0, 3, 10, 3, W, 0.0), (5, 3.14, 5, 6, W, None)], [])
    assert not space.outline.sees(at((4, 3.12)), at((6, 3.12)))


def test_a_hole_in_a_zone_is_not_floor():
    space, at = build({"hall": [rect(0, 0, 10, 6), rect(4, 2, 6, 4)]}, [], [], 12)
    assert not space.free(*at((5, 3))) and space.free(*at((3, 3)))
    assert abs(area(space) - 56) < 0.01 and len(space.corners) == 4


def test_the_borders_of_a_zone_are_where_one_can_walk_into_it():
    zones = {"hall": [rect(0, 0, 6, 4)], "stair": [rect(6, 0, 9, 4)]}
    space, _ = build(zones, [(6, 1, 6, 4, W, 0.0)], [])
    ((a, b),) = space.borders({"stair"})
    assert abs(math.dist(a, b) - 1.0) < 1e-3
    space, _ = build(zones, [(6, 0, 6, 4, W, 0.0)], [])
    assert space.borders({"stair"}) == []


@pytest.mark.parametrize("seed", range(12))
def test_turning_the_plan_or_nudging_it_does_not_change_the_space(seed):
    r = random.Random(seed)
    zones = {"corridor": [rect(0, 0, 11.37, 2.13)], "room": [rect(1.04, 2.33, 7.91, 7.4)]}
    walls = [(0, 2.23, 11.37, 2.23, W, 0.0), (7.96, 2.23, 7.96, 7.4, 0.1, 0.05), (0.94, 2.23, 0.94, 7.4, W, None)]
    for _ in range(3):
        x, y, a = r.uniform(2, 6), r.uniform(3, 6), r.uniform(0, math.pi)
        walls.append((x, y, x + math.cos(a), y + math.sin(a), r.choice([0.1, 0.15]), r.choice([0.0, 0.05, None])))
    doors = [(0, r.uniform(2, 7), 0.9, {0})]
    straight, _ = build(zones, walls, doors)
    other, _ = build(zones, walls, doors, r.uniform(1, 89))
    nudge = 10 ** r.uniform(-7, -4.5)
    near, _ = build({z: [[(x + r.uniform(-nudge, nudge), y + r.uniform(-nudge, nudge)) for x, y in ring] for ring in rings]
                     for z, rings in zones.items()},
                    [(*(v + r.uniform(-nudge, nudge) for v in w[:4]), *w[4:]) for w in walls], doors)
    for space in (other, near):
        assert abs(area(space) - area(straight)) < 0.005
        assert [round(g[2], 2) for g in sorted(space.gaps, key=lambda g: g[2])] == \
            pytest.approx([round(g[2], 2) for g in sorted(straight.gaps, key=lambda g: g[2])], abs=0.011)


def test_a_wall_lost_on_the_way_is_noticed(monkeypatch):
    whole = Space.walls_at
    monkeypatch.setattr(Space, "walls_at", lambda self, x, y: [n for n in whole(self, x, y) if n != 1])
    with pytest.raises(SpaceError, match="wall number 1 does not block"):
        build({"hall": [rect(0, 0, 10, 6)]}, [(0, 6, 10, 6, W, 0.0), (5, 0, 5, 4, W, 0.0)], [])


def test_a_door_closed_for_no_reason_is_noticed(monkeypatch):
    monkeypatch.setattr(Space, "walls_at", lambda self, x, y: self._bodies.at(x, y))  # no opening opens anything
    with pytest.raises(SpaceError, match="door 0 are not connected"):
        build(ROOMS, [(0, 2.1, 10, 2.1, W, 0.0)], [(0, 5, 0.9, {0})])


def test_a_door_that_finds_no_zone_on_one_side_is_listed():
    for apart, expected in ((0.5, []), (0.7, ["door"])):
        zones = {"corridor": [rect(0, 0, 10, 2)], "room": [rect(0, 2.2 + apart, 10, 8)]}
        door = Opening((5, 2.1), (1.0, 0.0), 0.9, W, 0.0, frozenset({0}), "door", True)
        assert Space(zones, [Wall((0, 2.1), (10, 2.1), W, 0.0)], [door], 0.5, 0.6).unreached == expected


def test_a_narrow_place_beside_a_door_belongs_to_the_room():
    """The space behind the wall in front of the door opens towards the ends of that wall, not towards the door."""
    space, at = build(ROOMS, [(0, 2.1, 10, 2.1, W, 0.0), (1.5, 2.65, 8.5, 2.65, 0.1, 0.0)], [(0, 5, 0.9, {0})])
    assert sorted(round(a[0] - 30.013, 2) for a, _, _ in space.gaps) == [4.55, 5.45]


def test_outlines_that_do_not_resolve_are_refused(monkeypatch):
    monkeypatch.setattr(egress_space._Division, "_cut", lambda self, pieces: set(pieces))
    with pytest.raises(SpaceError, match="nearly coincide"):
        build(ROOMS, [], [])
    with pytest.raises(SpaceError, match="has no length"):
        build(ROOMS, [(5, 5, 5, 5, W, 0.0)], [])
