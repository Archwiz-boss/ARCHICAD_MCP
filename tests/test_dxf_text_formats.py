"""Only a text format that is fully understood gives a mark to a beam; every other one is listed for the user."""

import random

import pytest

from archicad_study_mcp.tools import beam_lines as bl
from archicad_study_mcp.tools import dxf
from archicad_study_mcp.tools.mtext_format import read_mtext

UNDERSTOOD = [
    "G1", r"{\f字型|b0|i0|c136|p34;G1}", r"{\fArial|b1|i0|c0|p34;G1}", r"{\fArial|b0|i0;G1}", r"\fArial;G1", r"{\Ftxt.shx;G1}",
    r"{\Ftxt.shx,chineset.shx;G1}", r"{\fMicrosoft JhengHei UI|b0|i0|c136|p34;\C1;G1}", r"\C256;G1", r"\c16711680;G1",
    r"\LG1\l", r"\OG1\o", r"\KG1\k", r"{\H0.7x;G1}", r"{\H.7x;G1}", r"{\H2.5;G1}", r"{\W0.8;G1}", r"{\W1;G1}", r"{\T1.2;G1}",
    r"{{\C1;{\W0.8;G1}}}", r"G1\P30x60", r"\C1;G1\P{\H0.7x;(30x60)}", "G1 100%", "{G1}", r"{\H0.7x;G1} {\H0.7x;30x60}", "G1{}"]

NOT_UNDERSTOOD = [
    # sign, exponent, leading zero, zero, bare point, missing or other number
    *(rf"{{\{c}{n};G1}}" for c in "HWT" for n in ("+2", "-2", "2e0", "08", "0", "0.0", "2.", "", "x", "2,5", " 2", "2 ", "２", "1.2.3", "2X", "2xx", "+2x")),
    # factors of the present value are only sure for the height, and once
    r"{\W2x;G1}", r"{\T2x;G1}", r"{\H0.5x;{\H0.5x;G1}}", r"{\H3;\H0.5x;G1}",
    # out of the ordinary
    r"{\W0.01;G1}", r"{\W90;G1}", r"{\T9;G1}", r"{\H900;G1}", r"{\H0.001x;G1}", r"{\H" + "9" * 400 + ";G1}",
    # codes that are not on the list, in both cases
    r"{\Q15;G1}", r"{\Q-15;G1}", r"\A1;G1", r"\A0;G1", r"\pxqc;G1", r"\pi2,l3;G1", r"\pxqr;G1", r"\S30/60;G1", r"G1 \S30^60;", r"G1\S30#60;",
    r"\~G1", r"G1\N30x60", r"G1\Xb", r"\h2;G1", r"\w2;G1", r"\t2;G1", r"\q2;G1", r"\a1;G1", r"\s1/2;G1", r"\n G1", r"\x G1", r"\zG1",
    r"\U+0047 G1", r"\M+1A4E9 G1", r"G1 \\", r"G1 \{a\}",
    # colours, fonts
    r"\C;G1", r"\C-1;G1", r"\C1.5;G1", r"\C257;G1", r"\c+5;G1", r"\c99999999;G1", r"\f;G1", r"\f|b0|i0;G1", r"\f@字型|b0|i0|c136|p34;G1",
    r"\fArial|b0|i1|c0|p34;G1", r"\fArial|b2|i0;G1", r"\fArial|x9;G1", r"\fArial|i0|b0;G1", r"\FC:\fonts\txt.shx;G1",
    # not closed
    r"{\W2G1}", r"\C1G1", r"\H2x G1", r"{\fArial G1}", "{G1", "G1}", "}G1{", r"{\W2;G1", r"{{\W2;G1}", "G1 " + "\\",
    # caret and percent codes, control signs
    "^IG1", "G1^J30x60", "G1 %%c", "%%uG1", "G1\t30x60", "G1\n30x60"]


@pytest.mark.parametrize("raw", UNDERSTOOD)
def test_a_format_on_the_list_is_read(raw):
    assert read_mtext(raw, 1.0, 1.0)


@pytest.mark.parametrize("raw", NOT_UNDERSTOOD)
def test_any_other_format_is_not_read(raw):
    assert read_mtext(raw, 1.0, 1.0) is None


