"""Curved, polygonal and curtain walls in the repeated walking distance: they do not block, so no length is given where a
path, or the line between two paths, meets one. Offline tests."""

import math

import pytest

from archicad_study_mcp.tools.egress_routes import Line
from archicad_study_mcp.tools.egress_space import Space
from archicad_study_mcp.tools.egress_unseen import Unseen, UnseenWall
from test_egress_repeated import Plan, corridor_plan, pair, repeated, room_between, row

KINDS = ["curved_wall", "polygonal_wall", "curtain_wall"]


def unseen(p, kind, *points, angle=0.25):
    """One of the three kinds of wall along some points (only a curtain wall takes more than two). The body of a
    polygonal wall, 0.2 m thick, lies on the right of the line; a curved wall bulges to the right."""
    (x0, y0), (x1, y1) = points[0], points[-1]
    guid = p.wall(x0, y0, x1, y1)
    details = p.m.elements[guid]["details"]
    if kind == "curved_wall":
        details["arcAngle"] = angle
    elif kind == "polygonal_wall":
        size = math.dist((x0, y0), (x1, y1))
        nx, ny = (y1 - y0) / size * 0.2, (x0 - x1) / size * 0.2
        details.update(geometryType="Polygonal", begThickness=0.0, polygonOutline=[
            {"x": x, "y": y} for x, y in ((x0, y0), (x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1, y1))])
    else:
        p.m.elements[guid].update(type="CurtainWall", details={"referenceLine": [{"x": x, "y": y} for x, y in points]})
    return guid


def door_panel(p, wall, a, b, z=0.0, name="玻璃門"):
    """A panel of a curtain wall between two points in plan."""
    panel = p.guid()
    p.m.add_element(panel, "CurtainWallPanel", 0, {"className": name, "isHidden": False, "polygonCoordinates": [
        {"x": x, "y": y, "z": h} for (x, y), h in ((a, z), (b, z), (b, z + 2.1), (a, z + 2.1))]})
    p.m.elements[wall].setdefault("panels", []).append(panel)


