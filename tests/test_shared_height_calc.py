"""Characterization tests pinning current Zone/opening height conversion behaviour
for get_zone_takeoff_impl and get_exterior_openings_by_zone_impl before refactoring.

Covers: normal cases, floor thickness, openings straddling zone top/bottom,
different stories, missing values, non-numeric values, NaN/infinity, and zero/negative heights.
"""

from __future__ import annotations

import math

import pytest

from archicad_study_mcp.tools import review, takeoff
from fake_archicad import FakeArchicad, g

TOP = g(8100)
ZONE_A = g(8101)
WALL_A = g(8102)
WALL_OTHER = g(8103)
WIN_A = g(8104)
WIN_OTHER = g(8105)
DOOR_A = g(8106)

BOTH_TOOLS = pytest.mark.parametrize(
    "tool",
    [takeoff.get_zone_takeoff_impl, review.get_exterior_openings_by_zone_impl],
)


def _rect(x: float, y: float, w: float, h: float) -> list[dict]:
    return [
        {"x": x, "y": y},
        {"x": x + w, "y": y},
        {"x": x + w, "y": y + h},
        {"x": x, "y": y + h},
    ]


def _make_model(
    *,
    stories: list[tuple[int, str, object]] | None = None,
    zone_story: int = 0,
    zone_details: dict | None = None,
    zone_top: object = "2.8",
    wall_story: int = 0,
    wall_offset: object = 0.0,
    win_details: dict | None = None,
) -> FakeArchicad:
    m = FakeArchicad()
    for idx, name, level in (stories if stories is not None else [(-1, "B1F", -3.0), (0, "1F", 0.0), (1, "2F", 3.2)]):
        m.add_story(idx, name, level)
    m.add_property(TOP, "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    m.add_element(
        WALL_A,
        "Wall",
        wall_story,
        {
            "geometryType": "Straight",
            "begCoordinate": {"x": 0.0, "y": 0.0},
            "endCoordinate": {"x": 5.0, "y": 0.0},
            "height": 3.0,
            "bottomOffset": wall_offset,
        },
        eid="W1",
    )
    zd = {
        "numberStr": "101",
        "name": "Room",
        "polygonOutline": _rect(0.0, 0.0, 5.0, 4.0),
        "height": 2.7,
        "bottomOffset": 0.0,
        "floorThickness": 0.1,
    }
    if zone_details:
        zd.update(zone_details)
    props = {} if zone_top is _OMIT else {TOP: zone_top}
    m.add_element(ZONE_A, "Zone", zone_story, zd, props)
    m.relations[ZONE_A] = {
        "zoneRelations": {
            "wallParts": [{"elementId": {"guid": WALL_A}, "begDistance": 0.0, "endDistance": 5.0}],
        }
    }
    if win_details is not None:
        wd = {
            "width": 2.0,
            "height": 1.2,
            "sillHeight": 1.0,
            "ownerElementId": {"guid": WALL_A},
            "libPart": {"name": "Window"},
        } | win_details
        m.add_element(WIN_A, "Window", zone_story, wd, eid="WIN1")
        m.relations[WIN_A] = {"openingRelations": {"fromRoom": {"guid": ZONE_A}}}
    return m


_OMIT = object()


def _add_other_story_window(
    m: FakeArchicad,
    *,
    opening_story: int = -1,
    wall_story: int = -1,
    wall_offset: object = 0.0,
    sill: object = 5.0,
    height: object = 1.0,
    width: object = 1.2,
    include_wall: bool = True,
    owner_guid: str | None = WALL_OTHER,
) -> None:
    if include_wall:
        m.add_element(
            WALL_OTHER,
            "Wall",
            wall_story,
            {
                "geometryType": "Straight",
                "begCoordinate": {"x": 0.0, "y": 4.0},
                "endCoordinate": {"x": 5.0, "y": 4.0},
                "height": 3.0,
                "bottomOffset": wall_offset,
            },
            eid="W_OTHER",
        )
    details = {
        "width": width,
        "height": height,
        "sillHeight": sill,
        "libPart": {"name": "OtherWin"},
    }
    if owner_guid is not None:
        details["ownerElementId"] = {"guid": owner_guid}
    m.add_element(WIN_OTHER, "Window", opening_story, details, eid="W_OTHER_OP")
    m.relations[WIN_OTHER] = {"openingRelations": {}}


