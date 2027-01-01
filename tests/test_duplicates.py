"""Elements already at the place where grid lines or facade panels are to be built. Offline tests only."""

import math
import random
import time

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import design, duplicates, dxf, structure
from archicad_study_mcp.tools.duplicates import Shape, compare, distance, line_overlap
from fake_archicad import g
from test_undo_notes import model, wall

GRIDS = {"x_spacings_m": [6], "y_spacings_m": [8], "extension_m": 1.0, "story": "1F"}  # 1, 2, A, B


@pytest.fixture
def gw():
    gw = model()
    gw.add_story(1, "2F", 3.0)
    gw.grids = []
    return gw


def add_grid(gw, guid, start, end, floor=0, eid="", **broken):
    dx, dy = end[0] - start[0], end[1] - start[1]
    gw.grids.append({"elementId": {"guid": guid}, "floorIndex": floor, "pos": {"x": start[0], "y": start[1]},
                     "angle": math.atan2(dy, dx), "length": math.hypot(dx, dy), "libraryPartName": "Grid"} | broken)
    gw.add_element(guid, "Object", floor, {}, eid=eid)


def grids(gw, **args):
    return structure.preview_create_grids_impl(gw, 1, **GRIDS | args)


def apply_grids(gw, p):
    return structure.apply_create_grids_impl(gw, 1, p["plan_token"])


def labels(p, key="plan"):
    return [r["label"] for r in p[key]]


def written(gw, command):
    return [w[command] for w in gw.writes if command in w]


# ---- grid lines -------------------------------------------------------------

@pytest.mark.parametrize("start, end", [((6, -1), (6, 9)), ((6, 9), (6, -1)), ((6.004, -1), (6, 9.003))],
                         ids=["same", "other way round", "within 5 mm"])
def test_a_line_that_is_there_is_listed_and_not_created(gw, start, end):
    add_grid(gw, g(50), start, end, eid="GR-2")
    p = grids(gw)
    assert labels(p) == ["1", "A", "B"] and (p["to_create"], p["not_created"]) == (3, 1)
    [d] = p["duplicates"]
    assert d["label"] == "2" and d["create"] is False and d["kind"] == "same place and size"
    assert (d["existing"][0]["guid"], d["existing"][0]["id"]) == (g(50), "GR-2")
    assert d["existing"][0]["distance_m"] == pytest.approx(0 if start[0] == 6 else 0.004, abs=1e-6)
    assert "1 of 4 are not created" in p["note"]
    out = apply_grids(gw, p)
    assert out["success"] and [r["label"] for r in out["created"]] == ["1", "A", "B"]


def test_lines_of_another_story_or_farther_away_are_no_duplicates(gw):
    add_grid(gw, g(50), (6, -1), (6, 9), floor=1)
    add_grid(gw, g(51), (6.006, -1), (6.006, 9))
    p = grids(gw)
    assert labels(p) == ["1", "2", "A", "B"] and p["duplicates"] == p["overlaps"] == []


def test_the_user_names_the_lines_to_create_anyway(gw):
    add_grid(gw, g(50), (6, -1), (6, 9))
    add_grid(gw, g(51), (-1, 0), (7, 0))
    p = grids(gw)
    ids = {d["label"]: d["approval_id"] for d in p["duplicates"]}
    assert set(ids) == {"2", "A"} and len(set(ids.values())) == 2
    q = grids(gw, approved_duplicates=[ids["A"]])
    assert labels(q) == ["1", "A", "B"]
    assert [(d["label"], d["create"]) for d in q["duplicates"]] == [("2", False), ("A", True)]
    assert len(apply_grids(gw, q)["created"]) == 3


def test_an_approval_holds_only_for_what_the_user_saw(gw):
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        grids(gw, approved_duplicates=["yes"])
    add_grid(gw, g(50), (6, -1), (6, 9))
    seen = grids(gw)["duplicates"][0]["approval_id"]
    add_grid(gw, g(51), (6, -1), (6, 9))  # one more at the same place
    with pytest.raises(ArchicadDataError, match="ask the user again"):
        grids(gw, approved_duplicates=[seen])
    assert not gw.writes


