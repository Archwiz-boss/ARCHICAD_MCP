"""Clear dimensions of rooms: every room shape, with values worked out by hand from the walls drawn here.

The basic room: Zone 101 from (0, 0) to (4, 3). Structural walls 0.2 m thick stand outside it, thin finish walls 0.02 m
thick inside it, so the clear size is 4 x 3 to the structure and 3.96 x 2.96 to the finish."""

import math
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import room_dimensions as rooms
from archicad_study_mcp.tools.write_previews import PreviewInputError
from fake_archicad import FakeArchicad, g

COMMAND = "CreateAssociativeDimensions"
ZONE = g(1)
BASE, TILE = 1, 2  # layer indexes


def pt(x, y):
    return {"x": x, "y": y}


def add_wall(gw, n, name, beg, end, t, side, ref="Outside", layer=BASE, floor=0, **details):
    """A wall whose body lies left (+1), right (-1) or on both sides (0) of its reference line."""
    ln = math.dist(beg, end)
    nx, ny = -(end[1] - beg[1]) / ln, (end[0] - beg[0]) / ln
    at = {off: (beg[0] + nx * off, beg[1] + ny * off) for off in ((-t / 2, t / 2) if side == 0 else (0.0, side * t))}
    off = sorted(at)  # right face, left face
    outside = {"Outside": 0.0, "Inside": side * t}.get(ref, off[0] if details.get("flipped") else off[1])
    gw.add_element(g(n), "Wall", floor, {
        "geometryType": "Straight", "begCoordinate": pt(*beg), "endCoordinate": pt(*end), "begThickness": t,
        "height": 3.0, "bottomOffset": 0.0, "referenceLineLocation": ref, "offset": 0.0} | details, eid=name)
    gw.elements[g(n)] |= {"layer": layer, "faces": {
        10: at[outside], 20: at[next(o for o in off if o != outside)]}}
    corners = [(p[0] + nx * o, p[1] + ny * o) for p in (beg, end) for o in off]
    xs, ys = zip(*corners)
    gw.boxes3d[g(n)] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys)}


def add_column(gw, n, name, corners, floor=0, **details):
    xs, ys = zip(*corners)
    gw.add_element(g(n), "Column", floor, {
        "origin": pt(sum(xs) / 4, sum(ys) / 4), "width": 0.4, "depth": 0.4, "height": 3.0, "bottomOffset": 0.0,
        "circleBased": False, "isSlanted": False, "veneer": {"thickness": 0.0}} | details, eid=name)
    gw.elements[g(n)] |= {"layer": BASE, "snaps": list(corners)}
    gw.boxes3d[g(n)] = {"xMin": min(xs), "xMax": max(xs), "yMin": min(ys), "yMax": max(ys)}


def square(x, y, half=0.2):
    return [(x - half, y - half), (x + half, y - half), (x + half, y + half), (x - half, y + half)]


def add_zone(gw, guid, number, corners, **details):
    gw.add_element(guid, "Zone", 0, {"name": "Room", "numberStr": number, "height": 3.0, "bottomOffset": 0.0,
                                     "polygonOutline": [pt(*c) for c in corners]} | details)


def structure(gw):
    add_wall(gw, 11, "S", (0, 0), (4, 0), 0.2, -1)
    add_wall(gw, 12, "E", (4, 0), (4, 3), 0.2, -1)
    add_wall(gw, 13, "N", (4, 3), (0, 3), 0.2, -1)
    add_wall(gw, 14, "W", (0, 3), (0, 0), 0.2, -1)


def finishes(gw):
    add_wall(gw, 21, "FS", (0, 0), (4, 0), 0.02, 1, layer=TILE)
    add_wall(gw, 22, "FE", (4, 0), (4, 3), 0.02, 1, layer=TILE)
    add_wall(gw, 23, "FN", (4, 3), (0, 3), 0.02, 1, layer=TILE)
    add_wall(gw, 24, "FW", (0, 3), (0, 0), 0.02, 1, layer=TILE)


def room_model():
    m = FakeArchicad()
    m.boxes3d = {}
    m.add_story(0, "1F")
    m.add_story(1, "2F", 3.0)
    m.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i, "name": name, "isHidden": False}
                for i, name in ((BASE, "Base"), (TILE, "Example finish"))]
    m.attributes = {"Layer": [{"attributeId": row["attributeId"], "index": row["index"]} for row in m.layers]}
    add_zone(m, ZONE, "101", [(0, 0), (4, 0), (4, 3), (0, 3)])
    structure(m)
    return m


@pytest.fixture
def gw():
    return room_model()


def preview(gw, face="finish", layers=None, **kwargs):
    return rooms.preview_room_clear_dimensions_impl(gw, 1, "1F", face, layers, **kwargs)


def apply(gw, p):
    return rooms.apply_room_clear_dimensions_impl(gw, 1, p["plan_token"])


def sizes(p):
    return {r["direction_name"]: r["clear_m"] for r in p["plan"]}


