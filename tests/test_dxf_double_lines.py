"""Beams drawn as two parallel lines. Expected centrelines and widths are worked out by hand; lengths in the drawings are
millimetres unless a test says otherwise."""

import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import beam_lines as bl
from archicad_study_mcp.tools import dxf
from dxf_drawing import Drawing


@pytest.fixture(params=["stand-in", "real file"])
def read(request, monkeypatch, tmp_path):
    def run(drawing, **options):
        if request.param == "real file":
            pytest.importorskip("ezdxf")
            path = drawing.save(tmp_path)
        else:
            path = drawing.stand_in(monkeypatch)
        return dxf.read_dxf_beams_impl(path, "B", **({"double_line": True} | options))
    return run


def rows(out):
    return sorted((b["start"]["x"], b["start"]["y"], b["end"]["x"], b["end"]["y"], b["width"]) for b in out["beams"])


def left(out):
    return {r["reason"]: r["count"] for r in out["not_built"]}


def test_two_lines_are_one_beam(read):
    out = read(Drawing().beam(0, 0, 6000, 300))
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3)] and out["count"] == 1 and out["not_built"] == []
    assert len(out["beams"][0]["lines"]) == 2 and all(len(side) == 1 for side in out["beams"][0]["lines"])
    assert out["widths"] == [{"width_m": 0.3, "count": 1}] and out["directions"] == {"x": 1}


def test_a_single_line_is_no_beam(read):
    out = read(Drawing().line((0, 0), (6000, 0)))
    assert out["beams"] == [] and left(out) == {bl.UNPAIRED: 1}
    assert out["not_built"][0]["rows"][0]["end"] == {"x": 6.0, "y": 0.0}


def test_direction_of_drawing_and_unequal_lengths(read):
    """The beam runs where both sides are."""
    out = read(Drawing().line((0, 0), (6000, 0)).line((7000, 400), (500, 400)))
    assert rows(out) == [(0.5, 0.2, 6, 0.2, 0.4)]


@pytest.mark.parametrize("turn", [30, 45, 90, 120, 179.9])
def test_a_beam_at_any_angle(read, turn):
    out = read(Drawing(turn=turn).beam(0, -200, 5000, 200))
    b, = out["beams"]
    ends = [(b["start"]["x"], b["start"]["y"]), (b["end"]["x"], b["end"]["y"])]
    want = [(0, 0), (5 * math.cos(math.radians(turn)), 5 * math.sin(math.radians(turn)))]
    assert sorted(ends) == [pytest.approx(p, abs=2e-6) for p in sorted((round(x, 6), round(y, 6)) for x, y in want)]
    assert b["width"] == pytest.approx(0.4, abs=1e-6)
    assert b["direction"] == {30: "diagonal", 45: "diagonal", 90: "y", 120: "diagonal", 179.9: "x"}[turn]


def test_far_from_the_origin(read):
    out = read(Drawing(turn=20, at=(250_000_000, 2_700_000_000)).beam(0, 0, 8000, 350))
    assert [b["width"] for b in out["beams"]] == [0.35]


@pytest.mark.parametrize("width, found", [(99, 0), (100, 1), (2500, 1), (2501, 0)])
def test_the_width_limits_are_included(read, width, found):
    assert read(Drawing().beam(0, 0, 6000, width))["count"] == found


@pytest.mark.parametrize("overlap, found", [(300, 0), (301, 1)])
def test_the_overlap_must_be_more_than_the_limit(read, overlap, found):
    out = read(Drawing().line((0, 0), (3000, 0)).line((3000 - overlap, 200), (6000, 200)))
    assert out["count"] == found


@pytest.mark.parametrize("off, found", [(0.4, 1), (0.6, 0)])
def test_parallel_within_half_a_degree(read, off, found):
    y = 300 + 400 * math.tan(math.radians(off))
    drawing = Drawing().line((0, 0), (400, 0)).line((0, 300), (400, y))
    assert read(drawing)["count"] == found
    assert read(drawing, parallel_tolerance_deg=1.0)["count"] == 1


