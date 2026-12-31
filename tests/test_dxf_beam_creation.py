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
    ([beam(0, id="B1", width=0.3, height=0)], (0.3, 0.6), "height must be a number > 0"),
    ([beam(0)], (0, 0.6), "width_m must be a number > 0"),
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


BAD = [float("nan"), float("inf"), float("-inf")]


@pytest.mark.parametrize("value", [*BAD, 0, -0.3, "0.3", True])
@pytest.mark.parametrize("key", ["width", "height"])
def test_an_impossible_section_is_refused(key, value):
    rows = [beam(0, id="B1", **({"width": 0.3, "height": 0.6} | {key: value}))]
    with pytest.raises(PreviewInputError, match=f"Beam 1 .B1.: {key}"):
        preview(model(), rows)
    with pytest.raises(PreviewInputError, match=f"{key}_m"):
        preview(model(), [beam(0)], *(value if k == key else 0.5 for k in ("width", "height")))


@pytest.mark.parametrize("value", [*BAD, None, "1"])
def test_an_impossible_place_is_refused(value):
    with pytest.raises(PreviewInputError, match="Beam 2 .no mark.: end x"):
        preview(model(), [beam(0), {"start": {"x": 0, "y": 0}, "end": {"x": value, "y": 0}}], 0.3, 0.6)
    with pytest.raises(PreviewInputError, match="dx_m"):
        preview(model(), [beam(0)], 0.3, 0.6, dx_m=value)
    with pytest.raises(PreviewInputError, match="level_m"):
        dxf.preview_create_beams_impl(model(), 1, "1F", [beam(0)], value, 0.3, 0.6)


def test_a_row_without_ends_is_refused():
    with pytest.raises(PreviewInputError, match="Beam 1 .no mark.: start x"):
        preview(model(), [{"x": 0.3, "y": 0.4, "width": 0.6, "depth": 0.8}], 0.3, 0.6)


@pytest.mark.parametrize("key, value", [(k, v) for k in ("width", "depth") for v in (*BAD, 0, -0.4)]
                         + [(k, v) for k in ("x", "y", "angle") for v in BAD])
def test_an_impossible_column_is_refused(key, value):
    column = {"x": 0, "y": 0, "width": 0.4, "depth": 0.5, "angle": 0.0, "label": "C1"} | {key: value}
    with pytest.raises(PreviewInputError, match=f"Column 1 .C1.: {key}"):
        dxf.preview_create_columns_impl(model(), 1, "1F", [column], 3.0, building_material="RC")


@pytest.mark.parametrize("value", BAD)
def test_an_impossible_column_height_or_offset_is_refused(value):
    good = [{"x": -1, "y": -2, "width": 0.4, "depth": 0.5}]
    for size, more, name in ((value, {}, "height_m"), (3.0, {"dy_m": value}, "dy_m")):
        with pytest.raises(PreviewInputError, match=name):
            dxf.preview_create_columns_impl(model(), 1, "1F", good, size, building_material="RC", **more)
    assert dxf.preview_create_columns_impl(model(), 1, "1F", good, 3.0, building_material="RC")["plan_token"]


def test_beams_that_were_not_built_are_announced_first(monkeypatch):
    """The rows of not_built can be previewed as they are; one message says why they were left out and what they get."""
    d = Drawing()
    for n, text in enumerate(("B1", "B1", "G9", None)):
        d.beam(0, 5000 * n, 6000, 5000 * n + (400 if text == "B1" else 300))
        if text:
            d.text(text, (2800, 5000 * n + 450))
    d.beam(0, 20000, 6000, 20300).text("B1", (1000, 20350)).text("G9", (4000, 20350))
    out = dxf.read_dxf_beams_impl(d.stand_in(monkeypatch), "B", double_line=True, text_layer_x="T", text_layer_y="T",
                                  size_table=[{"mark": "B1", "width_m": 0.3, "height_m": 0.6}])
    rows = [r for group in out["not_built"] for r in group["rows"]]
    p = preview(model(), [beam(-5, id="B1", width=0.3, height=0.6), *rows], 0.9, 0.8)
    assert next(iter(p)) == "warning" and p["plan_token"]
    assert p["warning"] == (
        "Tell the user first: 5 of these 6 beams were not built when the drawing was read, and would be created now. "
        "width differs from the size table: 2 (B1) as 0.9 x 0.6 m, width from the batch; "
        "mark not in the size table: 1 (G9) as 0.3 x 0.8 m, height from the batch; "
        "no mark: 1 as 0.3 x 0.8 m, height from the batch; "
        "two different marks: 1 (B1/G9) as 0.3 x 0.8 m, height from the batch.")


def test_rows_with_their_own_size_say_so_and_other_beams_say_nothing():
    row = beam(0, id="B1", width=0.35, height=0.6, not_built="width differs from the size table")
    assert "1 (B1) as 0.35 x 0.6 m." in preview(model(), [row], 0.9, 0.9)["warning"]
    assert "warning" not in preview(model(), [beam(0, id="B1")], 0.9, 0.9)


HUGE = 10 ** 400  # a whole number no float can hold


@pytest.mark.parametrize("place, shift", [(1e308, 1e308), (-1e308, -1e308), (HUGE, 0.0), (0.0, HUGE), (10 ** 308, 10 ** 308)])
@pytest.mark.parametrize("axis", ["x", "y"])
@pytest.mark.parametrize("kind", ["column", "start", "end"])
def test_a_place_that_overflows_gets_no_token(kind, axis, place, shift):
    """Both numbers may be fine and only their sum is not."""
    gw = model()
    with pytest.raises(PreviewInputError, match="must be a number"):
        if kind == "column":
            row = {"x": 0.0, "y": 0.0, "width": 0.3, "depth": 0.3} | {axis: place}
            dxf.preview_create_columns_impl(gw, 1, "1F", [row], 3.0, building_material="RC", **{f"d{axis}_m": shift})
        else:
            row = beam(0, width=0.3, height=0.6)
            row[kind] = row[kind] | {axis: place}
            preview(gw, [row], **{f"d{axis}_m": shift})
    assert not gw.writes


@pytest.mark.parametrize("key", ["width", "height", "depth", "angle", "height_m", "level_m"])
def test_a_number_too_large_for_a_float_is_an_input_error(key):
    gw = model()
    with pytest.raises(PreviewInputError, match=key):
        if key in ("depth", "angle", "height_m"):
            row = {"x": 0.0, "y": 0.0, "width": 0.3, "depth": 0.3} | ({key: HUGE} if key != "height_m" else {})
            dxf.preview_create_columns_impl(gw, 1, "1F", [row], HUGE if key == "height_m" else 3.0, building_material="RC")
        elif key == "level_m":
            dxf.preview_create_beams_impl(gw, 1, "1F", [beam(0, width=0.3, height=0.6)], HUGE, building_material="RC")
        else:
            preview(gw, [beam(0, width=0.3, height=0.6) | {key: HUGE}])
    assert not gw.writes


def test_a_reference_line_that_overflows_gets_no_token(monkeypatch):
    monkeypatch.setattr(dxf, "_story_level", lambda *a: (0, 1e308, "1F"))
    with pytest.raises(PreviewInputError, match="reference line"):
        dxf.preview_create_beams_impl(model(), 1, "1F", [beam(0, width=0.3, height=0.6)], 1e308, building_material="RC")
