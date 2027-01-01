"""preview / apply_height_ratio_drawings: the lines and texts against hand calculations and against the figures of
check_height_ratio, and the same write rules as the table worksheet. Method: domain/height-ratio-archicad.md."""

import math
import random
from pathlib import Path

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import height_ratio as check
from archicad_study_mcp.tools import height_ratio_core as core
from archicad_study_mcp.tools import height_ratio_drawings as tool
from archicad_study_mcp.tools import layers
from archicad_study_mcp.tools import planar as pl
from fake_archicad import FakeArchicad, g


def rect(x1, y1, x2, y2):
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


ONE = {"site": {"points": rect(0, 0, 20, 30)}, "roads": [{"name": "S", "points": rect(-10, -8, 30, 0), "legal_width": 8}],
       "parts": [{"name": "A", "points": rect(5, 4, 15, 14), "height_m": 36}],
       "volume_control": True, "method_15": "both", "ratio": 1.5, "roads_confirmed": True}
# South 15 m and west 8 m with a 4 m corner cut, a podium and a tower set back on it
TWO = ONE | {"site": {"points": [[4, 0], [30, 0], [30, 40], [0, 40], [0, 4]]},
             "roads": [{"name": "S", "points": rect(4, -15, 50, 0), "legal_width": 15},
                       {"name": "W", "points": rect(-8, 4, 0, 60), "legal_width": 8}],
             "parts": [{"name": "low", "points": rect(4, 4, 27, 36), "height_m": 15},
                       {"name": "tower", "points": rect(8, 9, 24, 32), "height_m": 50}]}


def preview(model, review=ONE, **kw):
    return tool.preview_height_ratio_drawings_impl(model, 1, "Height", "HR-01", **review, **kw)


def drawn(review=ONE, max_lines=1500, scale=200.0):
    return tool.build_drawings(None, None, review, scale, 2.5, max_lines)


def lines(d, role):
    return [((n["start"]["x"], n["start"]["y"]), (n["end"]["x"], n["end"]["y"])) for n in d["drawn"]["lines"]
            if n["role"] == role]


def in_section(d, role, road):
    """The lines of one role in one section: x from the boundary line into the site, y the height."""
    (x0, y0), = [s["boundary_at"] for s in d["drawn"]["sections"] if s["road"] == road]
    first = starts(d)
    n = first.index(starts(d, road)[0])
    part = {"drawn": {"lines": d["drawn"]["lines"][first[n]:(first + [None])[n + 1]]}}
    return [((a[0] - x0, a[1] - y0), (b[0] - x0, b[1] - y0)) for a, b in lines(part, role)]


def starts(d, road=None):
    """Where the lines of each section begin: with the ground line, the only level line through its boundary point."""
    return [next(n for n, line in enumerate(d["drawn"]["lines"]) if line["role"] == "note" and
                 abs(line["start"]["y"]) < 1e-6 and abs(line["end"]["y"]) < 1e-6 and
                 line["start"]["x"] < s["boundary_at"][0] < line["end"]["x"])
            for s in d["drawn"]["sections"] if road in (None, s["road"])]


def on_plan(d, role):
    """The lines of one role on the plan, in project coordinates."""
    px, py = d["drawn"]["plan_at"]["project"]
    plan = {"drawn": {"lines": d["drawn"]["lines"][:starts(d)[0]]}}
    return [((a[0] + px, a[1] + py), (b[0] + px, b[1] + py)) for a, b in lines(plan, role)]


def has(found, a, b, off=2e-3):
    return any(max(math.dist(a, p), math.dist(b, q)) <= off or max(math.dist(a, q), math.dist(b, p)) <= off
               for p, q in found)


def at(line, x):
    (x1, y1), (x2, y2) = line
    return y1 + (x - x1) * (y2 - y1) / (x2 - x1)


def turned(points, angle, dx, dy):
    c, s = math.cos(angle), math.sin(angle)
    return [[x * c - y * s + dx, x * s + y * c + dy] for x, y in points]


def moved(review, angle, dx, dy):
    def shape(spec):
        return spec | {"points": turned(spec["points"], angle, dx, dy)}
    return review | {"site": shape(review["site"]), "roads": [shape(r) for r in review["roads"]],
                     "parts": [shape(p) for p in review["parts"]]}


# ------------------------------------------------------------ one road by hand

def test_section_lines_by_hand():
    # Sw 8, D 4, H 36. 3.6 line: 0 at the opposite boundary (-8), 3.6 x (8 + 4) = 43.2 at the building.
    # 1.5 to the opposite boundary: 1.5 x 12 = 18. 第 14 條: 1.5 x 8 + 6 = 18, level.
    d = drawn()
    slopes = in_section(d, "slope", "S")
    steep = next(s for s in slopes if s[0] == (-8, 0) and math.isclose(at(s, 0) , 28.8, abs_tol=1e-3))
    flat = next(s for s in slopes if s[0] == (-8, 0) and s is not steep)
    level = next(s for s in slopes if s[0][1] == s[1][1])
    assert math.isclose(at(steep, 4), 43.2, abs_tol=1e-3) and math.isclose(at(flat, 4), 18, abs_tol=1e-3)
    assert level[0] == (-8, 18) and len(slopes) == 3          # an 8 m road has no 9 m strip
    building = in_section(d, "building", "S")
    assert has(building, (4, 0), (4, 36)) and has(building, (4, 36), (14, 36)) and has(building, (14, 36), (14, 0))
    assert has(in_section(d, "note", "S"), (4, 18), (4, 43.2))
    texts = [t["text"] for t in d["drawn"]["texts"]]
    for text in ("Sw 8.00", "D 4.00", "A H 36.00", "3.6 允許 43.20 差額 7.20", "第 14 條 允許 18.00 差額 -18.00",
                 "對側倍數 允許 18.00 差額 -18.00", "60.00", "80.00", "20.00"):
        assert text in texts, text
    assert any(tool.PENDING in t for t in texts) and not any("符合" in t for t in texts)


def test_plan_lines_by_hand():
    d = drawn()
    assert has(on_plan(d, "boundary"), (0, 0), (20, 0)) and has(on_plan(d, "opposite"), (0, -8), (20, -8))
    assert has(on_plan(d, "road"), (0, 0), (0, -8)) and has(on_plan(d, "building"), (5, 4), (15, 4))
    site = on_plan(d, "site")
    assert len(site) == 3 and has(site, (20, 0), (20, 30))    # the fourth edge is the boundary line
    # shadow 36 / 3.6 - 4 = 6 m onto the road; its side on the boundary line is already drawn
    assert has(on_plan(d, "shadow"), (5, -6), (15, -6)) and not has(on_plan(d, "shadow"), (5, 0), (15, 0))
    assert not on_plan(d, "zone")


