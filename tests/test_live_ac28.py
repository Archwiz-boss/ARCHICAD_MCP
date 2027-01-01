"""Regressions for what the live run on Archicad 28 found (docs/version-support.md). The room is the one that was tested:
10 x 6 m, 0.2 m walls with the reference line on the outer face, a centred partition at x = 5, one zone on each side."""

import math

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import checks, design, dxf, edits, egress, layers, openings, query, review, sheets, takeoff, walls
from archicad_study_mcp.tools import greenmaterial as gm
from archicad_study_mcp.tools import structure
from fake_archicad import FakeArchicad, g

S, E, N, W, P = (g(i) for i in range(1, 6))  # walls: south, east, north, west, partition
LEFT, RIGHT = g(10), g(11)
D_IN, D_OUT, WIN1, WIN2 = (g(i) for i in range(20, 24))


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}, {"x": x0, "y": y0}]


@pytest.fixture
def room():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.6)

    def wall(guid, x0, y0, x1, y1, ref):
        m.add_element(guid, "Wall", 0, {
            "geometryType": "Straight", "begCoordinate": {"x": x0, "y": y0}, "endCoordinate": {"x": x1, "y": y1},
            "begThickness": 0.2, "height": 3.0, "bottomOffset": 0.0, "referenceLineLocation": ref}, eid=f"W{guid[-1]}")

    wall(S, 0, 0, 10, 0, "Outside")
    wall(E, 10, 0, 10, 6, "Outside")
    wall(N, 10, 6, 0, 6, "Outside")
    wall(W, 0, 6, 0, 0, "Outside")
    wall(P, 5, 0.2, 5, 5.8, "Center")
    m.boxes3d = {S: {"xMin": 0, "xMax": 10, "yMin": 0, "yMax": 0.2, "zMin": 0, "zMax": 3}}

    def opening(guid, etype, owner, c, w, h):
        m.add_element(guid, etype, 0, {"libPart": {"name": etype}, "ownerElementId": {"guid": owner}, "width": w,
                                       "height": h, "centerOffset": c, "sillHeight": 0.0})

    opening(D_IN, "Door", P, 0.8, 0.9, 2.1)
    opening(D_OUT, "Door", S, 8.0, 1.0, 2.1)
    opening(WIN1, "Window", N, 2.5, 1.5, 1.2)
    opening(WIN2, "Window", N, 7.5, 1.5, 1.2)
    zone = lambda num, name, poly: {"numberStr": num, "name": name, "height": 3.0, "polygonOutline": poly}
    m.add_element(LEFT, "Zone", 0, zone("1", "辦公室", rect(0.2, 0.2, 4.9, 5.8)))
    m.add_element(RIGHT, "Zone", 0, zone("2", "會議室", rect(5.1, 0.2, 9.8, 5.8)))
    part = lambda w, a, b: {"elementId": {"guid": w}, "begDistance": a, "endDistance": b}
    zr = lambda *parts: {"zoneRelations": {"elementsGroupedByType": [], "wallParts": list(parts), "beamParts": [],
                                           "curtainWallSegmentParts": []}}
    both = lambda a, b=None: {"openingRelations": {"fromRoom": {"guid": a}} | ({"toRoom": {"guid": b}} if b else {})}
    m.relations.update({
        LEFT: zr(part(S, 0.2, 4.9), part(P, 0, 5.6), part(N, 5.1, 9.8), part(W, 0.2, 5.8)),
        RIGHT: zr(part(S, 5.1, 9.8), part(E, 0.2, 5.8), part(N, 0.2, 4.9), part(P, 0, 5.6)),
        D_IN: both(LEFT, RIGHT), D_OUT: both(RIGHT), WIN1: both(RIGHT), WIN2: both(LEFT)})
    m.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(700)}, "index": 1, "name": "鋼筋混凝土"}]}
    return m