def test_a_line_added_after_the_preview_stops_the_apply(gw):
    p = grids(gw)
    add_grid(gw, g(50), (6, 9), (6, -1))
    with pytest.raises(ArchicadDataError, match="changed since the preview.*Nothing was written"):
        apply_grids(gw, p)
    with pytest.raises(ArchicadDataError, match="plan_token"):  # used up
        apply_grids(gw, p)
    assert not gw.writes


def test_a_line_added_elsewhere_does_not_stop_the_apply(gw):
    p = grids(gw)
    add_grid(gw, g(50), (60, 9), (60, -1))
    assert apply_grids(gw, p)["success"]


def test_a_shorter_line_on_the_same_axis_is_a_reminder_only(gw):
    add_grid(gw, g(50), (6, 0), (6, 5), eid="GR")
    add_grid(gw, g(51), (6, 9), (6, 20))  # only meets the end of line 2
    p = grids(gw)
    assert labels(p) == ["1", "2", "A", "B"] and p["duplicates"] == []
    [o] = p["overlaps"]
    assert o["label"] == "2" and o["existing"] == [{"guid": g(50), "id": "GR"}]
    assert "1 partly overlap" in p["note"]
    assert len(apply_grids(gw, p)["created"]) == 4


def test_nothing_left_to_create_gives_no_token(gw):
    assert apply_grids(gw, grids(gw))["success"]
    p = grids(gw)
    assert p["plan"] == [] and p["plan_token"] is None and p["not_created"] == 4
    assert "no plan_token" in p["note"]


def test_lines_of_one_batch_at_the_same_place(gw):
    p = grids(gw, x_spacings_m=[6, 0.004])
    assert labels(p) == ["1", "2", "A", "B"]
    [d] = p["duplicates"]
    assert d["label"] == "3" and d["existing"] == [] and d["same_batch"][0]["label"] == "2"
    q = grids(gw, x_spacings_m=[6, 0.004], approved_duplicates=[d["approval_id"]])
    assert labels(q) == ["1", "2", "3", "A", "B"]


@pytest.mark.parametrize("broken", [{"elementId": {}}, {"elementId": None}, {"pos": {"x": "6", "y": -1}}, {"pos": [6, -1]},
                                    {"angle": math.nan}, {"length": math.inf}, {"error": {"code": -1}}, {"length": 0.0}, {"pos": {}}, {"angle": None}, {"floorIndex": None}])
def test_unreadable_lines_are_counted(gw, broken):
    add_grid(gw, g(50), (6, -1), (6, 9), **broken)
    p = grids(gw)
    assert p["unreadable_existing"] == 1 and p["note"].startswith("WARNING: 1 existing elements could not be read")
    assert p["plan_token"] and p["to_create"] == 4  # a reminder, no refusal, even if none could be read
    assert apply_grids(gw, p)["success"]


@pytest.mark.parametrize("fail", [
    lambda gw: gw.failing.add("GetGridElements"), lambda gw: setattr(gw, "_t_GetGridElements", lambda p: {}),
    lambda gw: setattr(gw, "window", "Layout")], ids=["command fails", "no list", "layout in front"])
def test_no_token_when_the_lines_cannot_be_read(gw, fail):
    p = grids(gw)
    fail(gw)
    with pytest.raises(Exception):
        grids(gw)
    with pytest.raises(Exception):
        apply_grids(gw, p)
    assert not gw.writes


def test_a_duplicate_on_a_hidden_layer_is_found_and_marked(gw):
    add_grid(gw, g(50), (6, -1), (6, 9))
    gw.hidden.add(g(50))
    assert grids(gw)["duplicates"][0]["existing"][0]["on_hidden_layer"] is True


def test_the_list_stops_at_60_rows_and_says_so(gw):
    for i in range(71):
        add_grid(gw, g(100 + i), (i * 3, -1), (i * 3, 9))
    p = grids(gw, x_spacings_m=[3] * 70)
    assert len(p["duplicates"]) == duplicates.SHOWN_ROWS == dxf.SHOWN_ROWS
    assert p["duplicates_not_shown"] == 11 and p["not_created"] == 71


# ---- grid lines without a story ----------------------------------------------

def asked(gw, p):
    assert (p["needs_choice"], p["plan"], p["plan_token"], p["preview_only"]) == (["story"], [], None, True)
    assert "to_create" not in p and not gw.writes


