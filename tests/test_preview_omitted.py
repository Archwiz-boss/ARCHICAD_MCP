"""A preview of columns, beams or facade panels lists 60 rows; the rest must still be counted by size."""

from collections import Counter

import pytest

from archicad_study_mcp.tools import design, dxf
from fake_archicad import g
from test_undo_notes import model, wall

OMITTED_SENTENCE = "Before asking the user to confirm"


def rectangle(i, width=0.4, depth=0.6):
    return {"x": i, "y": 0, "width": width, "depth": depth}


def beam(i, **size):
    return {"start": {"x": 0, "y": i}, "end": {"x": 6, "y": i}} | size


def columns(gw, rows):
    return dxf.preview_create_columns_impl(gw, 1, "1F", rows, 3.0, building_material="RC")


def beams(gw, rows):
    return dxf.preview_create_beams_impl(gw, 1, "1F", rows, 3.0, 0.3, 0.6)


def panels(gw, n, depths=None):
    wall(gw, g(1), length=n)
    return design.preview_facade_panels_impl(gw, 1, g(1), 1, 3, depths_m=depths)


CASES = {
    "columns": lambda gw, n: columns(gw, [rectangle(i) for i in range(n)]),
    "beams": lambda gw, n: beams(gw, [beam(i) for i in range(n)]),
    "panels": panels,
}
EVERY_PREVIEW = pytest.mark.parametrize("preview", CASES.values(), ids=CASES.keys())


@EVERY_PREVIEW
@pytest.mark.parametrize("n, omitted", [(1, 0), (60, 0), (61, 1), (201, 141)])
def test_counts_and_note(preview, n, omitted):
    p = preview(model(), n)
    assert (p["plan_total"], p["plan_listed"], p["plan_omitted"]) == (n, n - omitted, omitted)
    assert len(p["plan"]) == n - omitted
    assert [size["count"] for size in p["sizes"]] == [n]
    assert (OMITTED_SENTENCE in p["note"]) is bool(omitted)
    if omitted:
        assert f"all {n} items" in p["note"] and f"{omitted} are not listed" in p["note"]


# In each of these the first 60 rows all have one size, so counting only the listed rows cannot pass.
def mixed_columns(gw):
    rows = [rectangle(i) for i in range(60)]
    rows += [rectangle(i, 0.5, 0.5) | {"round": True} for i in range(60, 67)]
    rows += [rectangle(i, 0.5, 0.5) for i in range(67, 70)]
    rows += [rectangle(i, 0.6, 0.4) for i in range(70, 72)] + [rectangle(72)]
    return columns(gw, rows)


def mixed_beams(gw):
    rows = [beam(i) for i in range(60)]
    rows += [beam(i, width=0.4, height=0.8) for i in range(60, 68)]
    rows += [beam(i, height=0.8) for i in range(68, 70)] + [beam(70)]
    return beams(gw, rows)


def mixed_panels(gw):
    return panels(gw, 71, depths=[0.05] * 60 + [0.15] * 8 + [0.25] * 3)


COLUMN = {"shape": "rectangular", "width_m": 0.4, "depth_m": 0.6, "height_m": 3.0}
BEAM = {"width_m": 0.3, "height_m": 0.6}
PANEL = {"width_m": 1, "height_m": 3, "depth_m": 0.05}

MIXED = {
    "columns": (mixed_columns, "create_columns", "CreateColumns", "columnsData", [
        COLUMN | {"count": 61},
        {"shape": "round", "diameter_m": 0.5, "height_m": 3.0, "count": 7},
        {"shape": "rectangular", "width_m": 0.5, "depth_m": 0.5, "height_m": 3.0, "count": 3},
        {"shape": "rectangular", "width_m": 0.6, "depth_m": 0.4, "height_m": 3.0, "count": 2}]),
    "beams": (mixed_beams, "create_beams", "CreateBeams", "beamsData", [
        BEAM | {"count": 61}, {"width_m": 0.4, "height_m": 0.8, "count": 8},
        {"width_m": 0.3, "height_m": 0.8, "count": 2}]),
    "panels": (mixed_panels, "facade_panels", "CreateMorphs", "morphsData", [
        PANEL | {"count": 60}, PANEL | {"depth_m": 0.15, "count": 8}, PANEL | {"depth_m": 0.25, "count": 3}]),
}

APPLY = {"create_columns": dxf.apply_create_columns_impl, "create_beams": dxf.apply_create_beams_impl,
         "facade_panels": design.apply_facade_panels_impl}

SENT_SIZE = {
    "CreateColumns": lambda d: (d["circleBased"], d["width"], d["depth"], d["height"]),
    "CreateBeams": lambda d: (d["width"], d["height"]),
    "CreateMorphs": lambda d: (d["size"]["x"], d["size"]["z"], d["size"]["y"]),
}


def size_row(command, row):
    """A row of sizes in the same form as SENT_SIZE."""
    if command == "CreateColumns":
        width = row.get("diameter_m", row.get("width_m"))
        return row["shape"] == "round", width, row.get("diameter_m", row.get("depth_m")), row["height_m"]
    if command == "CreateBeams":
        return row["width_m"], row["height_m"]
    return row["width_m"], row["height_m"], row["depth_m"]


@pytest.mark.parametrize("preview, tool, command, key, sizes", MIXED.values(), ids=MIXED.keys())
def test_sizes_cover_every_row_and_match_what_apply_writes(preview, tool, command, key, sizes):
    gw = model()
    p = preview(gw)
    assert p["plan_omitted"] > 0 and p["sizes"] == sizes
    assert sum(size["count"] for size in p["sizes"]) == p["plan_total"]
    assert APPLY[tool](gw, 1, p["plan_token"])["success"]
    sent = [d for w in gw.writes if command in w for d in w[command][key]]
    assert Counter(map(SENT_SIZE[command], sent)) == {size_row(command, row): row["count"] for row in p["sizes"]}


def test_round_column_with_two_different_sides_shows_both():
    p = columns(model(), [rectangle(0, 0.5, 0.6) | {"round": True}])
    assert p["sizes"] == [{"shape": "round", "width_m": 0.5, "depth_m": 0.6, "height_m": 3.0, "count": 1}]


def test_every_size_is_listed_when_there_are_many():
    p = beams(model(), [beam(i, width=0.2 + i / 1000, height=0.6) for i in range(150)])
    assert len(p["sizes"]) == 150 and sum(size["count"] for size in p["sizes"]) == 150