@pytest.mark.parametrize("wider, found", [(5, 1), (6, 0), (140, 0)])
def test_a_beam_that_is_wider_at_one_end_is_listed(read, wider, found):
    """The same 5 mm as between the drawn width and the table. No single width: the row gives both."""
    out = read(Drawing().line((0, 0), (20000, 0)).line((0, 300), (20000, 300 + wider)))
    assert out["count"] == found
    if not found:
        assert left(out) == {bl.NOT_PARALLEL: 1}
        row, = out["not_built"][0]["rows"]
        assert row["drawn_widths"] == pytest.approx([0.3, 0.3 + wider / 1000], abs=1e-4) and "width" not in row


def test_the_limits_can_be_changed(read):
    d = Drawing().beam(0, 0, 6000, 300)
    assert read(d, max_width_m=0.25)["count"] == 0 and read(d, min_width_m=0.35)["count"] == 0
    assert read(d, min_overlap_m=6.5)["count"] == 0
    with pytest.raises(ArchicadDataError, match="min_width_m"):
        read(d, min_width_m=3.0)


def test_inches(read):
    out = read(Drawing(units=1).beam(0, 0, 240, 12))
    assert rows(out) == [(0, 0.1524, 6.096, 0.1524, 0.3048)]


@pytest.mark.parametrize("y", [(0, 300, 600), (0, 300, 700), (0, 150, 300)], ids=["even", "uneven", "with-centreline"])
def test_three_parallel_lines_are_left_open(read, y):
    d = Drawing()
    for v in y:
        d.line((0, v), (6000, v))
    out = read(d)
    assert out["beams"] == [] and left(out) == {bl.SEVERAL_PARTNERS: 3}


def test_a_smaller_largest_width_settles_three_lines(read):
    out = read(Drawing().beam(0, 0, 6000, 300).line((0, 2000), (6000, 2000)), max_width_m=1.0)
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3)] and left(out) == {bl.UNPAIRED: 1}


def test_two_beams_side_by_side(read):
    """The space of 400 between them is no beam."""
    out = read(Drawing().beam(0, 0, 6000, 300).beam(0, 700, 6000, 1000))
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3), (0, 0.85, 6, 0.85, 0.3)]
    assert all(b["nearest_of_several"] for b in out["beams"])


def test_beams_wider_than_the_space_between_them_are_left_open(read):
    out = read(Drawing().beam(0, 0, 6000, 400).beam(0, 700, 6000, 1100))
    assert out["beams"] == [] and left(out) == {bl.SEVERAL_PARTNERS: 4}


def test_one_line_beside_different_beams_along_its_length(read):
    out = read(Drawing().line((0, 0), (20000, 0)).line((0, 300), (8000, 300)).line((12000, -400), (20000, -400)))
    assert rows(out) == [(0, 0.15, 8, 0.15, 0.3), (12, -0.2, 20, -0.2, 0.4)]


def test_a_tee_is_one_through_beam_and_one_that_joins(read):
    d = Drawing().line((0, 0), (6000, 0)).line((0, 300), (3000, 300)).line((3250, 300), (6000, 300))
    d.line((3000, 300), (3000, 5000)).line((3250, 300), (3250, 5000))
    out = read(d)
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3), (3.125, 0.3, 3.125, 5, 0.25)] and out["not_built"] == []
    through = next(b for b in out["beams"] if b["direction"] == "x")
    assert through["joined_over"] == [{"x": 3.125, "y": 0.15}] and sorted(map(len, through["lines"])) == [1, 2]


