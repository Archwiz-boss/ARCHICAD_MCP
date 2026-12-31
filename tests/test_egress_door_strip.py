"""check_walking_distance: the strip that carries a path through a door opens the door's own wall only. Offline tests."""

import math

import pytest

from archicad_study_mcp.tools import egress
from fake_archicad import FakeArchicad, g

MARGIN = 0.25 * math.sqrt(2)


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


def build(walls=(), doors=((0, 4.0, ("房間", "安全梯"), 0.9),), zones=None, thickness=0.2, ref=0, boxes=True):
    """A room 0..8 x 0..6 above a stair zone, a door between them in the wall y = -0.1. walls are more walls as
    (x0, y0, x1, y1, thickness[, ref]); doors as (wall number, offset, zone names, width), wall 0 being the door wall.
    The coordinates are where the middle of each wall body runs. ref puts its reference line there (0), on the face to
    the left of start → end (1) or to the right (-1); boxes=False leaves the walls without a 3D box."""
    m = FakeArchicad()
    m.boxes3d = {}
    m.add_story(0, "1F", 0.0)
    ids, wall_ids, n = {}, [], 0
    for name, box in (zones or {"房間": (0, 0, 8, 6), "安全梯": (0, -2.2, 8, -0.2)}).items():
        n += 1
        ids[name] = g(n)
        m.add_element(g(n), "Zone", 0, {"numberStr": "", "name": name, "holes": [], "polygonOutline": rect(*box)})
    for x0, y0, x1, y1, t, *side in [(0, -0.1, 8, -0.1, thickness, ref), *walls]:
        n += 1
        wall_ids.append(g(n))
        at = side[0] if side else 0
        ln = math.dist((x0, y0), (x1, y1))
        dx, dy = -(y1 - y0) / ln * t / 2, (x1 - x0) / ln * t / 2  # half the thickness to the left
        m.add_element(g(n), "Wall", 0, {"begCoordinate": {"x": x0 + dx * at, "y": y0 + dy * at},
                                        "endCoordinate": {"x": x1 + dx * at, "y": y1 + dy * at}, "begThickness": t,
                                        "referenceLineLocation": "Outside" if at else "Center"})
        if boxes:
            xs, ys = (x0 + dx, x0 - dx, x1 + dx, x1 - dx), (y0 + dy, y0 - dy, y1 + dy, y1 - dy)
            m.boxes3d[g(n)] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys), "zMin": 0, "zMax": 3}
    for i, (wall, offset, names, width) in enumerate(doors):
        n += 1
        m.add_element(g(n), "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": wall_ids[wall]},
                                        "width": width, "centerOffset": offset}, eid=f"D{i}")
        m.relations[g(n)] = {"openingRelations": {k: {"guid": ids[z]} for k, z in zip(("fromRoom", "toRoom"), names)}}
    return m


def walked(model, cell_m=0.25):
    out = egress.check_walking_distance_impl(model, 1, "1F", cell_m=cell_m)
    return next(r for r in out["zones"] if r["zone"] == "房間")["max_walking_m"]


