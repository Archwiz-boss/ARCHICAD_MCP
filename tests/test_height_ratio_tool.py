"""check_height_ratio: reading shapes, the questions it asks first, and results that do not depend on where the
drawing lies, how it is turned, or how its points are ordered. Random cases are checked against a grid."""

import math
import random

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import height_ratio as tool
from archicad_study_mcp.tools import height_ratio_core as hr
from archicad_study_mcp.tools import planar as pl
from fake_archicad import FakeArchicad, g


def rect(x1, y1, x2, y2):
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


class NoArchicad:
    def tapir(self, *args):
        raise AssertionError("Archicad must not be touched when only coordinates are given")

    official = tapir


no_archicad = NoArchicad()


ANSWERS = {"volume_control": True, "method_15": "both", "ratio": 1.5, "roads_confirmed": True}
SITE = {"points": rect(0, 0, 20, 30)}
SOUTH = {"name": "S", "points": rect(-10, -8, 30, 0), "legal_width": 8}
TAPER = {"name": "Taper", "points": [[-10, 0], [-10, -4], [30, -12], [30, 0]]}
# Trapezoid area = 320 m², perimeter = 56 + sqrt(40² + 8²).
TAPER_PERIMETER = 56 + math.hypot(40, 8)
TAPER_WHOLE = 1280 / (TAPER_PERIMETER + math.sqrt(TAPER_PERIMETER**2 - 16 * 320))
PART = {"name": "A", "points": rect(5, 4, 15, 14), "height_m": 36}


def check(site=SITE, roads=(SOUTH,), parts=(PART,), provider=no_archicad, port=None, **kw):
    return tool.check_height_ratio_impl(provider, port, site, list(roads), list(parts), **(ANSWERS | kw))


# ------------------------------------------------------------ questions first

def test_first_call_only_returns_the_roads_to_confirm():
    out = tool.check_height_ratio_impl(no_archicad, None, SITE, [SOUTH | {"legal_width": None}], [PART])
    assert out["status"] == "needs_input" and out["checked"] is False and "parts" not in out and "art164" not in out
    asked = " ".join(out["questions"])
    assert "volume_control" in asked and "method_15" in asked and "roads_confirmed" in asked
    assert "width_basis" not in asked
    road = out["roads"][0]
    assert road["estimated_from_shapes"] and road["width"] == 8 and any("not the legal" in w for w in road["warnings"])
    assert out["model_changed"] is False


@pytest.mark.parametrize("confirmed", [False, True])
def test_tapered_road_waits_for_width_choice(confirmed):
    out = check(roads=[TAPER], roads_confirmed=confirmed)
    assert out["status"] == "needs_input" and not out["checked"]
    assert "zones" not in out and "parts" not in out
    question, = [q for q in out["questions"] if "width_basis" in q]
    assert "legal_width" in question
    # Over the 20 m of site frontage, the linear taper goes from 6 to 10 m.
    assert "Taper" in question and "least (narrowest): 6 m" in question
    assert "mean (frontage average): 8 m" in question
    assert f"whole_mean (whole fill average): {TAPER_WHOLE:.4f} m" in question
    assert "widest (reference only): 10 m" in question
    assert out["roads"][0]["width"] == 6
    assert "provisional" in out["roads"][0]["width_basis"]


def test_one_question_lists_every_road_that_needs_a_width_choice():
    north = {"name": "North", "frontage": [[20, 30], [0, 30]], "opposite": [[0, 34], [20, 40]]}
    out = check(roads=[TAPER, north])
    question, = out["questions"]
    south_line, north_line = question.splitlines()[1:]
    assert "Taper" in south_line and "whole_mean" in south_line
    assert "North" in north_line and "whole_mean" not in north_line


@pytest.mark.parametrize(("change", "status"), [(0.01, "checked"), (0.015, "needs_input")])
def test_width_tolerance_uses_the_full_range(change, status):
    road = {"name": "S", "frontage": [[0, 0], [20, 0]], "opposite": [[0, -8], [20, -8 - change]]}
    assert check(roads=[road])["status"] == status


@pytest.mark.parametrize("points", [
    rect(-5, -8, 25, -0.05),
    [[-5, -8], [30, -8], [25, 0], [-2, 0]],
])
def test_equal_frontage_width_does_not_ask_when_whole_fill_average_differs(points):
    out = check(roads=[{"name": "S", "points": points}])
    assert out["status"] == "checked" and "questions" not in out
    road = out["roads"][0]
    assert road["width"] == 8 and road["estimated_from_shapes"]
    assert road["measured"]["greatest"]["width"] == 8
    assert road["measured"]["whole_fill_mean"] < 7.99