@pytest.mark.parametrize("widest", [0.6, 2.5])
def test_several_beams_join_one_with_a_short_piece_between(read, widest):
    """Between the second and third joining beam only 200 mm of the side is left: too short to pair, still the same beam.
    Those two are 250 wide and 200 apart, so their own lines stay open."""
    d = Drawing().line((0, 0), (9000, 0))
    for a, b in ((0, 2000), (2250, 5000), (5250, 5450), (5700, 9000)):
        d.line((a, 300), (b, 300))
    for x in (2000, 5000, 5450):
        d.line((x, 300), (x, 4000)).line((x + 250, 300), (x + 250, 4000))
    out = read(d, max_width_m=widest)
    assert rows(out) == [(0, 0.15, 9, 0.15, 0.3), (2.125, 0.3, 2.125, 4, 0.25)]
    assert left(out) == {bl.SEVERAL_PARTNERS: 4}


def test_a_crossing_with_all_lines_broken_gives_separate_pieces(read):
    d = Drawing()
    for x0, x1 in ((0, 3000), (3300, 6000)):
        d.beam(x0, 0, x1, 300)
    for y0, y1 in ((-4000, 0), (300, 4000)):
        d.beam(3000, y0, 3300, y1)
    out = read(d)
    assert rows(out) == [(0, 0.15, 3, 0.15, 0.3), (3.15, -4, 3.15, 0, 0.3), (3.15, 0.3, 3.15, 4, 0.3), (3.3, 0.15, 6, 0.15, 0.3)]
    assert out["not_built"] == []


def test_a_crossing_with_unbroken_lines(read):
    out = read(Drawing().beam(0, 0, 6000, 300).beam(3000, -4000, 3300, 4000))
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3), (3.15, -4, 3.15, 4, 0.3)]


def test_a_beam_cut_at_a_column_stays_in_pieces(read):
    out = read(Drawing().beam(0, 0, 3000, 300).beam(3600, 0, 8000, 300))
    assert rows(out) == [(0, 0.15, 3, 0.15, 0.3), (3.6, 0.15, 8, 0.15, 0.3)]


def test_a_break_on_one_side_only_is_listed(read):
    """The outer side of an edge beam runs past the column; no joining beam explains the break."""
    out = read(Drawing().line((0, 0), (8000, 0)).line((0, 300), (3000, 300)).line((3600, 300), (8000, 300)))
    assert rows(out) == [(0, 0.15, 3, 0.15, 0.3), (3.6, 0.15, 8, 0.15, 0.3)]
    assert out["one_sided_breaks"] == [{"x": 3.3, "y": 0.3, "length_m": 0.6}] and out["one_sided_break_count"] == 1


def test_beams_drawn_as_closed_polylines_across_a_column(read):
    """The two end caps, 500 long and 400 apart, face each other across the column. They are no beam."""
    out = read(Drawing().box(0, 0, 5000, 500).box(5400, 0, 9400, 500))
    assert rows(out) == [(0, 0.25, 5, 0.25, 0.5), (5.4, 0.25, 9.4, 0.25, 0.5)]
    assert left(out) == {bl.END_CAP: 4}


def test_end_caps_of_lines(read):
    out = read(Drawing().beam(0, 0, 6000, 300).line((0, 0), (0, 300)).line((6000, 300), (6000, 0)))
    assert out["count"] == 1 and left(out) == {bl.END_CAP: 2}


@pytest.mark.parametrize("draw", [
    lambda d: d.box(0, 0, 600, 800),
    lambda d: d.line((0, 0), (600, 0)).line((600, 800), (600, 0)).line((600, 800), (0, 800)).line((0, 0), (0, 800)),
], ids=["polyline", "lines"])
def test_a_column_outline_is_no_beam(read, draw):
    out = read(draw(Drawing()))
    assert out["beams"] == [] and left(out) == {bl.COLUMN_OUTLINE: 1}
    row, = out["not_built"][0]["rows"]
    assert (row["x"], row["y"], {row["width"], row["depth"]}, len(row["lines"])) == (0.3, 0.4, {0.6, 0.8}, 4)


def test_a_beam_through_a_column_outline(read):
    """The column sides are nearer to the beam's sides than these to each other."""
    out = read(Drawing().beam(0, -150, 8000, 150).box(3000, -300, 3600, 300))
    assert rows(out) == [(0, 0, 8, 0, 0.3)] and left(out) == {bl.COLUMN_OUTLINE: 1}