COLS = [{"x": 0, "y": 0, "width": 0.4, "depth": 0.6}, {"x": 3, "y": 0, "width": 0.5, "depth": 0.5, "round": True}]


# ---- 1. columns: a profile in the tool default ignores width and depth

def test_columns_need_a_section_and_get_the_size_asked_for(room):
    room.profile_tool_default = True
    with pytest.raises(ArchicadDataError, match="building_material"):
        dxf.preview_create_columns_impl(room, 1, "2F", COLS, 3.0)
    with pytest.raises(ArchicadDataError, match="not found"):
        dxf.preview_create_columns_impl(room, 1, "2F", COLS, 3.0, building_material="木")
    p = dxf.preview_create_columns_impl(room, 1, "2F", COLS, 3.0, building_material="鋼筋混凝土")
    out = dxf.apply_create_columns_impl(room, 1, p["plan_token"])
    assert out["success"] and out["read_back_mismatch"] == []
    assert room.shown_story == 1  # the target story is shown before anything is created


def test_wrong_column_size_is_not_success(room):
    room.profile_tool_default = True
    p = dxf.preview_create_columns_impl(room, 1, "1F", COLS, 3.0, favorite_name="輪廓柱")
    out = dxf.apply_create_columns_impl(room, 1, p["plan_token"])
    assert not out["success"] and out["created"] == 2 and out["mismatch_count"] == 2
    diff = out["read_back_mismatch"][0]["differences"]
    assert diff["width_m"] == {"asked": 0.4, "read_back": 0.207} and diff["depth_m"]["read_back"] == 2.98
    assert "round" in out["read_back_mismatch"][1]["differences"]


