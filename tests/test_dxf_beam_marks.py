"""Beam marks on the drawing and the size table the user gives. Drawings are in millimetres."""

import importlib.util
import math
import random
import struct
from pathlib import Path

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import beam_lines as bl
from archicad_study_mcp.tools import char_widths, dxf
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
LEFT_END = [{"align": (0, 0)}, {"align": (0, 2)}, {"mtext": True, "align": 1}, {"mtext": True, "align": 4}]
LONG = [{"mark": "B1234", "width_m": 0.3, "height_m": 0.6}]


def in_a_row(turn=0):
    """Two beams in one line, from -4 to 0 and from 0.1 to 4.1 m."""
    return Drawing(turn=turn).beam(-4000, -150, 0, 150).beam(100, -150, 4100, 150)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("how, sure_at, open_at", [(h, -600, 155) for h in RIGHT_END] + [(h, 700, -55) for h in LEFT_END])
def test_a_text_may_reach_from_its_anchor_to_another_beam(read, how, sure_at, open_at, turn):
    """How far depends on the font, which the drawing does not tell. Towards the other side it never reaches."""
    out = read(in_a_row(turn).text("B1234", (sure_at, 0), height=240, **how), size_table=LONG)
    assert out["count"] == 1 and left(out) == {bl.NO_MARK: 1} and out["unsure_marks"] == []
    outer = max(abs(out["beams"][0][e][a]) for e in ("start", "end") for a in "xy")
    assert outer == (4.0 if sure_at < 0 else 4.1)
    out = read(in_a_row(turn).text("B1234", (open_at, 0), height=240, **how), size_table=LONG)
    assert out["beams"] == [] and left(out) == {bl.UNSURE_MARK: 2}


def test_an_open_mark_names_the_beams_it_can_mean(read):
    out = read(in_a_row().text("B1234", (155, 0), height=240, align=(2, 0)).beam(-4000, 5000, 4000, 5300), size_table=LONG)
    assert out["unsure_marks"] == [{"mark": "B1234", "x": 0.155, "y": 0.0, "beams": [
        {"beam": 1, "start": {"x": -4.0, "y": 0.0}, "end": {"x": 0.0, "y": 0.0}, "width": 0.3},
        {"beam": 2, "start": {"x": 0.1, "y": 0.0}, "end": {"x": 4.1, "y": 0.0}, "width": 0.3}]}]
    rows = {r["beam"]: r for g in out["not_built"] if g["reason"] == bl.UNSURE_MARK for r in g["rows"]}
    assert rows.keys() == {1, 2} and rows[2]["start"]["x"] == 0.1


def test_a_beam_between_the_two_ends_of_the_text_is_not_missed(read):
    """The nearest and the farthest place of the centre are both far from the short crossing-free beam in the middle."""
    d = Drawing().beam(-6000, -150, -900, 150).beam(-700, -150, -300, 150).beam(-100, -150, 6000, 150)
    out = read(d.text("B1234", (0, 0), height=240, align=(2, 2)), size_table=LONG)
    assert [b["beam"] for b in out["unsure_marks"][0]["beams"]] == [1, 2, 3] and out["beams"] == []


def test_a_mark_whose_text_may_leave_the_reach_stays_open(read):
    """The beam is the only one, but the text may as well stand beyond its end."""
    out = read(Drawing().beam(0, 0, 4000, 300).text("B1234", (4500, 100), height=600), size_table=LONG)
    assert out["beams"] == [] and left(out) == {bl.UNSURE_MARK: 1} and len(out["unsure_marks"][0]["beams"]) == 1


def test_the_height_of_a_text_counts(read):
    """Anchored at the top, on the axis of the upper beam, the letters hang down to the lower one."""
    for height, beams in ((100, [0.85]), (700, [])):
        d = Drawing().beam(0, 0, 6000, 300).beam(0, 700, 6000, 1000)
        assert [b["start"]["y"] for b in read(d.text("B1", (2000, 850), height=height, align=(1, 3)))["beams"]] == beams


def area_of(**text):
    pytest.importorskip("ezdxf")
    import ezdxf
    msp = ezdxf.new().modelspace()
    kind, content, on = text.pop("kind", "TEXT"), text.pop("content", "B1"), text
    e = msp.add_text(content, dxfattribs=on) if kind == "TEXT" else msp.add_mtext(content, dxfattribs=on)
    corners = dxf._text_centres(e, dxf._text_angle(e))
    return [round(f(c[k] for c in corners), 3) for k in (0, 1) for f in (min, max)]


