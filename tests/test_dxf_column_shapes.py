"""Which polylines of a DXF layer become columns. The entities are stand-ins, so this runs without ezdxf; the last test
reads a real DXF file when ezdxf is there."""

import math
from types import SimpleNamespace as NS

import pytest

from archicad_study_mcp.tools import dxf
from fake_archicad import FakeArchicad, g

RECT = [(0, 0), (600, 0), (600, 800), (0, 800)]  # mm


class LwPolyline:
    def __init__(self, points, closed=False, bulge=0.0):
        self.points, self.closed, self.bulge = points, closed, bulge
        self.dxf = NS(layer="S-COL")

    def dxftype(self):
        return "LWPOLYLINE"

    def get_points(self, fmt):
        values = {"x": lambda p: p[0], "y": lambda p: p[1], "b": lambda p: self.bulge}
        return [tuple(values[c](p) for c in fmt) for p in self.points]


class Polyline:
    def __init__(self, points, closed=False, bulge=0.0):
        self.vertices = [NS(dxf=NS(location=NS(x=x, y=y), bulge=bulge)) for x, y in points]
        self.is_closed = closed
        self.dxf = NS(layer="S-COL")

    def dxftype(self):
        return "POLYLINE"


@pytest.fixture
def read(monkeypatch):
    def run(*entities):
        doc = NS(modelspace=lambda: NS(query=lambda q: list(entities)))
        monkeypatch.setattr(dxf, "_open", lambda path: (doc, 0.001, 4))
        return dxf.read_dxf_columns_impl("plan.dxf", "S-COL")
    return run


def reasons(out):
    return {r["reason"]: r["count"] for r in out["skipped_polylines"]}


def turned(points, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(x * c - y * s, x * s + y * c) for x, y in points]


@pytest.mark.parametrize("kind", [LwPolyline, Polyline])
def test_an_open_polyline_of_four_points_is_no_column(read, kind):
    out = read(kind(RECT))
    assert out["columns"] == [] and out["skipped_entities"] == {kind([]).dxftype(): 1}
    assert reasons(out) == {"not closed": 1}


@pytest.mark.parametrize("points", [
    [(0, 0), (800, 0), (600, 500), (200, 500)],  # trapezium
    [(0, 0), (600, 0), (800, 500), (200, 500)],  # parallelogram
    [(0, 0), (600, 800), (600, 0), (0, 800)],    # crossing sides
    [(0, 0), (600, 0), (0, 0), (600, 0)],        # back and forth
], ids=["trapezium", "parallelogram", "crossing", "back-and-forth"])
@pytest.mark.parametrize("kind", [LwPolyline, Polyline])
def test_a_closed_shape_without_right_angles_is_no_column(read, kind, points):
    out = read(kind(points, closed=True))
    assert out["count"] == 0 and reasons(out) == {"corners are not right angles": 1}


@pytest.mark.parametrize("kind", [LwPolyline, Polyline])
@pytest.mark.parametrize("points, closed", [
    (RECT, True), ([*RECT, RECT[0]], False), ([*RECT, RECT[0]], True), ([*RECT, (0.2, 0.1)], False),
    ([RECT[0], *RECT, RECT[0], RECT[0]], True),
], ids=["closed", "first-point-again", "both", "almost-the-first-point", "points-given-twice"])
def test_a_rectangle_is_found_however_it_is_closed(read, kind, points, closed):
    out = read(kind(points, closed))
    assert out["columns"] == [{"x": 0.3, "y": 0.4, "width": 0.6, "depth": 0.8, "angle": 0.0, "round": False}]
    assert out["skipped_polylines"] == [] and out["skipped_entities"] == {}


def test_a_turned_rectangle_keeps_its_size_and_angle(read):
    column = read(LwPolyline(turned(RECT, 30), closed=True))["columns"][0]
    assert (column["width"], column["depth"], column["angle"]) == (0.6, 0.8, round(math.radians(30), 6))


def skewed(cos):
    """A parallelogram whose corners have this cosine."""
    return [(0, 0), (600, 0), (600 + 800 * cos, 800 * math.sqrt(1 - cos * cos)), (800 * cos, 800 * math.sqrt(1 - cos * cos))]


def test_the_right_angle_tolerance_is_the_one_of_the_method(read):
    assert read(LwPolyline(skewed(0.049), closed=True))["count"] == 1
    assert read(LwPolyline(skewed(0.051), closed=True))["count"] == 0