def test_figures_are_those_of_the_check():
    for review in (ONE, TWO):
        d, out = drawn(review), check.check_height_ratio_impl(None, None, **review)
        assert d["result"] == out
        texts = [t["text"] for t in d["drawn"]["texts"]]
        for row in out["art164"]["shadow"]:
            area = sum(abs(pl.ring_area(p["outline"])) - sum(abs(pl.ring_area(h)) for h in p["holes"])
                       for p in row["polygons"])
            assert math.isclose(area, row["As"], abs_tol=0.01)
            assert all(f"{row[k]:.2f}" in texts for k in ("As", "limit", "margin", "L", "Sw"))
        for point in d["points"]:
            for rule in point["rules"]:
                worst = min(r[rule]["margin"] for p in out["parts"] for piece in p["pieces"]
                            if piece["road"] == point["road"] for r in piece["points"])
                assert abs(point["row"][rule]["margin"] - worst) <= 1e-3


# ------------------------------------------------------------ two roads, corner cut, tower

def test_two_roads_corner_cut_and_set_back_tower():
    d = drawn(TWO)
    # both boundary lines run on to the corner (0, 0); the corner cut stays a site edge
    assert has(on_plan(d, "boundary"), (0, 0), (30, 0)) and has(on_plan(d, "boundary"), (0, 40), (0, 0))
    assert has(on_plan(d, "site"), (0, 4), (4, 0))
    # S governs 30 m deep; W its 10 - 4 = 6 m strip beyond
    zone = on_plan(d, "zone")
    assert len(zone) == 2 and has(zone, (0, 30), (6, 30)) and has(zone, (6, 30), (6, 40))
    south, west = in_section(d, "building", "S"), in_section(d, "building", "W")
    assert has(south, (4, 0), (4, 15)) and has(south, (9, 15), (9, 50)) and has(south, (32, 50), (32, 15))
    assert has(west, (4, 0), (4, 15)) and has(west, (8, 15), (8, 50))
    # the slope of W ends where its land ends, 6 m in: 3.6 x (8 + 6) = 50.4
    assert any(math.dist(b, (6, 50.4)) < 2e-3 for _, b in in_section(d, "slope", "W"))
    assert has(in_section(d, "zone", "W"), (6, 0), (6, 1.15 * 50))
    assert [s["road"] for s in d["drawn"]["sections"]] == ["S", "W"]


@pytest.mark.parametrize("angle, dx, dy", [(0.0, 250000.0, 2650000.0), (0.6, 0.0, 0.0), (2.4, 301234.5, 2712345.6)])
def test_turned_and_far_from_the_origin(angle, dx, dy):
    here, there = drawn(TWO), drawn(moved(TWO, angle, dx, dy))
    for road in ("S", "W"):
        for role in ("slope", "building", "boundary", "opposite", "zone"):
            a, b = in_section(here, role, road), in_section(there, role, road)
            assert len(a) == len(b) and all(has(b, *line, off=0.01) for line in a), (road, role)
    (a, b), = [turned(line, angle, dx, dy) for line in [[(0, 0), (30, 0)]]]
    assert has(on_plan(there, "boundary"), a, b)
    for one, other in zip(here["result"]["art164"]["shadow"], there["result"]["art164"]["shadow"]):
        assert math.isclose(one["As"], other["As"], abs_tol=0.01)


def test_nine_metre_strip_is_drawn_for_a_road_under_7_m():
    # W 6: within 3.5 m of the centre line = 0.5 m from the boundary
    review = ONE | {"roads": [{"name": "S", "points": rect(-10, -6, 30, 0), "legal_width": 6}],
                    "parts": [{"name": "A", "points": rect(5, 0.2, 15, 10), "height_m": 12}]}
    d = drawn(review)
    slopes = in_section(d, "slope", "S")
    assert has(slopes, (-3, 9), (0.5, 9)) and has(slopes, (0.5, 9), (0.5, 0))
    assert any(t["text"] == "9 m 限制（路心 3.5 m 內）建築 12.00" for t in d["drawn"]["texts"])
    assert not any("9 m" in t["text"] for t in drawn(review | {"method_15": "opposite_ratio"})["drawn"]["texts"])


def test_width_from_the_fill_is_marked_and_its_far_side_is_the_opposite_line():
    d = drawn(ONE | {"roads": [{"name": "S", "points": [[-10, 0], [-10, -8], [30, -12], [30, 0]], "width_basis": "least"}]})
    assert has(on_plan(d, "opposite"), (-10, -8), (30, -12)) or any(
        math.isclose(at(line, 10), -10, abs_tol=0.01) for line in on_plan(d, "opposite"))
    assert any("圖形估算" in t["text"] for t in d["drawn"]["texts"])


def test_a_rule_that_is_worst_elsewhere_is_named_on_the_section():
    # the far side comes nearer to the east: the ratio rule is worst there, 第 164 條 at the lowest D
    roads = [{"name": "S", "frontage": [[0, 0], [20, 0]], "opposite": [[0, -12], [20, -8]], "width_basis": "least"}]
    parts = [{"name": "A", "points": [[2, 3], [18, 3.5], [18, 12], [2, 12]], "height_m": 20}]
    d = drawn(ONE | {"roads": roads, "parts": parts, "method_15": "opposite_ratio"})
    assert [p["rules"] for p in d["points"]] == [["art164"], ["opposite_ratio"]]
    assert any(t["text"].startswith("對側倍數最不利在 P2") for t in d["drawn"]["texts"])


def test_road_without_a_building_part_has_no_section():
    d = drawn(TWO | {"parts": [{"name": "A", "points": rect(10, 5, 20, 15), "height_m": 20}]})
    assert [s["road"] for s in d["drawn"]["sections"]] == ["S"]
    assert any("W：範圍內沒有建築量體" in t["text"] for t in d["drawn"]["texts"])


