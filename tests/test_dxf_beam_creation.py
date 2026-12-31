"""Creating beams that carry their own mark and section, as read_dxf_beams returns them."""

import pytest

from archicad_study_mcp.tools import dxf
from archicad_study_mcp.tools.write_previews import PreviewInputError
from dxf_drawing import Drawing
from test_undo_notes import model


def beam(y, **own):
    return {"start": {"x": 0, "y": y}, "end": {"x": 6, "y": y}} | own


def preview(gw, rows, *size, **more):
    return dxf.preview_create_beams_impl(gw, 1, "1F", rows, 3.0, *size, **({"building_material": "RC"} | more))


def test_every_beam_keeps_its_own_section_and_mark():
    gw = model()
    p = preview(gw, [beam(0, id="B1", width=0.3, height=0.6), beam(1, id="B2", width=0.4, height=0.8)])
    done = dxf.apply_create_beams_impl(gw, 1, p["plan_token"])
    assert done["success"] and done["created"] == 2
    sent = gw.writes[0]["CreateBeams"]["beamsData"]
    assert [(b["id"], b["width"], b["height"]) for b in sent] == [("B1", 0.3, 0.6), ("B2", 0.4, 0.8)]


def test_the_preview_counts_every_mark_also_of_rows_it_does_not_list():
    rows = [beam(n, id="B1", width=0.3, height=0.6) for n in range(60)]
    rows += [beam(60 + n, id="B2", width=0.4, height=0.8) for n in range(5)] + [beam(70)]
    p = preview(model(), rows, 0.3, 0.6)
    assert p["marks"] == [{"id": "B1", "width_m": 0.3, "height_m": 0.6, "count": 60},
                          {"id": "B2", "width_m": 0.4, "height_m": 0.8, "count": 5},
                          {"id": None, "width_m": 0.3, "height_m": 0.6, "count": 1}]
    assert "Element ID" in p["note"] and "marks_with_several_sizes" not in p


def test_one_mark_with_two_sizes_is_pointed_out():
    p = preview(model(), [beam(0, id="B1", width=0.3, height=0.6), beam(1, id="B1", width=0.3, height=0.7)])
    assert p["marks_with_several_sizes"] == ["B1"] and "marks_with_several_sizes" in p["note"]


@pytest.mark.parametrize("rows, size, message", [
    ([beam(0, id="B1", width=0.3)], (), "Beam 1 .B1. has no height"),
    ([beam(0, width=0.3, height=0.6), beam(1, height=0.6)], (), "Beam 2 .no mark. has no width"),
    ([beam(0, id="B1", width=0.3, height=0)], (0.3, 0.6), "height must be > 0"),
    ([beam(0)], (0, 0.6), "must be > 0"),
])
def test_a_missing_or_impossible_section_gives_no_token(rows, size, message):
    with pytest.raises(PreviewInputError, match=message):
        preview(model(), rows, *size)


def test_one_section_for_the_batch_as_before():
    p = preview(model(), [beam(0), beam(1)], 0.3, 0.6)
    assert "marks" not in p and p["sizes"] == [{"width_m": 0.3, "height_m": 0.6, "count": 2}]
    assert [(b["width"], b["height"], b["id"]) for b in p["plan"]] == [(0.3, 0.6, None)] * 2


def test_from_the_drawing_to_the_model(monkeypatch):
    d = Drawing().beam(0, 0, 6000, 300).beam(8000, 1000, 8400, 7000).beam(0, 9000, 6000, 9300)
    path = d.text("B1", (2800, 400)).text("G1", (7900, 3800), 90).stand_in(monkeypatch)
    out = dxf.read_dxf_beams_impl(path, "B", double_line=True, text_layer_x="T", text_layer_y="T", size_table=[
        {"mark": "B1", "width_m": 0.3, "height_m": 0.6}, {"mark": "G1", "width_m": 0.4, "height_m": 0.8}])
    gw = model()
    p = preview(gw, out["beams"], dx_m=10.0)
    assert dxf.apply_create_beams_impl(gw, 1, p["plan_token"])["success"]
    sent = {b["id"]: b for b in gw.writes[0]["CreateBeams"]["beamsData"]}
    assert sent.keys() == {"B1", "G1"}
    assert sent["B1"]["begCoordinate"] == {"x": 10.0, "y": 0.15} and sent["B1"]["endCoordinate"] == {"x": 16.0, "y": 0.15}
    assert sent["G1"]["begCoordinate"] == {"x": 18.2, "y": 1.0} and (sent["G1"]["width"], sent["G1"]["height"]) == (0.4, 0.8)