def test_what_a_format_changes():
    """Lines, greatest height, least and greatest width factor times height, and whether heights differ."""
    assert read_mtext(r"{\H0.5x;G1}\P30x60", 2.0, 1.0) == (["G1", "30x60"], 2.0, 1.0, 2.0, True)
    assert read_mtext(r"{\W2;G1}", 2.0, 1.0) == (["G1"], 2.0, 4.0, 4.0, False)
    assert read_mtext(r"{\T2;G1}", 1.0, 0.8) == (["G1"], 1.0, 0.8, 1.6, False)
    assert read_mtext(r"{\H3;}G1", 2.0, 1.0) == (["G1"], 2.0, 2.0, 2.0, False)
    assert read_mtext(r"{\W2;G1}", 1.0, 0.8) is None  # whether \W replaces the factor of the style is not sure


class Plan:
    """One beam from 0 to 6 m with its mark on it, and a second one 3 m above."""

    def __init__(self, tmp_path):
        ezdxf = pytest.importorskip("ezdxf")
        self.path, self.doc = tmp_path / "plan.dxf", ezdxf.new(units=6)
        self.msp = self.doc.modelspace()
        self.beam(0, 6, 0).beam(0, 6, 3)

    def beam(self, x0, x1, y):
        for d in (-0.15, 0.15):
            self.msp.add_line((x0, y + d), (x1, y + d), dxfattribs={"layer": "S"})
        return self

    def text(self, text="G1", **on):
        return self.msp.add_text(text, dxfattribs={"layer": "T", "height": 0.2, "insert": (3, 0)} | on)

    def mtext(self, text="G1", **on):
        return self.msp.add_mtext(text, dxfattribs={"layer": "T", "char_height": 0.2, "insert": (3, 0), "attachment_point": 5} | on)

    def read(self):
        self.doc.saveas(self.path)
        return dxf.read_dxf_beams_impl(str(self.path), "S", double_line=True, text_layer_x="T", text_layer_y="T",
                                       size_table=[{"mark": m, "width_m": 0.3, "height_m": 0.6} for m in ("G1", "G2")])


@pytest.fixture
def plan(tmp_path):
    return Plan(tmp_path)


def ready(out):
    return [(b["id"], b["start"]["y"]) for b in out["beams"]]


def is_asked(out):
    """The one mark is listed as not placed, with beams for reference that are not built either."""
    row, = out["unsure_marks"]
    listed = {r["beam"] for g in out["not_built"] if g["reason"] == bl.UNSURE_MARK for r in g["rows"]}
    return row["mark"] == "G1" and row["position"] == bl.UNKNOWN and {b["beam"] for b in row["beams"]} <= listed and not out["beams"]


@pytest.mark.parametrize("raw", [r"{\f字型|b0|i0|c136|p34;G1}", r"\C1;{\H0.8x;G1}\P(30x60)"])
def test_the_usual_way_autocad_writes_a_mark_is_matched(plan, raw):
    plan.mtext(raw)
    assert ready(plan.read()) == [("G1", 0.0)]


@pytest.mark.parametrize("raw", [r"{\W+8;G1}", r"{\W8e0;G1}", r"\A1;G1", r"\pxqc;G1", r"G1\S30/60;", r"\Q15;G1", r"{\W2G1}", r"\C1G1", "{G1",
                                 r"{\H;G1}", r"\~G1", r"\H2x G1", r"{\fArial G1}"])
def test_an_mtext_with_another_code_is_asked_about(plan, raw):
    plan.mtext(raw)
    assert is_asked(plan.read())


@pytest.mark.parametrize("on", [
    {"halign": 3, "align_point": (5, 0)}, {"halign": 5, "align_point": (3, 0)}, {"halign": 4, "valign": 2, "align_point": (3, 0)},
    {"text_generation_flag": 2}, {"text_generation_flag": 4}, {"width": 0.05}, {"width": 20}, {"oblique": 60},
    {"oblique": -45}, {"extrusion": (0, 0, -1), "insert": (-3, 0)}, {"style": "missing"}, {"text": "%%065G1"}, {"text": "G1^I"}])
def test_a_text_with_another_format_is_asked_about(plan, on):
    plan.text(**on)
    if on.get("text"):
        assert ready(plan.read()) == []
    else:
        assert is_asked(plan.read())


@pytest.mark.parametrize("on", [
    {}, {"halign": 1, "align_point": (3, 0)}, {"halign": 2, "align_point": (3, 0)}, {"halign": 4, "align_point": (3, 0)},
    {"halign": 1, "valign": 2, "align_point": (3, 0)}, {"halign": 5, "align_point": (5, 0)}, {"width": 0.8}, {"oblique": 15}, {"text": "%%uG1"}])
def test_an_ordinary_text_is_matched(plan, on):
    plan.text(**on)
    assert ready(plan.read()) == [("G1", 0.0)]


@pytest.mark.parametrize("on", [
    {"width": 0.05}, {"width": 0.3}, {"flow_direction": 3}, {"extrusion": (0, 0, -1)}, {"style": "missing"}])