def test_curved_outlines_are_simplified_but_areas_are_not():
    arc = [[20 + 15 * math.cos(t / 200 * math.pi), 20 + 15 * math.sin(t / 200 * math.pi)] for t in range(400)]
    review = ONE | {"site": {"points": rect(0, 0, 40, 60)}, "roads": [{"name": "S", "points": rect(-10, -8, 50, 0),
                                                                     "legal_width": 8}],
                    "parts": [{"name": "A", "points": arc, "height_m": 40}]}
    full, less = drawn(review, max_lines=5000), drawn(review, max_lines=250)
    assert full["drawn"]["simplified"] is None and len(full["drawn"]["lines"]) > 400
    assert len(less["drawn"]["lines"]) <= 250 and less["drawn"]["simplified"]["tolerance_m"] >= 0.005
    assert less["result"] == full["result"]
    assert any("弧線的線條有簡化" in t["text"] for t in less["drawn"]["texts"])
    with pytest.raises(core.HeightRatioError, match="max_lines"):
        drawn(review, max_lines=20)


def test_texts_do_not_lie_on_each_other():
    d = drawn(TWO)
    boxes = [tool._box(t["text"], t["x"], t["y"], t["anchor"], 0.5) for t in d["drawn"]["texts"]]
    hit = [(a, b) for n, a in enumerate(boxes) for b in boxes[n + 1:]
           if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
    assert not hit


# ------------------------------------------------------------ questions first, then the write rules

def test_whatever_the_check_asks_comes_back_as_it_is(monkeypatch):
    asked = {"status": "needs_input", "checked": True, "questions": ["Which width?"], "roads": []}
    monkeypatch.setattr(check, "check_height_ratio_impl", lambda *a, **k: dict(asked))
    p = preview(FakeArchicad())
    assert {k: p[k] for k in asked} == asked and p["plan_token"] is None

@pytest.mark.parametrize("change, status", [({"roads_confirmed": False}, "confirm_roads"),
                                            ({"volume_control": None}, "needs_input"), ({"ratio": None}, "needs_input"),
                                            ({"parts": []}, "checked")])
def test_no_token_while_something_is_open(change, status):
    model, review = FakeArchicad(), ONE | change
    p = preview(model, review)
    assert p["status"] == status and p["plan_token"] is None and model.writes == []
    assert p["questions" if status != "checked" else "nothing_to_check"] == \
        check.check_height_ratio_impl(None, None, **review)["questions" if status != "checked" else "nothing_to_check"]


def test_a_road_of_uneven_width_is_asked_about_before_it_is_drawn():
    # 8 m wide at x = -10 and 12 m at x = 30: along the site (0 to 20) 9 m at least, 10 m on average
    road = {"name": "S", "points": [[-10, 0], [-10, -8], [30, -12], [30, 0]]}
    model, review = FakeArchicad(), ONE | {"roads": [road]}
    asked = check.check_height_ratio_impl(None, None, **review)
    assert asked["status"] == "needs_input" and asked["questions"]
    p = preview(model, review)
    assert {k: p[k] for k in asked} == asked and p["plan_token"] is None and model.writes == []
    for basis, width in (("least", 9.0), ("mean", 10.0)):
        p = preview(model, review | {"roads": [road | {"width_basis": basis}]})
        assert p["plan_token"] and p["review"]["roads"][0]["width"] == width
        assert f"Sw {width:.2f}（圖形估算）" in p["texts_on_drawing"]         # the section
        assert f"S Sw {width:.2f}（圖形估算）" in p["texts_on_drawing"]       # the plan


def test_a_refused_check_gives_no_preview():
    with pytest.raises(core.HeightRatioError, match="height"):
        preview(FakeArchicad(), ONE | {"parts": [{"name": "A", "points": rect(5, 4, 15, 14), "height_m": -1}]})


def test_apply_draws_exactly_the_preview_once():
    model = FakeArchicad()
    p = preview(model)
    assert model.writes == [] and not getattr(model, "dbs", [])
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert out["success"] and out["misplaced_lines"] == [] and out["misplaced_texts"] == []
    assert (out["lines_created"], out["texts_created"]) == (p["lines"], p["texts"])
    assert out["fills_created"] == p["fills"] == 1 and out["misplaced_fills"] == []
    assert "Undo (Ctrl+Z) 3 times" in out["note"] and "the fills, the lines and the texts" in out["note"]
    sent = next(w["CreateLineElements"] for w in model.writes if "CreateLineElements" in w)
    assert sent["databaseId"]["guid"] == out["worksheet_database"]
    assert all(set(line) == {"begCoordinate", "endCoordinate"} for line in sent["linesData"])
    written = len(model.writes)
    with pytest.raises(ArchicadDataError, match="plan_token"):
        tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert len(model.writes) == written
    assert preview(model)["name_conflicts"]


def test_another_project_or_a_changed_element_is_refused(monkeypatch):
    model = FakeArchicad()
    model.add_element(g(1), "Hatch", details={"coordinates": [{"x": x, "y": y} for x, y in rect(5, 4, 15, 14)]})
    review = ONE | {"parts": [{"name": "A", "guid": g(1), "height_m": 36}]}
    token = preview(model, review)["plan_token"]
    model.elements[g(1)]["details"]["coordinates"][0]["y"] = 3
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        tool.apply_height_ratio_drawings_impl(model, 1, token)
    token, tapir = preview(model, review)["plan_token"], model.tapir

    def other(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        return reply | {"projectLocation": "C:/other.pln"} if command == "GetProjectInfo" else reply
    monkeypatch.setattr(model, "tapir", other)
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        tool.apply_height_ratio_drawings_impl(model, 1, token)
    assert model.writes == []


def test_refused_lines_are_reported(monkeypatch):
    model = FakeArchicad()
    p, tapir = preview(model), model.tapir

    def partly(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        if command == "CreateLineElements":
            reply["elements"][0] = {"error": {"code": -1, "message": "refused"}}
        return reply
    monkeypatch.setattr(model, "tapir", partly)
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert not out["success"] and out["lines_created"] == p["lines"] - 1 and out["errors"]


def test_lines_and_texts_that_read_back_differently_are_reported(monkeypatch):
    model = FakeArchicad()
    p, tapir = preview(model, pens={"slope": 3}), model.tapir

    def changed(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        for row in reply.get("detailsOfElements", []) if command == "GetDetailsOfElements" else []:
            d = row["details"]
            if "begCoordinate" in d and d.get("linePenIndex") == 3:
                d["linePenIndex"] = 1
            if d.get("text") == "D 4.00":
                d["text"] = "D"
        return reply
    monkeypatch.setattr(model, "tapir", changed)
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert not out["success"] and [m["differs"] for m in out["misplaced_lines"]] == [["linePenIndex"]] * 3
    assert [m["differs"] for m in out["misplaced_texts"]] == [["text"]]


def test_read_back_works_while_the_worksheet_is_not_in_front():
    model = FakeArchicad()
    model.header_only_elsewhere = True                        # before Archicad 29
    assert tool.apply_height_ratio_drawings_impl(model, 1, preview(model)["plan_token"])["success"]


def test_pens_and_line_types_per_role():
    model = FakeArchicad()
    model.attributes = {"Line": [{"attributeId": {"guid": g(800)}, "index": 2, "name": "Dashed"}]}
    p = preview(model, TWO, pens={"site": 4}, line_types={"zone": "Dashed"})
    assert tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])["success"]
    sent = next(w["CreateLineElements"]["linesData"] for w in model.writes if "CreateLineElements" in w)
    assert sum(line.get("linePenIndex") == 4 for line in sent) == p["lines_by_role"]["site"]
    assert sum(line.get("lineTypeId") == {"guid": g(800)} for line in sent) == p["lines_by_role"]["zone"] + p["lines_by_role"]["road"]
    for bad in ({"pens": {"sky": 1}}, {"pens": {"site": 0}}, {"line_types": {"zone": "Wavy"}},
                {"shadow_fill": "Wavy"}):
        with pytest.raises(ValueError if "pens" in bad else ArchicadDataError):
            preview(model, **bad)


# ------------------------------------------------------------ the shadow as fills

PENS = {1: ((0, 0, 0), 0.13), 2: ((0, 0, 0), 0.35), 3: ((1, 0, 0), 0.25), 4: ((1, 0, 0), 0.18), 5: ((0, 0, 1), 0.13),
        6: ((0.5, 0.5, 0.5), 0.13), 7: ((1, 1, 1), 0.13), 8: ((0, 1, 0), 0.13)}


def named(kind, *names):
    return [{"attributeId": {"guid": g((800 if kind == "Line" else 900) + n)}, "index": n + 1, "name": name}
            for n, name in enumerate(names)]


def project(lines=("實線", "虛線", "二點鏈線", "一點鏈線"), fills=("實心填充", "45° 斜線"), pens=PENS):
    model = FakeArchicad()
    model.attributes, model.pens = {"Line": named("Line", *lines), "Fill": named("Fill", *fills)}, pens
    return model


def island(model):
    """A road fill 8 m wide with a traffic island of 2 x 1 m where the shadow falls, and a part on each side of a gap."""
    def ring(*box):
        return [{"x": float(x), "y": float(y)} for x, y in rect(*box)]
    model.add_element(g(7), "Hatch", details={"coordinates": ring(-10, -8, 30, 0),
                                              "holes": [{"polygonOutline": ring(4, -3, 6, -2)}]})
    return ONE | {"roads": [{"name": "S", "guid": g(7), "width_basis": "whole_mean"}],
                  "parts": [{"name": "A", "points": rect(2, 4, 8, 14), "height_m": 36},
                            {"name": "B", "points": rect(12, 4, 18, 14), "height_m": 36}]}


def sent_fills(model):
    return next(w["CreateHatches"]["hatchesData"] for w in model.writes if "CreateHatches" in w)


def test_one_fill_per_piece_of_shadow_with_its_hole():
    # shadow 36 / 3.6 - 4 = 6 m deep: 6 x 6 - 2 x 1 = 34 in front of A, 6 x 6 = 36 in front of B
    model = project()
    p = preview(model, island(model))
    assert p["shadow_fills"] == [{"road": "S", "fills": 2, "holes": 1, "area": 70.0, "As": 70.0}]
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert out["success"] and out["fills_created"] == 2
    sent = next(w["CreateHatches"] for w in model.writes if "CreateHatches" in w)
    assert sent["databaseId"]["guid"] == out["worksheet_database"]
    fills = sent_fills(model)
    assert sorted(round(tool.fill_area({"coordinates": f["coordinates"], "holes": [h["polygonOutline"] for h in f["holes"]]}),
                        3) for f in fills) == [34, 36]
    assert all(f["fillId"] == {"guid": g(901)} and f["fillPenIndex"] == 6 and f["contourPenIndex"] == 0
               and f["fillBackgroundPenIndex"] == 0 for f in fills)
    assert p["shadow_fill_style"] == {"fill": "45° 斜線", "pen": 6, "background": "transparent"}


@pytest.mark.parametrize("review", [ONE, TWO, moved(TWO, 2.4, 301234.5, 2712345.6)])
def test_the_fills_have_the_area_of_the_check(review):
    for row in preview(FakeArchicad(), review)["shadow_fills"]:
        assert row["fills"] and math.isclose(row["area"], row["As"], abs_tol=0.011)


def test_a_simplified_drawing_keeps_the_area_of_the_fills():
    # a round building: its shadow has a curved edge, drawn with fewer lines but filled as calculated
    arc = [[20 + 15 * math.cos(t / 200 * math.pi), 20 + 15 * math.sin(t / 200 * math.pi)] for t in range(400)]
    p = preview(FakeArchicad(), ONE | {"site": {"points": rect(0, 0, 40, 60)}, "parts": [
        {"name": "A", "points": arc, "height_m": 40}], "roads": [
        {"name": "S", "points": rect(-10, -8, 50, 0), "legal_width": 8}]}, max_lines=250)
    row, = p["shadow_fills"]
    assert p["simplified"] and p["lines"] <= 250 and math.isclose(row["area"], row["As"], abs_tol=0.011)
    assert any("弧線的線條有簡化" in t for t in p["texts_on_drawing"])


def test_refused_fills_are_reported(monkeypatch):
    model = project()
    p, tapir = preview(model, island(model)), model.tapir

    def partly(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        if command == "CreateHatches":
            reply["elements"][0] = {"error": {"code": -1, "message": "bad polygon"}}
        return reply
    monkeypatch.setattr(model, "tapir", partly)
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert not out["success"] and out["fills_created"] == 1 and "bad polygon" in out["errors"][0]
    assert out["lines_created"] == p["lines"] and "3 times" in out["note"]


def test_fills_all_refused_are_no_undo_step(monkeypatch):
    model = project()
    p, tapir = preview(model), model.tapir
    monkeypatch.setattr(model, "tapir", lambda port, command, parameters=None: {"elements": [
        {"error": {"code": -1, "message": "no"}}]} if command == "CreateHatches" else tapir(port, command, parameters))
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert not out["success"] and "2 times" in out["note"] and "refused all of the fills" in out["note"]


@pytest.mark.parametrize("change, differs", [
    (lambda d: d["coordinates"][1].update(x=99.0), ["coordinates"]), (lambda d: d.update(holes=[]), ["holes"]),
    (lambda d: d["holes"].append(d["holes"][0]), ["holes"]), (lambda d: d.update(fillPenIndex=1), ["fillPenIndex"]),
    (lambda d: d.update(fillId={"guid": g(900)}), ["fillId"]), (lambda d: d.pop("coordinates"), ["coordinates"]),
    (lambda d: d["coordinates"].reverse(), None)])             # the same outline the other way round is no difference
def test_a_fill_that_reads_back_differently_is_reported(monkeypatch, change, differs):
    model = project()
    p, tapir = preview(model, island(model)), model.tapir

    def changed(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        for row in reply.get("detailsOfElements", []) if command == "GetDetailsOfElements" else []:
            if row["details"].get("contourPenIndex") == 0 and row["details"]["holes"]:
                change(row["details"])
        return reply
    monkeypatch.setattr(model, "tapir", changed)
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert [m["differs"] for m in out["misplaced_fills"]] == ([differs] if differs else [])
    assert out["success"] is (differs is None)


def test_a_fill_that_is_not_in_the_worksheet_is_reported(monkeypatch):
    model = project()
    p, tapir = preview(model), model.tapir

    def elsewhere(port, command, parameters=None):
        reply = tapir(port, command, parameters)
        if command == "CreateHatches":
            model.elements[reply["elements"][0]["elementId"]["guid"]]["database"] = None
        return reply
    monkeypatch.setattr(model, "tapir", elsewhere)
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert not out["success"] and out["not_in_worksheet"] == {"Hatch": 1} and out["misplaced_fills"] == []


# ------------------------------------------------------------ how the lines look

def test_lines_look_as_decided():
    p = preview(project(), TWO)
    look = {role: (s["pen"], s["line_type"]) for role, s in p["styles"].items()}
    assert look == {"boundary": (3, "一點鏈線"), "opposite": (3, "一點鏈線"), "zone": (5, "虛線"), "road": (6, "虛線"),
                    "site": (2, "實線"), "building": (2, "實線"), "shadow": (6, "實線"), "slope": (4, "實線"),
                    "note": (1, "實線")}
    assert p["style_notes"] == [] and p["styles"]["boundary"]["pen_color"] == "#ff0000"


@pytest.mark.parametrize("names, found", [
    (("Solid Line", "Dashed", "Dotted & Dashed"), ("Solid Line", "Dashed", "Dotted & Dashed")),
    (("Solid", "Long Dashed", "Dense Dashed 2", "Center Line"), ("Solid", "Long Dashed", "Center Line")),
    (("Wavy", "Dash Double Dot"), (None, None, None)), ((), (None, None, None))])
def test_line_types_are_found_by_name_only(names, found):
    model = project(lines=names, fills=("Solid Fill", "Brick 45°"))
    p = preview(model, TWO)
    assert tuple(p["styles"][role]["line_type"] for role in ("site", "zone", "boundary")) == found
    notes = "".join(p["style_notes"])
    assert ("找不到線型" in notes and "境界線（紅色一點鏈線）" in notes) is (None in found)
    assert "找不到 45 度斜線的填充樣式" in notes and p["shadow_fill_style"]["fill"] is None
    assert tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])["success"]
    sent = next(w["CreateLineElements"]["linesData"] for w in model.writes if "CreateLineElements" in w)
    assert any("lineTypeId" in line for line in sent) is (found != (None, None, None))
    assert all("fillId" not in f for f in sent_fills(model))


def test_pens_that_cannot_be_read_are_left_to_the_user():
    model = project(pens=None)
    p = preview(model)
    assert all(s["pen"] is None for s in p["styles"].values())
    assert "顏色要自己指定" in p["style_notes"][0] and "境界線" in p["style_notes"][0]
    out = tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])
    assert out["success"] and any("筆號" in x for x in out["read_back"]["not_compared"])
    sent = next(w["CreateLineElements"]["linesData"] for w in model.writes if "CreateLineElements" in w)
    assert not any("linePenIndex" in line for line in sent) and "fillPenIndex" not in sent_fills(model)[0]