def test_wrong_beam_size_is_not_success(room):
    room.profile_tool_default = True
    beams = [{"start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}}]
    p = dxf.preview_create_beams_impl(room, 1, "1F", beams, 3.0, 0.4, 0.7)
    assert not dxf.apply_create_beams_impl(room, 1, p["plan_token"])["success"]
    beams = [{"start": {"x": 0, "y": 2}, "end": {"x": 6, "y": 2}}]  # the first one stands where it was built
    p = dxf.preview_create_beams_impl(room, 1, "1F", beams, 3.0, 0.4, 0.7, building_material="鋼筋混凝土")
    assert dxf.apply_create_beams_impl(room, 1, p["plan_token"])["success"]


# ---- 2. a section in front lists only part of the model

@pytest.mark.parametrize("window", ["Section", "Layout", "Worksheet"])
def test_queries_refuse_a_window_that_shows_part_of_the_model(room, window):
    room.window = window
    for call in (lambda: query.find_elements_impl(room, 1, "Wall"),
                 lambda: walls.check_wall_orientation_impl(room, 1, "1F"),
                 lambda: takeoff.get_zone_takeoff_impl(room, 1, "1F"),
                 lambda: sheets.preview_wall_sections_impl(room, 1, "1F"),
                 lambda: checks.get_model_summary_impl(room, 1),
                 lambda: structure.get_grids_impl(room, 1)):
        with pytest.raises(ArchicadDataError, match=f"in front in Archicad is {window}"):
            call()
    room.window = "3DModel"
    assert query.find_elements_impl(room, 1, "Wall")["total"] == 5


def test_text_edits_need_a_model_window_with_and_without_a_story(room):
    room.window = "Worksheet"
    for story in (None, "1F"):
        with pytest.raises(ArchicadDataError, match="Worksheet"):
            edits.preview_text_edits_impl(room, 1, "A", "B", story=story)


def test_empty_plan_is_not_a_success(room):
    from mcp.server.mcpserver import MCPServer

    from archicad_study_mcp.tools.base import add_tools

    for e in (D_IN, D_OUT, WIN1, WIN2):
        del room.elements[e]
    p = sheets.preview_wall_sections_impl(room, 1, "1F")
    with pytest.raises(ArchicadDataError, match="plan is empty"):
        sheets.apply_wall_sections_impl(room, 1, p["plan_token"])

    def apply_zone_heights() -> dict:
        """x"""
        return {"attempted": 0, "success": True}

    srv = MCPServer(name="test")  # a real server: add_tools also closes the arguments of a write tool on it
    add_tools(srv, [(apply_zone_heights, "x")])
    fn = srv._tool_manager.get_tool("apply_zone_heights").fn
    assert fn()["success"] is False and fn()["nothing_to_write"]


# ---- 3. hidden layers empty the zone relations

def test_hidden_layers_are_reported(room):
    shown = takeoff.get_zone_takeoff_impl(room, 1, "1F")
    assert shown["warnings"] == [] and shown["zones_missing_from_totals"] == 0
    left = next(z for z in shown["zones"] if z["number"] == "1")
    assert left["baseboard_m"] == pytest.approx(2 * (4.7 + 5.6) - 0.9)
    assert openings.count_openings_by_zone_impl(room, 1, "1F")["warnings"] == []

    # Hidden walls, doors and windows keep their relations: same numbers, no warning.
    room.hidden = {S, E, N, W, P, D_IN, D_OUT, WIN1, WIN2}
    same = takeoff.get_zone_takeoff_impl(room, 1, "1F")
    assert same["warnings"] == [] and same["totals"] == shown["totals"]
    assert openings.count_openings_by_zone_impl(room, 1, "1F")["warnings"] == []

    room.hidden = {LEFT}  # one of two zones
    out = openings.count_openings_by_zone_impl(room, 1, "1F")
    assert out["included"] == 2 and out["warnings"][0].startswith("1 zones in scope")
    assert openings.count_openings_by_zone_impl(room, 1)["warnings"]
    assert ac.zone_layer_warnings(room, 1, 1) == []  # another story

    room.hidden = {LEFT, RIGHT}
    out = openings.count_openings_by_zone_impl(room, 1, "1F")
    assert out["included"] == 0 and any("hidden layers" in w for w in out["warnings"])
    out = takeoff.get_zone_takeoff_impl(room, 1, "1F")
    assert any("hidden layers" in w for w in out["warnings"])
    assert all(z["baseboard_m"] is None and z["wall_finish_m2"] is None for z in out["zones"])  # never too large
    assert out["zones_missing_from_totals"] == 2 and "baseboard_m" not in out["totals"]
    assert review.get_exterior_openings_by_zone_impl(room, 1, "1F")["warnings"]
    assert walls.check_wall_orientation_impl(room, 1, "1F")["warnings"]


def test_opening_beyond_the_zone_does_not_empty_its_result(room):
    # D_OUT sits on the right half of the south wall: a missing relation there must not touch the left zone.
    room.relations[D_OUT] = {"openingRelations": {}}
    z = {r["number"]: r for r in takeoff.get_zone_takeoff_impl(room, 1, "1F")["zones"]}
    assert z["1"]["baseboard_m"] is not None and z["2"]["baseboard_m"] is None
    assert [o["guid"] for o in z["2"]["openings_without_relation"]] == [D_OUT]


# ---- 4. walking distance must not be shorter than the straight line

@pytest.mark.parametrize("cell", [0.1, 0.2, 0.25, 0.4])
def test_walking_distance_is_never_below_the_straight_line(room, cell):
    out = egress.check_walking_distance_impl(room, 1, "1F", cell_m=cell, stair_zone_keywords=["會議"])
    got = out["zones"][0]["max_walking_m"]
    # farthest corner of the left room to the near edge of the partition door (y 0.55 to 1.45, on x = 5)
    straight = math.hypot(5 - 0.2, 5.8 - 1.45)
    assert straight <= got <= straight * 1.15 + 2 * cell


def test_touching_zones_connect_only_through_the_door(room):
    # Zones drawn to the wall axis touch each other; the path must still go round to the door.
    room.elements[LEFT]["details"]["polygonOutline"] = rect(0, 0, 5, 6)
    room.elements[RIGHT]["details"]["polygonOutline"] = rect(5, 0, 10, 6)
    out = egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"], exit_doors=[D_OUT])
    left = next(z for z in out["zones"] if z["zone"].startswith("1"))
    # corner (0, 6) -> partition door (5, 1.45) -> outside door (7.5, 0)
    assert left["max_walking_m"] >= math.hypot(5, 4.55) + math.hypot(2.5, 0.55)


# ---- 5. drawings overlap on paper, not in the model

def test_overlap_uses_the_bounds_on_the_layout(room):
    lay = room.add_nav("LayoutBook", "LayoutItem", "平面圖", "A-1")
    room.databases[lay["navigatorItemId"]["guid"]] = g(500)
    room.add_nav("PublicViewMap", "StoryItem", "1F", "1")
    room.add_nav("PublicViewMap", "StoryItem", "2F", "2")
    bounds = {"xMin": 0.35, "yMin": 0.02, "xMax": 0.40, "yMax": 0.10}  # beside the cells, reached by the wider drawing
    room.add_element(g(600), "Drawing", 0, {"bounds": bounds})
    room.elements[g(600)]["database"] = g(500)
    args = (room, 1, "A-1 平面圖", ["1 1F", "2 2F"])
    room.shown_story = 1
    p = sheets.preview_place_views_impl(*args, columns=1, cell_width_m=0.2, origin_x_m=0.12)
    assert p["skipped_cells"] == []
    out = sheets.apply_place_views_impl(*args[:2], p["plan_token"])
    assert out["overlaps"] == [["2 2F", f"already on the layout: {g(600)}"]]  # not with each other
    assert out["drawings_already_on_layout"] == 1 and out["size_unreadable"] == []
    assert out["window_in_front"] == room.window == "FloorPlan" and room.shown_story == 1


# ---- 6. green material values travel as text

def test_property_values_are_sent_as_text_and_compared_by_type():
    assert ac.property_text(True) == "true" and ac.property_text(0.3) == "0.3"
    assert ac.same_property_value(True, "True") and not ac.same_property_value(True, "False")
    assert ac.same_property_value(0.3, "0.300") and ac.same_property_value(0.3, "0,300")
    assert ac.same_property_value(0.12345, "0.123") and not ac.same_property_value(0.3, "0.301")
    assert not ac.same_property_value(0.3, None) and ac.same_property_value("x", "x")
    assert gm._flag("False") is False and gm._flag("True") is True and gm._flag(None) is None


# ---- 7. wall sides

def test_outer_wall_along_two_rooms_is_exterior(room):
    out = walls.check_wall_orientation_impl(room, 1, "1F")
    assert out["interior_candidates"] == [P] and set(out["exterior_candidates"]) == {S, E, N, W}
    assert out["side_not_determined"] == [] and out["warnings"] == []


# ---- 8. smaller points

def test_facade_panels_start_at_the_wall_face(room):
    off = lambda side: design.preview_facade_panels_impl(room, 1, S, 1.0, 1.0, side=side)["face_offset_m"]
    assert off("right") == 0.02 and off("left") == 0.22  # the body is on the left of the south wall
    centred = design.preview_facade_panels_impl(room, 1, P, 1.0, 1.0)
    assert centred["face_offset_m"] == 0.12 and centred["warning"] is None
    unknown = design.preview_facade_panels_impl(room, 1, N, 1.0, 1.0)
    assert unknown["face_offset_m"] == 0.22 and "3D box" in unknown["warning"]


def test_sections_are_limited_in_height(room):
    p = sheets.preview_wall_sections_impl(room, 1, "1F", wall_guids=[N])
    assert (p["plan"][0]["bottom_m"], p["plan"][0]["top_m"]) == (-0.5, 3.5)
    sheets.apply_wall_sections_impl(room, 1, p["plan_token"])
    sent = room.writes[-1]["CreateSections"]["sectionsData"][0]
    assert sent["details"] == {"verticalRange": "Limited", "relativeToStory": False, "verticalRangeMin": -0.5,
                               "verticalRangeMax": 3.5}
    free = sheets.preview_wall_sections_impl(room, 1, "1F", wall_guids=[N], start_number=5, height_margin_m=None)
    assert "bottom_m" not in free["plan"][0]

# ---- second run: smaller points handled in 0.18.0

def test_passage_connects_a_zone_without_doors(room):
    room.elements[LEFT]["details"]["polygonOutline"] = rect(0, 0, 5, 6)
    room.elements[RIGHT]["details"]["polygonOutline"] = rect(5, 0, 10, 6)
    del room.elements[D_IN]
    room.add_element(g(30), "Opening", 0, {})
    run = lambda **kw: egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"],
                                                          exit_doors=[D_OUT], **kw)
    out = run()
    left = next(z for z in out["zones"] if z["zone"].startswith("1"))
    assert left["max_walking_m"] is None and "no door touches this zone" in left["warning"]
    assert out["opening_elements_ignored"] == 1
    out = run(passages=[{"x": 5, "y": 1.0, "width_m": 0.9}])
    left = next(z for z in out["zones"] if z["zone"].startswith("1"))
    assert out["passages"][0]["zones"] == ["1 辦公室", "2 會議室"]
    assert left["max_walking_m"] >= math.hypot(5, 4.55) + math.hypot(2.5, 0.55)
    with pytest.raises(ArchicadDataError, match="width_m"):
        run(passages=[{"x": 5, "y": 1.0}])


def test_openings_in_an_outer_wall_along_two_rooms_are_exterior(room):
    out = review.get_exterior_openings_by_zone_impl(room, 1, "1F")
    text = str(out["zones"])
    assert "uncertain" not in text and text.count("exterior candidate") == 3
    assert out["interior_openings_skipped"] == 1


def test_hidden_layer_is_named_as_the_reason(room):
    for i, hidden in ((800, True), (801, False)):
        room.add_element(g(i), "Text", 0, {"text": "A", "rawText": "A"}, editable=False)
        if hidden:
            room.hidden.add(g(i))
    reasons = {s["guid"]: s["reason"] for s in edits.preview_text_edits_impl(room, 1, "A", "B")["skipped"]}
    assert "hidden layer" in reasons[g(800)] and reasons[g(801)].startswith("not editable")


def test_table_on_a_hidden_layer_is_not_success(room):
    room.hidden_text_layer = True
    room.attributes["Layer"] = [{"attributeId": {"guid": g(900)}, "index": 7, "name": "圖說"}]
    room.layers = [{"attributeId": {"guid": g(900)}, "index": 7, "name": "圖說", "isHidden": False}]
    args = (room, 1, "表", "T-1", [["a", "b"]], [1.0, 1.0], 0.5)
    p = layers.preview_table_worksheet_impl(*args)
    out = layers.apply_table_worksheet_impl(*args[:2], p["plan_token"])
    assert not out["success"] and out["on_hidden_layer"] == {"Text": 2} and "cannot be seen" in out["warnings"][0]
    args = (room, 1, "表2", "T-2", [["a", "b"]], [1.0, 1.0], 0.5)
    p = layers.preview_table_worksheet_impl(*args, layer_index=7)
    assert p["layer"]["name"] == "圖說"
    out = layers.apply_table_worksheet_impl(*args[:2], p["plan_token"])
    assert out["success"] and out["on_hidden_layer"] == {} and out["warnings"] == []
    with pytest.raises(ArchicadDataError, match="No layer with index 99"):
        layers.preview_table_worksheet_impl(*args, layer_index=99)


def test_layer_visibility_is_bound_to_the_window(room):
    room.attributes["Layer"] = [{"attributeId": {"guid": g(900)}, "index": 7, "name": "植栽"}]
    room.layers = [{"attributeId": {"guid": g(900)}, "index": 7, "name": "植栽", "isHidden": False}]
    p = layers.preview_layer_visibility_impl(room, 1, ["植栽"])
    assert p["window"] == "FloorPlan"
    room.window = "Worksheet"
    with pytest.raises(ArchicadDataError, match="window in front changed"):
        layers.apply_layer_visibility_impl(room, 1, p["plan_token"])


# ---- third run: shop fronts modelled as windows, and what a passage may open

def test_floor_level_window_is_listed_not_used(room):
    del room.elements[D_IN]
    room.elements[WIN2]["details"] |= {"height": 2.3, "width": 3.0}
    run = lambda **kw: egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"],
                                                          exit_doors=[D_OUT], **kw)
    left = next(z for z in run()["zones"] if z["zone"].startswith("1"))
    assert left["max_walking_m"] is None and "floor_level_windows" in left["warning"]
    win = left["floor_level_windows"]
    assert [(w["window"], w["x"], w["y"], w["width_m"]) for w in win] == [(WIN2, 2.5, 6.0, 3.0)]
    at = {k: win[0][k] for k in ("x", "y", "width_m")}
    # Without exit true it leads nowhere; with it, the distance ends at the window.
    assert next(z for z in run(passages=[at])["zones"] if z["zone"].startswith("1"))["max_walking_m"] is None
    out = run(passages=[at | {"exit": True}])
    assert out["passages"][0]["exit"] and out["passages"][0]["assumed"]
    got = next(z for z in out["zones"] if z["zone"].startswith("1"))["max_walking_m"]
    straight = 6 - 0.2
    assert straight <= got <= math.hypot(straight, 0.8) * 1.15 + 0.5