def test_without_a_story_the_user_is_asked_and_nothing_is_planned(gw):
    gw.shown_story, gw.skip_null_floor = 1, True
    p = grids(gw, story=None)
    asked(gw, p)
    assert p["stories"] == [
        {"index": 0, "shown_number": 1, "name": "1F", "level_m": 0.0, "shown_now": False},
        {"index": 1, "shown_number": 2, "name": "2F", "level_m": 3.0, "shown_now": True}]
    assert "Ask the user which story" in p["note"] and gw.shown_story == 1
    assert grids(gw, story=None, x_spacings_m=[], y_spacings_m=[]) == p  # the list, before the spacings are known


def test_an_unknown_shown_story_marks_none(gw):
    gw.shown_story = 7
    p = grids(gw, story=None)
    asked(gw, p)
    assert not any(s["shown_now"] for s in p["stories"]) and "did not say which story it shows" in p["note"]


@pytest.mark.parametrize("answer", [{}, {"stories": []}, {"stories": [{"name": "1F"}]}, "raise"])
def test_stories_that_cannot_be_read_are_said_so(gw, monkeypatch, answer):
    tapir = gw.tapir

    def broken(port, name, params=None):
        if name != "GetStories":
            return tapir(port, name, params)
        if answer == "raise":
            raise ArchicadDataError("GetStories failed")
        return answer

    monkeypatch.setattr(gw, "tapir", broken)
    p = grids(gw, story=None)
    asked(gw, p)
    assert p["stories"] is None and "could not be read" in p["note"]


def test_with_a_story_the_shown_one_does_not_matter(gw):
    p = grids(gw)
    gw.shown_story = 1
    assert apply_grids(gw, p)["success"]
    assert {i["floorIndex"] for i in written(gw, "CreateGridElements")[0]["gridElements"]} == {0}


# ---- facade panels -----------------------------------------------------------

ANGLES = pytest.mark.parametrize("angle", [0, 30, 90, 215])


def slanted_wall(gw, angle):
    wall(gw, g(1), length=6, name="W1")
    a = math.radians(angle)
    gw.elements[g(1)]["details"]["endCoordinate"] = {"x": 6 * math.cos(a), "y": 6 * math.sin(a)}


def panels(gw, **args):
    return design.preview_facade_panels_impl(gw, 1, g(1), **{"panel_width_m": 1, "panel_height_m": 1, "gap_m": 0.2} | args)


def apply_panels(gw, p):
    return design.apply_facade_panels_impl(gw, 1, p["plan_token"])


@pytest.fixture
def one_panel(gw):
    """A morph at the place of the first planned panel."""
    slanted_wall(gw, 0)
    p = panels(gw)
    gw.add_element(g(60), "Morph", 0, gw.morph_details(
        {"basePoint": p["plan"][0]["base"], "size": p["plan"][0]["size"]} | p["axes"]))
    return gw, gw.elements[g(60)]["details"]


@ANGLES
def test_the_same_panels_are_not_created_twice(gw, angle):
    slanted_wall(gw, angle)
    first = panels(gw)
    assert first["duplicates"] == first["overlaps"] == [] and first["to_create"] == first["panel_count"] == 10
    made = apply_panels(gw, first)["morph_guids"]
    p = panels(gw)
    assert p["plan"] == [] and p["plan_token"] is None and p["not_created"] == 10
    assert {d["kind"] for d in p["duplicates"]} == {"same place and size"}
    assert {d["existing"][0]["guid"] for d in p["duplicates"]} == set(made)
    # the other side of the wall and another height are other places
    assert panels(gw, side="left")["not_created"] == 0
    assert panels(gw, bottom_m=1.2, top_m=2.2)["not_created"] == 5  # exactly the second row


@ANGLES
@pytest.mark.parametrize("size", [{"depths_m": [0.15]}, {"panel_width_m": 0.9, "gap_m": 0.3}])
def test_another_size_at_the_same_place_is_listed_apart(gw, angle, size):
    slanted_wall(gw, angle)
    apply_panels(gw, panels(gw, top_m=1.0))
    p = panels(gw, top_m=1.0, **size)
    assert p["to_create"] == 0 and {d["kind"] for d in p["duplicates"]} == {"same place, other size"}