def test_pens_of_the_current_table_are_read_before_archicad_27(monkeypatch):
    model, rows = project(), project()._t_GetPens({})["pens"]
    model.failing.add("GetPens")
    monkeypatch.setattr(model, "_t_GetCurrentPenTable", lambda p: {"attributeId": {"guid": g(5)}}, raising=False)
    monkeypatch.setattr(model, "_t_GetPenTables", lambda p: {"penTables": [{"pens": rows}]} if p == {
        "attributeIds": [{"attributeId": {"guid": g(5)}}]} else {}, raising=False)
    assert preview(model)["styles"]["boundary"]["pen"] == 3


def test_a_pen_set_without_the_colour_says_so():
    p = preview(project(pens={1: ((0, 0, 0), 0.13), 2: ((0, 0, 0), 0.25)}))
    assert p["styles"]["boundary"]["pen"] == 2 and p["styles"]["site"]["pen"] == 2
    assert "沒有接近的顏色" in p["style_notes"][0] and "境界線" in p["style_notes"][0] and "基地外框" not in p["style_notes"][0]


def test_what_the_user_gives_wins():
    model = project()
    p = preview(model, pens={"boundary": 8, "shadow": 5}, line_types={"boundary": "二點鏈線"}, shadow_fill="實心填充")
    assert (p["styles"]["boundary"]["pen"], p["styles"]["boundary"]["line_type"]) == (8, "二點鏈線")
    assert p["styles"]["opposite"]["pen"] == 3 and p["shadow_fill_style"]["fill"] == "實心填充"
    assert tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])["success"]
    assert (sent_fills(model)[0]["fillPenIndex"], sent_fills(model)[0]["fillId"]) == (5, {"guid": g(900)})