def test_wide_passage_does_not_cut_through_the_partition_beside_it(room):
    # 5.5 m wide in the north wall, up to the partition at x = 5: it must not connect the two rooms.
    del room.elements[D_IN]
    room.elements[LEFT]["details"]["polygonOutline"] = rect(0, 0, 5, 6)
    room.elements[RIGHT]["details"]["polygonOutline"] = rect(5, 0, 10, 6)
    out = egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"],
                                             exit_doors=[D_OUT],
                                             passages=[{"x": 2.1, "y": 6.0, "width_m": 5.5}])
    left = next(z for z in out["zones"] if z["zone"].startswith("1"))
    assert left["max_walking_m"] is None
    with pytest.raises(ArchicadDataError, match="No straight wall at passage"):
        egress.check_walking_distance_impl(room, 1, "1F", passages=[{"x": 2.5, "y": 3.0, "width_m": 1.0}])


# ---- fourth run: a path must not run along the outside from one door to the next

@pytest.fixture
def street(room):
    """Two rooms on the south wall. The right one has an outside door close to the partition, the left one none."""
    del room.elements[D_IN]
    room.elements[D_OUT]["details"] |= {"centerOffset": 6.05, "width": 2.0}  # 5.05 to 7.05
    return room


@pytest.mark.parametrize("cell", [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5])
@pytest.mark.parametrize("touching", [False, True])
def test_passage_without_exit_does_not_reach_the_door_next_to_it(street, cell, touching):
    if touching:
        street.elements[LEFT]["details"]["polygonOutline"] = rect(0, 0, 5, 6)
        street.elements[RIGHT]["details"]["polygonOutline"] = rect(5, 0, 10, 6)
    window = {"x": 2.2, "y": 0.0, "width_m": 5.45}  # up to x 4.925, as in the project
    run = lambda **p: egress.check_walking_distance_impl(street, 1, "1F", cell_m=cell, stair_zone_keywords=["樓梯"],
                                                         exit_doors=[D_OUT], passages=[window | p])
    zones = {z["zone"][0]: z["max_walking_m"] for z in run()["zones"]}
    assert zones["1"] is None and zones["2"] is not None
    assert run()["passages"][0]["zones"] == ["1 辦公室"]
    assert next(z for z in run(exit=True)["zones"] if z["zone"][0] == "1")["max_walking_m"] >= 5.5