def reasons(p):
    return [(s["direction"], s["reason"]) for s in p["skipped"]]


# ---- what the user has to choose ------------------------------------------

@pytest.mark.parametrize("face", [None, "", "both"])
def test_face_is_never_chosen_for_the_user(gw, face):
    with pytest.raises(PreviewInputError, match="Ask the user which face.*finish_layers"):
        preview(gw, face)


def test_layer_that_does_not_exist_is_refused_and_not_guessed(gw):
    with pytest.raises(PreviewInputError, match="'finish'.*list_layers"):
        preview(gw, layers=["finish"])  # only a part of the name


# ---- which face -----------------------------------------------------------

def test_finish_and_structure_faces(gw):
    finishes(gw)
    finish = preview(gw, "finish", ["Example finish"])
    assert sizes(finish) == {"X": 3.96, "Y": 2.96}  # 4 - 2 x 0.02, 3 - 2 x 0.02
    assert [(r["from"]["id"], r["to"]["id"]) for r in finish["plan"]] == [("FW", "FE"), ("FS", "FN")]
    assert finish["exceptions"][0]["remarks"] == ["the Zone measures 4.000 m here"]
    behind = preview(gw, "structure", [" example FINISH "])
    assert sizes(behind) == {"X": 4.0, "Y": 3.0} and behind["exceptions"] == []
    assert [(r["from"]["id"], r["to"]["id"]) for r in behind["plan"]] == [("W", "E"), ("S", "N")]


def test_missing_finish_wall_is_reported_and_still_dimensioned(gw):
    finishes(gw)
    del gw.elements[g(22)]
    p = preview(gw, layers=["Example finish"])
    assert sizes(p) == {"X": 3.98, "Y": 2.96}  # 4 - 0.02 on the west only
    assert "no finish wall at this end: the dimension goes to Wall E" in p["exceptions"][0]["remarks"]
    assert p["summary"]["ends_without_finish_wall"] == 1


def test_without_layers_the_first_face_is_taken_and_said_to_be_unidentified(gw):
    finishes(gw)
    p = preview(gw, "finish")
    assert sizes(p) == {"X": 3.96, "Y": 2.96} and "without its finish walls is not noticed" in p["warnings"][0]
    assert p["summary"]["ends_without_finish_wall"] is None and p["plan"][0]["from"]["finish"] is None
    told = preview(gw, "finish", [])  # the user said that there are none
    assert not any("finish" in w for w in told["warnings"]) and told["exceptions"][0]["remarks"] == [
        "the Zone measures 4.000 m here"]


def test_structure_needs_an_answer_about_the_finish_layers(gw):
    with pytest.raises(PreviewInputError, match=r"needs finish_layers. Ask the user.*empty list \[\]"):
        preview(gw, "structure")
    assert sizes(preview(gw, "structure", [])) == {"X": 4.0, "Y": 3.0}


@pytest.mark.parametrize("layers, text", [
    (["Base"], "check that Wall FW is the structure: it is only 20 mm thick and no finish wall at this end in front of it"),
    ([], "check that Wall FW is the structure: it is only 20 mm thick")])
def test_doubtful_structure_is_named_and_not_blocked(gw, layers, text):
    """The thin walls are on another layer than the one given."""
    finishes(gw)
    p = preview(gw, "structure", layers)
    assert sizes(p) == {"X": 3.96, "Y": 2.96} and text in p["exceptions"][0]["remarks"]


def test_structure_without_a_finish_wall_on_one_side_is_named(gw):
    finishes(gw)
    del gw.elements[g(22)]
    p = preview(gw, "structure", ["Example finish"])
    assert sizes(p) == {"X": 4.0, "Y": 3.0}
    assert [e["remarks"] for e in p["exceptions"]] == [
        ["check that Wall E is the structure: no finish wall at this end in front of it"]]
    assert p["summary"]["ends_without_finish_wall"] == 1


@pytest.mark.parametrize("ref, side, flipped, face", [
    ("Outside", -1, False, 10), ("Inside", -1, False, 20), ("Center", 0, False, 10), ("Center", 0, True, 20)])
def test_face_index_follows_the_reference_line(gw, ref, side, flipped, face):
    """East wall drawn upwards; the room is on its left."""
    x = 4.0 if side else 4.1  # with the line in the middle the face is still at x = 4
    add_wall(gw, 12, "E", (x, 0), (x, 3), 0.2, side, ref, flipped=flipped)
    row = next(r for r in preview(gw)["plan"] if r["direction_name"] == "X")
    assert row["clear_m"] == 4.0
    assert row["witness_points"][1] == {"elementId": {"guid": g(12)}, "line": True, "inIndex": face}


# ---- shapes ---------------------------------------------------------------

def test_dimension_line_lies_half_a_metre_beside_the_middle(gw):
    x, y = preview(gw)["plan"]
    assert (x["reference_point"], x["direction"]) == (pt(2.0, 1.0), pt(1.0, 0.0))
    assert (y["reference_point"], y["direction"]) == (pt(2.5, 1.5), pt(0.0, 1.0))