@pytest.mark.parametrize("cell_m, gap", [(0.25, 0.3), (0.25, 0.4), (0.25, 0.5), (0.25, 0.6), (0.5, 0.6), (0.5, 1.0)])
def test_a_wall_close_in_front_of_a_door_is_walked_around(cell_m, gap):
    """A wall from x = 1.5 to 6.5 just inside the room. From the corner under (0, 6) the way goes round its end at
    (1.5, gap) and on to the door edge near (3.55, -0.1), not through the wall."""
    found = walked(build(walls=[(1.5, gap, 6.5, gap, 0.2)]), cell_m)
    around = math.dist((cell_m / 2, 6 - cell_m / 2), (1.5, gap)) + math.dist((1.5, gap), (3.55, -0.1))
    assert found >= around
    assert found > walked(build(), cell_m) + 0.9


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
@pytest.mark.parametrize("walls, doors", [
    # a wall at right angles to the door wall, its face flush with the jamb, on each side and both
    ([(4.55, -0.1, 4.55, 2.0, 0.2)], None),
    ([(3.45, -0.1, 3.45, 2.0, 0.2), (4.55, -0.1, 4.55, 2.0, 0.2)], None),
    # a thin mullion, as where a curtain wall meets the door
    ([(4.48, -0.1, 4.48, 1.0, 0.05)], None),
    # the door wall drawn a second time, a finish layer overlapping it, and the wall carried on by another one
    ([(0, -0.1, 8, -0.1, 0.2)], None),
    ([(0, -0.02, 8, -0.02, 0.1)], None),
    ([(4.2, -0.1, 8, -0.1, 0.2)], None),
], ids=["jamb_wall", "both_jambs", "mullion", "drawn_twice", "finish_layer", "carried_on"])
def test_walls_beside_the_door_or_part_of_its_wall_leave_it_open(cell_m, walls, doors):
    plain, found = walked(build(), cell_m), walked(build(walls=walls), cell_m)
    assert found is not None and found == pytest.approx(plain, abs=0.01)


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
def test_a_door_in_the_corner_of_the_room_stays_open(cell_m):
    walls = [(0.0, -0.1, 0.0, 6.0, 0.2)]
    door = ((0, 0.55, ("房間", "安全梯"), 0.9),)
    assert walked(build(walls=walls, doors=door), cell_m) == pytest.approx(walked(build(doors=door), cell_m), abs=0.01)


def two_layers(doors):
    """A wall in two layers, reference lines 0.2 m apart, between a room and a lobby that has the door to the stair."""
    zones = {"房間": (0, 0.2, 8, 6), "前室": (0, -2.2, 8, -0.2), "安全梯": (8.2, -2.2, 11, -0.2)}
    walls = [(0, 0.1, 8, 0.1, 0.2), (8.1, -2.2, 8.1, -0.2, 0.2)]
    return build(walls=walls, doors=(*doors, (2, 1.0, ("前室", "安全梯"), 0.9)), zones=zones)


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
def test_two_walls_back_to_back_with_a_door_in_each_are_walked_through(cell_m):
    both = ((0, 4.0, ("房間", "前室"), 0.9), (1, 4.0, ("房間", "前室"), 0.9))
    assert walked(two_layers(both), cell_m) is not None


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
def test_a_second_layer_without_a_door_of_its_own_closes_the_way(cell_m):
    """Two walls side by side are two walls: the other layer has no opening, so nobody gets through."""
    assert walked(two_layers(((0, 4.0, ("房間", "前室"), 0.9),)), cell_m) is None


def test_a_door_with_no_other_wall_near_blocks_no_move_in_its_strip(monkeypatch):
    found = []
    real = egress._strip_crossings
    monkeypatch.setattr(egress, "_strip_crossings", lambda *a: found.append(real(*a)) or found[-1])
    walked(build(walls=[(5.0, 3.0, 8.0, 3.0, 0.2)]))
    assert found == [{}]


def veneer(thick, thin, with_veneer=True, refs=(0, 0), boxes=True):
    """A structural wall with the door in y = -0.1, a veneer against its room face, and the zones on both sides. Also
    returns where the middle of the veneer runs."""
    face = -0.1 + thick / 2
    zones = {"房間": (0, face + thin, 8, 6), "安全梯": (0, -2.2, 8, -0.1 - thick / 2)}
    y = face + thin / 2
    walls = [(0, y, 8, y, thin, refs[1])] if with_veneer else []
    return build(walls=walls, zones=zones, thickness=thick, ref=refs[0], boxes=boxes), y


def room(model, **kw):
    out = egress.check_walking_distance_impl(model, 1, "1F", **kw)
    return next(r for r in out["zones"] if r["zone"] == "房間"), out


LAYERS = [(0.2, 0.02), (0.2, 0.05), (0.15, 0.05), (0.15, 0.1), (0.12, 0.1), (0.2, 0.1), (0.25, 0.1), (0.1, 0.1),
          (0.2, 0.2)]


