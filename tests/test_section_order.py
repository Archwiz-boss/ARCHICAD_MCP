"""Section numbers follow the walls in plan: left to right, then top to bottom."""

from pathlib import Path

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import sheets
from fake_archicad import FakeArchicad, g


def model(walls, openings=None, reverse=False):
    """walls: {number: (element ID, start, end)}; each has one door, or the doors of openings {number: offsets}."""
    m = FakeArchicad()
    m.add_story(0, "1F")
    for n, (eid, a, b) in sorted(walls.items(), reverse=reverse):
        m.add_element(g(n), "Wall", 0, {
            "geometryType": "Straight", "begCoordinate": dict(zip("xy", a)), "endCoordinate": dict(zip("xy", b)),
            "arcAngle": 0.0, "begThickness": 0.2, "height": 3.0, "bottomOffset": 0.0}, eid=eid)
        for i, c in enumerate((openings or {}).get(n, [1.0])):
            m.add_element(g(100 * n + i), "Door", 0, {"ownerElementId": {"guid": g(n)}, "centerOffset": c,
                                                      "width": 0.9, "height": 2.1})
    return m


def preview(m, **kw):
    return sheets.preview_wall_sections_impl(m, 1, "1F", **kw)


def walls_of(p):
    return [s["wall"] for s in p["plan"]]


# Element IDs run against the plan on purpose. Midpoints: D (2, 8), C (2.3, 0), B (10, 8), A (10, 0).
GRID = {1: ("A", (8, 0), (12, 0)), 2: ("B", (8, 8), (12, 8)), 3: ("C", (0.3, 0), (4.3, 0)), 4: ("D", (0, 8), (4, 8))}


def test_left_to_right_then_top_to_bottom_is_the_default():
    p = preview(model(GRID))
    assert [(s["name"], s["wall"], s["column"]) for s in p["plan"]] == [
        ("WS-01", "D", 1), ("WS-02", "C", 1), ("WS-03", "B", 2), ("WS-04", "A", 2)]
    assert [s["wall_guid"] for s in p["plan"]] == [g(4), g(3), g(2), g(1)]
    assert p["plan"][1]["wall_midpoint"] == {"x": 2.3, "y": 0.0} and p["sort_order"] == "x_then_y"


def test_the_element_id_order_stays_available():
    p = preview(model(GRID), sort_order="element_id")
    assert walls_of(p) == ["A", "B", "C", "D"] and "column" not in p["plan"][0]


def test_the_column_tolerance_can_be_set():
    walls = GRID | {3: ("C", (-0.3, 0), (3.7, 0))}  # midpoint 0.3 m left of D, and below it
    assert walls_of(preview(model(walls))) == ["D", "C", "B", "A"]
    p = preview(model(walls), column_tolerance_m=0)
    assert walls_of(p) == ["C", "D", "B", "A"] and p["column_tolerance_m"] == 0


def test_close_walls_do_not_chain_into_one_column():
    """Each midpoint is 0.4 m from the next one: a column is measured from its first wall, not from neighbour to
    neighbour, so the third wall starts the next column."""
    walls = {n: (f"W{n}", (0.4 * n, n), (0.4 * n + 2, n)) for n in (1, 2, 3)}
    p = preview(model(walls))
    assert [(s["wall"], s["column"]) for s in p["plan"]] == [("W2", 1), ("W1", 1), ("W3", 2)]


def test_walls_that_get_no_section_do_not_change_the_order():
    """X at 0.0 has an unreadable opening: it must not start a column that separates B from A."""
    walls = {1: ("X", (-1, 0), (1, 0)), 2: ("A", (-0.7, 5), (1.3, 5)), 3: ("B", (-0.3, 9), (1.7, 9))}
    p = preview(model(walls, {1: [None]}), mode="perpendicular")
    assert walls_of(p) == ["B", "A"] and [s["wall"] for s in p["skipped"]] == ["X"]


@pytest.mark.parametrize("reverse", [False, True])
def test_equal_positions_have_a_fixed_order(reverse):
    walls = {7: ("W2", (0, 0), (4, 0)), 5: ("W1", (0, 0), (4, 0)), 6: ("W1", (4, 0), (0, 0))}
    p = preview(model(walls, reverse=reverse))
    assert [s["wall_guid"] for s in p["plan"]] == [g(5), g(6), g(7)]  # element ID, then GUID