def test_dimension_line_stays_in_a_narrow_room(gw):
    add_zone(gw, g(2), "102", [(4.2, 0), (5.0, 0), (5.0, 3), (4.2, 3)])
    add_wall(gw, 15, "E2", (5.0, 0), (5.0, 3), 0.2, -1)
    p = preview(gw, zone_guids=[g(2)])
    assert sizes(p) == {"X": 0.8}  # the walls to the north and south end at x = 4
    assert p["plan"][0]["reference_point"] == pt(4.6, 1.0)


def test_turned_room(gw):
    """A 5 x 2 room turned by the angle of a 3-4-5 triangle: along (0.8, 0.6) and (-0.6, 0.8)."""
    def at(a, b):
        return 20 + 0.8 * a - 0.6 * b, 0.6 * a + 0.8 * b
    c = [at(0, 0), at(5, 0), at(5, 2), at(0, 2)]
    add_zone(gw, g(2), "102", c)
    for n in range(4):
        add_wall(gw, 31 + n, f"T{n}", c[n], c[(n + 1) % 4], 0.2, -1)
    p = preview(gw, zone_guids=[g(2)])
    assert [r["clear_m"] for r in p["plan"]] == pytest.approx([5.0, 2.0])
    assert [r["direction_name"] for r in p["plan"]] == ["36.87 degrees from X", "126.87 degrees from X"]
    assert apply(gw, p)["verification"] == "checked"


def test_column_in_the_middle_of_the_way(gw):
    add_column(gw, 41, "C1", square(3.0, 1.5))
    p = preview(gw)
    assert sizes(p) == {"X": 2.8, "Y": 3.0}  # to the west side of the column at 3.0 - 0.2
    end = p["plan"][0]["witness_points"][1]
    assert end == {"elementId": {"guid": g(41)}, "line": False, "inIndex": 1}  # the corner nearer to the line at y = 1.0
    assert apply(gw, p)["verification"] == "checked"


def test_column_in_a_corner_does_not_make_the_room_l_shaped(gw):
    add_column(gw, 41, "C1", square(3.8, 2.8))
    gw.elements[ZONE]["details"]["polygonOutline"] = [
        pt(*c) for c in [(0, 0), (4, 0), (4, 2.6), (3.6, 2.6), (3.6, 3), (0, 3)]]
    assert sizes(preview(gw)) == {"X": 4.0, "Y": 3.0}


@pytest.mark.parametrize("change, text", [
    ({"circleBased": True}, "round column"), ({"isSlanted": True}, "slanted column"),
    ({"veneer": {"thickness": 0.02}}, "veneer")])
def test_columns_that_cannot_be_dimensioned(gw, change, text):
    add_column(gw, 41, "C1", square(3.0, 1.5), **change)
    p = preview(gw)
    assert sizes(p) == {"Y": 3.0} and reasons(p) == [("X", f"Column C1: {text}" if "veneer" not in text else
                                                      "Column C1: column with a veneer")]


def test_column_whose_snap_points_are_not_its_surface(gw):
    add_column(gw, 41, "C1", square(3.0, 1.5))
    gw.elements[g(41)]["snaps"] = square(3.0, 1.5, 0.15)
    assert "do not match its 3D box" in reasons(preview(gw))[0][1]


def test_measuring_point_in_a_column(gw):
    add_column(gw, 41, "C1", square(2.0, 1.5))
    p = preview(gw)
    assert not p["plan"] and reasons(p) == [(None, "the measuring point is inside Column C1")]


def l_shape(gw):
    """Zone 101 becomes an L: (0,0) (4,0) (4,1) (1,1) (1,3) (0,3)."""
    gw.elements[ZONE]["details"]["polygonOutline"] = [
        pt(*c) for c in [(0, 0), (4, 0), (4, 1), (1, 1), (1, 3), (0, 3)]]
    add_wall(gw, 15, "I1", (4, 1), (1, 1), 0.2, -1)
    add_wall(gw, 16, "I2", (1, 1), (1, 3), 0.2, -1)


def test_l_shape_needs_measuring_points(gw):
    l_shape(gw)
    p = preview(gw)
    assert not p["plan"] and "give measure_points" in p["skipped"][0]["reason"]
    p = preview(gw, measure_points={ZONE: [pt(3, 0.5), pt(0.5, 2.5)]})
    assert [(r["measure_point"]["x"], r["direction_name"], r["clear_m"]) for r in p["plan"]] == [
        (3, "X", 4.0), (3, "Y", 1.0), (0.5, "X", 1.0), (0.5, "Y", 3.0)]


def test_measuring_points_outside_the_room_or_of_another_zone(gw):
    assert "not inside the Zone" in preview(gw, measure_points={ZONE: [pt(9, 9)]})["skipped"][0]["reason"]
    with pytest.raises(PreviewInputError, match="Not a Zone of story"):
        preview(gw, measure_points={g(77): [pt(1, 1)]})