def _zone(out: dict, guid: str = ZONE_A) -> dict:
    return next(z for z in out["zones"] if z["guid"] == guid)


def _other_summary(out: dict) -> tuple[list[tuple[str, str]], int]:
    other = out["other_story_openings"]
    return [(r["guid"], r["reason"]) for r in other["openings"]], other["height_unknown"]


# ---------------------------------------------------------------- 1. Normal cases & floor thickness

@pytest.mark.parametrize("wall_offset,sill,height,top,band,exp_bot,exp_top,exp_band_area", [
    # Standard: opening 1.0..2.5, band 2.0..2.8 -> overlap 0.5 * 2.0 = 1.0
    (0.0, 1.0, 1.5, "2.8", 0.8, 1.0, 2.5, 1.0),
    # Completely inside band: opening 2.1..2.6, band 2.0..2.8 -> overlap 0.5 * 2.0 = 1.0
    (0.0, 2.1, 0.5, "2.8", 0.8, 2.1, 2.6, 1.0),
    # Completely below band: opening 0.5..1.9, band 2.0..2.8 -> overlap 0.0
    (0.0, 0.5, 1.4, "2.8", 0.8, 0.5, 1.9, 0.0),
    # Touching band bottom exactly: opening 0.5..2.0, band 2.0..2.8 -> overlap 0.0
    (0.0, 0.5, 1.5, "2.8", 0.8, 0.5, 2.0, 0.0),
    # Completely above zone top: opening 2.9..3.4, band 2.0..2.8 -> overlap 0.0
    (0.0, 2.9, 0.5, "2.8", 0.8, 2.9, 3.4, 0.0),
    # Touching zone top from above: opening 2.8..3.4, band 2.0..2.8 -> overlap 0.0
    (0.0, 2.8, 0.6, "2.8", 0.8, 2.8, 3.4, 0.0),
    # Same-story wall with positive and negative bottomOffset
    (0.25, 1.0, 1.2, "2.8", 0.8, 1.25, 2.45, 0.9),
    (-0.3, 1.5, 1.2, "2.8", 0.8, 1.2, 2.4, 0.8),
    # Floor thickness 0.25 included in Archicad top ("2.95"): band 2.15..2.95
    (0.0, 1.0, 1.4, "2.95", 0.8, 1.0, 2.4, 0.5),
])
def test_exterior_band_normal_and_floor_thickness(
    wall_offset, sill, height, top, band, exp_bot, exp_top, exp_band_area
):
    m = _make_model(
        zone_details={"height": 2.7, "bottomOffset": 0.0, "floorThickness": 0.25},
        zone_top=top,
        wall_offset=wall_offset,
        win_details={"width": 2.0, "height": height, "sillHeight": sill},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=band)
    z = _zone(out)
    op = z["openings"][0]
    assert z["zone_top_m"] == pytest.approx(float(top))
    assert op["opening_bottom_m"] == pytest.approx(exp_bot)
    assert op["opening_top_m"] == pytest.approx(exp_top)
    assert op["band_area_m2"] == pytest.approx(exp_band_area)
    assert z["band_area_m2"] == pytest.approx(exp_band_area)
    assert z["band_area_known_m2"] == pytest.approx(exp_band_area)
    assert z["band_openings_unknown"] == 0
    assert z["warnings"] == []