def test_a_column_as_wide_as_the_beam_is_not_added_to_it(read):
    out = read(Drawing().box(0, 0, 300, 300).beam(300, 0, 6000, 300))
    assert rows(out) == [(0.3, 0.15, 6, 0.15, 0.3)] and left(out) == {bl.COLUMN_OUTLINE: 1}


def test_a_small_opening_between_beams_builds_nothing(read):
    """Beams around an opening of 1500 x 1500: the inner lines close a rectangle like that of a column."""
    out = read(Drawing().box(0, 0, 1500, 1500).box(-300, -300, 1800, 1800))
    assert out["beams"] == []


def test_double_lines_around_a_corner_may_be_walls(read):
    out = read(Drawing().poly([(0, 0), (6000, 0), (6000, 5000)], False).poly([(0, 200), (5800, 200), (5800, 5000)], False))
    assert out["beams"] == [] and left(out) == {bl.WALL_CORNER: 2}
    assert {r["width"] for r in out["not_built"][0]["rows"]} == {0.2}


def test_the_same_drawing_twice_gives_each_beam_once(read):
    d = Drawing().beam(0, 0, 6000, 300).beam(0, 0, 6000, 300).box(8000, 0, 8600, 600).box(8000, 0, 8600, 600)
    out = read(d)
    assert rows(out) == [(0, 0.15, 6, 0.15, 0.3)] and left(out) == {bl.COLUMN_OUTLINE: 1}


def test_a_side_in_touching_pieces_is_one_side(read):
    d = Drawing().line((0, 0), (11000, 0)).line((0, 300), (600, 300)).line((600, 300), (4000, 300)).line((4000, 300), (11000, 300))
    assert rows(read(d)) == [(0, 0.15, 11, 0.15, 0.3)]


def test_arcs_and_short_lines_are_counted(read):
    out = read(Drawing().poly([(0, 0, 0.5), (3000, 0), (3000, 100)], False).beam(0, 5000, 6000, 5300))
    assert out["count"] == 1 and out["skipped_entities"] == {"polyline arc segments": 1} and left(out) == {bl.SHORT: 1}


def test_long_lists_keep_their_count(read):
    d = Drawing()
    for n in range(201):
        d.line((0, 3000 * n), (6000, 3000 * n))
    row, = read(d)["not_built"]
    assert (row["count"], len(row["rows"]), row["omitted"]) == (201, 200, 1)


# ---------------------------------------------------------------- without the option

def test_single_lines_read_as_before(read):
    out = read(Drawing().line((0, 0), (6000, 0)).line((0, 4000), (6000, 4000)).line((0, 0), (100, 0)), double_line=False)
    assert out == {
        "layer": "B", "metres_per_unit": 0.001, "count": 2, "skipped_entities": {},
        "beams": [{"start": {"x": 0.0, "y": 0.0}, "end": {"x": 6.0, "y": 0.0}},
                  {"start": {"x": 0.0, "y": 4.0}, "end": {"x": 6.0, "y": 4.0}}],
        "note": "Single lines are read as beam axes. Double-line beam outlines need their centrelines drawn first."}


def test_single_lines_warn_when_they_look_double(read):
    out = read(Drawing().beam(0, 0, 6000, 300).beam(0, 4000, 6000, 4400), double_line=False)
    assert out["count"] == 4 and "2 pairs of parallel lines 0.3 to 0.4 m apart" in out["warning"]
    assert "double_line=true" in out["warning"]


def test_the_warning_counts_lines_with_several_partners(read):
    out = read(Drawing().beam(0, 0, 6000, 300).line((0, 600), (6000, 600)), double_line=False)
    assert "0 pairs" in out["warning"] and "3 more lines" in out["warning"]


def test_the_shortest_length_also_holds_for_pairs(read):
    out = read(Drawing().beam(0, 0, 2000, 300).beam(0, 5000, 3000, 5300), min_length_m=3)
    assert rows(out) == [(0, 5.15, 3, 5.15, 0.3)] and left(out) == {bl.SHORT: 1}


