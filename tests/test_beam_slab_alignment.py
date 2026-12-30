"""Beam tops at the structural slabs: slabs drawn up to the beam (slab_top) or passing over it (slab_bottom)."""

import math

import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import structure

LEFT, RIGHT, FINISH, BEAM = g(1), g(2), g(3), g(50)
CONCRETE, FLOORING = 1, 2


def rect(x0, y0, x1, y1):
    return [{"x": x, "y": y} for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]


def slab(gw, guid, name, top, outline, layer=CONCRETE, function="load_bearing", thickness=0.15, story=0, **details):
    gw.add_element(guid, "Slab", story, {"thickness": thickness, "level": top - gw.stories[story]["level"],
                                         "offsetFromTop": 0.0, "polygonOutline": outline, "holes": []} | details, eid=name)
    gw.elements[guid] |= {"layer": layer, "function": function}


def beam(gw, guid=BEAM, name="B1", start=(0, 5), end=(10, 5), level=2.9, **details):
    gw.add_element(guid, "Beam", 0, {
        "begCoordinate": dict(zip("xy", start)), "endCoordinate": dict(zip("xy", end)), "level": level,
        "anchorPoint": "TopCenter", "width": 0.4, "height": 0.6, "offset": 0.0, "isFlipped": False, "beamShape": "Straight",
        "slantAngle": 0.0, "arcAngle": 0.0, "verticalCurveHeight": 0.0} | details, eid=name)


def project(*stories):
    gw = FakeArchicad()
    for i, level in enumerate(stories or (0.0,)):
        gw.add_story(i, f"{i + 1}F", level)
    gw.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i, "name": name}
                 for i, name in ((CONCRETE, "結構 - 樓板"), (FLOORING, "完成面 - 樓板"))]
    gw.attributes = {"Layer": gw.layers}
    return gw


@pytest.fixture
def flush():
    """The way the owner draws: structural slabs up to both sides of the beam (y 4.8 and 5.2, tops at 3.0) and a floor
    finish over everything (top 3.05, underside 3.0)."""
    gw = project()
    slab(gw, LEFT, "S-LEFT", 3.0, rect(0, 5.2, 10, 10))
    slab(gw, RIGHT, "S-RIGHT", 3.0, rect(0, 0, 10, 4.8))
    slab(gw, FINISH, "FINISH", 3.05, rect(0, 0, 10, 10), FLOORING, "non_load_bearing", 0.05)
    beam(gw)
    return gw


def preview(gw, alignment="slab_top", **kw):
    kw = kw or {"load_bearing_only": True}
    return structure.preview_beam_slab_alignment_impl(gw, 1, "1F", alignment, **kw)


def apply(gw, p):
    return structure.apply_beam_slab_alignment_impl(gw, 1, p["plan_token"])


def only(rows):
    assert len(rows) == 1, rows
    return rows[0]


# ---- the choices of the user ----

def test_without_choices_nothing_is_planned(flush):
    p = structure.preview_beam_slab_alignment_impl(flush, 1, "1F")
    assert [c["setting"] for c in p["needs_choice"]] == ["alignment", "structural slabs"]
    assert p["plan"] == [] and p["plan_token"] is None
    assert p["slab_groups"] == [
        {"layer": "完成面 - 樓板", "structural_function": "non_load_bearing", "slabs": 1},
        {"layer": "結構 - 樓板", "structural_function": "load_bearing", "slabs": 2}]
    with pytest.raises(ArchicadDataError, match="plan_token"):
        apply(flush, p)


@pytest.mark.parametrize("settings, asked", [
    ({"load_bearing_only": True}, ["alignment"]),
    ({"alignment": "slab_top"}, ["structural slabs"]),
    ({"alignment": "slab_top", "structural_layers": [" "]}, ["structural slabs"]),
    ({"alignment": "slab_top", "target_slabs": {BEAM: LEFT}}, ["structural slabs"]),  # other beams have no slab named
])
def test_each_missing_choice_is_asked_for(flush, settings, asked):
    p = structure.preview_beam_slab_alignment_impl(flush, 1, "1F", **settings)
    assert [c["setting"] for c in p["needs_choice"]] == asked and p["plan_token"] is None


