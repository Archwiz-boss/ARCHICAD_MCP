"""Direct unit tests for archicad_study_mcp.archicad.heights shared helpers."""

from __future__ import annotations

import math

import pytest

from archicad_study_mcp.archicad import heights


@pytest.mark.parametrize("raw,expected", [
    (0, 0.0),
    (2.8, 2.8),
    (-0.5, -0.5),
    ("2.8", 2.8),
    (" +28e-1 ", 2.8),
    (None, None),
    ("", None),
    ("2,8", None),
    ("1 000", None),
    ("abc", None),
    (True, None),
    (False, None),
    (float("nan"), None),
    (float("inf"), None),
    (float("-inf"), None),
    ("NaN", None),
    ("Infinity", None),
])
def test_finite_number(raw, expected):
    got = heights.finite_number(raw)
    if expected is None:
        assert got is None
    else:
        assert got == pytest.approx(expected)


def test_story_levels_and_lines_above():
    table = [
        {"index": -1, "level": -3.0},
        {"index": 0, "level": 0.5},
        {"index": 1, "level": "3.7"},
        {"index": 2, "level": None},
        {"index": 3, "level": float("nan")},
    ]
    levels = heights.story_levels(table)
    assert levels == {-1: -3.0, 0: 0.5, 1: 3.7, 2: None, 3: None}
    assert heights.story_lines_above(levels, 0) == [pytest.approx(-3.5), pytest.approx(0.0), pytest.approx(3.2)]
    assert heights.story_lines_above(levels, 2) == []
    assert heights.story_lines_above(levels, 99) == []


def test_wall_base_and_wall_bases():
    levels = {-1: -3.0, 0: 0.0, 1: 3.2, 2: None}
    rows = {
        "same": {"floorIndex": 0, "details": {"bottomOffset": 0.15}},
        "below": {"floorIndex": -1, "details": {"bottomOffset": 0.2}},
        "above": {"floorIndex": 1, "details": {"bottomOffset": -0.5}},
        "no_offset": {"floorIndex": 0, "details": {}},
        "bad_offset": {"floorIndex": 0, "details": {"bottomOffset": float("nan")}},
        "no_level": {"floorIndex": 2, "details": {"bottomOffset": 0.0}},
    }
    got = heights.wall_bases(rows, 0, levels)
    assert got["same"] == (pytest.approx(0.15), None)
    assert got["below"] == (pytest.approx(-2.8), None)
    assert got["above"] == (pytest.approx(2.7), None)
    assert got["no_offset"] == (None, "wall base missing")
    assert got["bad_offset"] == (None, "wall base missing")
    assert got["no_level"] == (None, "the wall has another home story and a story level is missing")
    assert heights.wall_base(None, 0, levels) == (None, "wall base missing")
    # Same-story wall succeeds even if story 0 level is missing
    assert heights.wall_base(rows["same"], 0, {0: None}) == (pytest.approx(0.15), None)


def test_zone_bottom_floor_thickness_and_span():
    assert heights.zone_bottom({"bottomOffset": 0.2}) == (pytest.approx(0.2), False)
    assert heights.zone_bottom({"bottomOffset": 0.0}) == (0.0, False)
    assert heights.zone_bottom({}) == (0.0, True)
    assert heights.zone_bottom({"bottomOffset": float("nan")}) == (0.0, True)

    assert heights.zone_floor_thickness({"floorThickness": 0.15}) == pytest.approx(0.15)
    assert heights.zone_floor_thickness({"floorThickness": -0.2}) == 0.0
    assert heights.zone_floor_thickness({"floorThickness": float("inf")}) == 0.0
    assert heights.zone_floor_thickness({}) == 0.0

    # Top known: (low, top, top)
    assert heights.zone_span({"bottomOffset": 0.1, "height": 2.7}, 2.95, [3.2]) == (
        pytest.approx(0.1), pytest.approx(2.95), pytest.approx(2.95),
    )
    # Top unknown, height unknown: (low, low, inf)
    assert heights.zone_span({"bottomOffset": 0.1, "height": None}, None, [3.2]) == (
        pytest.approx(0.1), pytest.approx(0.1), math.inf,
    )
    # Top unknown, floorThickness raises upper bound above next story line
    assert heights.zone_span({"bottomOffset": 0.0, "height": 2.7, "floorThickness": 0.8}, None, [3.2]) == (
        0.0, pytest.approx(2.7), pytest.approx(3.5),
    )
    # Top unknown, next story line is higher than sure + floorThickness
    assert heights.zone_span({"bottomOffset": 0.0, "height": 2.7, "floorThickness": 0.1}, None, [3.2]) == (
        0.0, pytest.approx(2.7), pytest.approx(3.2),
    )
    # Top unknown, no story line above: upper bound is inf
    assert heights.zone_span({"bottomOffset": 0.0, "height": 2.7, "floorThickness": 0.1}, None, [0.0]) == (
        0.0, pytest.approx(2.7), math.inf,
    )


def test_opening_span_and_overlap():
    assert heights.opening_span(0.1, 0.9, 1.2) == (pytest.approx(1.0), pytest.approx(2.2), None)
    assert heights.opening_span(0.1, 0.9, 0.0) == (pytest.approx(1.0), pytest.approx(1.0), None)
    assert heights.opening_span(0.1, 0.9, -1.0) == (pytest.approx(1.0), pytest.approx(0.0), None)
    assert heights.opening_span(None, 0.9, 1.2) == (None, None, "wall base missing")
    assert heights.opening_span(None, 0.9, 1.2, base_error="custom") == (None, None, "custom")
    # Sill missing takes precedence over missing wall base
    assert heights.opening_span(None, None, 1.2, base_error="wall base missing") == (None, None, "sill height missing")
    assert heights.opening_span(0.0, 0.9, float("nan")) == (None, None, "opening height missing")

    assert heights.span_overlap(1.0, 2.5, 2.0, 2.8) == pytest.approx(0.5)
    assert heights.span_overlap(2.5, 3.5, 2.0, 2.8) == pytest.approx(0.3)
    assert heights.span_overlap(1.5, 3.5, 2.0, 2.8) == pytest.approx(0.8)
    assert heights.span_overlap(0.0, 1.5, 2.0, 2.8) == 0.0
    assert heights.span_overlap(2.2, 1.2, 2.0, 2.8) == 0.0