def test_approved_panels_are_created_and_the_rest_is_not(gw):
    slanted_wall(gw, 0)
    apply_panels(gw, panels(gw))
    d = panels(gw)["duplicates"][3]
    p = panels(gw, approved_duplicates=[d["approval_id"]])
    assert [(r["row"], r["col"]) for r in p["plan"]] == [(d["row"], d["col"])] and p["plan_total"] == 1
    assert apply_panels(gw, p)["created"] == 1


def test_panels_that_cover_others_in_part_are_a_reminder(gw):
    slanted_wall(gw, 0)
    apply_panels(gw, panels(gw, top_m=1.0))
    p = panels(gw, top_m=1.0, panel_width_m=2.5)
    assert p["duplicates"] == [] and p["to_create"] == 2 and p["overlaps"]
    # panels that only touch are no overlap
    assert panels(gw, bottom_m=1.0, top_m=2.0)["overlaps"] == []


def test_a_panel_added_after_the_preview_stops_the_apply(gw):
    slanted_wall(gw, 0)
    p, q = panels(gw), panels(gw, bottom_m=1.2, top_m=2.2)  # q: only the second row, so not identical to p
    assert q["to_create"] and apply_panels(gw, p)["success"]
    writes = len(gw.writes)
    with pytest.raises(ArchicadDataError, match="changed since the preview.*Nothing was written"):
        apply_panels(gw, q)
    assert len(gw.writes) == writes


def test_unreadable_morphs_are_counted_and_far_ones_are_not_read(gw):
    slanted_wall(gw, 0)
    for n in (60, 61):
        gw.add_element(g(n), "Morph", 0, {})
    gw.boxes3d = {g(61): {"xMin": 90, "xMax": 91, "yMin": 0, "yMax": 1, "zMin": 0, "zMax": 1}}
    p = panels(gw)
    assert p["unreadable_existing"] == 1 and p["note"].startswith("WARNING: 1 existing elements could not be read")
    assert p["plan_token"] and apply_panels(gw, p)["success"]


def test_no_token_when_the_morphs_cannot_be_read(gw):
    slanted_wall(gw, 0)
    p = panels(gw)
    gw.add_element(g(60), "Morph", 0, {})
    for command in ("GetElementsByType", "Get3DBoundingBoxes", "GetDetailsOfElements"):
        gw.failing = {command}
        with pytest.raises(Exception):
            panels(gw)
    with pytest.raises(Exception):
        apply_panels(gw, p)
    assert not gw.writes


def tilted(gw, height, **at):
    """A panel leaning away from the wall by 45 degrees, its lowest edge at the given place."""
    c = math.sqrt(0.5)
    gw.add_element(g(60), "Morph", 0, gw.morph_details({
        "basePoint": at, "size": {"x": 1.0, "y": 0.05, "z": height}, "xAxis": {"x": 1.0, "y": 0.0, "z": 0.0},
        "yAxis": {"x": 0.0, "y": -c, "z": c}, "zAxis": {"x": 0.0, "y": c, "z": c}}), eid="LEAN")


@pytest.mark.parametrize("y, z", [(-0.2 - math.sqrt(0.5), 0.0), (-0.7, 0.05)], ids=["same outline edge", "partly"])
def test_a_leaning_morph_is_a_reminder_only(gw, y, z):
    slanted_wall(gw, 0)
    tilted(gw, 1.0, x=0.1, y=y, z=z)
    p = panels(gw, panel_height_m=0.2, top_m=0.2, face_offset_m=0.2)
    assert p["duplicates"] == [] and p["not_created"] == 0
    [o] = p["overlaps"]
    assert o["existing"] == [{"guid": g(60), "by_outline": True, "id": "LEAN"}]
    assert "may not really touch" in p["note"]
    assert apply_panels(gw, p)["created"] == p["to_create"] == 5


def test_an_outline_that_only_touches_is_told_and_a_box_is_not(one_panel):
    gw, d = one_panel
    d["origin"]["z"] = 1.0
    assert panels(gw, top_m=1.0)["overlaps"] == []
    d["body"]["vertices"].append({"x": 0.5, "y": 0.025, "z": 1.0})  # no longer a plain box
    assert len(panels(gw, top_m=1.0)["overlaps"]) == 1