@pytest.mark.parametrize("points", [{ZONE: [{"x": 1}]}, {ZONE: [[1, 2]]}, {ZONE: 3}])
def test_unusable_measuring_points_are_refused(gw, points):
    with pytest.raises(PreviewInputError, match="measure_points has to be"):
        preview(gw, measure_points=points)


def test_faces_that_are_not_parallel(gw):
    """The east wall leans by 1 in 300, about 0.19 degrees: within what a Zone may be off, but not parallel."""
    add_wall(gw, 12, "E", (4, 0), (4.01, 3), 0.2, -1)
    p = preview(gw)
    assert sizes(p) == {"Y": 3.0} and reasons(p) == [("X", "Wall W and Wall E: the two faces are not parallel")]


def test_oblique_wall(gw):
    gw.elements[ZONE]["details"]["polygonOutline"] = [pt(*c) for c in [(0, 0), (4, 0), (3, 3), (0, 3)]]
    add_wall(gw, 12, "E", (4, 0), (3, 3), 0.2, -1)
    p = preview(gw)
    assert sizes(p) == {"Y": 3.0} and reasons(p) == [("X", "Wall E: the face is oblique to this direction")]


@pytest.mark.parametrize("change, text", [
    ({"arcAngle": 0.5}, "curved wall"), ({"geometryType": "Trapezoid", "endThickness": 0.3}, "two thicknesses"),
    ({"profileType": "Slanted"}, "slanted wall"), ({"structureType": "Composite"}, "shows the core"),
    ({"structureType": "Profile"}, "shows the core"), ({"offset": 0.05}, "reference line"),
    ({"polygonOutline": [pt(4, 0), pt(4.2, 0), pt(4.2, 3), pt(4, 3)], "geometryType": "Polygonal"}, "polygonal wall")])
def test_walls_that_cannot_be_dimensioned(gw, change, text):
    gw.elements[g(12)]["details"] |= change
    p = preview(gw)
    assert sizes(p) == {"Y": 3.0}
    (direction, reason), = reasons(p)
    assert direction == "X" and reason.startswith("Wall E: ") and text in reason


def test_composite_behind_a_finish_wall_does_not_matter(gw):
    finishes(gw)
    gw.elements[g(12)]["details"]["structureType"] = "Composite"
    assert sizes(preview(gw, "finish", ["Example finish"])) == {"X": 3.96, "Y": 2.96}
    assert sizes(preview(gw, "structure", ["Example finish"])) == {"Y": 3.0}


def test_open_side_does_not_run_on_to_the_next_room(gw):
    del gw.elements[g(12)]
    add_wall(gw, 15, "Far", (9, 0), (9, 3), 0.2, -1)
    p = preview(gw)
    assert sizes(p) == {"Y": 3.0} and reasons(p)[0][0] == "X" and "open side" in reasons(p)[0][1]


def borders(gw, *walls):
    gw.relations = {ZONE: {"zoneRelations": {"wallParts": [{"elementId": {"guid": g(n)}} for n in walls]}}}


@pytest.mark.parametrize("gap, listed, clear", [
    (0.07, None, None), (0.07, (11, 13, 14), None),  # another room's wall across an open side
    (0.07, (11, 12, 13, 14), 4.07),                  # Archicad says that it borders this Zone
    (0.0, (11, 13, 14), None),                       # it touches the Zone, but Archicad does not list it
    (0.009, None, 4.009), (0.011, None, None)])      # without a list only contact counts, up to 10 mm
def test_a_wall_outside_the_zone_has_to_belong_to_the_room(gw, gap, listed, clear):
    add_wall(gw, 12, "E", (4 + gap, 0), (4 + gap, 3), 0.2, -1)
    if listed:
        borders(gw, *listed)
    p = preview(gw)
    assert sizes(p) == ({"X": clear} if clear else {}) | {"Y": 3.0}
    if not clear:
        assert reasons(p)[0][1].startswith(f"Wall E, {gap * 1000:.0f} mm outside the Zone: not shown to be a boundary")
    assert p["summary"]["zones_without_boundary_data"] == (0 if listed else 1)


@pytest.mark.parametrize("listed", [(11, 13, 14), (11, 12, 13, 14)])
def test_a_wall_in_the_room_counts_only_when_archicad_lists_it(gw, listed):
    """The next room's wall reaches 20 mm into the open side, and the west wall stands 20 mm back: together 4 m, the
    size of the Zone, so the value alone shows nothing."""
    add_wall(gw, 12, "E", (3.98, 0), (3.98, 3), 0.2, -1)
    add_wall(gw, 14, "W", (-0.02, 3), (-0.02, 0), 0.2, -1)
    borders(gw, *listed)
    p = preview(gw)
    if 12 in listed:
        assert sizes(p) == {"X": 4.0, "Y": 3.0}
    else:
        assert sizes(p) == {"Y": 3.0} and reasons(p) == [
            ("X", "Wall E: stands in the room, but Archicad does not list it as a boundary of this Zone")]