@BOTH_TOOLS
@pytest.mark.parametrize("zone_top,floor_thick,op_bot,op_h,exp_listed,exp_unknown", [
    # Readable top includes floor thickness (2.7 + 0.25 = 2.95): opening at 2.72..2.90 reaches zone
    ("2.95", 0.25, 2.72, 0.18, True, 0),
    # Readable top 2.95: opening starting at 2.945 (overlap 0.005 <= 0.01) is ignored
    ("2.95", 0.25, 2.945, 0.5, False, 0),
    # Unreadable top, floorThickness 0.8 pushes limit to 3.5 (above 2F story line 3.2)
    (None, 0.8, 3.3, 0.5, False, 1),
    (None, 0.8, 3.495, 0.5, False, 0),
    (None, 0.8, 3.6, 0.5, False, 0),
    # Unreadable top, floorThickness 0.1 -> story line 3.2 is higher than 2.7 + 0.1 = 2.8
    (None, 0.1, 3.0, 0.5, False, 1),
    (None, 0.1, 3.25, 0.5, False, 0),
    # Unreadable top, floorThickness unusable (0, negative, None, non-numeric, NaN, inf) -> falls back to story line 3.2
    (None, 0.0, 3.0, 0.5, False, 1),
    (None, -0.5, 3.0, 0.5, False, 1),
    (None, None, 3.0, 0.5, False, 1),
    (None, "thick", 3.0, 0.5, False, 1),
    (None, float("nan"), 3.0, 0.5, False, 1),
    (None, float("inf"), 3.0, 0.5, False, 1),
    (None, float("-inf"), 3.0, 0.5, False, 1),
])
def test_other_story_floor_thickness_with_and_without_zone_top(
    tool, zone_top, floor_thick, op_bot, op_h, exp_listed, exp_unknown
):
    m = _make_model(
        zone_details={"height": 2.7, "bottomOffset": 0.0, "floorThickness": floor_thick},
        zone_top=zone_top,
    )
    # Wall on B1F (-3.0) with bottomOffset 0 -> sill = op_bot + 3.0 gives opening bottom = op_bot on 1F
    _add_other_story_window(m, opening_story=-1, wall_story=-1, wall_offset=0.0, sill=op_bot + 3.0, height=op_h)
    out = tool(m, 1, "1F")
    expected_rows = [(WIN_OTHER, "reaches_zone_height")] if exp_listed else []
    assert _other_summary(out) == (expected_rows, exp_unknown)


# ---------------------------------------------------------------- 2. Openings straddling zone top or bottom

