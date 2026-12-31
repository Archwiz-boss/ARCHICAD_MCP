"""Beam marks on the drawing and the size table the user gives. Drawings are in millimetres."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import beam_lines as bl
from archicad_study_mcp.tools import dxf
from dxf_drawing import Drawing

TABLE = [{"mark": "B1", "width_m": 0.3, "height_m": 0.6}, {"mark": "b1", "width_m": 0.25, "height_m": 0.5},
         {"mark": "B2", "width_m": 0.3, "height_m": 0.7}]


@pytest.fixture(params=["stand-in", "real file"])
def read(request, monkeypatch, tmp_path):
    def run(drawing, **options):
        if request.param == "real file":
            pytest.importorskip("ezdxf")
            path = drawing.save(tmp_path)
        else:
            path = drawing.stand_in(monkeypatch)
        shared = {"double_line": True, "text_layer_x": "T", "text_layer_y": "T", "size_table": TABLE}
        return dxf.read_dxf_beams_impl(path, "B", **(shared | options))
    return run


def got(out):
    return sorted((b["id"], b["width"], b["height"]) for b in out["beams"])


def left(out):
    return {r["reason"]: r["count"] for r in out["not_built"]}


def frame():
    """An X beam and a Y beam, 300 wide each, 6000 long, apart from each other."""
    return Drawing().beam(0, 0, 6000, 300).beam(8000, 1000, 8300, 7000)


def test_the_mark_gives_the_size(read):
    out = read(frame().text("B1", (2800, 400)).text("B2", (7900, 3800), 90))
    assert got(out) == [("B1", 0.3, 0.6), ("B2", 0.3, 0.7)] and out["count"] == 2 and out["not_built"] == []
    assert out["marks"] == [{"id": "B1", "count": 1, "width_m": 0.3, "height_m": 0.6},
                            {"id": "B2", "count": 1, "width_m": 0.3, "height_m": 0.7}]


def test_mtext_and_a_size_behind_the_mark(read):
    out = read(frame().text("B1 (30x60)", (2800, 400), mtext=True).text("B2(30x70)", (7900, 3800), 90, mtext=True))
    assert got(out) == [("B1", 0.3, 0.6), ("B2", 0.3, 0.7)]


def test_marks_are_case_sensitive(read):
    out = read(Drawing().beam(0, 0, 6000, 250).beam(0, 5000, 6000, 5300).text("b1", (2800, 350)).text("B1", (2800, 5400)))
    assert got(out) == [("B1", 0.3, 0.6), ("b1", 0.25, 0.5)]
    out = read(Drawing().beam(0, 0, 6000, 300).text("b2", (2800, 400)))
    assert out["beams"] == [] and left(out) == {bl.NOT_IN_TABLE: 1}


def test_the_rule_for_the_rest(read):
    table = [*TABLE, {"mark": "其餘 B開頭", "width_m": 0.3, "height_m": 0.8}, {"mark": "其餘 BX 開頭", "width_m": 0.3, "height_m": 0.9}]
    d = Drawing()
    for n, mark in enumerate(("B1", "B7", "BX3")):
        d.beam(0, 5000 * n, 6000, 5000 * n + 300).text(mark, (2800, 5000 * n + 400))
    assert got(read(d, size_table=table)) == [("B1", 0.3, 0.6), ("B7", 0.3, 0.8), ("BX3", 0.3, 0.9)]


def test_no_mark_unknown_mark_and_two_marks_are_listed_one_by_one(read):
    d = Drawing()
    for n in range(4):
        d.beam(0, 5000 * n, 6000, 5000 * n + 300)
    d.text("G9", (2800, 5400)).text("B1", (1500, 10400)).text("B2", (4000, 10400)).text("B1", (1500, 15400)).text("B1", (4000, 15400))
    out = read(d)
    assert got(out) == [("B1", 0.3, 0.6)]
    assert left(out) == {bl.NO_MARK: 1, bl.NOT_IN_TABLE: 1, bl.TWO_MARKS: 1}
    by = {r["reason"]: r["rows"][0] for r in out["not_built"]}
    assert by[bl.NO_MARK]["start"] == {"x": 0.0, "y": 0.15} and by[bl.NOT_IN_TABLE]["id"] == "G9"
    assert by[bl.TWO_MARKS]["marks"] == ["B1", "B2"] and "height" not in by[bl.TWO_MARKS]


@pytest.mark.parametrize("width, ready", [(305, 1), (306, 0), (295, 1), (294, 0)])
def test_a_width_that_differs_from_the_table_is_the_users_choice(read, width, ready):
    out = read(Drawing().beam(0, 0, 6000, width).text("B1", (2800, 400)))
    assert out["count"] == ready
    if ready:
        assert got(out) == [("B1", 0.3, 0.6)]
    else:
        row, = out["not_built"][0]["rows"]
        assert out["not_built"][0]["reason"] == bl.WIDTH_DIFFERS and "width" not in row
        assert (row["id"], row["drawn_width"], row["table_width"], row["height"]) == ("B1", width / 1000, 0.3, 0.6)


def test_separate_layers_need_no_rotation(read):
    d = frame().text("B1", (2800, 400), layer="TX").text("B2", (7000, 3800), layer="TY")
    assert got(read(d, text_layer_x="TX", text_layer_y="TY")) == [("B1", 0.3, 0.6), ("B2", 0.3, 0.7)]
    out = read(d, text_layer_x="TX", text_layer_y=None)
    assert got(out) == [("B1", 0.3, 0.6)] and left(out) == {bl.NO_MARK: 1}


def test_a_mark_goes_to_a_beam_of_its_direction(read):
    """At the junction the turned mark is nearer to the X beam, but it runs along the Y beam."""
    d = Drawing().beam(0, 0, 6000, 300).beam(2850, 300, 3150, 5000).text("B2", (2750, 600), 90)
    out = read(d)
    assert [(b["id"], b["direction"]) for b in out["beams"]] == [("B2", "y")] and left(out) == {bl.NO_MARK: 1}


def test_horizontal_marks_beside_a_y_beam_are_not_guessed(read):
    """All marks are written horizontally on one layer: the one beside the Y beam must not go to the X beam."""
    out = read(Drawing().beam(0, 0, 6000, 300).beam(3000, 300, 3300, 5000).text("B2", (3400, 1500)))
    assert out["beams"] == [] and left(out) == {bl.NO_MARK: 2}
    assert out["unused_marks"] == [{"mark": "B2", "x": 3.4, "y": 1.5, "reason": "a beam of another direction is nearer"}]


@pytest.mark.parametrize("y, ready", [(1640, 1), (1660, 0)])
def test_the_reach_of_an_x_beam(read, y, ready):
    """1.5 m from the axis, which is at y = 150."""
    out = read(Drawing().beam(0, 0, 6000, 300).text("B1", (3000, y)))
    assert out["count"] == ready and out["unused_mark_count"] == 1 - ready


@pytest.mark.parametrize("off, ready", [(640, 1), (660, 0)])
def test_the_reach_of_a_slanting_beam(read, off, ready):
    """Half of the width and 0.5 m from the axis."""
    out = read(Drawing(turn=30).beam(0, -150, 6000, 150).text("B1", (1000, off)))
    assert out["count"] == ready


def test_a_mark_between_two_beams(read):
    """Neither beam is ready while the mark may belong to the other one."""
    for y in (650, 550):
        out = read(Drawing().beam(0, 0, 6000, 300).beam(0, 1000, 6000, 1300).text("B1", (2800, y)))
        assert out["beams"] == [] and left(out) == {bl.UNSURE_MARK: 2}
        assert [m["mark"] for m in out["unsure_marks"]] == ["B1"] and out["unsure_mark_count"] == 1
        assert [r["marks"] for r in out["not_built"][0]["rows"]] == [["B1"], ["B1"]]


def test_a_beam_with_its_own_mark_also_waits_for_an_unsure_one(read):
    d = Drawing().beam(0, 0, 6000, 300).beam(0, 1000, 6000, 1300).text("B1", (1000, 150)).text("B2", (4000, 600))
    out = read(d)
    assert out["beams"] == [] and [r["marks"] for r in out["not_built"][0]["rows"]] == [["B1", "B2"], ["B2"]]
    same = Drawing().beam(0, 0, 6000, 300).beam(0, 1000, 6000, 1300).text("B1", (1000, 150)).text("B1", (4000, 600))
    assert got(read(same)) == [("B1", 0.3, 0.6)]


def test_one_mark_names_one_beam_only(read):
    """The pieces on both sides of a column are two beams; the mark belongs to the piece it stands at."""
    out = read(Drawing().beam(0, 0, 4000, 300).beam(4600, 0, 9000, 300).text("B1", (1800, 400)))
    assert got(out) == [("B1", 0.3, 0.6)] and left(out) == {bl.NO_MARK: 1}


def test_without_a_table_the_marks_are_read_first(read):
    out = read(frame().text("B1", (2800, 400)).text("B2", (7900, 3800), 90), size_table=None)
    assert out["marks"] == [{"id": "B1", "count": 1, "width_m": 0.3}, {"id": "B2", "count": 1, "width_m": 0.3}]
    assert all("height" not in b for b in out["beams"]) and "size table" in out["note"]


def test_marks_on_single_lines(read):
    d = Drawing().line((0, 0), (6000, 0)).line((0, 5000), (6000, 5000)).text("B1", (2800, 100))
    out = read(d, double_line=False)
    assert got(out) == [("B1", 0.3, 0.6)] and left(out) == {bl.NO_MARK: 1}


@pytest.mark.parametrize("texts, others", [([], 0), (["600x700"], 1)])
def test_a_layer_without_marks_lists_every_beam(read, texts, others):
    d = frame()
    for t in texts:
        d.text(t, (2800, 400))
    out = read(d)
    assert out["beams"] == [] and out["count"] == 0 and left(out) == {bl.NO_MARK: 2}
    assert len(out["not_built"][0]["rows"]) == 2 and "No beam mark was read" in out["warning"]
    assert f"{others} other texts" in out["warning"]


def test_an_empty_size_table_is_not_the_same_as_none(read):
    d = frame().text("B1", (2800, 400)).text("B2", (7900, 3800), 90)
    out = read(d, size_table=[])
    assert out["beams"] == [] and left(out) == {bl.NOT_IN_TABLE: 2} and "size_table is empty" in out["warning"]
    assert read(d, size_table=None)["count"] == 2


def test_other_texts_are_counted(read):
    out = read(frame().text("B1", (2800, 400)).text("(1FL-20)", (2800, 800)))
    assert out["other_texts"] == {"(1FL-20)": 1} and out["other_text_count"] == 1
    with pytest.raises(ArchicadDataError, match="text_layer_x"):
        read(frame(), text_layer_x=None, text_layer_y=None)


def test_a_mark_the_table_names_counts_whatever_it_looks_like(read):
    out = read(Drawing().beam(0, 0, 6000, 300).text("2G1", (2800, 400)),
               size_table=[{"mark": "2G1", "width_m": 0.3, "height_m": 0.6}])
    assert got(out) == [("2G1", 0.3, 0.6)]


@pytest.mark.parametrize("rows, message", [
    ([{"mark": "B1", "width_m": 0.3, "height_m": 0.6}, {"mark": "B1", "width_m": 0.3, "height_m": 0.7}], "row 2 .B1.: another row"),
    ([{"mark": "B1", "width_m": 0.3}], "row 1 .B1.: width_m and height_m"),
    ([{"mark": "B1", "width_m": 0, "height_m": 0.6}], "above 0"),
    ([{"mark": "B1", "width_m": 0.3, "height_m": 10 ** 400}], "above 0"),
    ([{"mark": " ", "width_m": 0.3, "height_m": 0.6}], "row 1: no mark"),
])
def test_a_table_with_errors_is_refused(read, rows, message):
    with pytest.raises(ArchicadDataError, match=message):
        read(frame().text("B1", (2800, 400)), size_table=rows)


@pytest.mark.parametrize("x", [100, 12000, 21400])
def test_a_mark_anywhere_along_a_long_beam(read, x):
    out = read(Drawing().beam(0, 0, 24000, 300).text("B1", (x, 400)))
    assert got(out) == [("B1", 0.3, 0.6)]


def test_a_mark_between_the_end_of_a_long_beam_and_a_short_one(read):
    """The middle of the long beam is far away, its axis is as near as that of the short beam."""
    d = Drawing().beam(0, -150, 24000, 150).beam(19000, 500, 24000, 800)
    out = read(d.text("B1", (21400, 300)), max_width_m=0.32)
    assert out["beams"] == [] and left(out) == {bl.UNSURE_MARK: 2}
    near_long = Drawing().beam(0, -150, 24000, 150).beam(19000, 500, 24000, 800).text("B1", (21400, 100))
    out = read(near_long, max_width_m=0.32)
    assert [(b["id"], b["end"]["y"]) for b in out["beams"]] == [("B1", 0.0)] and left(out) == {bl.NO_MARK: 1}


RIGHT_END = [{"align": (2, 0)}, {"align": (2, 2)}, {"mtext": True, "align": 3}, {"mtext": True, "align": 6}]


@pytest.mark.parametrize("how", RIGHT_END)
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_a_text_belongs_to_the_beam_it_stands_at_not_to_its_anchor(read, how, turn):
    """The anchor is past the end of the first beam, at the second one; the letters stand along the first."""
    d = Drawing(turn=turn).beam(-4000, -150, 0, 150).beam(100, -150, 4100, 150).text("B1234", (155, 0), height=240, **how)
    out = read(d, size_table=[{"mark": "B1234", "width_m": 0.3, "height_m": 0.6}])
    b, = out["beams"]
    assert max(abs(b[e][a]) for e in ("start", "end") for a in "xy") == 4.0  # the second beam ends at 4.1
    assert left(out) == {bl.NO_MARK: 1}


def test_the_height_of_a_text_counts(read):
    """Anchored at the top, on the axis of the upper beam, the letters hang down to the lower one."""
    d = Drawing().beam(0, 0, 6000, 300).beam(0, 700, 6000, 1000)
    assert [b["start"]["y"] for b in read(d.text("B1", (2000, 850), height=700, align=(1, 3)))["beams"]] == []
    d = Drawing().beam(0, 0, 6000, 300).beam(0, 700, 6000, 1000)
    assert [b["start"]["y"] for b in read(d.text("B1", (2000, 850), height=1400, align=(1, 3)))["beams"]] == [0.15]


def test_a_width_that_is_not_known_exactly_leaves_the_mark_open(read):
    """The length of a text depends on the font. Here it decides which of two beams in a row is the nearer one."""
    d = Drawing().beam(0, 0, 4000, 300).beam(4100, 0, 8100, 300)
    out = read(d.text("B1", (3780, 400), height=300))
    assert out["beams"] == [] and left(out) == {bl.UNSURE_MARK: 2} and out["unsure_mark_count"] == 1