@pytest.mark.parametrize("cell_m", [0.1, 0.25, 0.5])
@pytest.mark.parametrize("thick, thin", LAYERS)
def test_a_passage_on_the_veneer_lets_the_way_through(cell_m, thick, thin):
    model, y = veneer(thick, thin)
    for at in (y, y + thin / 2, y + 0.25):  # on the reference line, on the room face, a little into the room
        row, out = room(model, cell_m=cell_m, passages=[{"x": 4.0, "y": at, "width_m": 0.9}])
        assert row["max_walking_m"] is not None, at
        assert out["passages"][0]["wall"] == g(4)  # zones are 1 and 2, the structural wall 3, the veneer 4
    plain, _ = room(veneer(thick, thin, with_veneer=False)[0], cell_m=cell_m)  # as if the veneer were not there
    assert row["max_walking_m"] == pytest.approx(plain["max_walking_m"], abs=cell_m + 0.01)


@pytest.mark.parametrize("y, wall", [(0.0, 4), (-0.01, 3), (0.03, 4), (0.05, 4)])
def test_a_passage_opens_the_wall_whose_body_holds_the_point(y, wall):
    """Structural wall body -0.2..0.0, veneer 0.0..0.05. At the face between them the nearer reference line decides."""
    model, _ = veneer(0.2, 0.05)
    _, out = room(model, passages=[{"x": 4.0, "y": y, "width_m": 0.9}])
    assert out["passages"][0]["wall"] == g(wall)


def test_a_passage_where_a_partition_meets_a_wall_opens_the_wall_that_runs_on():
    """The point is on the reference line of the thick wall where a thinner one ends on it: the thinner one does not
    reach half the passage width to both sides of the point."""
    model = build(walls=[(4.0, -0.1, 4.0, 3.0, 0.1)])
    _, out = room(model, passages=[{"x": 4.0, "y": -0.1, "width_m": 0.9}])
    assert out["passages"][0]["wall"] == g(3)


def test_the_wall_in_front_of_a_door_is_named_with_a_passage_that_works():
    model, y = veneer(0.2, 0.05)
    row, _ = room(model)
    assert row["max_walking_m"] is None
    assert g(4) in row["warning"] and g(3) not in row["warning"]
    assert f"passage x=4.0, y={round(y, 3)}, width_m=0.9" in row["warning"]
    row, _ = room(model, passages=[{"x": 4.0, "y": round(y, 3), "width_m": 0.9}])
    assert row["max_walking_m"] is not None and "warning" not in row


def test_a_room_cut_off_for_another_reason_names_no_wall():
    """No door at all: there is no door for a wall to stand in front of."""
    model = build(walls=[(0, 3.0, 8, 3.0, 0.2)], doors=())
    out_of_reach = egress.check_walking_distance_impl(
        model, 1, "1F", passages=[{"x": 4.0, "y": -0.1, "width_m": 0.9}])
    text = next(r for r in out_of_reach["zones"] if r["zone"] == "房間")["warning"]
    assert "stands in front" not in text


# 1: the reference line on the room face of its wall, 0: in its middle, -1: on the face away from the room
SIDES = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1)]


@pytest.mark.parametrize("cell_m", [0.1, 0.25, 0.5])
@pytest.mark.parametrize("refs", SIDES)
def test_a_wall_without_an_opening_blocks_wherever_the_reference_lines_are(cell_m, refs):
    for thick, thin in ((0.2, 0.05), (0.15, 0.1), (0.2, 0.2)):
        row, _ = room(veneer(thick, thin, refs=refs)[0], cell_m=cell_m)
        assert row["max_walking_m"] is None, (thick, thin)


@pytest.mark.parametrize("cell_m", [0.1, 0.25, 0.5])
@pytest.mark.parametrize("refs", SIDES)
def test_a_passage_on_the_veneer_works_wherever_the_reference_lines_are(cell_m, refs):
    for thick, thin in ((0.2, 0.05), (0.15, 0.1), (0.12, 0.1), (0.2, 0.2)):
        model, y = veneer(thick, thin, refs=refs)
        row, out = room(model, cell_m=cell_m, passages=[{"x": 4.0, "y": y, "width_m": 0.9}])
        assert row["max_walking_m"] is not None, (thick, thin)
        assert out["passages"][0]["wall"] == g(4) and out["passages"][0]["wall_assumed"] is False