@pytest.mark.parametrize("settings", [
    {"structural_layers": ["No such layer"]}, {"load_bearing_only": True, "max_gap_m": 0},
    {"load_bearing_only": True, "max_gap_m": 4.0}, {"load_bearing_only": True, "target_slabs": {g(77): LEFT}},
    {"load_bearing_only": True, "target_slabs": {BEAM: g(77)}},
])
def test_settings_that_cannot_be_used_are_refused(flush, settings):
    with pytest.raises(ArchicadDataError, match="alignment must be"):
        preview(flush, "top")
    with pytest.raises(ArchicadDataError):
        preview(flush, **settings)


# ---- slab_top ----

@pytest.mark.parametrize("settings", [
    {"load_bearing_only": True}, {"structural_layers": ["結構 - 樓板"]},
    {"structural_layers": ["結構 - 樓板"], "load_bearing_only": True}])
def test_flush_top_is_found_beside_the_beam_not_from_the_finish(flush, settings):
    p = preview(flush, **settings)
    row = only(p["plan"])
    assert (row["old_level_m"], row["new_level_m"], row["shift_m"]) == (2.9, 3.0, 0.1)
    assert (row["basis"], row["slab"], row["new_beam_top_m"], row["slab_top_m"]) == ("slab_top", "S-LEFT", 3.0, 3.0)
    assert [(s["slab"], s["points_by_line"]) for s in row["slabs"]] == [
        ("S-LEFT", {"left": 9, "right": 0}), ("S-RIGHT", {"left": 0, "right": 9})]
    assert "warning" not in row
    f = p["slab_filter"]
    assert (f["matched"], f["excluded"], f["unreadable"]) == (2, 1, 0)
    assert apply(flush, p)["success"] and flush.elements[BEAM]["details"]["level"] == 3.0


def test_slab_bottom_on_a_flush_beam_finds_no_structural_slab_over_the_axis(flush):
    p = preview(flush, "slab_bottom")
    assert p["plan"] == [] and "over the beam axis" in only(p["skipped"])["reason"]


@pytest.mark.parametrize("change", [
    {"anchorPoint": "TopCenter", "offset": 1.0, "begCoordinate": {"x": 0, "y": 4}, "endCoordinate": {"x": 10, "y": 4}},
    {"anchorPoint": "TopLeft", "begCoordinate": {"x": 0, "y": 5.2}, "endCoordinate": {"x": 10, "y": 5.2}},
    {"anchorPoint": "TopRight", "begCoordinate": {"x": 0, "y": 4.8}, "endCoordinate": {"x": 10, "y": 4.8}},
    {"anchorPoint": "TopLeft", "begCoordinate": {"x": 10, "y": 4.8}, "endCoordinate": {"x": 0, "y": 4.8}},
    {"anchorPoint": "TopLeft", "offset": 0.4, "begCoordinate": {"x": 0, "y": 4.8}, "endCoordinate": {"x": 10, "y": 4.8}},
])
def test_offset_and_anchor_place_the_sides_of_the_beam(flush, change):
    """The body of the beam is always y 4.8 to 5.2, wherever its reference line runs."""
    slab(flush, LEFT, "S-LEFT", 3.0, rect(0, 5.2, 10, 5.3))  # strips: a side point 0.1 m off would miss them
    slab(flush, RIGHT, "S-RIGHT", 3.0, rect(0, 4.7, 10, 4.8))
    flush.elements[BEAM]["details"] |= change
    row = only(preview(flush)["plan"])
    assert sum(s["points"] for s in row["slabs"]) == 18 and row["new_level_m"] == 3.0