@pytest.mark.parametrize("change", [
    lambda v: v.pop(), lambda v: v.append({"x": 0.5, "y": 0.0, "z": 0.0}), lambda v: v[7].update(z=0.9),
    lambda v: [p.update(y=0.0) for p in v]], ids=["seven corners", "one more", "cut", "flat"])
def test_only_a_plain_box_can_be_at_the_same_place(one_panel, change):
    gw, d = one_panel
    assert panels(gw)["not_created"] == 1
    change(d["body"]["vertices"])
    p = panels(gw)
    assert p["not_created"] == 0 and p["overlaps"][0]["existing"][0]["by_outline"] is True


# ---- answers that are not whole ----------------------------------------------------

MALFORMED = "gave an incomplete answer.*Nothing was written"


@pytest.mark.parametrize("answer", [
    {}, [], {"gridElements": None}, {"gridElements": {}}, {"gridElements": [None]}, {"gridElements": [], "cancelled": True},
    {"gridElements": [], "error": {"code": -1}}], ids=str)
def test_a_malformed_grid_answer_is_an_error(gw, answer):
    p = grids(gw)
    gw._t_GetGridElements = lambda _: answer
    with pytest.raises(ArchicadDataError, match=MALFORMED):
        grids(gw)
    with pytest.raises(ArchicadDataError, match=MALFORMED):
        apply_grids(gw, p)
    assert not gw.writes


@pytest.mark.parametrize("command, answer", [
    ("GetElementsByType", {}), ("GetElementsByType", {"elements": [None]}),
    ("GetElementsByType", {"elements": [], "cancelled": True}),
    ("Get3DBoundingBoxes", {"boundingBoxes3D": [None]}), ("Get3DBoundingBoxes", {"boundingBoxes3D": []}),
    ("Get3DBoundingBoxes", {"boundingBoxes3D": [{}], "cancelled": True})], ids=str)
def test_a_malformed_morph_answer_is_an_error(gw, command, answer):
    slanted_wall(gw, 0)
    p = panels(gw)
    gw.add_element(g(60), "Morph", 0, {})
    setattr(gw, "_t_" + command, lambda _: answer)
    with pytest.raises(ArchicadDataError, match=MALFORMED):
        panels(gw)
    with pytest.raises(ArchicadDataError, match=MALFORMED):
        apply_panels(gw, p)
    assert not gw.writes


@pytest.mark.parametrize("rows", [None, [], [None]], ids=str)
def test_malformed_details_of_morphs_are_an_error(gw, rows):
    slanted_wall(gw, 0)
    gw.add_element(g(60), "Morph", 0, {})
    details = gw._t_GetDetailsOfElements
    gw._t_GetDetailsOfElements = lambda p: (
        {"detailsOfElements": rows} if p["elements"][0]["elementId"]["guid"] == g(60) else details(p))
    with pytest.raises(ArchicadDataError, match=MALFORMED):
        panels(gw)


@pytest.mark.parametrize("item", [{}, {"elementId": {}}, {"elementId": {"guid": ""}}, {"error": {"code": -1}}], ids=str)
def test_morphs_without_a_guid_are_counted(gw, item):
    slanted_wall(gw, 0)
    listed = gw._t_GetElementsByType
    gw._t_GetElementsByType = lambda p: {"elements": [item]} if p["elementType"] == "Morph" else listed(p)
    p = panels(gw)
    assert p["unreadable_existing"] == 1 and p["plan_token"] and p["note"].startswith("WARNING: 1 ")


@pytest.mark.parametrize("index", [0, 3, -1])
@pytest.mark.parametrize("value", [math.nan, math.inf, "1", None, True], ids=str)
def test_one_bad_vertex_makes_a_morph_unreadable(one_panel, index, value):
    gw, d = one_panel
    d["body"]["vertices"][index]["x"] = value
    p = panels(gw)
    assert (p["unreadable_existing"], p["not_created"]) == (1, 0)


def test_an_error_beside_the_body_makes_a_morph_unreadable(one_panel):
    gw, _ = one_panel
    details = gw._t_GetDetailsOfElements
    gw._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [
        r | {"error": {"code": -1}} if gw.elements[e["elementId"]["guid"]]["type"] == "Morph" else r
        for e, r in zip(p["elements"], details(p)["detailsOfElements"])]}
    assert panels(gw)["unreadable_existing"] == 1