@pytest.mark.parametrize(("basis", "width"), [
    ("least", 6), ("mean", 8), ("whole_mean", TAPER_WHOLE),
])
def test_explicit_width_basis_is_used(basis, width):
    out = check(roads=[TAPER | {"width_basis": basis}])
    assert out["status"] == "checked"
    assert out["roads"][0]["width"] == round(width, 4)


def test_legal_width_and_excluded_road_do_not_need_width_choice():
    out = check(roads=[TAPER | {"legal_width": 9}])
    assert out["status"] == "checked" and out["roads"][0]["width"] == 9
    north = {"name": "North", "points": rect(-10, 30, 30, 38)}
    out = check(roads=[TAPER | {"exclude": True}, north])
    assert out["status"] == "checked" and out["roads"][0]["excluded"]


def test_width_choice_uses_straightened_measurements():
    front = [[0, 0], [10, 2], [20, 0]]
    site = {"points": [*front, [20, 30], [0, 30]]}
    road = {"name": "Bent", "frontage": front, "opposite": [[-10, -8], [30, -8]]}
    assert check(site, [road], [])["status"] == "needs_input"
    out = check(site, [road | {"straighten": True}], [])
    assert out["status"] == "checked" and out["roads"][0]["width"] == 8


def test_equal_straightened_width_does_not_ask_when_whole_fill_average_differs():
    front = [[0, 0], [10, 2], [20, 0]]
    site = {"points": [*front, [20, 30], [0, 30]]}
    road = {"name": "Bent", "frontage": front, "opposite": [[-10, -8], [30, -8]],
            "points": [[-10, -8], [30, -8], [30, 0], [20, 0], [10, 2], [0, 0], [-10, 0]]}
    assert check(site, [road], [])["status"] == "needs_input"
    out = check(site, [road | {"straighten": True}], [])
    assert out["status"] == "checked" and "questions" not in out
    assert out["roads"][0]["width"] == 8
    assert abs(out["roads"][0]["measured"]["whole_fill_mean"] - 8) > 0.01


def test_roads_must_be_confirmed_and_the_ratio_given():
    out = check(roads_confirmed=False)
    assert out["status"] == "confirm_roads" and "zones" not in out and len(out["questions"]) == 1
    out = check(ratio=None)
    assert out["status"] == "needs_input" and "ratio" in out["questions"][0]
    out = check(method_15="article14", ratio=None)
    assert out["status"] == "checked" and "opposite_ratio" not in out


def test_checked_result_and_heights_from_elevations():
    out = check()
    # set back 4 m: 3.6 x (8 + 4) = 43.2; shadow 10 x (36 / 3.6 - 4) = 60 against 20 x 8 / 2 = 80
    assert out["status"] == "checked" and out["parts"][0]["art164"]["allowed"] == 43.2
    assert out["art164"]["shadow"][0]["As"] == 60 and out["art164"]["shadow"][0]["within_limit"]
    assert len(out["not_checked"]) >= 5 and "not a ruling" in out["note"]
    part = PART | {"height_m": None, "top_elevation_m": 136.5}
    asked = check(parts=[part])
    assert asked["status"] == "needs_input" and "ground_level_m" in asked["questions"][0]
    assert check(parts=[part], ground_level_m=100.5)["parts"][0]["height"] == 36
    with pytest.raises(hr.HeightRatioError, match="height_m"):
        check(parts=[{"name": "A", "points": rect(5, 4, 15, 14)}])


def test_taipei_centre_depth_is_a_setting():
    site = {"points": rect(0, 0, 30, 50)}
    roads = [{"name": "W1", "points": rect(-20, 50, 50, 60), "legal_width": 10},
             {"name": "W2", "points": rect(-6, -20, 0, 70), "legal_width": 6}]
    def w2(depth):
        return sum(z["area"] for z in check(site, roads, [], centre_depth_m=depth)["zones"] if z["road"] == "W2")
    # W1 takes 20 m; below it W2's band is (depth - 3) x 30: 第 16 條 7 x 30; 臺北市 12 m: 9 x 30
    assert w2(10) == 210 and w2(12) == 270


# ------------------------------------------------------------ shapes from Archicad