@pytest.mark.parametrize("refs", SIDES)
def test_the_point_in_the_warning_is_in_the_middle_of_that_wall_and_works(refs):
    model, y = veneer(0.2, 0.1, refs=refs)
    row, _ = room(model)
    assert f"passage x=4.0, y={round(y, 3)}, width_m=0.9" in row["warning"] and "smaller cell_m" in row["warning"]
    row, out = room(model, passages=[{"x": 4.0, "y": round(y, 3), "width_m": 0.9}])
    assert out["passages"][0]["wall"] == g(4) and row["max_walking_m"] is not None


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
@pytest.mark.parametrize("refs", SIDES)
def test_one_wall_drawn_twice_stays_open_whichever_face_carries_the_reference_line(cell_m, refs):
    found = walked(build(walls=[(0, -0.1, 8, -0.1, 0.2, refs[1])], ref=refs[0]), cell_m)
    assert found is not None


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
def test_two_walls_with_one_reference_line_and_their_bodies_on_either_side_are_two_walls(cell_m):
    model = build(walls=[(0, 0.1, 8, 0.1, 0.2, -1)], ref=1)  # both reference lines on the face at y = 0
    assert walked(model, cell_m) is None


def test_with_no_3d_box_the_wall_blocks_and_the_result_says_it_is_an_assumption():
    model, _ = veneer(0.2, 0.05, refs=(1, 0), boxes=False)
    row, out = room(model)
    assert row["max_walking_m"] is None and "may be part of the door's own wall" in row["warning"]
    text = " ".join(out["warnings"])
    assert "Assumption" in text and g(4) in text and "3D box" in text
    # a wall drawn twice is blocked too: with no box it cannot be told from two walls on either side of one line
    row, out = room(build(walls=[(0, -0.1, 8, -0.1, 0.2, 1)], ref=-1, boxes=False))
    assert row["max_walking_m"] is None and "Assumption" in " ".join(out["warnings"])


def test_a_wall_that_only_carries_on_the_door_wall_needs_no_box():
    """The door wall split in two beside the opening: the second piece does not run in front of the door."""
    model = build(walls=[(4.5, -0.1, 8, -0.1, 0.2, 1)], ref=1, boxes=False)
    row, out = room(model)
    assert row["max_walking_m"] is not None and "Assumption" not in " ".join(out["warnings"])


def test_a_passage_chosen_without_a_3d_box_is_marked():
    model, y = veneer(0.2, 0.05, refs=(1, 0), boxes=False)
    _, out = room(model, passages=[{"x": 4.0, "y": y, "width_m": 0.9}])
    assert out["passages"][0]["wall_assumed"] is True
    assert "wall_assumed" in " ".join(out["warnings"])
    _, out = room(build(boxes=False), passages=[{"x": 2.0, "y": -0.1, "width_m": 0.9}])  # only one wall there
    assert out["passages"][0]["wall_assumed"] is False


@pytest.mark.parametrize("walls", [1, 4])
def test_the_3d_boxes_are_read_in_one_call(walls):
    more = [(0, 2.0 + k, 8, 2.0 + k, 0.1, 1) for k in range(walls)]
    model = build(walls=more, ref=1)
    calls, real = [], model._t_Get3DBoundingBoxes
    model._t_Get3DBoundingBoxes = lambda p: calls.append(len(p["elements"])) or real(p)
    room(model, passages=[{"x": 4.0, "y": 2.0, "width_m": 0.9}])
    assert calls == [walls + 1]


@pytest.mark.parametrize("change", [lambda rows: rows + rows[-1:], lambda rows: rows[:-1]], ids=["one_more", "one_less"])
def test_boxes_that_do_not_match_the_walls_asked_for_are_all_unread(change):
    """Rows are matched to walls by order. One wall drawn twice stays open with its boxes, and is blocked and reported
    as an assumption without them."""
    model = build(walls=[(0, -0.1, 8, -0.1, 0.2, 1)], ref=-1)
    assert room(model)[0]["max_walking_m"] is not None
    real = model._t_Get3DBoundingBoxes
    model._t_Get3DBoundingBoxes = lambda p: {"boundingBoxes3D": change(real(p)["boundingBoxes3D"])}
    row, out = room(model)
    assert row["max_walking_m"] is None
    assert "Assumption" in " ".join(out["warnings"])