def test_other_pens_after_the_preview_are_refused():
    model = project()
    token = preview(model)["plan_token"]
    model.pens = {1: ((1, 0, 0), 0.13)}
    with pytest.raises(ArchicadDataError, match="(?i)preview again"):
        tool.apply_height_ratio_drawings_impl(model, 1, token)
    assert model.writes == []


# ------------------------------------------------------------ found by the independent review

def table(model):
    p = layers.preview_table_worksheet_impl(model, 1, "Height", "HR-01", [["A"]], [1], 1)
    return lambda: layers.apply_table_worksheet_impl(model, 1, p["plan_token"])


def sheet(model):
    p = preview(model)
    return lambda: tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])


def answering(monkeypatch, model, command, change):
    """The model, whose answer to one command is changed."""
    tapir = model.tapir

    def changed(port, name, parameters=None):
        reply = tapir(port, name, parameters)
        return change(reply) or reply if name == command else reply
    monkeypatch.setattr(model, "tapir", changed)


@pytest.mark.parametrize("make", [sheet, table])
def test_a_worksheet_that_was_there_before_is_never_drawn_into(monkeypatch, make):
    model = project()
    model.dbs = [{"type": "Worksheet", "databaseId": {"guid": g(777)}, "name": "Old", "referenceId": "OLD"}]
    apply = make(model)
    answering(monkeypatch, model, "CreateWorksheets", lambda reply: {"databases": [{"databaseId": {"guid": g(777).lower()}}]})
    with pytest.raises(ArchicadDataError, match="'Old'.*[Nn]othing was drawn"):
        apply()
    assert model.writes == []