@pytest.mark.parametrize("start, end, centers", [
    ((0, 0), (10, 0), [(2, 0), (7, 0)]), ((10, 0), (0, 0), [(3, 0), (8, 0)]),
    ((0, 0), (0, 10), [(0, 7), (0, 2)]), ((0, 10), (0, 0), [(0, 8), (0, 3)]),
    ((0, 0), (0.4, 10), None),  # a little out of plumb is still one column: from the top
])
def test_openings_of_a_wall_run_left_to_right_or_top_to_bottom(start, end, centers):
    p = preview(model({1: ("W", start, end)}, {1: [2.0, 7.0]}), mode="perpendicular")
    mids = [((s["start"]["x"] + s["end"]["x"]) / 2, (s["start"]["y"] + s["end"]["y"]) / 2) for s in p["plan"]]
    if centers:
        assert mids == [pytest.approx(c) for c in centers]
    else:
        assert mids[0][1] > mids[1][1]


@pytest.mark.parametrize("reverse", [False, True])
def test_openings_above_each_other_have_a_fixed_order(reverse):
    m = model({1: ("W", (0, 0), (10, 0))}, {1: [2.0, 2.0]})
    if reverse:
        m.elements = dict(reversed(m.elements.items()))
    assert [s["openings"] for s in preview(m, mode="perpendicular")["plan"]] == [[g(100)], [g(101)]]


def test_the_sections_are_written_with_the_numbers_of_the_preview():
    m = model(GRID)
    out = sheets.apply_wall_sections_impl(m, 1, preview(m)["plan_token"])
    assert [(c["name"], c["wall"]) for c in out["created"]] == [
        ("WS-01", "D"), ("WS-02", "C"), ("WS-03", "B"), ("WS-04", "A")]


def test_a_wall_moved_after_the_preview_is_refused():
    m = model(GRID)
    token = preview(m)["plan_token"]
    for end in ("begCoordinate", "endCoordinate"):
        m.elements[g(1)]["details"][end]["y"] = 20
    with pytest.raises(ArchicadDataError, match="plan_token"):
        sheets.apply_wall_sections_impl(m, 1, token)
    assert not m.writes


@pytest.mark.parametrize("bad", [{"sort_order": "y_then_x"}, {"column_tolerance_m": -1},
                                 {"column_tolerance_m": float("nan")}])
def test_bad_order_settings_are_refused(bad):
    with pytest.raises(ArchicadDataError, match=next(iter(bad))):
        preview(model(GRID), **bad)


def test_the_element_id_order_keeps_the_order_archicad_gives_for_equal_offsets():
    """As before position numbering: the opening with the larger GUID is listed first and stays first."""
    m = model({1: ("W", (0, 0), (10, 0))}, {1: [2.0, 2.0]})
    m.elements = dict(reversed(m.elements.items()))
    p = preview(m, mode="perpendicular", sort_order="element_id")
    assert [s["openings"] for s in p["plan"]] == [[g(101)], [g(100)]]


def test_no_tolerance_compares_the_raw_x():
    """Midpoints 0 and 0.0004 m in X; the right wall is higher. Upstream compares X itself, so the left one is first."""
    walls = {1: ("L", (-1, 0), (1, 0)), 2: ("R", (-0.9996, 5), (1.0004, 5))}
    p = preview(model(walls), column_tolerance_m=0)
    assert [(s["wall"], s["column"]) for s in p["plan"]] == [("L", 1), ("R", 2)]
    assert walls_of(preview(model(walls), column_tolerance_m=0.001)) == ["R", "L"]


def test_no_tolerance_compares_the_raw_x_of_the_openings_too():
    """The wall leans 0.4 mm to the right on its way up: only a wall with equal X at both ends runs from the top."""
    lean = preview(model({1: ("W", (0, 0), (0.0004, 10))}, {1: [2.0, 7.0]}), mode="perpendicular", column_tolerance_m=0)
    plumb = preview(model({1: ("W", (0, 0), (0, 10))}, {1: [2.0, 7.0]}), mode="perpendicular", column_tolerance_m=0)
    assert [s["openings"] for s in lean["plan"]] == [[g(100)], [g(101)]]
    assert [s["openings"] for s in plumb["plan"]] == [[g(101)], [g(100)]]


def test_a_trapezoid_wall_is_skipped_and_the_method_says_so():
    m = model({1: ("T", (0, 0), (4, 0)), 2: ("W", (5, 0), (9, 0))})
    m.elements[g(1)]["details"]["geometryType"] = "Trapez"
    p = preview(m)
    assert p["skipped"] == [{"wall": "T", "reason": "not a straight wall"}]
    assert [(s["name"], s["wall"]) for s in p["plan"]] == [("WS-01", "W")]
    method = (Path(__file__).parents[1] / "domain" / "wall-section-batch-archicad.md").read_text(encoding="utf-8")
    assert "梯形以外" not in method and "弧牆、梯形牆、多邊形牆" in method