@pytest.mark.parametrize("anchor, up", [("TopCenter", 0.0), ("Center", 0.3), ("BottomCenter", 0.6)])
def test_the_anchor_gives_the_beam_top(flush, anchor, up):
    flush.elements[BEAM]["details"]["anchorPoint"] = anchor
    flush.elements[BEAM]["details"]["level"] = 2.9 - up
    assert only(preview(flush)["plan"])["new_level_m"] == pytest.approx(3.0 - up)


def test_slabs_of_the_other_stories_do_not_count(flush):
    flush.add_story(1, "2F", 3.2)
    slab(flush, g(7), "2F-SLAB", 3.2 + 3.0, rect(0, 0, 10, 10), story=1)
    slab(flush, g(8), "GROUND", 0.0, rect(0, 0, 10, 10), function=None)
    row = only(preview(flush)["plan"])
    assert row["new_level_m"] == 3.0 and "warning" not in row


def test_edge_beam_with_a_slab_on_one_side(flush):
    del flush.elements[RIGHT]
    row = only(preview(flush)["plan"])
    assert row["new_level_m"] == 3.0 and "right 0 of 9" in row["warning"]


def test_a_beam_in_any_direction(flush):
    for guid in (LEFT, RIGHT):
        del flush.elements[guid]
    c, s = math.cos(0.7), math.sin(0.7)
    turn = lambda pts: [{"x": p["x"] * c - p["y"] * s, "y": p["x"] * s + p["y"] * c} for p in pts]
    slab(flush, LEFT, "S-LEFT", 3.0, turn(rect(0, 0.2, 10, 0.3)))
    slab(flush, RIGHT, "S-RIGHT", 3.0, turn(rect(0, -0.3, 10, -0.2)))
    beam(flush, start=(0, 0), end=(10 * c, 10 * s))
    assert [x["points"] for x in only(preview(flush)["plan"])["slabs"]] == [9, 9]


# ---- different heights ----

def test_two_sides_at_different_heights_are_left_to_the_user(flush):
    flush.elements[RIGHT]["details"]["level"] = 2.8
    p = preview(flush)
    assert p["plan"] == [] and p["skipped"] == []
    row = only(p["needs_decision"])
    assert (row["guid"], row["beam"], row["beam_top_m"]) == (BEAM, "B1", 2.9)
    assert [(c["slab_guid"], c["slab"], c["slab_top_m"], c["points"], c["shift_m"]) for c in row["candidates"]] == [
        (LEFT, "S-LEFT", 3.0, 9, 0.1), (RIGHT, "S-RIGHT", 2.8, 9, -0.1)]
    assert only(apply(flush, p)["needs_decision"])["guid"] == BEAM
    assert flush.elements[BEAM]["details"]["level"] == 2.9, "nothing is written for it"

    p = preview(flush, load_bearing_only=True, target_slabs={BEAM.lower(): RIGHT.lower()})
    row = only(p["plan"])
    assert (row["slab_guid"], row["new_level_m"], row["chosen_by"]) == (RIGHT, 2.8, "user")
    assert "another height" in row["warning"]
    assert apply(flush, p)["success"] and flush.elements[BEAM]["details"]["level"] == 2.8


def test_heights_that_change_along_the_beam_are_left_to_the_user():
    gw = project()
    slab(gw, g(1), "LONG", 3.0, rect(0, 0, 7, 10))
    slab(gw, g(2), "SHORT", 2.9, rect(7, 0, 10, 10))
    beam(gw, level=2.7)
    row = only(preview(gw, "slab_bottom")["needs_decision"])
    assert [c["slab"] for c in row["candidates"]] == ["LONG", "SHORT"]  # upstream order: most sample points first
    assert "upstream rule" in row["reason"]