@pytest.mark.parametrize("cell", [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5])
def test_two_doors_in_the_outer_wall_do_not_connect_their_rooms(street, cell):
    # The left door leads out, but relations name a zone on both sides, so it is no exit: only the right one is.
    street.add_element(g(31), "Door", 0, {"libPart": {"name": "Door"}, "ownerElementId": {"guid": S}, "width": 2.0,
                                          "height": 2.1, "centerOffset": 3.95, "sillHeight": 0.0})
    street.relations[g(31)] = {"openingRelations": {"fromRoom": {"guid": LEFT}, "toRoom": {"guid": LEFT}}}
    out = egress.check_walking_distance_impl(street, 1, "1F", cell_m=cell, stair_zone_keywords=["樓梯"],
                                             exit_doors=[D_OUT])
    zones = {z["zone"][0]: z["max_walking_m"] for z in out["zones"]}
    assert zones["1"] is None and zones["2"] is not None


@pytest.mark.parametrize("cell", [0.1, 0.25])
def test_doors_behind_each_other_in_a_wall_of_two_layers_connect(room, cell):
    second = g(6)
    room.elements[RIGHT]["details"]["polygonOutline"] = rect(5.9, 0.2, 9.8, 5.8)
    room.add_element(second, "Wall", 0, room.elements[P]["details"] | {
        "begCoordinate": {"x": 5.8, "y": 0.2}, "endCoordinate": {"x": 5.8, "y": 5.8}})
    room.add_element(g(32), "Door", 0, room.elements[D_IN]["details"] | {"ownerElementId": {"guid": second}})
    room.relations[D_IN] = {"openingRelations": {"fromRoom": {"guid": LEFT}, "toRoom": {"guid": LEFT}}}
    room.relations[g(32)] = {"openingRelations": {"fromRoom": {"guid": RIGHT}, "toRoom": {"guid": RIGHT}}}
    out = egress.check_walking_distance_impl(room, 1, "1F", cell_m=cell, stair_zone_keywords=["會議"])
    left = next(z for z in out["zones"] if z["zone"].startswith("1"))
    assert left["max_walking_m"] >= math.hypot(5.8 - 0.2, 5.8 - 1.45)