@pytest.mark.parametrize("make", [sheet, table])
@pytest.mark.parametrize("command, count, kind", [("CreateLineElements", "lines_created", "Line"),
                                                  ("CreateTexts", "texts_created", "Text"),
                                                  ("CreateHatches", "fills_created", "Hatch")])
def test_an_answer_without_a_guid_is_not_counted_as_created(monkeypatch, make, command, count, kind):
    if make is table and kind == "Hatch":
        pytest.skip("a table has no fills")
    model = project()
    apply = make(model)
    sent = []
    answering(monkeypatch, model, command, lambda reply: sent.append(len(reply["elements"])) or reply["elements"].__setitem__(0, {}))
    out = apply()
    assert not out["success"] and out[count] == sent[0] - 1 and out["unconfirmed"] == {kind: 1}
    assert any("not confirmed" in w for w in out["warnings"])


@pytest.mark.parametrize("make", [sheet, table])
@pytest.mark.parametrize("command, kind", [("CreateLineElements", "Line"), ("CreateTexts", "Text"), ("CreateHatches", "Hatch")])
def test_an_element_outside_the_worksheet_is_reported(monkeypatch, make, command, kind):
    if make is table and kind == "Hatch":
        pytest.skip("a table has no fills")
    model = project()
    apply = make(model)
    answering(monkeypatch, model, command, lambda reply: model.elements[reply["elements"][0]["elementId"]["guid"]].update(
        database=g(777)))
    out = apply()
    assert not out["success"] and out["not_in_worksheet"] == {kind: 1} and out["unconfirmed"] == {}
    assert any("not in the new worksheet" in w for w in out["warnings"])


@pytest.mark.parametrize("make", [sheet, table])
def test_a_switch_of_project_after_the_worksheet_names_the_empty_worksheet(monkeypatch, make):
    model = project()
    apply = make(model)
    answering(monkeypatch, model, "CreateWorksheets", lambda reply: setattr(model, "project_location", "C:/other.pln"))
    with pytest.raises(ArchicadDataError, match="empty worksheet 'Height'.*delete it by hand"):
        apply()
    assert model.writes == []


def test_the_road_is_drawn_as_the_shadow_counts_on_it():
    # the fill begins 0.2 m off the site; the check closes that sliver, so the drawing does too
    d = drawn(ONE | {"roads": [{"name": "S", "points": rect(-10, -8, 30, -0.2)}]})
    road = on_plan(d, "road")
    assert not any(abs(a[1] + 0.2) < 0.01 and abs(b[1] + 0.2) < 0.01 for a, b in road)
    assert has(road, (-10, 0), (-10, -8)) and has(road, (30, 0), (30, -8))
    assert d["result"]["art164"]["shadow"][0]["As"] == 60


def test_the_opposite_line_is_where_the_section_meets_it():
    # the far side runs from (-10, -6) to (30, -10): 7.5 m away at x = 5, while the least width along the site is 7
    d = drawn(ONE | {"roads": [{"name": "S", "points": [[-10, -6], [30, -10], [30, 0], [-10, 0]], "width_basis": "least"}]})
    x = d["points"][0]["row"]["point"][0] - d["result"]["roads"][0]["lines"][0][0][0]
    real = -(7 + x / 10)
    (a, _), = in_section(d, "opposite", "S")
    assert math.isclose(a[0], real, abs_tol=2e-3) and abs(real + 7) > 0.1
    slopes = in_section(d, "slope", "S")
    assert any(math.dist(s[0], (-7, 0)) < 2e-3 and math.isclose(at(s, 4), 3.6 * 11, abs_tol=1e-2) for s in slopes)
    texts = [t["text"] for t in d["drawn"]["texts"]]
    assert "採用 Sw 起點 7.00" in texts and f"對側境界線 {-real:.2f}" in texts


def test_a_start_moved_by_extra_width_is_named():
    d = drawn(ONE | {"roads": [ONE["roads"][0] | {"extra_width": 20}]})
    texts = [t["text"] for t in d["drawn"]["texts"]]
    assert "1.5:1 起點 28.00（含加寬 20.00）" in texts and not any("採用 Sw 起點" in t for t in texts)
    assert any(math.dist(s[0], (-28, 0)) < 2e-3 for s in in_section(d, "slope", "S"))
    assert not any("起點" in t["text"] for t in drawn()["drawn"]["texts"])


def test_the_building_is_cut_exactly_where_the_plan_shows():
    thin = ONE | {"parts": [{"name": "A", "points": [[5, 4], [5.004, 14], [4.996, 14]], "height_m": 36}]}
    walls = in_section(drawn(thin), "building", "S")
    assert len(walls) == 3 and has(walls, (4, 0), (4, 36)) and has(walls, (4, 36), (14, 36)) and has(walls, (14, 36), (14, 0))
    # a building that the line only touches at a corner: one line there, and the drawing says what it is
    tip = ONE | {"parts": [{"name": "A", "points": [[5, 4], [14, 5], [15, 10]], "height_m": 36}]}
    d = drawn(tip)
    assert d["points"][0]["row"]["point"] == [5, 4]
    assert has(in_section(d, "building", "S"), (4, 0), (4, 36)) and len(in_section(d, "building", "S")) == 1
    assert any("剖線只碰到角點" in t["text"] for t in d["drawn"]["texts"])