def test_a_column_in_the_room_needs_no_list(gw):
    add_column(gw, 41, "C1", square(3.0, 1.5))
    borders(gw, 11, 12, 13, 14)
    assert sizes(preview(gw)) == {"X": 2.8, "Y": 3.0}


@pytest.mark.parametrize("listed", [None, (21, 22, 23, 24)])
def test_gap_between_finish_wall_and_the_wall_behind(gw, listed):
    finishes(gw)
    if listed:  # Archicad lists the walls at the Zone only; the wall behind is known by touching them
        borders(gw, *listed)
    assert sizes(preview(gw, "structure", ["Example finish"])) == {"X": 4.0, "Y": 3.0}
    add_wall(gw, 12, "E", (4.07, 0), (4.07, 3), 0.2, -1)
    p = preview(gw, "structure", ["Example finish"])
    assert sizes(p) == {"Y": 3.0}
    assert reasons(p)[0][1].startswith("Wall E, 70 mm behind Wall FE: there is a gap behind the finish wall")
    del gw.elements[g(12)]
    assert "no wall or column behind this finish wall" in reasons(preview(gw, "structure", ["Example finish"]))[0][1]
    assert sizes(preview(gw, "finish", ["Example finish"])) == {"X": 3.96, "Y": 2.96}  # the finish face is not in doubt


def test_failed_relations_leave_contact_with_the_zone_edge(gw):
    gw.failing.add("GetRelationsOfElements")
    p = preview(gw)
    assert sizes(p) == {"X": 4.0, "Y": 3.0} and p["summary"]["zones_without_boundary_data"] == 1
    assert any("no bordering walls for 1 Zone" in w for w in p["warnings"])


def test_zone_drawn_to_the_middle_of_the_walls(gw):
    gw.elements[ZONE]["details"]["polygonOutline"] = [
        pt(*c) for c in [(-0.1, -0.1), (4.1, -0.1), (4.1, 3.1), (-0.1, 3.1)]]
    p = preview(gw)
    assert sizes(p) == {"X": 4.0, "Y": 3.0}  # the walls decide, not the Zone
    assert [r["zone_m"] for r in p["plan"]] == [4.2, 3.2] and p["summary"]["zone_size_differs"] == 2


def test_walls_of_other_stories_and_hidden_walls(gw):
    gw.elements[g(12)]["floorIndex"] = 1
    assert "open side" in reasons(preview(gw))[0][1]  # it stands above this room
    gw.elements[g(12)]["details"] |= {"bottomOffset": -3.0, "height": 6.0}
    assert reasons(preview(gw)) == [("X", "Wall E: its home story is another one (index 1)")]
    gw.elements[g(12)]["floorIndex"] = 0
    gw.elements[g(12)]["details"]["bottomOffset"] = 0.0
    gw.hidden.add(g(12))
    p = preview(gw)
    assert "open side" in reasons(p)[0][1] and p["not_considered"]["hidden_walls_and_columns"] == 1


def test_hotlinked_and_low_walls(gw):
    gw.elements[g(12)]["hotlink"] = g(900)
    gw.elements[g(11)]["details"]["height"] = 0.9
    p = preview(gw)
    assert reasons(p) == [("X", "Wall E: hotlinked")]
    assert p["exceptions"][0]["remarks"] == ["Wall S covers less than half of the height of the Zone"]


# ---- existing dimensions, lists -------------------------------------------

def test_second_preview_skips_what_is_dimensioned(gw):
    assert apply(gw, preview(gw))["success"]
    p = preview(gw)
    assert not p["plan"] and [r for _, r in reasons(p)] == ["already dimensioned between the same two faces"] * 2
    with pytest.raises(ArchicadDataError, match="^All of these are already dimensioned: nothing was added"):
        apply(gw, p)


def test_empty_plan_for_other_reasons_is_not_called_dimensioned(gw):
    del gw.elements[g(12)], gw.elements[g(11)]
    with pytest.raises(ArchicadDataError, match="plan is empty"):
        apply(gw, preview(gw))


def change_reading(gw, monkeypatch, change):
    """The first existing dimension is read back changed."""
    first, read = next(i for i, e in gw.elements.items() if e["type"] == "Dimension"), gw._t_GetDimensionData

    def reading(params):
        rows = read(params)["dimensionsData"]
        return {"dimensionsData": [change(row) if row["elementId"]["guid"] == first else row for row in rows]}

    monkeypatch.setattr(gw, "_t_GetDimensionData", reading)


def without(*path):
    def change(row):
        *way, last = path
        part = row
        for key in way:
            part = part[key]
        part.pop(last)
        return row
    return change


def with_value(value, *path):
    def change(row):
        part = row
        for key in path[:-1]:
            part = part[key]
        part[path[-1]] = value
        return row
    return change


def both(*changes):
    def change(row):
        for one in changes:
            row = one(row)
        return row
    return change


POINT, VALUE = ("witnessPoints", 0), ("witnessPoints", 1, "dimensionValue")
UNATTACHED = both(without(*POINT, "baseElementId"), without("witnessPoints", 1, "baseElementId"))