def test_the_area_a_text_centre_can_lie_in(monkeypatch):
    """x from, x to, y from, y to, for letters 1 to 3 text heights wide that lean 0.1 out of their places."""
    monkeypatch.setattr(char_widths, "HEADROOM", 0.0)
    monkeypatch.setattr(char_widths, "WIDTHS", dict.fromkeys(["chinese", *map(chr, range(32, 127))], (1.0, 3.0, 0.1)))
    assert area_of(height=1) == [0.9, 3.1, 0, 1]
    assert area_of(height=2) == [1.8, 6.2, 0, 2]
    assert area_of(height=1, width=2) == [1.8, 6.2, 0, 1]
    assert area_of(height=1, content="梁號一") == [1.4, 4.6, 0, 1]
    assert area_of(height=1, content="B1  ", halign=2, align_point=(0, 0)) == [-9.1, -0.9, 0, 1]
    assert area_of(height=1, halign=4, align_point=(0, 0)) == [-0.1, 0.1, -0.25, 0.25]
    assert area_of(height=1, content="B1" * 20, halign=5, align_point=(10, 0)) == [5, 5, 0, 1]
    assert area_of(height=1, content="B1" * 20, halign=5, align_point=(0, 10)) == [-1, 0, 5, 5]
    assert area_of(height=1, halign=4, align_point=(0, 0), oblique=30) == [-0.677, 0.677, -0.25, 0.25]
    m = {"kind": "MTEXT", "char_height": 1}
    assert area_of(**m, attachment_point=6) == [-3.1, -0.9, -0.25, 0.25]
    assert area_of(**m, attachment_point=4, content=r"{\W2;B1}") == [1.8, 6.2, -0.25, 0.25]
    assert area_of(**m, attachment_point=4, content=r"{\W0.5;B1}") == [0.45, 1.55, -0.25, 0.25]
    assert area_of(**m, attachment_point=4, content=r"{\T2;B1}") == [0.8, 6.2, -0.25, 0.25]
    assert area_of(**m, attachment_point=1, content=r"{\H2x;B1}") == [1.8, 6.2, -2, 0]
    assert area_of(**m, attachment_point=4, content=r"{\H2x;B}1") == [0.8, 6.2, -1, 1]
    assert area_of(**m, attachment_point=1, content=r"B1\P30x60", width=16) == [2.4, 7.6, -2.667, 0]


def test_an_unmeasured_letter_can_have_any_width_up_to_three_heights():
    assert char_widths.limits("ก") == (0.0, 3.0, 1.0)
    assert char_widths.text_limits("ก" * 4) == (0.0, 12.0)
    assert char_widths.text_limits("") == (0, 0)


def test_the_table_of_widths_holds_what_a_beam_mark_can_hold():
    w = char_widths.WIDTHS
    assert {"chinese", "full", "×", *map(chr, range(32, 127))} <= w.keys()
    assert all(0 < low <= high < 3 and 0 <= lean < 3 for low, high, lean in w.values())
    low, high, lean = char_widths.limits("W")
    assert (low, high, lean) == pytest.approx((w["W"][0] * 0.85, w["W"][1] * 1.15, w["W"][2] * 1.15))
    assert char_widths.limits("梁") == char_widths.limits("號") and char_widths.limits("Ｂ")[1] == pytest.approx(w["full"][1] * 1.15)
    assert char_widths.limits("梁")[0] == pytest.approx(w["?"][0] * 0.85)  # a font without it shows a question mark


def test_the_measuring_script_reads_a_stroke_font():
    """Two letters of 10 units height: A is drawn with a line and a quarter circle, B calls A and goes on without ink."""
    spec = importlib.util.spec_from_file_location("measure", Path(__file__).parents[1] / "scripts" / "measure_char_widths.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)

    def record(code, body):
        return struct.pack("<HH", code, len(body)) + body
    # A: 6 to the right, clockwise arc of radius 2 from 90 to 0 degrees. B: A at half size, pen up, 3 and then (skipped) 9.
    data = b"AutoCAD-86 unifont 1.0\r\n\x1a" + struct.pack("<H", 3) + record(0, b"font\0\x0a\x02\0\0\0\0")
    data += record(65, b"\0\x60\x0a\x02\xa2\0") + record(66, b"\0\x03\x02\x07\0\x41\x04\x02\x02\x30\x0e\x90\0")
    font = script.Shx(data)
    assert font.above == 10 and font.advance(65) == pytest.approx(8) and max(font.inked) == pytest.approx(8)
    assert font.advance(66) == pytest.approx(7) and max(font.inked) == pytest.approx(4)


def test_every_beam_that_a_point_of_the_area_means_is_found():
    """Against many points of the area, each judged on its own."""
    rng, several = random.Random(5), 0
    for _ in range(150):
        axes = []
        for _ in range(rng.randint(2, 9)):
            x, y, turn, size = rng.uniform(-3, 3), rng.uniform(-3, 3), math.radians(rng.choice((0, 0, 0, 90, 40))), rng.uniform(0.3, 4)
            axes.append(((x, y), (x + size * math.cos(turn), y + size * math.sin(turn))))
        angles = [bl.angle_of(*a) for a in axes]
        kinds = [bl.direction_of(a) for a in angles]
        turn, long, high = rng.choice((0, 0, 90, 40)), rng.uniform(0, 3), rng.uniform(0, 0.5)
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        area = [(u * c - v * s, u * s + v * c) for u, v in ((0, 0), (long, 0), (long, high), (0, high))]
        text = {"angle": turn, "axes": rng.choice(("x", "xy", "xy")), "area": area}
        reaches = [0.65 if k == "diagonal" else 1.5 for k in kinds]
        near = bl._Near(axes, kinds, reaches, text, bl._written_for(text, angles, kinds))
        found, none = near.beams()
        for k in range(400):
            u, v = long * (k % 80) / 79, high * (k // 80) / 4
            here, nothing = near.at((u * c - v * s, u * s + v * c))
            assert here <= found and (none or not nothing)
        several += len(found) > 1
    assert several > 40