def layered_exit(outer_relations=("房間",)):
    """Two layers, each with a door at the same place, and the outer one alone designated as the exit. The inner door
    has a zone on one side only."""
    zones = {"房間": (0, 0.2, 8, 6)}
    return build(walls=[(0, 0.1, 8, 0.1, 0.2)], zones=zones,
                 doors=((0, 4.0, outer_relations, 0.9), (1, 4.0, ("房間",), 0.9)))


@pytest.mark.parametrize("cell_m", [0.25, 0.5])
@pytest.mark.parametrize("outer", [("房間",), ()])
def test_an_undesignated_door_in_front_is_not_called_a_wall_with_no_opening(cell_m, outer):
    model = layered_exit(outer)
    row, _ = room(model, cell_m=cell_m, exit_doors=["D0"])
    text = row["warning"]
    assert row["max_walking_m"] is None and "with no opening" not in text
    assert "not designated as an exit" in text and f"id=D1 guid={g(5)}" in text and "passages" in text
    row, _ = room(model, cell_m=cell_m, exit_doors=["D0"], passages=[{"x": 4.0, "y": 0.1, "width_m": 0.9}])
    assert row["max_walking_m"] is not None


def test_a_door_elsewhere_in_the_wall_in_front_leaves_it_a_wall_with_no_opening():
    zones = {"房間": (0, 0.2, 8, 6)}
    model = build(walls=[(0, 0.1, 8, 0.1, 0.2)], zones=zones,
                  doors=((0, 4.0, ("房間",), 0.9), (1, 1.0, ("房間",), 0.9)))
    row, _ = room(model, exit_doors=["D0"])
    assert "with no opening" in row["warning"] and "not designated" not in row["warning"]


@pytest.mark.parametrize("cell_m", [0.1, 0.25, 0.5])
@pytest.mark.parametrize("walls", [((0, 0.025, 8, 0.025, 0.05), (0, 0.075, 8, 0.075, 0.05)),
                                   ((0, 0.05, 8, 0.05, 0.1), (0, 0.25, 8, 0.25, 0.1))])
def test_all_walls_in_front_of_a_door_are_named_at_once(cell_m, walls):
    face = max(y + t / 2 for _, y, _, _, t in walls)
    model = build(walls=walls, zones={"房間": (0, face, 8, 6), "安全梯": (0, -2.2, 8, -0.2)})
    row, _ = room(model, cell_m=cell_m)
    assert row["max_walking_m"] is None
    assert g(4) in row["warning"] and g(5) in row["warning"] and g(3) not in row["warning"]
    passages = [{"x": 4.0, "y": y, "width_m": 0.9} for _, y, _, _, _ in walls]
    row, _ = room(model, cell_m=cell_m, passages=passages)
    assert row["max_walking_m"] is not None


@pytest.mark.parametrize("cell_m, over", [(0.25, 0.2), (0.5, 0.3), (0.1, 0.25)])
def test_an_outline_that_runs_past_a_wall_line_is_named_as_the_reason(cell_m, over):
    """The room's outline goes a little past the middle of its far wall: the cells out there cannot be reached."""
    wall = [(0, 6.0, 8, 6.0, 0.2)]
    row, _ = room(build(walls=wall, zones={"房間": (0, 0, 8, 6 + over), "安全梯": (0, -2.2, 8, -0.2)}), cell_m=cell_m)
    text = row["warning"]
    assert row["max_walking_m"] is None and "check doors" not in text
    assert g(4) in text and "zone outline" in text and "wall face" in text
    fine = build(walls=wall, zones={"房間": (0, 0, 8, 5.9), "安全梯": (0, -2.2, 8, -0.2)})
    assert room(fine, cell_m=cell_m)[0]["max_walking_m"] is not None


def test_a_room_cut_in_two_by_a_wall_is_not_blamed_on_its_outline():
    model = build(walls=[(0, 3.0, 8, 3.0, 0.2)])
    row, _ = room(model)
    assert row["max_walking_m"] is None and "zone outline" not in row["warning"]