@pytest.mark.parametrize("settings, reason", [
    ({"target_slabs": {BEAM: g(4)}}, "none of the sample points"),
    ({"target_slabs": {BEAM: g(5)}}, "more than max_gap_m"),
])
def test_a_slab_named_by_the_user_passes_the_same_checks(flush, settings, reason):
    slab(flush, g(4), "ELSEWHERE", 3.0, rect(20, 0, 30, 10))
    slab(flush, g(5), "HIGH", 4.2, rect(0, 0, 10, 10))
    p = preview(flush, load_bearing_only=True, **settings)
    assert p["plan"] == [] and reason in only(p["skipped"])["reason"]


def test_a_named_slab_outside_the_filter_is_used_with_a_warning(flush):
    row = only(preview(flush, load_bearing_only=True, target_slabs={BEAM: FINISH})["plan"])
    assert row["slab_guid"] == FINISH and row["new_level_m"] == 3.05 and "does not meet the filter" in row["warning"]


def test_no_filter_is_needed_when_every_beam_has_a_named_slab(flush):
    p = preview(flush, beam_guids=[BEAM], target_slabs={BEAM: LEFT})
    row = only(p["plan"])
    assert row["new_level_m"] == 3.0 and "no filter was given" in row["warning"]
    assert p["slab_filter"]["matched"] == 0


# ---- slab_bottom: the upstream rule ----

def test_the_main_slab_wins_over_a_nearer_one_of_the_same_underside():
    gw = project()
    slab(gw, g(1), "SMALL", 3.0, rect(4.5, 0, 5.5, 10))
    slab(gw, g(2), "MAIN", 3.0, rect(0, 0, 10, 10))
    beam(gw, level=2.8)
    row = only(preview(gw, "slab_bottom")["plan"])
    assert (row["slab"], row["new_level_m"], row["slab_bottom_m"]) == ("MAIN", 2.85, 2.85)


def test_upstream_order_after_the_sample_count():
    """Equal cover: first the underside lowest in relation to the slab's own story, then the area, then the distance."""
    def hit(name, offset, area, move, points=9):
        return {"slab": {"guid": name, "level_offset": offset, "area": area}, "points": points, "move": move}
    hits = [hit("near", -0.15, 50, 0.1), hit("large", -0.15, 80, 0.5), hit("low", -0.3, 20, 0.9), hit("few", -0.9, 99, 0, 3)]
    assert [h["slab"]["guid"] for h in sorted(hits, key=structure._upstream_order)] == ["low", "large", "near", "few"]


def test_a_main_slab_beyond_the_largest_shift_is_not_replaced_by_a_nearer_one():
    gw = project()
    slab(gw, g(1), "NEAR", 3.0, rect(0, 0, 2, 10))
    slab(gw, g(2), "MAIN", 4.5, rect(0, 0, 10, 10))
    beam(gw, level=2.8)
    p = preview(gw, "slab_bottom")
    assert p["plan"] == [] and "MAIN" in only(p["skipped"])["reason"] and "max_gap_m" in only(p["skipped"])["reason"]


def test_holes_and_arcs_of_the_slab_are_followed():
    gw = project()
    outline = rect(0, 0, 10, 4)
    slab(gw, g(1), "S", 3.0, outline, holes=[{"polygonOutline": rect(2, 1, 8, 3)}])
    beam(gw, start=(2, 2), end=(8, 2), level=2.8)
    assert only(preview(gw, "slab_bottom")["skipped"])["reason"].startswith("no slab")
    # the last edge, x = 0, bulges outwards as a half circle; Tapir ends its arc at the repeated first point
    slab(gw, g(1), "S", 3.0, outline, polygonArcs=[{"begIndex": 3, "endIndex": 4, "arcAngle": math.pi}])
    beam(gw, start=(-1.5, 2), end=(-0.5, 2), level=2.8)
    assert only(preview(gw, "slab_bottom")["plan"])["slabs"][0]["points"] == 9


# ---- structural slabs that cannot be told ----