# ---- fifth run: zones on top of each other, and a door that opens onto two zones

@pytest.mark.parametrize("cell", [0.1, 0.25, 0.4])
@pytest.mark.parametrize("named", ["first", "copy"])
def test_zones_on_top_of_each_other_keep_their_path(room, cell, named):
    before = egress.check_walking_distance_impl(room, 1, "1F", cell_m=cell, stair_zone_keywords=["樓梯"],
                                                exit_doors=[D_OUT])
    assert before["overlapping_zones"] == [] and before["warnings"] == []
    want = {z["zone"]: z["max_walking_m"] for z in before["zones"]}
    copy = {LEFT: g(40), RIGHT: g(41)}
    for z, c in copy.items():
        d = room.elements[z]["details"]
        room.add_element(c, "Zone", 0, d | {"name": d["name"] + "(疊)"})
        room.relations[c] = room.relations[z]
    if named == "copy":  # Archicad names the zone that did not get the cells
        both = lambda a, b=None: {"openingRelations": {"fromRoom": {"guid": a}} | ({"toRoom": {"guid": b}} if b else {})}
        room.relations.update({D_IN: both(copy[LEFT], copy[RIGHT]), D_OUT: both(copy[RIGHT])})
    out = egress.check_walking_distance_impl(room, 1, "1F", cell_m=cell, stair_zone_keywords=["樓梯"],
                                             exit_doors=[D_OUT])
    got = {z["zone"]: z["max_walking_m"] for z in out["zones"]}
    assert got == want | {k + "(疊)": v for k, v in want.items()}
    assert len(out["overlapping_zones"]) == 2 and "2 pairs of zones" in out["warnings"][0]
    assert not any("warning" in z for z in out["zones"])