def test_an_mtext_with_other_settings_is_asked_about(plan, on):
    """A column narrower than the widest font may break the line, so the width of the letters says nothing any more."""
    plan.mtext("G1", **on)
    assert is_asked(plan.read())


def test_a_wide_column_is_understood(plan):
    plan.mtext("G1", width=2.0)
    assert ready(plan.read()) == [("G1", 0.0)]


@pytest.mark.parametrize("on, font", [({"flags": 4}, ""), ({"font": "@mingliu.ttc"}, ""), ({"generation_flags": 2}, ""), ({"oblique": 80}, ""), ({}, "@MingLiU")])
@pytest.mark.parametrize("kind", ["text", "mtext"])
def test_a_style_written_downwards_or_mirrored_is_asked_about(plan, kind, on, font):
    style = plan.doc.styles.new("Odd", dxfattribs=on)
    if font:
        style.set_extended_font_data(font)
    getattr(plan, kind)(style="Odd")
    assert is_asked(plan.read())


def test_the_beams_beside_it_are_for_reference_and_nothing_is_said_twice(plan):
    for x in range(1, 6):
        plan.mtext(r"\A1;G1", insert=(x, 0))
    plan.mtext("G2", insert=(3, 3))
    out = plan.read()
    assert ready(out) == [("G2", 3.0)] and out["unsure_mark_count"] == 5
    assert [[b["beam"] for b in r["beams"]] for r in out["unsure_marks"]] == [[1]] * 5
    said = out["warning"]
    assert said.startswith("5 marks") and said.count("文字格式無法判斷位置") == 1 and "not a complete list" in said


def test_a_mark_far_from_every_beam_is_asked_about_too(plan):
    plan.mtext(r"\A1;G1", insert=(300, 0))
    out = plan.read()
    assert out["unsure_marks"] == [{"mark": "G1", "x": 300.0, "y": 0.0, "position": bl.UNKNOWN, "beams": []}] and out["unused_marks"] == []


def test_notes_with_other_codes_are_not_taken_for_marks(plan):
    plan.mtext(r"\pxqc;30x60"), plan.mtext(r"\A1;{\H0.7x;\S1/2;}"), plan.mtext("G1")
    out = plan.read()
    assert ready(out) == [("G1", 0.0)] and out["unsure_marks"] == []


def test_a_height_factor_in_an_aligned_text_is_the_reviewed_case(plan):
    """ALIGNED grows the letters, so the mark may stand far above the line it is anchored on."""
    plan.text("G1", halign=3, insert=(0, 1.0), align_point=(6, 1.0))
    assert is_asked(plan.read())


def test_what_is_read_agrees_with_a_full_reader():
    """Random codes, whole and broken: whenever the text is read, ezdxf's own reader sees the same letters and sizes."""
    pytest.importorskip("ezdxf")
    from ezdxf.tools.text import MTextContext, MTextParser, TokenType
    rng, read = random.Random(11), 0
    parts = ["{", "}", "{", "}", "G1", " ", "30x60", r"\P", ";", r"\C1;", r"\c255;", r"\L", r"\l", r"\H0.5x;", r"\H2;", r"\W0.8;", r"\W+8;", r"\H-2;",
             r"\T1.2;", r"\H2", r"\W8e0;", r"\A1;", r"\Q9;", r"\pxqc;", r"\S1/2;", r"\fArial|b0|i0|c136|p34;", r"\fArial", "\\", r"\~", "^I", "%%c", "x"]
    for _ in range(20000):
        raw = "".join(rng.choice(parts) for _ in range(rng.randint(1, 7)))
        found = read_mtext(raw, 1.0, 1.0)
        if found is None:
            continue
        read += 1
        lines, height, narrow, wide, _ = found
        start = MTextContext()
        start.cap_height = 1.0
        seen = [""]
        for token in MTextParser(raw, start):
            assert token.type in (TokenType.WORD, TokenType.SPACE, TokenType.NEW_PARAGRAPH), raw
            if token.type == TokenType.NEW_PARAGRAPH:
                seen.append("")
                continue
            seen[-1] += token.data if token.type == TokenType.WORD else " "
            c = token.ctx
            size = c.cap_height * c.width_factor
            assert c.cap_height <= height + 1e-9 and narrow <= size * max(1, c.char_tracking_factor) + 1e-9, raw
            assert narrow <= size * c.char_tracking_factor + 1e-9 and size * c.char_tracking_factor <= wide + 1e-9, raw
        assert seen == lines, raw
    assert read > 1000