@pytest.mark.parametrize("double", [True, False])
def test_beams_above_the_limit_are_announced_and_can_be_read(read, monkeypatch, double):
    monkeypatch.setattr(dxf, "MAX_ITEMS", 2)
    d = Drawing()
    for n in range(5):
        d.line((0, 4000 * n), (6000, 4000 * n))
        if double:
            d.line((0, 4000 * n + 300), (6000, 4000 * n + 300))
    first, last = read(d, double_line=double), read(d, double_line=double, skip_beams=4)
    assert (first["count"], len(first["beams"]), first["not_returned"]) == (5, 2, 3)
    assert "5 beams in all" in first["warning"] and "3 are not returned" in first["warning"] and "skip_beams=2" in first["warning"]
    assert (last["count"], len(last["beams"]), last["not_returned"]) == (5, 1, 4) and last["beams"] != first["beams"][:1]
    assert "skip_beams" not in last["warning"]
    with pytest.raises(ArchicadDataError, match="skip_beams"):
        read(d, double_line=double, skip_beams=-1)


def tee(left_end, left_gap, right_gap, right_end):
    """A beam of 20 m whose upper side is broken by a joining beam, with the width at its four places."""
    d = Drawing().line((-10000, 0), (10000, 0)).line((-10000, left_end), (-200, left_gap)).line((200, right_gap), (10000, right_end))
    return d.line((-200, left_gap), (-200, 5000)).line((200, right_gap), (200, 5000))


def test_a_beam_that_is_wider_at_the_tee_is_not_joined(read):
    """Both outer ends are 300 wide, the middle is 366: only the ends of each piece show it."""
    out = read(tee(300, 366, 366, 300))
    assert [b["direction"] for b in out["beams"]] == ["y"] and left(out) == {bl.NOT_PARALLEL: 2}
    assert [sorted(r["drawn_widths"]) for r in out["not_built"][0]["rows"]] == [pytest.approx([0.3, 0.366], abs=1e-5)] * 2
    gap, = out["one_sided_breaks"]
    assert gap["widths"] == pytest.approx([0.3, 0.366, 0.366, 0.3], abs=1e-5) and gap["x"] == 0.0


@pytest.mark.parametrize("widths, joined", [
    ((300, 305, 305, 300), True), ((300, 300, 305, 305), True), ((300, 306, 306, 300), False), ((300, 300, 306, 306), False),
    ((300, 304, 304, 308), False), ((306, 300, 300, 300), False)])
def test_pieces_are_joined_only_when_all_four_widths_agree(read, widths, joined):
    out = read(tee(*widths))
    through = [b for b in out["beams"] if b["direction"] == "x"] + [r for g in out["not_built"] for r in g["rows"] if r.get("direction") == "x"]
    assert len(through) == (1 if joined else 2)
    assert any("joined_over" in b for b in through) == joined and len(out["one_sided_breaks"]) == (0 if joined else 1)
    if joined:
        assert through[0]["width"] == pytest.approx((min(widths) + max(widths)) / 2000, abs=1e-5)


def test_small_steps_at_several_tees_do_not_add_up(read):
    """300, 304 and 308: each step alone is small enough, all of it is not one width."""
    d = Drawing().line((0, 0), (15000, 0))
    for a, b, y in ((0, 5000, 300), (5300, 10000, 304), (10300, 15000, 308)):
        d.line((a, y), (b, y))
    for x, y0, y1 in ((5000, 300, 304), (10000, 304, 308)):
        d.line((x, y0), (x, 4000)).line((x + 300, y1), (x + 300, 4000))
    out = read(d)
    assert [b["direction"] for b in out["beams"]] == ["y", "y"] and left(out) == {bl.NOT_PARALLEL: 1}
    row, = out["not_built"][0]["rows"]
    assert row["drawn_widths"] == [0.3, 0.3, 0.304, 0.304, 0.308, 0.308]