@pytest.mark.parametrize("change", [
    without("direction"), without(*VALUE), without(*POINT, "inIndex"), without(*POINT, "line"),
    without(*POINT, "baseElementId"), UNATTACHED, both(UNATTACHED, without(*VALUE)),
    both(UNATTACHED, without("direction")), both(without(*POINT, "baseElementId"), without(*POINT, "coordinate")),
    both(UNATTACHED, with_value({"x": 0.0, "y": 3.0}, *POINT, "coordinate"))])  # another place on the same face
def test_partly_read_dimension_that_agrees_is_not_made_again(gw, monkeypatch, change):
    many(gw, 2)
    apply(gw, preview(gw, zone_guids=[ZONE]))
    change_reading(gw, monkeypatch, change)
    p = preview(gw)
    assert {r["zone"] for r in p["plan"]} == {"102 Room"} and len(p["plan"]) == 2  # the other room is not touched
    assert reasons(p) == [("X", rooms.MAYBE_ALREADY), ("Y", rooms.ALREADY)]
    assert p["summary"]["existing_dimensions_partly_read"] == 1 and p["not_considered"]["unreadable_dimensions"] == 0


@pytest.mark.parametrize("change", [
    both(without("direction"), with_value(4.3, *VALUE)), both(UNATTACHED, with_value(4.3, *VALUE)),
    both(UNATTACHED, with_value({"x": 0.0, "y": 1.0}, "direction")),
    both(UNATTACHED, with_value({"x": 0.1, "y": 0.0}, *POINT, "coordinate")),
    both(UNATTACHED, with_value({"x": 0.0, "y": 7.0}, *POINT, "coordinate")),  # in line with the face, in another room
    both(without(*POINT, "baseElementId"), with_value({"guid": g(13)}, "witnessPoints", 1, "baseElementId")),
    both(without(*VALUE), with_value(20, *POINT, "inIndex"))])
def test_partly_read_dimension_with_one_clear_difference_stops_nothing(gw, monkeypatch, change):
    apply(gw, preview(gw))
    change_reading(gw, monkeypatch, change)
    assert sizes(preview(gw)) == {"X": 4.0}


def test_many_dimensions_drawn_by_hand_do_not_stop_the_story(gw, monkeypatch):
    many(gw, 20)
    apply(gw, preview(gw, zone_guids=[ZONE]))
    read = gw._t_GetDimensionData
    monkeypatch.setattr(gw, "_t_GetDimensionData", lambda params: {
        "dimensionsData": [UNATTACHED(row) for row in read(params)["dimensionsData"]]})
    p = preview(gw)
    assert p["plan_total"] == 38 and p["skipped_total"] == 2 and p["summary"]["existing_dimensions_partly_read"] == 2


@pytest.mark.parametrize("change", [
    lambda row: {"error": {"code": -1, "message": "unreadable"}}, lambda row: None, lambda row: "text",
    without("witnessPoints"), with_value([], "witnessPoints"), with_value("none", "witnessPoints"),
    with_value([None, None], "witnessPoints"), with_value("unknown", "direction"),
    with_value({"x": 0, "y": 0}, "direction"), with_value({"x": 1}, "direction"), with_value("long", *VALUE),
    with_value(float("nan"), *VALUE), with_value(7, *POINT, "coordinate"), with_value("wall", *POINT, "baseElementId"),
    with_value("yes", *POINT, "line"), with_value([10], *POINT, "inIndex"), with_value({"guid": g(77)}, "elementId")])
def test_dimension_that_cannot_be_read_at_all(gw, monkeypatch, change):
    many(gw, 2)
    apply(gw, preview(gw, zone_guids=[ZONE]))
    change_reading(gw, monkeypatch, change)
    p = preview(gw)
    assert not p["plan"] and p["not_considered"]["unreadable_dimensions"] == 1
    assert [r for _, r in reasons(p)] == [rooms.UNKNOWN_DIMENSIONS, rooms.ALREADY] + [rooms.UNKNOWN_DIMENSIONS] * 2


def test_failed_reading_of_all_dimensions_is_listed(gw):
    apply(gw, preview(gw))
    gw.failing.add("GetDimensionData")
    p = preview(gw)
    assert not p["plan"] and p["not_considered"]["unreadable_dimensions"] == 2
    assert [r for _, r in reasons(p)] == [rooms.UNKNOWN_DIMENSIONS] * 2


def test_two_previews_applied_at_once_make_the_dimensions_once(gw, monkeypatch):
    plans, change = [preview(gw), preview(gw)], gw._t_ChangeWindow

    def slowly(params):
        time.sleep(0.3)  # the other apply has read its token by then and would have built its plan
        return change(params)

    monkeypatch.setattr(gw, "_t_ChangeWindow", slowly)

    def attempt(p):
        try:
            return apply(gw, p)["success"]
        except ArchicadDataError as e:
            return str(e)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, plans))
    refused = next(x for x in results if x is not True)
    assert True in results and refused.startswith("An identical preview has already been applied")
    assert sum(COMMAND in w for w in gw.writes) == 1
    assert sum(e["type"] == "Dimension" for e in gw.elements.values()) == 2