@pytest.mark.parametrize("box", [
    {"xMin": 100, "xMax": -100}, {"xMin": "90", "xMax": "91"}, {"xMin": 90, "xMax": math.nan}, {"xMin": 90, "xMax": None}],
    ids=str)
def test_a_wrong_box_does_not_hide_a_morph(one_panel, box):
    gw, _ = one_panel
    gw.boxes3d = {g(60): {"yMin": 0, "yMax": 1, "zMin": 0, "zMax": 1} | box}
    assert panels(gw)["not_created"] == 1


# ---- the geometry that a preview and an approval stand for ------------------------

REFUSED = "changed since the .*Nothing was written"


@pytest.mark.parametrize("approve", [False, True])
def test_a_line_moved_by_the_same_distance_stops_the_apply(gw, approve):
    add_grid(gw, g(50), (5.998, -1), (5.998, 9))
    p = grids(gw, approved_duplicates=[grids(gw)["duplicates"][0]["approval_id"]] if approve else None)
    gw.grids[0]["pos"]["x"] = 6.002
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_grids(gw, p)
    assert not gw.writes


@pytest.mark.parametrize("change", [
    lambda gw: gw.grids[0]["pos"].update(y=0.5), lambda gw: gw.grids[0].update(length=5.5), lambda gw: gw.grids.clear()],
    ids=["moved along", "longer", "gone"])
def test_a_changed_overlap_stops_the_apply(gw, change):
    add_grid(gw, g(50), (6, 0), (6, 5))
    p = grids(gw)
    assert p["overlaps"]
    change(gw)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_grids(gw, p)
    assert not gw.writes


def test_a_far_line_may_move(gw):
    add_grid(gw, g(50), (60, 0), (60, 5))
    p = grids(gw)
    gw.grids[0]["pos"]["y"] = 1.0
    assert apply_grids(gw, p)["success"]


def test_an_approval_ends_when_the_existing_line_moves(gw):
    add_grid(gw, g(50), (6, -1), (6, 9))
    seen = grids(gw)["duplicates"][0]["approval_id"]
    gw.grids[0]["pos"]["x"] = 6.001
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        grids(gw, approved_duplicates=[seen])


@ANGLES
@pytest.mark.parametrize("before, after", [(-0.002, 0.004), (0.2, 0.1)], ids=["same distance", "overlap"])
def test_a_moved_panel_stops_the_apply(gw, angle, before, after):
    slanted_wall(gw, angle)
    first = panels(gw)["plan"][0]
    gw.add_element(g(60), "Morph", 0, gw.morph_details({"basePoint": first["base"], "size": first["size"]}
                                                       | panels(gw)["axes"]))
    at = gw.elements[g(60)]["details"]["origin"]
    at["z"] += before
    p = panels(gw)
    assert len(p["duplicates"]) + len(p["overlaps"]) == 1
    at["z"] += after
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_panels(gw, p)
    assert not gw.writes


def test_an_approval_ends_when_wall_and_panels_move_together(gw):
    slanted_wall(gw, 0)
    apply_panels(gw, panels(gw))
    seen = panels(gw)["duplicates"][0]["approval_id"]
    for end in ("begCoordinate", "endCoordinate"):
        gw.elements[g(1)]["details"][end]["x"] += 20
    for e in gw.elements.values():
        if e["type"] == "Morph":
            e["details"]["origin"]["x"] += 20
    assert panels(gw)["not_created"] == 10
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        panels(gw, approved_duplicates=[seen])


def test_an_approval_ends_when_the_wall_changes_story(gw):
    slanted_wall(gw, 0)
    apply_panels(gw, panels(gw))
    seen = panels(gw)["duplicates"][0]["approval_id"]
    gw.elements[g(1)]["floorIndex"] = 1
    gw.elements[g(1)]["details"]["bottomOffset"] = -3.0  # at the same height as before
    assert panels(gw)["not_created"] == 10
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        panels(gw, approved_duplicates=[seen])


# ---- the comparison itself, also for columns and beams --------------------------