@pytest.mark.parametrize("extra, count", [(4.9, 1), (5.1, 0)])
def test_opposite_sides_may_differ_by_5_mm(read, extra, count):
    """The corners of a long wedge pass the angle check: 100 mm wide at one end and up to 5 mm more at the other."""
    out = read(LwPolyline([(0, 0), (3000, 0), (3000, 100 + extra), (0, 100)], closed=True))
    assert out["count"] == count
    assert reasons(out) == ({} if count else {"opposite sides differ in length": 1})


def test_other_shapes_are_counted_by_reason(read):
    out = read(LwPolyline(RECT, closed=True, bulge=0.4), Polyline(RECT, closed=True, bulge=0.4),
               LwPolyline([*RECT, (-300, 400)], closed=True), LwPolyline([(0, 0), (1, 1)]), LwPolyline(RECT))
    assert reasons(out) == {"has arc segments": 2, "not four corners": 1, "not closed": 2}
    assert out["skipped_entities"] == {"LWPOLYLINE": 4, "POLYLINE": 1} and out["count"] == 0
    assert "skipped_polylines" in out["note"]


def test_skipped_shapes_say_where_they_are(read):
    out = read(*(LwPolyline([(x + 1000 * n, y) for x, y in RECT]) for n in range(7)))
    row, = out["skipped_polylines"]
    assert row["count"] == 7 and row["at"] == [{"x": float(n), "y": 0.0} for n in range(5)]


@pytest.mark.parametrize("w, d, unusual", [(100, 3000, 0), (99, 600, 1), (600, 3001, 1), (600, 600, 0)])
def test_unusual_sizes_are_shown_and_kept(read, w, d, unusual):
    out = read(LwPolyline([(0, 0), (w, 0), (w, d), (0, d)], closed=True))
    assert out["count"] == 1 and (out["columns"][0]["width"], out["columns"][0]["depth"]) == (w / 1000, d / 1000)
    assert out.get("unusual_sizes", []) == out["columns"] * unusual
    assert out.get("unusual_size_count", 0) == unusual and ("warning" in out) is bool(unusual)


def test_only_the_rectangle_is_created_as_a_column(read):
    out = read(LwPolyline([*RECT, RECT[0]]), LwPolyline([(x + 5000, y) for x, y in RECT]),
               LwPolyline([(0, 0), (800, 0), (600, 500), (200, 500)], closed=True))
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(1)}, "name": "RC"}]}
    p = dxf.preview_create_columns_impl(m, 1, "1F", out["columns"], 3.0, building_material="RC")
    assert p["plan_total"] == 1 and p["sizes"] == [{"shape": "rectangular", "width_m": 0.6, "depth_m": 0.8,
                                                    "height_m": 3.0, "count": 1}]
    done = dxf.apply_create_columns_impl(m, 1, p["plan_token"])
    assert done["success"] and done["created"] == 1
    sent = m.writes[0]["CreateColumns"]["columnsData"]
    assert [(c["coordinates"]["x"], c["width"], c["depth"], c["circleBased"]) for c in sent] == [(0.3, 0.6, 0.8, False)]


def test_a_real_dxf_file(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    msp, on = doc.modelspace(), {"dxfattribs": {"layer": "S-COL"}}
    msp.add_lwpolyline(RECT, close=True, **on)
    msp.add_lwpolyline([(x + 2000, y) for x, y in [*RECT, RECT[0]]], **on)
    msp.add_polyline2d([(x + 4000, y) for x, y in RECT], close=True, **on)
    msp.add_lwpolyline([(x + 6000, y) for x, y in RECT], **on)
    msp.add_polyline2d([(x + 8000, y) for x, y in RECT], **on)
    msp.add_lwpolyline([(10000, 0), (10800, 0), (10600, 500), (10200, 500)], close=True, **on)
    msp.add_lwpolyline([(12000, 0, 0.5), (12600, 0, 0), (12600, 800, 0), (12000, 800, 0)], format="xyb", close=True, **on)
    msp.add_circle((14000, 0), 250, **on)
    path = str(tmp_path / "plan.dxf")
    doc.saveas(path)
    out = dxf.read_dxf_columns_impl(path, "S-COL")
    assert [(c["x"], c["round"]) for c in out["columns"]] == [(0.3, False), (2.3, False), (4.3, False), (14.0, True)]
    assert reasons(out) == {"not closed": 2, "corners are not right angles": 1, "has arc segments": 1}