@pytest.mark.parametrize("sill,height,exp_band_area", [
    # Straddles zone top (2.5..3.5 vs band 2.0..2.8) -> 0.3 * 2.0 = 0.6
    (2.5, 1.0, 0.6),
    # Spans entire band from below band bottom to above zone top (1.5..3.5 vs 2.0..2.8) -> 0.8 * 2.0 = 1.6
    (1.5, 2.0, 1.6),
    # Straddles band bottom (1.5..2.3 vs 2.0..2.8) -> 0.3 * 2.0 = 0.6
    (1.5, 0.8, 0.6),
    # Straddles zone bottom (starts at -0.5 below story, ends at 2.3 inside band) -> 0.3 * 2.0 = 0.6
    (-0.5, 2.8, 0.6),
    # Straddles zone bottom only (-0.5..1.5, below band 2.0..2.8) -> 0.0
    (-0.5, 2.0, 0.0),
])
def test_exterior_band_opening_straddling_top_and_bottom(sill, height, exp_band_area):
    m = _make_model(
        zone_top="2.8",
        win_details={"width": 2.0, "height": height, "sillHeight": sill},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    op = _zone(out)["openings"][0]
    assert op["opening_bottom_m"] == pytest.approx(sill)
    assert op["opening_top_m"] == pytest.approx(sill + height)
    assert op["band_area_m2"] == pytest.approx(exp_band_area)


@BOTH_TOOLS
@pytest.mark.parametrize("zone_top,op_bot,op_h,exp_listed,exp_unknown", [
    # Zone bottomOffset=0.2, height=2.5 (sure=2.7), top=2.8, 2F=3.2
    # Straddles zone bottom (> 0.01 m inside): -0.5..0.25 -> overlap 0.05 -> reaches
    ("2.8", -0.5, 0.75, True, 0),
    # Straddles zone bottom within tolerance (<= 0.01 m): -0.5..0.205 -> overlap 0.005 -> ignored
    ("2.8", -0.5, 0.705, False, 0),
    # Straddles zone top (> 0.01 m inside): 2.6..3.5 -> overlap 0.2 -> reaches
    ("2.8", 2.6, 0.9, True, 0),
    # Straddles zone top within tolerance (<= 0.01 m): 2.795..3.5 -> overlap 0.005 -> ignored
    ("2.8", 2.795, 0.705, False, 0),
    # Spans entire zone from below bottom to above top: -1.0..4.0 -> reaches
    ("2.8", -1.0, 5.0, True, 0),
    # Unreadable top: straddles 'sure' (2.7) with > 0.01 m inside -> reaches (certain)
    (None, 2.65, 1.0, True, 0),
    # Unreadable top: starts 0.005 below 'sure' (2.695..3.5) -> not certain, but > 0.01 inside 'most' (3.2) -> unknown
    (None, 2.695, 0.805, False, 1),
    # Unreadable top: straddles 'most' (3.2) with > 0.01 m inside (3.15..3.6) -> unknown
    (None, 3.15, 0.45, False, 1),
    # Unreadable top: straddles 'most' (3.2) within tolerance (3.195..3.6) -> ignored
    (None, 3.195, 0.405, False, 0),
    # Unreadable top: straddles zone bottom (0.2) -> reaches
    (None, -0.5, 0.75, True, 0),
])
def test_other_story_opening_straddling_zone_top_or_bottom(tool, zone_top, op_bot, op_h, exp_listed, exp_unknown):
    m = _make_model(
        zone_details={"bottomOffset": 0.2, "height": 2.5, "floorThickness": 0.1},
        zone_top=zone_top,
    )
    _add_other_story_window(m, opening_story=-1, wall_story=-1, wall_offset=0.0, sill=op_bot + 3.0, height=op_h)
    out = tool(m, 1, "1F")
    expected_rows = [(WIN_OTHER, "reaches_zone_height")] if exp_listed else []
    assert _other_summary(out) == (expected_rows, exp_unknown)


# ---------------------------------------------------------------- 3. Different stories

def test_exterior_band_different_story_walls_and_nonzero_target_story():
    # Target story is 2F (level=3.5); wall on 1F (level=0.0, bottomOffset=0.2) -> base above 2F = -3.3
    m = _make_model(
        stories=[(-1, "B1F", -3.2), (0, "1F", 0.0), (1, "2F", 3.5), (2, "3F", 6.8)],
        zone_story=1,
        zone_top="2.8",
        wall_story=0,
        wall_offset=0.2,
        win_details={"width": 1.5, "height": 1.0, "sillHeight": 5.5},
    )
    # opening bottom above 2F = -3.3 + 5.5 = 2.2, top = 3.2; band 2.0..2.8 -> overlap 0.6 * 1.5 = 0.9
    out = review.get_exterior_openings_by_zone_impl(m, 1, "2F", band_below_top_m=0.8)
    op = _zone(out)["openings"][0]
    assert op["opening_bottom_m"] == pytest.approx(2.2)
    assert op["opening_top_m"] == pytest.approx(3.2)
    assert op["band_area_m2"] == pytest.approx(0.9)

    # Wall on UPPER story 3F (level=6.8, bottomOffset=-0.5) -> base above 2F = 2.8; sill=-0.6 -> bottom=2.2
    m_up = _make_model(
        stories=[(-1, "B1F", -3.2), (0, "1F", 0.0), (1, "2F", 3.5), (2, "3F", 6.8)],
        zone_story=1,
        zone_top="2.8",
        wall_story=2,
        wall_offset=-0.5,
        win_details={"width": 1.5, "height": 1.0, "sillHeight": -0.6},
    )
    out_up = review.get_exterior_openings_by_zone_impl(m_up, 1, "2F", band_below_top_m=0.8)
    op_up = _zone(out_up)["openings"][0]
    assert op_up["opening_bottom_m"] == pytest.approx(2.2)
    assert op_up["opening_top_m"] == pytest.approx(3.2)
    assert op_up["band_area_m2"] == pytest.approx(0.9)


def test_exterior_band_same_story_wall_works_even_when_story_level_missing():
    m = _make_model(
        stories=[(0, "1F", None)],
        zone_story=0,
        zone_top="2.8",
        wall_story=0,
        wall_offset=0.1,
        win_details={"width": 2.0, "height": 1.0, "sillHeight": 1.5},
    )
    # base = 0.1 (no story level needed when wall floor == target idx), bottom = 1.6, top = 2.6, band 2.0..2.8 -> 0.6*2=1.2
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["band_area_m2"] == pytest.approx(1.2)
    assert z["warnings"] == []


@pytest.mark.parametrize("target_level,wall_level", [
    (None, 0.0),
    (3.5, None),
    (None, None),
])
def test_exterior_band_other_story_wall_missing_either_story_level(target_level, wall_level):
    m = _make_model(
        stories=[(0, "1F", wall_level), (1, "2F", target_level)],
        zone_story=1,
        zone_top="2.8",
        wall_story=0,
        wall_offset=0.0,
        win_details={"width": 2.0, "height": 1.0, "sillHeight": 5.0},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "2F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["openings"][0]["band_area_m2"] is None
    assert z["band_area_m2"] is None
    assert z["band_openings_unknown"] == 1
    assert any("story level is missing" in w for w in z["warnings"])


@BOTH_TOOLS
def test_other_story_opening_hosted_in_third_story_wall(tool):
    # Target 2F (3.5), opening home story 1F (0.0), owner wall home story B1F (-3.2, bottomOffset=0.2)
    # wall base above 2F = -3.2 + 0.2 - 3.5 = -6.5; sill 8.0 -> opening bottom = 1.5, top = 2.5 (inside 0..2.8)
    m = _make_model(
        stories=[(-1, "B1F", -3.2), (0, "1F", 0.0), (1, "2F", 3.5), (2, "3F", 6.8)],
        zone_story=1,
        zone_top="2.8",
        wall_story=1,
    )
    _add_other_story_window(m, opening_story=0, wall_story=-1, wall_offset=0.2, sill=8.0, height=1.0)
    out = tool(m, 1, "2F")
    assert _other_summary(out) == ([(WIN_OTHER, "reaches_zone_height")], 0)


@BOTH_TOOLS
def test_other_story_unreadable_top_when_target_story_level_missing_has_no_upper_limit(tool):
    # Target 1F has level=None, 2F has level=3.2; opening is in a 1F-hosted wall (same story as zone, so wall base works!)
    # Wait: opening home story is 2F, owner wall home story is 1F (same as target idx=0, so wall base needs no level!)
    m = _make_model(
        stories=[(0, "1F", None), (1, "2F", 3.2)],
        zone_story=0,
        zone_details={"bottomOffset": 0.0, "height": 2.7, "floorThickness": 0.1},
        zone_top=None,
    )
    # Opening on 2F hosted in WALL_OTHER whose home story is 1F (idx=0): base=0.0, sill=4.5 -> bottom=4.5..5.5
    # Because levels[0] is None, lines == [], so upper limit is +inf -> height_unknown == 1!
    _add_other_story_window(m, opening_story=1, wall_story=0, wall_offset=0.0, sill=4.5, height=1.0)
    out = tool(m, 1, "1F")
    assert _other_summary(out) == ([], 1)


# ---------------------------------------------------------------- 4. Missing values & warning priority

def test_exterior_band_missing_sill_and_wall_base_warning_priority():
    m = _make_model(
        zone_top="2.8",
        wall_offset=None,
        win_details={"width": 2.0, "height": 1.2, "sillHeight": None},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["openings"][0]["band_area_m2"] is None
    assert z["band_area_m2"] is None
    assert z["band_openings_unknown"] == 1
    assert any("band area not computed (sill height missing)" in w for w in z["warnings"])
    assert not any("wall base missing" in w for w in z["warnings"])


def test_exterior_band_missing_owner_or_wall_base():
    for scenario in ("no_owner", "missing_wall_offset"):
        m = _make_model(
            zone_top="2.8",
            wall_offset=None if scenario == "missing_wall_offset" else 0.0,
            win_details={
                "width": 2.0,
                "height": 1.2,
                "sillHeight": 1.0,
                "ownerElementId": None if scenario == "no_owner" else {"guid": WALL_A},
            },
        )
        out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
        z = _zone(out)
        assert z["openings"][0]["band_area_m2"] is None
        assert z["band_area_m2"] is None
        assert any("wall base missing" in w for w in z["warnings"])


@BOTH_TOOLS
@pytest.mark.parametrize("missing", ["owner", "unreadable_wall", "wall_offset", "sill", "height", "wall_story_level"])
def test_other_story_missing_values_count_as_height_unknown(tool, missing):
    m = _make_model(zone_top="2.8")
    if missing == "wall_story_level":
        m.stories[0]["level"] = None  # B1F level missing
    _add_other_story_window(
        m,
        opening_story=-1,
        wall_story=-1,
        wall_offset=None if missing == "wall_offset" else 0.0,
        sill=None if missing == "sill" else 4.0,
        height=None if missing == "height" else 1.0,
        include_wall=missing != "unreadable_wall",
        owner_guid=None if missing == "owner" else WALL_OTHER,
    )
    out = tool(m, 1, "1F")
    assert _other_summary(out) == ([], 1)
    assert any("cannot be placed in height" in w for w in out["warnings"])


@BOTH_TOOLS
def test_other_story_missing_zone_bottom_offset_warns_only_when_compared(tool):
    m = _make_model(zone_details={"bottomOffset": None}, zone_top="2.8")
    # Without other-story openings, no bottom offset warning
    out_none = tool(m, 1, "1F")
    assert not any("bottom offset" in w for w in out_none["warnings"])

    # With an other-story opening that IS related to the zone (so height comparison is skipped), still no warning
    _add_other_story_window(m, opening_story=-1, wall_story=-1, sill=4.0, height=1.0)
    m.relations[WIN_OTHER] = {"openingRelations": {"fromRoom": {"guid": ZONE_A}}}
    out_rel = tool(m, 1, "1F")
    assert _other_summary(out_rel) == ([(WIN_OTHER, "related_zone")], 0)
    assert not any("bottom offset" in w for w in out_rel["warnings"])

    # Without relation -> height is compared -> bottomOffset defaults to 0.0 and warning fires
    m.relations[WIN_OTHER] = {"openingRelations": {}}
    out_cmp = tool(m, 1, "1F")
    assert _other_summary(out_cmp) == ([(WIN_OTHER, "reaches_zone_height")], 0)
    assert any("bottom offset of 1 zones is missing" in w for w in out_cmp["warnings"])


# ---------------------------------------------------------------- 5. Non-numeric, NaN, Infinity

INVALID_NUMBERS = [
    "abc",
    "2,8",
    "1,000",
    "1 000",
    "",
    "   ",
    True,
    False,
    float("nan"),
    float("inf"),
    float("-inf"),
    "NaN",
    "Infinity",
    "-inf",
    "+inf",
]


@pytest.mark.parametrize("bad", INVALID_NUMBERS)
def test_exterior_band_rejects_invalid_numbers_in_zone_top(bad):
    m = _make_model(zone_top=bad, win_details={"width": 2.0, "height": 1.2, "sillHeight": 1.0})
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["zone_top_m"] is None
    assert z["openings"][0]["band_area_m2"] is None
    assert z["band_area_m2"] is None
    assert z["band_area_known_m2"] is None
    assert z["band_openings_unknown"] == 1
    assert any("zone top not read" in w for w in z["warnings"])


@pytest.mark.parametrize("field", ["sillHeight", "wall_offset", "story_level"])
@pytest.mark.parametrize("bad", ["abc", "1,5", True, float("nan"), float("inf"), float("-inf")])
def test_exterior_band_rejects_invalid_numbers_in_opening_wall_and_story(field, bad):
    wall_story = -1 if field == "story_level" else 0
    stories = [(-1, "B1F", bad if field == "story_level" else -3.0), (0, "1F", 0.0)]
    m = _make_model(
        stories=stories,
        zone_top="2.8",
        wall_story=wall_story,
        wall_offset=bad if field == "wall_offset" else 0.0,
        win_details={
            "width": 2.0,
            "height": 1.2,
            "sillHeight": bad if field == "sillHeight" else 4.0,
        },
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["openings"][0]["band_area_m2"] is None
    assert z["band_area_m2"] is None
    assert z["band_openings_unknown"] == 1
    assert z["opening_area_m2"] == pytest.approx(2.4)


@pytest.mark.parametrize("bad", ["abc", "1,5", True, False, float("nan"), float("inf"), float("-inf")])
def test_exterior_band_rejects_invalid_opening_width_and_height(bad):
    for key in ("width", "height"):
        m = _make_model(
            zone_top="2.8",
            win_details={
                "width": bad if key == "width" else 2.0,
                "height": bad if key == "height" else 1.2,
                "sillHeight": 1.0,
            },
        )
        out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
        z = _zone(out)
        op = z["openings"][0]
        assert op["area_m2"] is None and op["band_area_m2"] is None
        assert z["opening_area_m2"] == 0.0
        assert z["band_area_m2"] is None and z["band_openings_unknown"] == 1


@BOTH_TOOLS
@pytest.mark.parametrize("field", ["sill", "height", "wall_offset", "story_level"])
@pytest.mark.parametrize("bad", ["abc", "2,5", True, float("nan"), float("inf"), float("-inf")])
def test_other_story_rejects_invalid_numbers_as_height_unknown(tool, field, bad):
    stories = [(-1, "B1F", bad if field == "story_level" else -3.0), (0, "1F", 0.0), (1, "2F", 3.2)]
    m = _make_model(stories=stories, zone_top="2.8")
    _add_other_story_window(
        m,
        opening_story=-1,
        wall_story=-1,
        wall_offset=bad if field == "wall_offset" else 0.0,
        sill=bad if field == "sill" else 4.0,
        height=bad if field == "height" else 1.0,
    )
    out = tool(m, 1, "1F")
    assert _other_summary(out) == ([], 1)


@pytest.mark.parametrize("valid_str,expected", [
    ("2.8", 2.8),
    (" 2.8 ", 2.8),
    ("+2.8", 2.8),
    ("28e-1", 2.8),
    ("2.8E0", 2.8),
    (2, 2.0),
])
def test_exterior_band_accepts_plain_numeric_strings_and_ints(valid_str, expected):
    m = _make_model(
        zone_top=valid_str,
        wall_offset="0.0",
        win_details={"width": "2.0", "height": "1.0", "sillHeight": "1.5"},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    assert z["zone_top_m"] == pytest.approx(expected)
    assert z["band_openings_unknown"] == 0


@pytest.mark.parametrize("bad", ["abc", "2,7", True, False, float("nan"), float("inf"), float("-inf")])
def test_zone_takeoff_treats_invalid_zone_height_as_missing(bad):
    m = _make_model(zone_details={"height": bad})
    out = takeoff.get_zone_takeoff_impl(m, 1, "1F")
    z = _zone(out)
    assert z["height_m"] is None
    assert z["wall_finish_m2"] is None
    assert z["volume_m3"] is None
    assert "zone height missing" in z["warnings"]


# ---------------------------------------------------------------- 6. Zero and negative heights

@pytest.mark.parametrize("op_h,exp_area,exp_top,exp_band", [
    (0.0, 0.0, 2.2, 0.0),
    (-1.0, -2.0, 1.2, 0.0),
])
def test_exterior_band_zero_and_negative_opening_height(op_h, exp_area, exp_top, exp_band):
    m = _make_model(
        zone_top="2.8",
        win_details={"width": 2.0, "height": op_h, "sillHeight": 2.2},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    op = z["openings"][0]
    assert op["area_m2"] == pytest.approx(exp_area)
    assert op["opening_bottom_m"] == pytest.approx(2.2)
    assert op["opening_top_m"] == pytest.approx(exp_top)
    assert op["band_area_m2"] == pytest.approx(exp_band)
    assert z["band_area_m2"] == pytest.approx(exp_band)
    assert z["band_openings_unknown"] == 0


@pytest.mark.parametrize("band", [0.0, -0.5])
def test_exterior_band_zero_and_negative_band_below_top(band):
    m = _make_model(
        zone_top="2.8",
        win_details={"width": 2.0, "height": 1.5, "sillHeight": 1.0},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=band)
    z = _zone(out)
    op = z["openings"][0]
    assert op["opening_bottom_m"] == pytest.approx(1.0)
    assert op["opening_top_m"] == pytest.approx(2.5)
    assert op["band_area_m2"] == 0.0
    assert z["band_area_m2"] == 0.0


def test_exterior_band_negative_zone_top_and_negative_sill():
    # Zone top is -0.2 (e.g. sunken space), band 0.8 -> -1.0..-0.2; opening at -0.8..-0.1 -> overlap 0.6 * 2 = 1.2
    m = _make_model(
        zone_details={"bottomOffset": -2.5, "height": 2.2, "floorThickness": 0.1},
        zone_top="-0.2",
        wall_offset=-1.0,
        win_details={"width": 2.0, "height": 0.7, "sillHeight": 0.2},
    )
    out = review.get_exterior_openings_by_zone_impl(m, 1, "1F", band_below_top_m=0.8)
    z = _zone(out)
    op = z["openings"][0]
    assert z["zone_top_m"] == pytest.approx(-0.2)
    assert op["opening_bottom_m"] == pytest.approx(-0.8)
    assert op["opening_top_m"] == pytest.approx(-0.1)
    assert op["band_area_m2"] == pytest.approx(1.2)


@BOTH_TOOLS
@pytest.mark.parametrize("op_h", [0.0, -1.0])
def test_other_story_zero_and_negative_opening_height_never_reaches_or_unknown(tool, op_h):
    m = _make_model(zone_top="2.8")
    _add_other_story_window(m, opening_story=-1, wall_story=-1, wall_offset=0.0, sill=4.5, height=op_h)
    out = tool(m, 1, "1F")
    assert _other_summary(out) == ([], 0)

    # Also with unreadable zone top (where most = 3.2)
    m_notop = _make_model(zone_top=None)
    _add_other_story_window(m_notop, opening_story=-1, wall_story=-1, wall_offset=0.0, sill=5.9, height=op_h)
    out_notop = tool(m_notop, 1, "1F")
    assert _other_summary(out_notop) == ([], 0)


@pytest.mark.parametrize("zone_h,exp_finish,exp_vol", [
    (0.0, 0.0, 0.0),
    (-0.5, 18.0 * -0.5, 20.0 * -0.5),
])
def test_zone_takeoff_zero_and_negative_zone_height(zone_h, exp_finish, exp_vol):
    m = _make_model(zone_details={"height": zone_h})
    out = takeoff.get_zone_takeoff_impl(m, 1, "1F")
    z = _zone(out)
    assert z["height_m"] == pytest.approx(zone_h)
    assert z["wall_finish_m2"] == pytest.approx(exp_finish)
    assert z["volume_m3"] == pytest.approx(exp_vol)
    assert "zone height missing" not in z["warnings"]


@BOTH_TOOLS
@pytest.mark.parametrize("zone_top,zone_h,op_bot,op_h,exp_listed,exp_unknown", [
    # Readable top == 0.0 (zero height zone with bottomOffset=0.0) -> nothing reaches it
    ("0.0", 0.0, -0.5, 1.0, False, 0),
    # Readable top == -0.5 (negative height zone with bottomOffset=0.0) -> nothing reaches it
    ("-0.5", -0.5, -1.0, 1.5, False, 0),
    # Unreadable top, zone height == 0.0, bottomOffset=0.0, 2F=3.2 -> sure=0.0, most=3.2 -> 0.5..1.5 is unknown
    (None, 0.0, 0.5, 1.0, False, 1),
    # Unreadable top, zone height == -0.5, bottomOffset=0.0, 1F=0.0 is in lines (> -0.5 + 1e-6), so line=0.0,
    # most=max(0.0, -0.5 + 0.1)=0.0 -> opening 0.5..1.5 is above most -> neither listed nor unknown
    (None, -0.5, 0.5, 1.0, False, 0),
])
def test_other_story_zero_and_negative_zone_height(tool, zone_top, zone_h, op_bot, op_h, exp_listed, exp_unknown):
    m = _make_model(
        zone_details={"bottomOffset": 0.0, "height": zone_h, "floorThickness": 0.1},
        zone_top=zone_top,
    )
    _add_other_story_window(m, opening_story=-1, wall_story=-1, wall_offset=0.0, sill=op_bot + 3.0, height=op_h)
    out = tool(m, 1, "1F")
    expected_rows = [(WIN_OTHER, "reaches_zone_height")] if exp_listed else []
    assert _other_summary(out) == (expected_rows, exp_unknown)