def test_door_opens_onto_both_zones_in_front_of_it(room):
    # The right room is split at y = 0.8, in the middle of the partition door; Archicad names only one part.
    room.elements[RIGHT]["details"]["polygonOutline"] = rect(5.1, 0.8, 9.8, 5.8)
    room.add_element(g(42), "Zone", 0, room.elements[RIGHT]["details"] | {
        "numberStr": "3", "name": "走道", "polygonOutline": rect(5.1, 0.2, 9.8, 0.8)})
    out = egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"], exit_doors=[D_OUT])
    door = next(d for d in out["doors"] if d["door"] == D_IN)
    assert door["zones"] == ["1 辦公室", "2 會議室", "3 走道"]


@pytest.mark.parametrize("cell", [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5])
def test_door_next_to_a_partition_does_not_reach_the_room_behind_it(street, cell):
    out = egress.check_walking_distance_impl(street, 1, "1F", cell_m=cell, stair_zone_keywords=["樓梯"],
                                             exit_doors=[D_OUT])
    assert next(d for d in out["doors"] if d["door"] == D_OUT)["zones"] == ["2 會議室"]
    assert next(z for z in out["zones"] if z["zone"][0] == "1")["max_walking_m"] is None


# ---- zones on top of each other are counted twice in totals

def test_takeoff_warns_about_zones_on_top_of_each_other(room):
    clean = takeoff.get_zone_takeoff_impl(room, 1, "1F")
    assert clean["overlapping_zones"] == [] and clean["warnings"] == []
    room.add_element(g(40), "Zone", 0, {"numberStr": "9", "name": "重疊", "height": 3.4,
                                        "polygonOutline": rect(0.2, 0.2, 2.2, 5.8)})
    room.relations[g(40)] = room.relations[LEFT]
    out = takeoff.get_zone_takeoff_impl(room, 1, "1F")
    assert out["overlapping_zones"] == [{"shared_m2": 11.2, "zones": [
        {"guid": LEFT, "zone": "1 辦公室", "height_m": 3.0, "area_m2": 26.32},
        {"guid": g(40), "zone": "9 重疊", "height_m": 3.4, "area_m2": 11.2}]}]
    assert any("more than once" in w for w in out["warnings"])
    assert out["totals"]["polygon_area_m2"] == pytest.approx(clean["totals"]["polygon_area_m2"] + 11.2)
    # The walking distance check names the same pair, and a zone left out of the totals is no reason to warn.
    walk = egress.check_walking_distance_impl(room, 1, "1F", stair_zone_keywords=["樓梯"], exit_doors=[D_OUT])
    assert walk["overlapping_zones"] == out["overlapping_zones"]
    left_out = takeoff.get_zone_takeoff_impl(room, 1, "1F", exclude_zone_keywords=["重疊"])
    assert left_out["overlapping_zones"] == [] and left_out["warnings"] == []


def test_neighbours_that_barely_overlap_are_not_reported(room):
    room.elements[LEFT]["details"]["polygonOutline"] = rect(0.2, 0.2, 5.12, 5.8)  # 2 cm into the next zone
    assert takeoff.get_zone_takeoff_impl(room, 1, "1F")["overlapping_zones"] == []
    room.add_element(g(41), "Zone", 0, {"numberStr": "8", "name": "管道間", "height": 3.0,
                                        "polygonOutline": rect(6, 1, 6.4, 1.4)})  # small, but wholly inside another one
    found = takeoff.get_zone_takeoff_impl(room, 1, "1F")["overlapping_zones"]
    assert [o["shared_m2"] for o in found] == [0.16]