def test_change_while_the_floor_plan_is_shown_is_refused(gw, monkeypatch):
    p, change = preview(gw), gw._t_ChangeWindow

    def hide(params):
        gw.hidden.add(g(12))
        return change(params)

    monkeypatch.setattr(gw, "_t_ChangeWindow", hide)
    with pytest.raises(ArchicadDataError, match="(?s)0 of 2.*Not sent: 2.*Preview again"):
        apply(gw, p)
    assert not any(COMMAND in w for w in gw.writes)


@pytest.mark.parametrize("shift, accepted", [(1e-12, True), (9e-7, True), (1e-5, False)])
def test_rounding_between_two_readings_is_no_change(gw, monkeypatch, shift, accepted):
    p, change = preview(gw), gw._t_ChangeWindow

    def nudge(params):
        for end in ("begCoordinate", "endCoordinate"):
            gw.elements[g(12)]["details"][end]["x"] += shift
        return change(params)

    monkeypatch.setattr(gw, "_t_ChangeWindow", nudge)
    if accepted:
        assert apply(gw, p)["success"]
    else:
        with pytest.raises(ArchicadDataError, match="Preview again"):
            apply(gw, p)


def test_lengths_may_differ_by_both_ends_and_texts_by_their_rounding():
    row = {"clear_m": 4.0, "faces_at": [0.0, 4.0], "remarks": ["the Zone measures 3.999 m here"], "zone": "A 3.999 m room"}
    assert rooms._same_plan(row, row | {"clear_m": 4.000002, "faces_at": [-1e-6, 4.000001],
                                                  "remarks": ["the Zone measures 4.000 m here"]})
    for change in ({"clear_m": 4.00001}, {"faces_at": [0.0, 4.000002]}, {"remarks": ["Wall 4: thin"]},
                   {"zone": "A 4.000 m room"}):
        assert not rooms._same_plan(row, row | change)


def test_dimension_added_after_the_preview_is_refused(gw):
    many(gw, 2)
    first, same, part = preview(gw), preview(gw), preview(gw, zone_guids=[ZONE])
    apply(gw, first)
    with pytest.raises(ArchicadDataError, match="identical preview has already been applied"):
        apply(gw, same)
    with pytest.raises(ArchicadDataError, match="already dimensioned"):  # another plan, for some of the same places
        apply(gw, part)
    assert sum(COMMAND in w for w in gw.writes) == 1


def test_two_points_between_the_same_faces_give_one_dimension(gw):
    p = preview(gw, measure_points={ZONE: [pt(1, 1.5), pt(3, 1.5)]})
    assert len(p["plan"]) == 2 and all("already dimensioned in this preview" in r for _, r in reasons(p))


def many(gw, n):
    for i in range(1, n):
        x = 10.0 * i
        add_zone(gw, g(100 + i), str(101 + i), [(x, 0), (x + 4, 0), (x + 4, 3), (x, 3)])
        add_wall(gw, 1000 + 4 * i, "S", (x, 0), (x + 4, 0), 0.2, -1)
        add_wall(gw, 1001 + 4 * i, "E", (x + 4, 0), (x + 4, 3), 0.2, -1)
        add_wall(gw, 1002 + 4 * i, "N", (x + 4, 3), (x, 3), 0.2, -1)
        add_wall(gw, 1003 + 4 * i, "W", (x, 3), (x, 0), 0.2, -1)


def test_long_plan_is_cut_and_counted_but_written_in_full(gw):
    many(gw, 31)
    p = preview(gw)
    assert (len(p["plan"]), p["plan_total"], p["plan_omitted"]) == (60, 62, 2) and any("all 62 dimensions" in w for w in p["warnings"])
    assert p["summary"]["zones_complete"] == 31
    out = apply(gw, p)
    assert out["success"] and len(out["created"]) == 62 and "2 times" in out["note"]  # batches of 50
    assert [len(w[COMMAND]["dimensionsData"]) for w in gw.writes if COMMAND in w] == [50, 12]


# ---- read-back ------------------------------------------------------------

def test_favorite_and_story_are_sent(gw):
    apply(gw, preview(gw, favorite_name="Rooms"))
    sent = next(w[COMMAND]["dimensionsData"] for w in gw.writes if COMMAND in w)
    assert all(d["favoriteName"] == "Rooms" and d["floorIndex"] == 0 for d in sent)


def test_swapped_faces_are_found_and_stop_the_rest(gw):
    """If face 10 turns out to be the inside, every dimension runs over both walls: 4 + 2 x 0.2."""
    many(gw, 31)
    for e in gw.elements.values():
        if "faces" in e:
            e["faces"] = {10: e["faces"][20], 20: e["faces"][10]}
    out = apply(gw, preview(gw))
    assert out["verification"] == "mismatch" and not out["success"]
    assert len(out["created"]) == 50 and out["not_sent"] == 12 and out["value_mismatch_total"] == 50
    assert out["value_mismatch"][0]["read_value_m"] == pytest.approx(4.4)
    assert "12 dimension(s) were not sent" in out["note"] and sum(COMMAND in w for w in gw.writes) == 1