def drawing():
    m = FakeArchicad()
    closed = [{"x": x, "y": y} for x, y in rect(0, 0, 20, 30)]
    m.add_element(g(1), "Zone", details={"polygonOutline": closed, "holes": []})
    m.add_element(g(2), "Hatch", details={"coordinates": [{"x": x, "y": y} for x, y in rect(-10, -8, 30, 0)],
                                         "arcs": [], "holes": []})
    part = [{"x": x, "y": y} for x, y in rect(5, 4, 15, 14)]
    m.add_element(g(3), "Slab", details={"polygonOutline": part + part[:1], "holes": []})
    m.add_element(g(4), "PolyLine", details={"coordinates": [{"x": 0, "y": 0}, {"x": 20, "y": 0}]})
    m.add_element(g(5), "Wall", details={"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 1, "y": 0}})
    return m


def test_shapes_by_guid_and_mixed_with_points():
    m = drawing()
    out = check({"guid": g(1)}, [{"name": "S", "guid": g(2), "legal_width": 8}],
                [{"name": "A", "guid": g(3), "height_m": 36}], provider=m, port=1)
    assert out["art164"]["shadow"][0]["As"] == 60 and [r["type"] for r in out["read_from_archicad"]] == [
        "Zone", "Hatch", "Slab"]
    mixed = check(SITE, [{"name": "S", "frontage": {"guid": g(4)}, "legal_width": 8}], [PART], provider=m,
                  port=1)
    assert mixed["art164"]["shadow"][0]["As"] == 60


def test_unreadable_shapes_are_reported_not_skipped():
    m = drawing()
    with pytest.raises(ArchicadDataError, match="could not be read"):
        check({"guid": g(99)}, provider=m, port=1)
    with pytest.raises(hr.HeightRatioError, match="not closed"):
        check({"guid": g(4)}, provider=m, port=1)
    with pytest.raises(ArchicadDataError, match="is a Wall"):
        check({"guid": g(5)}, provider=m, port=1)
    with pytest.raises(hr.HeightRatioError, match="needs a connected Archicad"):
        check({"guid": g(1)})
    with pytest.raises(hr.HeightRatioError, match="three points"):
        check({"points": [[0, 0], [1, 0], [2, 0]]})


def test_arcs_and_holes_of_a_fill():
    m = FakeArchicad()
    # a half disc of radius 10 as the site: the arc runs counter-clockwise from (10, 0) to (-10, 0)
    m.add_element(g(1), "Hatch", details={"coordinates": [{"x": 10, "y": 0}, {"x": -10, "y": 0}],
                                         "arcs": [{"begIndex": 0, "endIndex": 1, "arcAngle": math.pi}],
                                         "holes": [{"coordinates": [{"x": x, "y": y} for x, y in rect(-1, 2, 1, 4)],
                                                    "arcs": []}]})
    out = check({"guid": g(1)}, [{"name": "S", "frontage": [[-10, 0], [10, 0]], "legal_width": 8}], [],
                provider=m, port=1)
    # half disc 50 pi = 157.08 less the 2 x 2 hole; chords within 1 mm of the arc: at most 31.4 m x 1 mm short
    assert 50 * math.pi - 4 - 0.035 < out["site_area"] <= 50 * math.pi - 4


# ------------------------------------------------------------ the same result wherever and however it is drawn

def four_road_case():
    site = rect(0, 0, 60, 60)
    roads = [{"name": "W1", "points": rect(-30, 60, 90, 80), "legal_width": 20},
             {"name": "W2", "points": rect(-12, -30, 0, 90), "legal_width": 12},
             {"name": "W3", "points": rect(60, -30, 68, 90), "legal_width": 8},
             {"name": "W4", "points": rect(-30, -6, 90, 0), "legal_width": 6}]
    parts = [{"name": "tower", "points": rect(10, 30, 30, 55), "height_m": 70},
             {"name": "low", "points": [[2, 2], [40, 2], [40, 12], [20, 12], [20, 25], [2, 25]], "height_m": 22}]
    return site, roads, parts


def summary(out):
    return ([round(z["area"], 5) for z in out["zones"]],
            [round(r["L"], 5) for r in out["roads"]],
            [(s["road"], round(s["As"], 5), round(s["limit"], 5)) for s in out["art164"]["shadow"]],
            [(p["name"], round(p["art164"]["allowed"], 5), round(p["opposite_ratio"]["allowed"], 5),
              round(p["art164"]["D"], 5)) for p in out["parts"]])


def moved(points, turn, dx, dy, how):
    c, s = math.cos(turn), math.sin(turn)
    pts = [[x * c - y * s + dx, x * s + y * c + dy] for x, y in points]
    if how == "reversed":
        pts.reverse()
    if how == "repeated":
        pts = [p for q in pts for p in (q, list(q))] + [list(pts[0])]
    if how == "shifted":
        pts = pts[2:] + pts[:2]
    return pts


@pytest.mark.parametrize("how", ["plain", "reversed", "repeated", "shifted"])
@pytest.mark.parametrize("turn, dx, dy", [(0.0, 0.0, 0.0), (math.radians(37), 200000.0, 2600000.0),
                                          (math.radians(-123.4), -5000.0, 77.7)])
def test_same_result_moved_turned_and_reordered(how, turn, dx, dy):
    site, roads, parts = four_road_case()
    base = summary(check({"points": site}, roads, parts))
    got = summary(check({"points": moved(site, turn, dx, dy, how)},
                        [r | {"points": moved(r["points"], turn, dx, dy, how)} for r in roads],
                        [p | {"points": moved(p["points"], turn, dx, dy, how)} for p in parts]))
    assert len(got[0]) == len(base[0])
    for a, b in zip(str(got).replace("(", "").replace(")", "").replace("[", "").replace("]", "").split(","),
                    str(base).replace("(", "").replace(")", "").replace("[", "").replace("]", "").split(",")):
        try:
            assert math.isclose(float(a), float(b), abs_tol=2e-4), (got, base)
        except ValueError:
            assert a == b


def test_map_coordinates_keep_their_precision():
    site, roads, parts = four_road_case()
    out = check({"points": moved(site, 0, 200000, 2600000, "plain")},
                [r | {"points": moved(r["points"], 0, 200000, 2600000, "plain")} for r in roads],
                [p | {"points": moved(p["points"], 0, 200000, 2600000, "plain")} for p in parts])
    worst = out["parts"][0]["art164"]
    # the tower's nearest point to W1 is y = 55: D = 5, allowed 3.6 x 25 = 90, and the point comes back in map
    # coordinates to the tenth of a millimetre
    assert worst["allowed"] == 90 and worst["point"][1] == 2600055.0 and worst["point"][0] in (200010.0, 200030.0)


# ------------------------------------------------------------ random cases against a grid

def test_random_cases_match_a_grid():
    rnd = random.Random(20270101)
    worst_zone = worst_shadow = 0.0
    step = 0.25
    for case in range(300):
        w, d = rnd.uniform(15, 50), rnd.uniform(15, 50)
        sides = {"S": ([(0, 0), (w, 0)], (0, -1)), "N": ([(w, d), (0, d)], (0, 1)),
                 "W": ([(0, d), (0, 0)], (-1, 0)), "E": ([(w, 0), (w, d)], (1, 0))}
        names = rnd.sample(sorted(sides), rnd.randint(1, 4))
        widths = {n: rnd.choice([4, 6, 8, 10, 12, 15, 20, 30]) + (k * 0.01 if rnd.random() < 0.9 else 0)
                  for k, n in enumerate(names)}
        roads = [{"name": n, "frontage": [sides[n][0]], "legal_width": widths[n]} for n in names]
        x1, y1 = rnd.uniform(0, w - 6), rnd.uniform(0, d - 6)
        x2, y2 = rnd.uniform(x1 + 3, w), rnd.uniform(y1 + 3, d)
        height = rnd.uniform(10, 90)
        scope = rnd.choice(["any", "own"])
        depth = rnd.choice([10.0, 11.0, 12.0])
        out = hr.review([[(0, 0), (w, 0), (w, d), (0, d)]], roads,
                        [{"name": "A", "rings": [[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]], "height": height}],
                        volume_control=True, method_15="none", scope=scope, centre_depth=depth)
        ranked = out["ranking"]

        def depth_from(name, x, y):   # distance to the infinite boundary line of that side
            return {"S": y, "N": d - y, "W": x, "E": w - x}[name]

        def governs(x, y):            # 第 16 條 read straight from the text, with distances only
            if len(ranked) == 1 or depth_from(ranked[0], x, y) <= min(2 * widths[ranked[0]], 30):
                return ranked[0]
            near = {n: depth_from(n, x, y) <= depth - widths[n] / 2 for n in ranked[1:]}
            if not any(near.values()):
                return ranked[0]
            for n in ranked[1:]:
                if depth_from(n, x, y) <= min(2 * widths[n], 30) and (scope == "any" or near[n]):
                    return n
            return ranked[0]

        grid = dict.fromkeys(ranked, 0.0)
        for i in range(int(w / step) + 1):
            for j in range(int(d / step) + 1):
                x, y = (i + 0.5) * step, (j + 0.5) * step
                if x < w and y < d:
                    cw, ch = min(step, w - i * step), min(step, d - j * step)
                    x, y = i * step + cw / 2, j * step + ch / 2
                    grid[governs(x, y)] += cw * ch
        exact = dict.fromkeys(ranked, 0.0)
        for zone in out["zones"]:
            exact[zone["road"]] += zone["area"]
        assert math.isclose(sum(exact.values()), w * d, abs_tol=1e-6)
        for n in ranked:
            worst_zone = max(worst_zone, abs(exact[n] - grid[n]) / (w * d))
        # shadow of the whole building on every road, against cells of the road strip in front of the site
        for sh in out["art164"]["shadow_whole_building"] or out["art164"]["shadow"]:
            n = sh["road"]
            (a, b), (nx, ny) = sides[n]
            length, reach = math.dist(a, b), height / 3.6
            lo, hi = (x1, x2) if n in "SN" else (y1, y2)
            gap = {"S": y1, "N": d - y2, "W": x1, "E": w - x2}[n]   # D of the nearest face
            # a rectangle square to the road: its width along the road x the depth that lies on the road
            by_hand = (hi - lo) * max(0.0, min(widths[n], reach - gap))
            worst_shadow = max(worst_shadow, abs(by_hand - sh["As"]))
            assert math.isclose(sh["limit"], length * widths[n] / 2, abs_tol=1e-6)
    print(f"\nrandom cases: worst zone area difference {worst_zone:.4%} of the site, "
          f"worst shadow area difference {worst_shadow:.2e} m2")
    assert worst_zone < 0.02 and worst_shadow < 1e-6


def test_random_slanted_shadows_match_points_on_a_grid():
    """Buildings turned against the road: the shadow area against a count of grid points on the road."""
    rnd = random.Random(164)
    worst = 0.0
    for case in range(40):
        turn = rnd.uniform(0, math.pi / 2)
        cx, cy, half = rnd.uniform(15, 35), rnd.uniform(8, 20), rnd.uniform(3, 6)
        square = [(cx + half * math.sqrt(2) * math.cos(turn + math.pi / 2 * k),
                   cy + half * math.sqrt(2) * math.sin(turn + math.pi / 2 * k)) for k in range(4)]
        width, height = rnd.choice([8, 12, 20]), rnd.uniform(40, 120)
        out = hr.review([[(0, 0), (50, 0), (50, 40), (0, 40)]],
                        [{"name": "S", "frontage": [[(0, 0), (50, 0)]], "legal_width": width}],
                        [{"name": "A", "rings": [square], "height": height}], volume_control=True, method_15="none")
        step, count = 0.1, 0
        for i in range(500):
            x = (i + 0.5) * step
            for j in range(int(width / step)):
                y = -(j + 0.5) * step
                # a road point is in shadow when the building lies straight behind it within H / 3.6
                top = y + height / 3.6
                hits = [y0 + (y1 - y0) * (x - x0) / (x1 - x0) for (x0, y0), (x1, y1)
                        in zip(square, square[1:] + square[:1]) if (x0 > x) != (x1 > x)]
                if hits and min(hits) <= top:
                    count += 1
        worst = max(worst, abs(count * step * step - out["art164"]["shadow"][0]["As"]))
    print(f"\nslanted shadows: worst difference {worst:.3f} m2")
    assert worst < 1.5


# ------------------------------------------------------------ one road drawn as several fills

def test_one_road_as_several_fills_by_guid_and_points():
    m = drawing()
    m.add_element(g(6), "Hatch", details={"coordinates": [{"x": x, "y": y} for x, y in rect(-10, -8, 5, 0)],
                                         "arcs": [], "holes": []})
    road = {"name": "S", "fills": [{"guid": g(6)}, {"points": rect(5, -8, 12, 0)}, {"points": rect(12.1, -8, 30, 0)}],
            "legal_width": 8}
    first = tool.check_height_ratio_impl(m, 1, SITE, [road], [PART])
    # the confirmation list says the road was put together from three fills and that a 0.1 m gap was closed
    info = first["roads"][0]
    assert first["status"] == "needs_input" and info["merged_fills"]["fills"] == 3
    assert info["merged_fills"]["widest_gap_closed"] == 0.1 and any("one road" in w for w in info["warnings"])
    out = check(SITE, [road], [PART], provider=m, port=1)
    assert out["art164"]["shadow"][0]["As"] == 60 and out["roads"][0]["L"] == 20
    with pytest.raises(hr.HeightRatioError, match="do not join"):
        check(SITE, [road | {"fills": [{"points": rect(-10, -8, 5, 0)}, {"points": rect(7, -8, 30, 0)}]}], [PART])
    with pytest.raises(hr.HeightRatioError, match="either one fill"):
        check(SITE, [road | {"points": rect(-10, -8, 30, 0)}], [PART])