def test_a_slab_whose_function_cannot_be_read_never_counts_as_structural(flush):
    flush.elements[RIGHT]["function"] = None
    p = preview(flush)
    assert (p["slab_filter"]["matched"], p["slab_filter"]["unreadable"]) == (1, 1)
    assert list(p["slab_filter"]["unreadable_reasons"].values()) == [1]
    assert "could not be checked against the filter" in only(p["plan"])["warning"]
    flush.failing.add("GetCategoryValuesOfElements")
    p = preview(flush)
    assert (p["slab_filter"]["matched"], p["slab_filter"]["unreadable"]) == (0, 3) and p["plan"] == []
    # by layer alone the function is not needed
    assert only(preview(flush, structural_layers=["結構 - 樓板"])["plan"])["new_level_m"] == 3.0


def test_layer_and_function_are_combined_with_and(flush):
    flush.elements[RIGHT]["function"] = "undefined"
    flush.elements[LEFT]["layer"] = FLOORING
    p = preview(flush, structural_layers=["結構 - 樓板"], load_bearing_only=True)
    assert p["slab_filter"]["matched"] == 0 and p["slab_filter"]["excluded"] == 3
    assert p["slab_filter"]["combined_with"] == "and" and p["plan"] == []


# ---- beams left out ----

@pytest.mark.parametrize("change, reason", [
    ({"arcAngle": 1.2, "beamShape": "HorizontallyCurved"}, "curved in plan"), ({"arcAngle": 1.2}, "curved in plan"),
    ({"isSlanted": True}, "slanted"), ({"verticalCurveHeight": 0.3}, "slanted or vertically curved"),
    ({"offset": None}, "offset"), ({"profileAngle": 0.2}, "rotated"), ({"width": None}, "width"), ({"isFlipped": True, "offset": 0.1}, "flipped"),
    ({"segments": [{"geometry": {"width": 0.4, "height": 0.6, "isHomogeneous": False, "endWidth": 0.8,
                                 "endHeight": 0.6}}]}, "width"),
])
def test_beams_that_cannot_be_measured_are_skipped_with_the_reason(flush, change, reason):
    flush.elements[BEAM]["details"] |= change
    p = preview(flush)
    assert p["plan"] == [] and reason in only(p["skipped"])["reason"]


def test_a_named_beam_of_another_story_is_reported(flush):
    p = preview(flush, load_bearing_only=True, beam_guids=[BEAM.lower(), g(99)])
    assert only(p["plan"])["guid"] == BEAM and only(p["skipped"])["guid"] == g(99)


# ---- what the preview is bound to ----

def raise_slab(gw):
    gw.elements[RIGHT]["details"]["level"] += 0.0004  # still counts as the same height


def lower_an_excluded_slab(gw):
    gw.elements[FINISH]["details"]["level"] -= 0.01


def change_function(gw):
    gw.elements[FINISH]["function"] = "load_bearing"


def rename_layer(gw):
    gw.layers[0]["name"] = "STRUCTURE"


def thicken(gw):
    gw.elements[LEFT]["details"]["thickness"] = 0.2


def cut_a_hole(gw):
    gw.elements[LEFT]["details"]["holes"] = [{"polygonOutline": rect(1, 8, 2, 9)}]


def delete_a_slab(gw):
    del gw.elements[RIGHT]


def widen_beam(gw):
    gw.elements[BEAM]["details"]["width"] = 0.42


@pytest.mark.parametrize("change", [raise_slab, lower_an_excluded_slab, change_function, rename_layer, thicken, cut_a_hole,
                                    widen_beam, delete_a_slab])
def test_apply_refuses_when_anything_behind_the_preview_changed(flush, change):
    p = preview(flush, structural_layers=["結構 - 樓板"], load_bearing_only=True)
    assert only(p["plan"])
    change(flush)
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        apply(flush, p)
    assert flush.elements[BEAM]["details"]["level"] == 2.9