def of_story(out):
    return out["repeated_distance"]["unseen_walls"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_wall_across_the_corridor_leaves_no_length(kind):
    p = corridor_plan()
    guid = unseen(p, kind, (0, 0), (0, 2))
    out = p.run()
    r = repeated(out, "走廊")
    assert r["status"] == out["repeated_distance"]["status"] == "undetermined" and "max_repeated_m" not in str(r)
    assert r["points_not_determined"] == r["sample_points"] and r["points_with_two_stairs"] == 0
    (wall,) = r["unseen_walls_in_the_way"]
    assert (wall["guid"], wall["kind"], wall["points"]) == (guid, kind, r["sample_points"])
    assert of_story(out)["in_the_way"] == r["unseen_walls_in_the_way"] and of_story(out)["not_included"]["count"] == 0
    assert "unseen_walls_in_the_way" in r["reason"] and "not a pass" in r["reason"]
    assert out["repeated_distance"]["zones_with_points_not_determined"] == ["走廊"]
    assert any("unseen_walls.in_the_way" in w for w in out["warnings"])


THICKNESSES = [0.005, 0.01, 0.02, 0.03, 0.039, 0.04, 0.05, 0.15]


def body(p, *points):
    """A polygonal wall with this outline."""
    guid = p.wall(*points[0], *points[1])
    p.m.elements[guid]["details"].update(geometryType="Polygonal", begThickness=0.0,
                                         polygonOutline=[{"x": x, "y": y} for x, y in points])
    return guid


def slab(x0, y0, x1, y1, t):
    """The outline of a wall of thickness t on the right of a line."""
    size = math.dist((x0, y0), (x1, y1))
    nx, ny = (y1 - y0) / size * t, (x0 - x1) / size * t
    return (x0, y0), (x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1, y1)


def shut(out, guid, zone="走廊"):
    """No start point of the zone has a length, and the wall is named."""
    r = repeated(out, zone)
    return r["status"] == "undetermined" and r["points_with_two_stairs"] == 0 and \
        [w["guid"] for w in r["unseen_walls_in_the_way"]] == [guid] and "max_repeated_m" not in str(r)


@pytest.mark.parametrize("t", THICKNESSES)
def test_how_thick_a_wall_across_the_corridor_is_does_not_matter(t):
    p = corridor_plan()
    guid = body(p, (0, 0), (t, 0), (t, 2), (0, 2))
    out = p.run()
    assert shut(out, guid) and any("unseen_walls.in_the_way" in w for w in out["warnings"])


@pytest.mark.parametrize("t", THICKNESSES)
@pytest.mark.parametrize("shape", ["slanted", "bent", "short"])
def test_thin_walls_of_other_shapes_across_the_corridor(shape, t):
    p = corridor_plan()
    if shape == "slanted":  # its ends run on past the edges of the corridor
        guid = body(p, *slab(-1.1, -0.1, 1.1, 2.1, t))
    elif shape == "bent":  # up to the middle, 1.5 m along it, then up to the other edge
        guid = body(p, (0, 0), (t, 0), (t, 1), (1.5 + t, 1), (1.5 + t, 2), (1.5, 2), (1.5, 1 + t), (0, 1 + t))
    else:  # 1 cm short of both edges
        guid = body(p, (0, 0.01), (t, 0.01), (t, 1.99), (0, 1.99))
    out = p.run()
    if shape == "bent":  # start points between the two arms reach both stairs through one arm each
        assert repeated(out, "走廊")["points_with_two_stairs"] == 0
    assert shut(out, guid)


@pytest.mark.parametrize("t", THICKNESSES)
def test_a_thin_wall_1_cm_short_of_the_corner_a_path_turns_at(t):
    """A room opens onto the corridor over its whole width; the wall stands in the opening, 1 cm short of its corners,
    round which paths to either stair turn."""
    p = corridor_plan()
    p.zone("房間", -1, -8, 1, 0)
    guid = body(p, (-0.99, 0), (0.99, 0), (0.99, -t), (-0.99, -t))
    out = p.run()
    assert shut(out, guid, "房間") and repeated(out, "走廊")["status"] == "computed"


@pytest.mark.parametrize("t", THICKNESSES)
def test_a_path_brushes_a_wall_within_2_cm_of_its_end_or_of_a_doorway(t):
    """A wall from y = 0 up to 5 with a doorway from 2 to 3. The path runs along y;
    a slanted one that starts to cross within 2 cm of the doorway still goes through a wall of 2 cm or more."""
    def meets(y, rise=0):
        floor = Unseen([UnseenWall("W", "W", "polygonal_wall", ring=[(0, 0), (t, 0), (t, 5), (0, 5)])], 0.25, (0, 0))
        floor.add_door("W", (0, 2.5), (0, 1), 1.0)
        return bool(floor.met_by(Line([(-1, y - rise), (1, y + rise)])))

    assert [meets(y) for y in (-0.01, 0.015, 0.025, 1)] == [False, False, True, True]
    assert [meets(y) for y in (1.975, 1.985, 2.5, 3.015, 3.025)] == [True, False, False, False, True]
    assert meets(3.015, rise=1) == (t >= 0.02)


@pytest.mark.parametrize("t", THICKNESSES)
def test_a_path_through_the_door_of_a_thin_wall_counts(t):
    p = Plan()
    p.zone("西段", -10, 0, 0, 2)
    p.zone("東段", t, 0, 10, 2) if t > 0.01 else p.zone("東段", 0.02, 0, 10, 2)
    p.zone("西梯間", -13, 0, -10.2, 2)
    p.zone("東梯間", 10.2, 0, 13, 2)
    p.door("D-W", p.wall(-10.1, 0, -10.1, 2), 1.0, "西段", "西梯間")
    p.door("D-E", p.wall(10.1, 0, 10.1, 2), 1.0, "東段", "東梯間")
    p.door("D-M", body(p, (0, 0), (0, 2), (t, 2), (t, 0)), 1.0, "西段", "東段")
    out = p.run()
    for zone in ("西段", "東段"):
        assert repeated(out, zone)["status"] == "computed", repeated(out, zone)
        assert pair(out, zone)["max_repeated_m"] == pytest.approx(2.35, abs=0.02)
    assert of_story(out)["in_the_way"] == []


@pytest.mark.parametrize("t", THICKNESSES)
def test_a_path_that_only_brushes_the_corner_of_a_wall_counts(t):
    """In the L-shaped hall paths turn at the inner corner (4, 4). A wall reaches 1 cm past it into the hall."""
    p = l_shape()
    body(p, (3.99, 3.99), (3.99, 3.99 + t), (8, 3.99 + t), (8, 3.99))
    out = p.run()
    r, plain = repeated(out, "大廳"), repeated(l_shape().run(), "大廳")
    assert r["status"] == "computed" and r["least_repeated_pair"] == plain["least_repeated_pair"]
    assert of_story(out)["in_the_way"] == []


@pytest.mark.parametrize("t", THICKNESSES)
def test_a_thin_wall_between_the_two_paths_counts_too(t):
    p = two_lanes()
    guid = body(p, (4, 1.5), (4, 1.5 + t), (12, 1.5 + t), (12, 1.5))
    r = repeated(p.run(cell_m=0.5), "大廳")
    assert r["status"] == "undetermined" and [w["guid"] for w in r["unseen_walls_in_the_way"]] == [guid]


@pytest.mark.parametrize("t", THICKNESSES)
def test_start_points_against_the_face_of_a_thin_wall(t):
    """Start points lie at x = 0.125 and so on. Those 5 mm from the wall reach only the stair on their side; those 1 mm
    from it are counted as inside it."""
    p = corridor_plan()
    guid = body(p, (0.13, 0), (0.13 + t, 0), (0.13 + t, 2), (0.13, 2))
    out = p.run()
    assert shut(out, guid) and "points_inside_walls" not in repeated(out, "走廊")
    p = corridor_plan()
    body(p, (0.126, 0), (0.126 + t, 0), (0.126 + t, 2), (0.126, 2))
    r = repeated(p.run(), "走廊")
    assert r["status"] == "undetermined" and r["points_inside_walls"] == 8


def l_shape():
    """A hall whose path to the north stair turns at the inner corner (4, 4)."""
    p = Plan()
    p.zone("大廳", 0, 0, 12, 4)
    p.m.elements[p.zones["大廳"]]["details"]["polygonOutline"] = [
        {"x": x, "y": y} for x, y in ((0, 0), (12, 0), (12, 4), (4, 4), (4, 12), (0, 12))]
    p.zone("東梯間", 12.2, 0, 15, 4)
    p.zone("北梯間", 0, 12.2, 4, 15)
    p.door("D-E", p.wall(12.1, 0, 12.1, 4), 2.0, "大廳", "東梯間")
    p.door("D-N", p.wall(0, 12.1, 4, 12.1), 2.0, "大廳", "北梯間")
    return p


@pytest.mark.parametrize("kind", KINDS)
def test_walls_round_the_building_change_nothing(kind):
    p = l_shape()
    if kind == "curtain_wall":
        unseen(p, kind, (0, 12), (0, 0), (12, 0))
        unseen(p, kind, (12, 4), (4, 4), (4, 12))
    else:
        for a, b in (((0, 12), (0, 0)), ((0, 0), (12, 0)), ((12, 4), (4, 4)), ((4, 4), (4, 12))):
            unseen(p, kind, a, b)
    out = p.run()
    assert repeated(out, "大廳") == repeated(l_shape().run(), "大廳") and repeated(out, "大廳")["status"] == "computed"
    assert of_story(out)["in_the_way"] == [] and not any("unseen_walls" in w for w in out["warnings"])


def test_the_box_shows_to_which_side_an_outer_wall_bulges():
    """The angle alone would have the wall bulge into the corridor."""
    p = corridor_plan()
    guid = unseen(p, "curved_wall", (-10, 0), (10, 0), angle=-0.6)
    p.m.boxes3d = {}
    assert repeated(p.run(), "走廊")["status"] != "computed"
    p.m.boxes3d[guid] = {"xMin": -10, "xMax": 10, "yMin": -1.6, "yMax": 0, "zMin": 0, "zMax": 3}
    assert repeated(p.run(), "走廊") == repeated(corridor_plan().run(), "走廊")


def halved(kind):
    """The corridor in two zones and a wall with a door between them."""
    p = Plan()
    p.zone("西段", -10, 0, -0.1, 2)
    p.zone("東段", 0.2, 0, 10, 2)
    p.zone("西梯間", -13, 0, -10.2, 2)
    p.zone("東梯間", 10.2, 0, 13, 2)
    p.door("D-W", p.wall(-10.1, 0, -10.1, 2), 1.0, "西段", "西梯間")
    p.door("D-E", p.wall(10.1, 0, 10.1, 2), 1.0, "東段", "東梯間")
    wall = p.wall(0, 0, 0, 2) if kind == "straight" else unseen(p, kind, (0, 0), (0, 2), angle=0.05)
    p.door("D-M", wall, 1.0, "西段", "東段")
    return p


@pytest.mark.parametrize("kind", ["curved_wall", "polygonal_wall"])
def test_a_path_through_the_door_of_such_a_wall_counts(kind):
    out, straight = halved(kind).run(), halved("straight").run()
    for zone in ("西段", "東段"):
        assert repeated(out, zone)["status"] == "computed" and "unseen_walls_in_the_way" not in repeated(out, zone)
        assert pair(out, zone)["max_repeated_m"] == pytest.approx(pair(straight, zone)["max_repeated_m"], abs=0.1)
    assert of_story(out)["in_the_way"] == []


@pytest.mark.parametrize("panel, passes", [({}, True), ({"name": "Door 90"}, True), ({"name": "Main"}, False),
                                           ({"z": 2.4}, False)])
def test_a_path_through_the_door_panel_of_a_curtain_wall_counts(panel, passes):
    """Its doors are panels. One zone on both sides, so paths take no notice of the wall: those beside the door meet
    the glass."""
    p = corridor_plan()
    guid = unseen(p, "curtain_wall", (0, 0), (0, 2))
    door_panel(p, guid, (0.05, 0.55), (0.05, 1.45), **panel)
    out = p.run()
    r = repeated(out, "走廊")
    if not passes:
        assert r["status"] == "undetermined" and of_story(out)["doors_in_curtain_walls"] == []
        return
    assert r["status"] == "incomplete" and pair(out, "走廊")["max_repeated_m"] == pytest.approx(2.35, abs=0.01)
    # The lines y = 0.125, 0.375, 1.625 and 1.875 of the eight run beside the door, which is 0.55 to 1.45.
    assert r["points_not_determined"] == r["points_with_two_stairs"] == 320
    (door,) = of_story(out)["doors_in_curtain_walls"]
    assert (door["guid"], door["x"], door["y"], door["width_m"]) == (guid, 0.05, 1.0, 0.9)


@pytest.mark.parametrize("off", [0.01, -0.01])
def test_a_start_point_next_to_the_wall_is_on_one_side_of_it(off):
    p = corridor_plan()
    unseen(p, "curtain_wall", (0.125 + off, 0), (0.125 + off, 2))
    r = repeated(p.run(), "走廊")
    assert r["points_not_determined"] == r["sample_points"]


def test_a_second_crossing_beside_the_door_is_not_excused():
    """Through the door panel at y = 1 and back through the glass of the return of the same wall."""
    p = corridor_plan()
    guid = unseen(p, "curtain_wall", (0, 0), (0, 2), (3, 2), (3, 0))
    door_panel(p, guid, (0, 0.55), (0, 1.45))
    r = repeated(p.run(), "走廊")
    assert r["status"] == "undetermined" and r["unseen_walls_in_the_way"][0]["points"] == r["sample_points"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_wall_elsewhere_leaves_the_other_zones_alone(kind):
    def plan():
        p = corridor_plan()
        p.zone("房間", -3, 2.2, 3, 6)
        p.door("D-R", p.wall(-3, 2.1, 3, 2.1), 3.0, "房間", "走廊")
        return p

    p = plan()
    guid = unseen(p, kind, (-3, 4), (3, 4))
    out, before = p.run(), plan().run()
    assert repeated(out, "走廊") == repeated(before, "走廊") and repeated(out, "走廊")["status"] == "computed"
    r = repeated(out, "房間")
    assert r["status"] == out["repeated_distance"]["status"] == "incomplete"
    behind = sum(y > 4 for y in (2.375 + 0.25 * n for n in range(15))) * 24
    assert abs(r["points_not_determined"] - behind) <= 24 and pair(out, "房間")["start_point"]["y"] < 4.1
    assert [w["guid"] for w in r["unseen_walls_in_the_way"]] == [guid]


def two_lanes(kind=None):
    """A hall with both stairs at the east end, one behind the other: a wall between the two paths, met by neither."""
    p = Plan()
    p.zone("大廳", 0, 0, 12, 3)
    p.zone("甲梯間", 12.2, 0, 15, 1.4)
    p.zone("乙梯間", 12.2, 1.6, 15, 3)
    p.wall(12.2, 1.5, 15, 1.5)
    east = p.wall(12.1, 0, 12.1, 3)
    p.door("D-A", east, 0.6, "大廳", "甲梯間")
    p.door("D-B", east, 2.4, "大廳", "乙梯間")
    if kind == "straight":
        p.wall(4, 1.5, 12, 1.5)
    elif kind:
        p.guids = [unseen(p, kind, (4, 1.5), (12, 1.5), angle=0.02)]
    return p


@pytest.mark.parametrize("kind", KINDS)
def test_a_wall_between_the_two_paths_counts_too(kind):
    """Start points in line with the wall reach either stair without going through it, but the wall decides how much of
    the two paths is repeated."""
    r = repeated(two_lanes(kind).run(), "大廳")
    alone = pair(two_lanes("straight").run(), "大廳")["max_repeated_m"]
    assert pair(two_lanes().run(), "大廳")["max_repeated_m"] > alone + 5
    assert r["status"] == "undetermined" and r["points_not_determined"] == r["sample_points"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_wall_on_the_open_edge_of_a_stair_counts(kind):
    """The stair zone touches the corridor, so the path ends on the wall without crossing it."""
    p = Plan()
    p.zone("走廊", -10, 0, 10, 2)
    p.zone("西梯間", -13, 0, -10.2, 2)
    p.zone("東梯間", 10, 0, 13, 2)
    p.door("D-W", p.wall(-10.1, 0, -10.1, 2), 1.0, "走廊", "西梯間")
    assert repeated(p.run(), "走廊")["status"] == "computed"
    unseen(p, kind, (10, 0), (10, 2), angle=0.05)
    r = repeated(p.run(), "走廊")
    assert r["status"] == "undetermined" and r["points_not_determined"] == r["sample_points"]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("gap", [0, 0.03])
def test_a_wall_that_fills_an_opening_is_met_at_its_very_end(kind, gap):
    """Out of the room paths turn at the corners (-1, 0) and (1, 0) of the opening, where the wall ends."""
    p = corridor_plan()
    p.zone("房間", -1, -8, 1, 0)
    unseen(p, kind, (-1 + gap, 0), (1 - gap, 0), angle=0.05)
    out = p.run()
    assert repeated(out, "走廊")["status"] == "computed"
    r = repeated(out, "房間")
    assert r["status"] == "undetermined" and r["points_not_determined"] == r["sample_points"]


def test_the_way_to_the_only_stair_counts_too():
    p = corridor_plan()
    unseen(p, "curtain_wall", (0, 0), (0, 2))
    p.m.elements[p.zones["西梯間"]]["details"]["name"] = "倉庫"
    r = repeated(p.run(), "走廊")
    assert r["status"] == "undetermined" and r["points_with_one_stair"] == 320 == r["points_not_determined"]


def test_a_third_stair_behind_such_a_wall_counts_only_where_it_is_paired():
    """The zones meet, so paths go through the curtain wall between them. To the south stair it is 26 m or more."""
    p = corridor_plan()
    p.zone("後場", -1, -26, 1, 0)
    unseen(p, "curtain_wall", (-1, 0), (1, 0))
    p.zone("南梯間", -1, -29, 1, -26.2)
    p.door("D-S", p.wall(-1, -26.1, 1, -26.1), 1.0, "後場", "南梯間")
    out = p.run()
    assert repeated(out, "走廊")["status"] == "computed" and pair(out, "走廊", "nearest_pair")["max_repeated_m"] < 2.4
    assert repeated(out, "後場")["points_not_determined"] == repeated(out, "後場")["sample_points"]
    near = p.run(limit_m=21)
    assert repeated(near, "走廊")["status"] == "computed" and of_story(near)["in_the_way"]


def test_points_in_the_body_of_a_polygonal_wall_are_left_out():
    p = corridor_plan()
    guid = unseen(p, "polygonal_wall", (-10, 0.3), (10, 0.3))
    out = p.run()
    assert repeated(out, "走廊")["points_inside_walls"] == 80 and guid


@pytest.mark.parametrize("kind", ["polygonal_wall", "curtain_wall"])
def test_a_wall_whose_position_cannot_be_read_is_listed(kind):
    p = corridor_plan()
    guid = unseen(p, kind, (0, 0), (0, 2))
    p.m.elements[guid]["details"].pop("polygonOutline", None)
    p.m.elements[guid]["details"].pop("referenceLine", None)
    p.m.boxes3d = {}
    out = p.run()
    unread = of_story(out)["not_included"]
    assert unread["count"] == 1 and [(w["guid"], w["kind"]) for w in unread["walls"]] == [(guid, kind)]
    assert repeated(out, "走廊")["status"] == "computed" and any("unseen_walls.not_included" in w for w in out["warnings"])
    # A wide box does not say where in it the wall stands; a thin one does.
    p.m.boxes3d[guid] = {"xMin": -4, "xMax": 4, "yMin": 0, "yMax": 2, "zMin": 0, "zMax": 3}
    assert of_story(p.run())["not_included"]["count"] == 1
    p.m.boxes3d[guid] = {"xMin": -0.1, "xMax": 0.1, "yMin": 0, "yMax": 2, "zMin": 0, "zMax": 3}
    out = p.run()
    assert of_story(out)["not_included"]["count"] == 0 and repeated(out, "走廊")["status"] == "undetermined"


def test_other_stories_and_the_plain_walking_distance_are_left_alone():
    p = corridor_plan()
    before = p.run(repeated_distance=False)
    guid = unseen(p, "curtain_wall", (0, 0), (0, 2))
    assert p.run(repeated_distance=False) == before
    p.m.add_story(1, "2F", 3.0)
    p.m.elements[guid]["floorIndex"] = 1
    assert of_story(p.run())["count"] == 0


def through(out):
    return [w for w in out["warnings"] if "max_walking_m (" in w]


@pytest.mark.parametrize("kind", KINDS)
def test_the_plain_walking_distance_says_which_wall_its_path_goes_through(kind):
    """A wall across the corridor in front of the west half of it: the room's path to the east stair does not meet it."""
    def plan():
        p = room_between(corridor_plan(), x=5.0)
        p.m.elements[p.zones["西梯間"]]["details"]["name"] = "倉庫"
        return p

    p = plan()
    guid = unseen(p, kind, (-3, 0), (-3, 2))
    out, before = p.run(repeated_distance=False), plan().run(repeated_distance=False)
    assert row(out, "走廊")["max_walking_through_walls"] == [guid]
    assert "max_walking_through_walls" not in row(out, "房間") and row(out, "倉庫")["max_walking_through_walls"] == [guid]
    assert [w.split(":")[0] for w in through(out)] == ["Zone 倉庫", "Zone 走廊"]  # longest first
    assert all(guid in w and kind in w for w in through(out))
    assert [r.get("max_walking_m") for r in out["zones"]] == [r.get("max_walking_m") for r in before["zones"]]
    assert through(p.run()) == through(out)  # the same with the repeated distance


@pytest.mark.parametrize("kind", KINDS)
def test_a_wall_no_path_goes_through_is_not_mentioned(kind):
    p = corridor_plan()
    unseen(p, kind, (-3, 4), (3, 4))
    assert p.run(repeated_distance=False) == corridor_plan().run(repeated_distance=False)


def test_a_path_through_the_door_of_a_curved_wall_is_not_mentioned():
    assert through(halved("curved_wall").run(repeated_distance=False)) == []


def test_walls_whose_position_cannot_be_read_make_one_warning():
    p = corridor_plan()
    guids = [unseen(p, "curtain_wall", (x, 0), (x, 2)) for x in (0, 3)]
    for guid in guids:
        p.m.elements[guid]["details"].pop("referenceLine")
    p.m.boxes3d = {}
    (warning,) = [w for w in p.run(repeated_distance=False)["warnings"] if "could not be read, so no path" in w]
    assert "2 wall(s)" in warning and all(g in warning for g in guids)


def test_without_such_walls_only_the_curtain_walls_are_asked_for():
    """What the check costs on a floor that has none of the three kinds."""
    p = corridor_plan()
    calls, ask = [], p.m.tapir
    p.m.tapir = lambda port, command, params=None: calls.append((command, (params or {}).get("elementType"))) or \
        ask(port, command, params)
    p.run(repeated_distance=False)
    assert calls.count(("GetElementsByType", "Wall")) == 1 and calls.count(("GetElementsByType", "CurtainWall")) == 1


def one_way_out():
    """A hall 8 by 0.5 with its stair zone against it: the way out runs along y = 0.125."""
    p = Plan()
    p.zone("大廳", 0, 0, 8, 0.5)
    p.zone("東梯間", 8, 0, 9, 0.5)
    return p


def plain(p):
    return p.run(repeated_distance=False)


def test_a_path_that_stays_inside_the_body_of_a_polygonal_wall_is_mentioned():
    p = one_way_out()
    guid = body(p, (-0.2, -0.2), (9, -0.2), (9, 0.7), (-0.2, 0.7))
    out = plain(p)
    assert row(out, "大廳")["max_walking_through_walls"] == [guid] and guid in through(out)[0]
    assert row(out, "大廳")["max_walking_m"] == row(plain(one_way_out()), "大廳")["max_walking_m"]


def not_checked(out):
    return [w for w in out["warnings"] if "could not be read, so no path" in w]


@pytest.mark.parametrize("kind, field, value", [
    ("curtain_wall", "referenceLine", [{"x": 4}, {"x": 4, "y": 0.7}]),
    ("curtain_wall", "referenceLine", [{"x": 4, "y": 0}, {"x": 4, "y": 1e-9}]),
    ("curved_wall", "begCoordinate", {"x": 4}),
    ("polygonal_wall", "polygonOutline", [{"x": 4}, {"x": 5, "y": 0}, {"x": 5, "y": 1}]),
    ("polygonal_wall", "polygonOutline", [{"x": x, "y": 0.4} for x in (4, 4, 4, 4)]),
    ("polygonal_wall", "polygonArcs", [{"begIndex": 0}]),
])
def test_a_wall_with_incomplete_coordinates_is_one_whose_position_cannot_be_read(kind, field, value):
    p = one_way_out()
    guid = unseen(p, kind, (4, -0.2), (4, 0.7))
    p.m.elements[guid]["details"][field] = value
    p.m.boxes3d = {}
    before = row(plain(one_way_out()), "大廳")["max_walking_m"]
    for repeated_too in (False, True):
        out = p.run(repeated_distance=repeated_too)
        assert row(out, "大廳")["max_walking_m"] == before
        (warning,) = not_checked(out)
        assert guid in warning


@pytest.mark.parametrize("box", [{"xMin": 3.9}, {"xMin": "a", "yMin": 0, "xMax": 4, "yMax": 1}])
def test_a_box_with_missing_values_is_not_used(box):
    p = one_way_out()
    guid = unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
    p.m.elements[guid]["details"].clear()
    p.m.boxes3d = {guid: box}
    (warning,) = not_checked(plain(p))
    assert guid in warning


def test_a_door_panel_with_incomplete_coordinates_is_no_door():
    p = one_way_out()
    guid = unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
    door_panel(p, guid, (4, 0), (4, 0.35))
    (panel,) = p.m.elements[guid]["panels"]
    del p.m.elements[panel]["details"]["polygonCoordinates"][0]["y"]
    assert row(plain(p), "大廳")["max_walking_through_walls"] == [guid]


def failing(p, command, element_type=None):
    ask = p.m.tapir

    def tapir(port, name, params=None):
        asked = [e["elementId"]["guid"] for e in (params or {}).get("elements", [])]
        if name == command and (element_type is None or (params or {}).get("elementType") == element_type or
                                any(p.m.elements[g]["type"] == element_type for g in asked if g in p.m.elements)):
            raise RuntimeError(f"{name} unavailable")
        return ask(port, name, params)

    p.m.tapir = tapir
    return p


@pytest.mark.parametrize("command", ["GetElementsByType", "GetDetailsOfElements"])
def test_curtain_walls_that_cannot_be_queried_leave_the_distance_and_say_so(command):
    p = one_way_out()
    unseen(p, "curtain_wall", (2, -0.2), (2, 0.7))
    polygonal = unseen(p, "polygonal_wall", (4, -0.2), (4, 0.7))
    before = row(plain(one_way_out()), "大廳")["max_walking_m"]
    out = plain(failing(p, command, "CurtainWall"))
    assert row(out, "大廳")["max_walking_m"] == before
    assert row(out, "大廳")["max_walking_through_walls"] == [polygonal]  # the other walls are still checked
    assert len([w for w in out["warnings"] if "curtain walls were not checked" in w]) == 1


@pytest.mark.parametrize("command", ["GetElementsByType", "GetDetailsOfElements"])
def test_curtain_walls_that_cannot_be_queried_give_no_repeated_length(command):
    p = corridor_plan()
    unseen(p, "curtain_wall", (0, 0), (0, 2))
    before = row(plain(corridor_plan()), "走廊")["max_walking_m"]
    out = failing(p, command, "CurtainWall").run()
    r, story = repeated(out, "走廊"), out["repeated_distance"]
    assert row(out, "走廊")["max_walking_m"] == before
    assert r["status"] == story["status"] == "undetermined" and "max_repeated_m" not in str(story) + str(r)
    assert r["points_not_determined"] == r["sample_points"] > 0 and r["points_with_two_stairs"] == 0
    assert "curtain walls could not be read" in r["reason"] and "not a pass" in r["reason"]
    assert story["reason"] == r["reason"] and story["zones_with_points_not_determined"] == ["走廊"]
    assert len([w for w in out["warnings"] if "curtain walls were not checked" in w]) == 1


def test_a_check_that_breaks_down_leaves_the_distance_and_says_so(monkeypatch):
    def broken(*args, **kwargs):
        raise ZeroDivisionError("broken")

    monkeypatch.setattr(Unseen, "met_by", broken)
    p = one_way_out()
    unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
    out = plain(p)
    assert row(out, "大廳")["max_walking_m"] == row(plain(one_way_out()), "大廳")["max_walking_m"]
    assert len([w for w in out["warnings"] if "could not be checked" in w]) == 1


def test_crossings_found_before_the_walls_are_carried_to_the_floor_are_not_kept():
    """The walking distance asks before close_to() adds the gap at the end of a wall; the repeated distance after."""
    route = Line([(0.125, 0.02), (1, 0.02), (2, 0.02), (3, 0.02)])
    walls = Unseen([UnseenWall("W", "W", "curtain_wall", line=[(2.5, 0.04), (2.5, 1)])], 0.25, (0, 0))
    assert walls.met_by(route) == set()
    walls.close_to(Space({"大廳": [[(0, 0), (4, 0), (4, 1), (0, 1)]]}, [], [], 0.5, 0.05))
    assert walls.met_by(route) == {0}


def tunnel():
    """A hall that lies in the body of a wall, all of it in front of a door through that wall."""
    p = Plan()
    p.zone("大廳", 0, 0, 1, 0.5)
    p.zone("東梯間", 1.25, 0, 2, 0.5)
    guid = body(p, (-0.2, -1), (1.22, -1), (1.22, 1.35), (-0.2, 1.35))
    p.m.elements[guid]["details"].update(begCoordinate={"x": 1.15, "y": -1}, endCoordinate={"x": 1.15, "y": 1.35})
    p.door("D1", guid, 1.25, "大廳", "東梯間", width=0.9)
    return p


def along_the_face(y):
    p = one_way_out()  # the way out runs along y = 0.125
    body(p, (-0.2, y), (9, y), (9, 0.7), (-0.2, 0.7))
    return p


@pytest.mark.parametrize("repeated_too", [False, True])
def test_a_path_along_the_face_or_in_a_doorway_of_a_polygonal_wall_is_not_mentioned(repeated_too):
    for p in (along_the_face(0.125), along_the_face(0.11), along_the_face(0.126), tunnel()):
        out = p.run(repeated_distance=repeated_too)
        assert through(out) == [] and all("max_walking_through_walls" not in r for r in out["zones"])
    assert through(along_the_face(0.1).run(repeated_distance=repeated_too))  # 2.5 cm inside the wall


@pytest.mark.parametrize("breaking", ["met_by", "not_clear_of"])
def test_a_walking_check_that_breaks_down_leaves_the_repeated_distance(breaking, monkeypatch):
    def plan():
        p = room_between(corridor_plan())
        unseen(p, "curtain_wall", (-3, 4), (3, 4))
        return p

    clean = plan().run()
    # Only the check of the walking distance fails: it is the first to ask, before the walls are carried to the floor.
    works = getattr(Unseen, breaking)

    def broken(self, *args):
        if self.edges is None:
            raise RuntimeError("broken")
        return works(self, *args)

    monkeypatch.setattr(Unseen, breaking, broken)
    out = plan().run()
    assert [r["repeated"] for r in out["zones"]] == [r["repeated"] for r in clean["zones"]]
    assert out["repeated_distance"] == clean["repeated_distance"]
    assert len([w for w in out["warnings"] if "could not be checked" in w]) == 1


@pytest.mark.parametrize("points, deep, expected", [
    ([(-1, 0.01), (1, 0.01)], 0.04, False),  # 1 cm inside the face all along
    ([(-1, 0.025), (1, 0.025)], 0.06, True),
    ([(0, 0.01), (0, -1)], 0.03, False),  # starts 1 cm inside the wall and leaves it
    ([(0, -1), (0, 1)], 0.005, True),  # through a wall far thinner than the tolerance
    ([(0, 0.0), (0, 1)], 0.005, False),  # starts on a face
    ([(-3, 0.06), (0, 0.06), (1, 0.06)], 0.06, False),  # in through a corner and ends on the far face
])
def test_a_route_is_not_clear_of_a_polygonal_wall_deep_in_it_or_through_it(points, deep, expected):
    ring = [(-2, 0), (2, 0), (2, deep), (-2, deep)]
    walls = Unseen([UnseenWall("W", "W", "polygonal_wall", ring=ring)], 0.25, (0, 0))
    assert bool(walls.not_clear_of(Line(points))) == expected


def panel_warnings(out):
    return [w for w in out["warnings"] if "door data" in w]


@pytest.mark.parametrize("spoil", [
    lambda d: d["polygonCoordinates"][0].pop("y"),
    lambda d: d["polygonCoordinates"][0].pop("z"),
    lambda d: d.pop("polygonCoordinates"),
    lambda d: d.pop("className"),
    lambda d: d.clear(),
])
def test_a_door_panel_that_cannot_be_read_is_said(spoil):
    for repeated_too in (False, True):
        p = one_way_out()
        guid = unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
        p.m.elements[guid]["id"] = "CW-1"
        door_panel(p, guid, (4, 0), (4, 0.35))
        assert panel_warnings(p.run(repeated_distance=repeated_too)) == []
        spoil(p.m.elements[p.m.elements[guid]["panels"][0]]["details"])
        (warning,) = panel_warnings(p.run(repeated_distance=repeated_too))
        assert "CW-1" in warning and guid in warning


def test_a_panel_that_is_no_door_needs_no_warning():
    p = one_way_out()
    guid = unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
    door_panel(p, guid, (4, 0), (4, 0.35), name="Main")
    del p.m.elements[p.m.elements[guid]["panels"][0]]["details"]["polygonCoordinates"][0]["y"]
    assert panel_warnings(plain(p)) == []


def test_door_panels_that_cannot_be_queried_are_said():
    p = one_way_out()
    guid = unseen(p, "curtain_wall", (4, -0.2), (4, 0.7))
    (warning,) = panel_warnings(plain(failing(p, "GetSubelementsOfHierarchicalElements")))
    assert guid in warning