def test_points_compare_by_distance_and_size():
    there = [Shape(((0.0, 0.0),), (0.4, 0.6), g(1))]
    rows = [Shape(((0.05, 0.0),), (0.4, 0.6)), Shape(((0.0, 0.05),), (0.5, 0.6)), Shape(((0.051, 0.0),), (0.4, 0.6))]
    found = compare(rows, there, 0.05, None, ("columns", 0), overlap=lambda a, b, tolerance: False)
    assert [(d["row"], d["kind"]) for d in found["duplicates"]] == [
        (0, "same place and size"), (1, "same place, other size")]
    assert found["build"] == [2]


def test_the_index_misses_nothing():
    """Every pair compared directly gives the same rows, also far from the origin and across cells."""
    rng = random.Random(1)

    def line(guid=None):
        x, y = 200000 + rng.randrange(12), 2500000 + rng.randrange(12)
        dx, dy = rng.choice([(1, 0), (0, 1), (0.6, 0.8)])
        n = rng.choice([0.5, 3, 7, -6])
        e = rng.choice([0, 0.004, 0.02])
        return Shape(((x + e, y), (x + e + n * dx, y + n * dy)), (), guid)

    there, rows = [line(g(i)) for i in range(250)], [line() for _ in range(120)]
    found = compare(rows, there, 0.005, None, ())
    same = {n: {o.guid for o in there if distance(r, o) <= 0.005 + 1e-9} for n, r in enumerate(rows)}
    assert {d["row"]: {h["guid"] for h in d["existing"]} for d in found["duplicates"] if d["existing"]} == {
        n: hits for n, hits in same.items() if hits}
    partly = {n: sorted(o.guid for o in there if line_overlap(rows[n], o, 0.005) and o.guid not in same[n])
              for n in found["build"]}
    assert {o["row"]: o["existing"] for o in found["overlaps"] if o["existing"]} == {n: v for n, v in partly.items() if v}
    assert any(same.values()) and any(partly.values())


@pytest.mark.parametrize("tolerance", [0.05, 1.0, 1.9, 2.02, 3.0, 25.0])
def test_no_tolerance_is_too_large_for_the_index(tolerance):
    rng = random.Random(6)

    def shape(ends, guid=None):
        x, y = rng.uniform(-60, 60), rng.uniform(-60, 60)
        angle, length = rng.uniform(-math.pi, math.pi), rng.uniform(0.5, 40)
        return Shape(((x, y), (x + length * math.cos(angle), y + length * math.sin(angle)))[:ends], (), guid)

    for ends, overlap in ((1, lambda *_: False), (2, line_overlap)):
        there, rows = [shape(ends, g(i)) for i in range(300)], [shape(ends) for _ in range(80)]
        rows += [Shape(tuple((x + tolerance * 0.999, y) for x, y in s.points)) for s in there[:40]]
        found = compare(rows, there, tolerance, None, (), overlap=overlap)
        hits = {n: {o.guid for o in there if distance(r, o) <= tolerance + 1e-9} for n, r in enumerate(rows)}
        assert {n: h for n, h in hits.items() if h} == {
            d["row"]: {e["guid"] for e in d["existing"]} for d in found["duplicates"] if d["existing"]}
        assert {o["row"]: set(o["existing"]) for o in found["overlaps"] if o["existing"]} == {
            n: part for n in found["build"]
            if (part := {o.guid for o in there if o.guid not in hits[n] and overlap(rows[n], o, tolerance)})}


def test_a_match_two_cells_away_is_found():
    found = compare([Shape(((-0.01, 0.0),))], [Shape(((2.0, 0.0),), (), g(1))], 2.02, None, ())
    assert found["build"] == [] and found["duplicates"][0]["existing"][0]["guid"] == g(1)


def test_500_lines_against_5000_are_quick():
    there = [Shape(((x, y), (x + 6.0, y)), (), g(i)) for i, (x, y) in
             enumerate((c * 3.0, r * 1.5) for r in range(50) for c in range(100))]
    rows = [Shape(((x, y), (x + 6.0, y))) for x, y in ((c * 6.0, r * 1.5) for r in range(10) for c in range(50))]
    start = time.perf_counter()
    found = compare(rows, there, 0.005, None, ())
    assert len(found["duplicates"]) == 500 and time.perf_counter() - start < 10  # about 0.2 s; the limit is for slow machines