def test_article_164_is_marked_for_reference_outside_volume_control():
    texts = [t["text"] for t in drawn(ONE | {"volume_control": False})["drawn"]["texts"]]
    assert "陰影 As（供參考）" in texts and "P1 3.6 允許 43.20（供參考）" in texts
    assert any(t.startswith("第 164 條") and "供參考" in t for t in texts)
    assert not any("164" in t or "As（" in t for t in [t["text"] for t in drawn()["drawn"]["texts"]])


@pytest.mark.parametrize("most", [1500, 150, 100])
def test_simplifying_leaves_square_corners_alone(most):
    outline = [[10 + 4 * math.cos(n * math.tau / 160), 9 + 4 * math.sin(n * math.tau / 160)] for n in range(160)]
    review = ONE | {"parts": [{"name": "A", "points": outline, "holes": [rect(9.8, 8.8, 10.2, 9.2)], "height_m": 36}]}
    d = drawn(review, max_lines=most)
    walls = on_plan(d, "building")
    for a, b in (((9.8, 8.8), (10.2, 8.8)), ((10.2, 8.8), (10.2, 9.2)), ((10.2, 9.2), (9.8, 9.2)), ((9.8, 9.2), (9.8, 8.8))):
        assert has(walls, a, b)
    assert bool(d["drawn"]["simplified"]) is (most < 1500)
    with pytest.raises(core.HeightRatioError, match="Corners are never left out"):
        drawn(review, max_lines=80)                            # before, the hole became one line


def test_what_still_has_too_many_lines_is_refused_with_their_number():
    # a saw-tooth outline is no curve: nothing of it may be left out
    teeth = [p for n in range(40) for p in ([2 + n * 0.4, 4.0], [2.2 + n * 0.4, 4.3])]
    review = ONE | {"parts": [{"name": "A", "points": teeth + [[18, 4], [18, 14], [2, 14]], "height_m": 36}]}
    full = len(drawn(review)["drawn"]["lines"])
    with pytest.raises(core.HeightRatioError, match=f"needs {full} lines"):
        drawn(review, max_lines=full - 1)
    assert tool.TOLERANCES[-1] <= 0.05


def test_the_live_case_reads_the_worksheet_while_another_window_is_in_front(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from live_tests.reader import Reader
    from live_tests.writes import HEIGHT, prepare_height_drawings
    model = project()
    model.header_only_elsewhere, model.port = True, 1
    plan = prepare_height_drawings(Reader(model))
    assert plan.state()["worksheets"] == 0
    p = tool.preview_height_ratio_drawings_impl(model, 1, **HEIGHT)
    assert tool.apply_height_ratio_drawings_impl(model, 1, p["plan_token"])["success"]
    assert plan.state() | {"texts": None} == {"worksheets": 1, "slope": 1, "walls": 2, "margin": 1, "fills": [60.0],
                                              "texts": None}


def test_the_drawing_measures_no_road_of_its_own(monkeypatch):
    # one calculation: the drawing takes the geometry of the check instead of working it out again from its answer
    calls = {"survey_roads": 0, "road_region": []}
    survey, region = core.survey_roads, core.road_region
    monkeypatch.setattr(core, "survey_roads", lambda *a, **k: calls.__setitem__("survey_roads", calls["survey_roads"] + 1) or survey(*a, **k))
    monkeypatch.setattr(core, "road_region", lambda road, *a, **k: calls["road_region"].append(road.name) or region(road, *a, **k))
    drawn(TWO)
    assert calls == {"survey_roads": 1, "road_region": ["S", "W"]}


def test_a_road_at_the_edge_of_the_tolerance_is_drawn_when_it_was_checked():
    road = {"name": "S", "points": rect(-10, -8, 30, -0.29999), "width_basis": "least"}
    case = moved(ONE | {"roads": [road]}, 0.1, 300000, 2600000)
    assert check.check_height_ratio_impl(None, None, **case)["art164"]["shadow"][0]["As"] == 60
    d = drawn(case)
    assert math.isclose(sum(map(tool.fill_area, d["drawn"]["fills"])), 60, abs_tol=1e-3)


@pytest.mark.parametrize("angle, dx, dy", [(0, 0, 0), (0.7, 300000, 2600000)])
def test_the_fill_of_a_long_building_has_the_area_of_the_check(angle, dx, dy):
    # 1000 x (36 / 3.6 - 4.000043) = 5999.957
    case = moved(ONE | {"site": {"points": rect(0, 0, 1200, 30)},
                        "roads": [{"name": "S", "points": rect(-10, -8, 1210, 0), "legal_width": 8}],
                        "parts": [{"name": "A", "points": rect(100, 4.000043, 1100, 14), "height_m": 36}]}, angle, dx, dy)
    d = drawn(case)
    assert math.isclose(sum(map(tool.fill_area, d["drawn"]["fills"])), 5999.957, abs_tol=0.005)
    assert math.isclose(d["result"]["art164"]["shadow"][0]["As"], 5999.957, abs_tol=0.005)


def beside(*points, height=25, **more):
    return ONE | {"parts": [ONE["parts"][0], {"name": "B", "points": [*points], "height_m": height}]} | more


@pytest.mark.parametrize("angle, dx, dy", [(0, 0, 0), (0.7, 300000, 2600000), (2.3, -5000, 40)])
@pytest.mark.parametrize("east, cut", [(4.9995, False), (4.99999, False), (5, False), (5.00001, True), (5.0005, True)])
def test_only_what_the_section_meets_is_drawn(east, cut, angle, dx, dy):
    # the section runs along x = 5, the west wall of A, which has the worst point; B ends short of it, on it or past it
    d = drawn(moved(beside(*rect(3, 16, east, 22)), angle, dx, dy))
    building = in_section(d, "building", "S")
    assert has(building, (4, 36), (14, 36))                   # its own wall counts as cut
    assert has(building, (16, 25), (22, 25)) is cut
    assert sum(t["text"] == "B H 25.00" for t in d["drawn"]["texts"]) == (2 if cut else 1)   # the plan names it too


def test_a_part_with_a_wall_on_the_section_is_cut_where_it_lies_across():
    # B runs along x = 5 from y = 16 to 19 and lies across it from there to 22
    d = drawn(beside([3, 16], [5, 16], [5, 19], [7, 19], [7, 22], [3, 22]))
    building = in_section(d, "building", "S")
    assert has(building, (19, 25), (22, 25)) and not has(building, (16, 25), (22, 25))


@pytest.mark.parametrize("make", [sheet, table])
@pytest.mark.parametrize("listed", [
    [], [{"type": "Section", "databaseId": {"guid": g(600)}, "name": "Height", "referenceId": "HR-01"}],
    [{"type": "Worksheet", "databaseId": {"guid": g(777)}, "name": "Old", "referenceId": "OLD"}],
    [{"type": "Worksheet", "databaseId": {"guid": g(777)}, "name": "Height", "referenceId": "OLD"}],
    [{"type": "Worksheet", "databaseId": {"guid": g(777)}, "name": "Old", "referenceId": "HR-01"}],
    [{"type": "Worksheet", "databaseId": {"guid": g(777)}}]])
def test_a_worksheet_that_cannot_be_found_again_is_not_drawn_into(monkeypatch, make, listed):
    # GetDatabases leaves out a kind it could not list, so that an old worksheet looks new
    model = project()
    apply = make(model)
    made = []
    answering(monkeypatch, model, "CreateWorksheets", lambda reply: made.append(1) or {"databases": [{"databaseId": {"guid": g(777)}}]})
    answering(monkeypatch, model, "GetDatabases", lambda reply: {"databases": listed if made else []})
    with pytest.raises(ArchicadDataError, match="'Height'.*may exist.*[Nn]othing was drawn") as refused:
        apply()
    assert made and model.writes == [] and "Confirmed as written: 0" in str(refused.value)


@pytest.mark.parametrize("make", [sheet, table])
def test_a_list_that_fails_after_the_worksheet_says_that_it_may_exist(monkeypatch, make):
    model = project()
    apply = make(model)
    made = []
    answering(monkeypatch, model, "CreateWorksheets", lambda reply: made.append(1))

    def failing(reply):
        if made:
            raise ArchicadDataError("no list")
    answering(monkeypatch, model, "GetDatabases", failing)
    with pytest.raises(ArchicadDataError, match="'Height'.*may exist.*[Nn]othing was drawn"):
        apply()
    assert model.writes == []


def test_the_fills_do_not_write_their_own_area():
    model = project()
    out = sheet(model)()
    assert out["success"]
    sent, = [w["CreateHatches"]["hatchesData"] for w in model.writes if "CreateHatches" in w]
    assert sent and all(fill["showArea"] is False for fill in sent)


def test_the_preview_says_how_much_of_the_road_is_drawn():
    assert "有法定路寬：只畫計入 L×Sw 的那一塊" in preview(project())["road_outline"]
    d = drawn(ONE | {"roads": [{"name": "S", "points": rect(-10, -8, 30, 0), "width_basis": "least"}]})
    assert has(on_plan(d, "road"), (-10, 0), (-10, -8)) and d["result"]["roads"][0]["L"] == 20


def typed(value, digits):
    """The same case with every coordinate rounded, as it is read off a drawing."""
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, list):
        return [typed(v, digits) for v in value]
    return {k: typed(v, digits) for k, v in value.items()} if isinstance(value, dict) else value