def test_right_value_on_the_wrong_faces_is_a_mismatch(gw):
    p = preview(gw)
    for n, dx in ((12, 0.2), (14, 0.2)):  # both witness points 0.2 m further east: the distance stays 4
        x, y = gw.elements[g(n)]["faces"][10]
        gw.elements[g(n)]["faces"][10] = (x + dx, y)
    out = apply(gw, p)
    assert out["value_mismatch"][0]["reason"] == "a witness point is on another face than planned"


def test_other_face_number_in_the_read_back_is_a_mismatch(gw, monkeypatch):
    p = preview(gw)

    def other_face(row):
        row["witnessPoints"][0]["inIndex"] = 21
        return row

    read = gw._t_GetDimensionData
    monkeypatch.setattr(gw, "_t_GetDimensionData", lambda params: {
        "dimensionsData": [other_face(row) for row in read(params)["dimensionsData"]]})
    out = apply(gw, p)
    assert out["verification"] == "mismatch" and "another face number" in out["value_mismatch"][0]["reason"]


@pytest.mark.parametrize("missing", ["inIndex", "line"])
def test_missing_face_number_in_the_read_back_is_not_checked(gw, monkeypatch, missing):
    p, read = preview(gw), gw._t_GetDimensionData

    def reading(params):
        rows = read(params)["dimensionsData"]
        rows[0]["witnessPoints"][0].pop(missing)
        return {"dimensionsData": rows}

    monkeypatch.setattr(gw, "_t_GetDimensionData", reading)
    out = apply(gw, p)
    assert (out["verification"], out["success"], out["values_matched"]) == ("unverified", False, 1)
    assert "face number of a wall was not returned" in out["value_not_checked"][0]["reason"]


def test_wall_thinner_than_the_tolerance_is_not_checked(gw):
    """Both faces of a wall of 0.004 mm give the same reading within 0.01 mm."""
    add_wall(gw, 12, "E", (4, 0), (4, 3), 0.000004, -1)
    out = apply(gw, preview(gw))
    assert (out["verification"], out["values_matched"]) == ("unverified", 1)
    assert "cannot be told apart" in out["value_not_checked"][0]["reason"]


def test_columns_are_checked_by_element_and_place(gw):
    add_column(gw, 41, "C1", square(3.0, 1.5))
    assert apply(gw, preview(gw))["verification"] == "checked"


def test_first_batch_that_cannot_be_read_stops_the_rest(gw):
    many(gw, 31)
    p = preview(gw)
    gw.failing.add("GetDimensionData")
    out = apply(gw, p)
    assert out["verification"] == "unverified" and out["not_sent"] == 12 and len(out["created"]) == 50
    assert "12 dimension(s) were not sent" in out["note"] and sum(COMMAND in w for w in gw.writes) == 1


def test_preview_note_is_one_sentence_before_the_token(gw):
    p = preview(gw)
    assert len(p["note"]) < 220 and p["not_confirmed_live"]


def test_failed_read_back_is_not_checked(gw):
    p = preview(gw)
    gw.failing.add("GetDimensionData")
    out = apply(gw, p)  # nothing is dimensioned yet, so the plan itself does not need this command
    assert out["verification"] == "unverified" and out["value_not_checked_total"] == 2 and not out["success"]
    assert "by hand" in out["note"]


def test_refused_dimension_is_listed(gw, monkeypatch):
    p, create = preview(gw), gw._t_CreateAssociativeDimensions

    def refuse_first(params):
        return {"elements": [{"error": {"code": -2, "message": "oblique"}}] + create(
            {"dimensionsData": params["dimensionsData"][1:]})["elements"]}

    monkeypatch.setattr(gw, "_t_CreateAssociativeDimensions", refuse_first)
    out = apply(gw, p)
    assert [f["direction"] for f in out["write_failed"]] == ["X"] and out["verification"] == "unverified"


def test_dropped_write_is_no_success(gw):
    p = preview(gw)
    gw.silently_drop_writes = True
    out = apply(gw, p)
    assert not out["success"] and out["values_matched"] == 0


def test_lost_answer_of_the_second_batch_says_what_is_known(gw, monkeypatch):
    many(gw, 31)
    p, create = preview(gw), gw._t_CreateAssociativeDimensions

    def lose_second(params):
        answer = create(params)
        if len(params["dimensionsData"]) == 12:
            raise TimeoutError("No reply")
        return answer

    monkeypatch.setattr(gw, "_t_CreateAssociativeDimensions", lose_second)
    with pytest.raises(ArchicadDataError) as caught:
        apply(gw, p)
    assert "Confirmed as written: 50 of 62 " in str(caught.value)
    assert "Result unknown: batch 2, 12 item(s)" in str(caught.value)