def roof(d, road, height):
    """From where to where the section shows something of this height."""
    level = [x for a, b in in_section(d, "building", road) if abs(a[1] - height) < 1e-6 and abs(b[1] - height) < 1e-6
             for x in (a[0], b[0])]
    return (min(level), max(level)) if level else None


def near_enough(found, wanted):
    return found is not None and all(abs(a - b) <= 0.005 for a, b in zip(found, wanted))


@pytest.mark.parametrize("digits", [3, 4])
def test_walls_a_millimetre_out_of_square_are_cut_all_the_way(digits):
    # rounded coordinates turn a wall by up to a millimetre: the section moves into the building until it is really cut
    rng, moves = random.Random(5), []
    for _ in range(120):
        d = drawn(typed(moved(ONE, rng.uniform(0, math.tau), 300000, 2600000), digits))
        assert near_enough(roof(d, "S", 36), (4, 14))
        assert not any("剖線只碰到角點" in t["text"] for t in d["drawn"]["texts"])
        assert d["points"][0]["row"] == {"part": "A"} | next(
            r for r in d["result"]["parts"][0]["pieces"][0]["points"] if r["point"] == d["points"][0]["row"]["point"])
        moves.append(d["drawn"]["sections"][0].get("moved_mm", 0))
    assert any(moves) and 0 in moves and max(moves) <= 3 * 10 ** (3 - digits)


@pytest.mark.parametrize("digits", [3, 4])
def test_two_roads_out_of_square(digits):
    rng = random.Random(5)
    for _ in range(40):
        d = drawn(typed(moved(TWO, rng.uniform(0, math.tau), 300000, 2600000), digits))
        assert near_enough(roof(d, "S", 50), (9, 32)) and near_enough(roof(d, "W", 50), (8, 24))
        assert near_enough(roof(d, "W", 15), (4, 27))
        (a, b), = in_section(d, "zone", "W")                   # the zone of this road ends 6 m in, not at the point
        assert abs(a[0] - 6) <= 0.005 and not in_section(d, "zone", "S")


def test_a_wall_that_leaves_the_section_half_way_is_cut_to_its_end():
    # the west wall leans out of the section by 1 mm after the first metre
    d = drawn(ONE | {"parts": [{"name": "A", "points": [[5, 4], [15, 4], [15, 14], [5.001, 14], [4.9999, 5]], "height_m": 36}]})
    assert near_enough(roof(d, "S", 36), (4, 14)) and d["drawn"]["sections"][0]["moved_mm"] == 1
    # the cut, the mark on the plan and the opposite boundary are on the one line
    marks = [line for line in on_plan(d, "note") if abs(line[0][0] - line[1][0]) < 1e-9 and abs(line[0][0] - 5.001) < 1e-6]
    assert len(marks) == 2


def test_the_section_stays_where_it_is_when_moving_gains_nothing():
    square, lean = drawn(), ONE | {"parts": [{"name": "A", "points": [[5, 4], [15, 4], [14.7, 14], [5.3, 14]], "height_m": 36}]}
    assert "moved_mm" not in square["drawn"]["sections"][0]
    # walls 30 cm out of square are no matter of millimetres: the section would only cut off the corner
    d = drawn(lean)
    assert "moved_mm" not in d["drawn"]["sections"][0]
    assert any("剖線只碰到角點" in t["text"] for t in d["drawn"]["texts"])


def test_the_preview_says_how_far_the_section_was_moved():
    out = preview(project(), ONE | {"parts": [{"name": "A", "points": [[5, 4], [15, 4], [15, 14], [5.001, 14]], "height_m": 36}]})
    assert out["sections"][0]["moved_mm"] == 1
