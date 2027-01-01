"""The site-side boundary line read from drawn shapes: every input an independent review found to give a wrong
figure, and random drawings a few centimetres off. Each case gives the same figures as an exact drawing, or is
refused. Method: domain/height-ratio-archicad.md."""

import math
import random

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import height_ratio as tool
from archicad_study_mcp.tools.height_ratio_core import HeightRatioError
from fake_archicad import FakeArchicad, g


def rect(x1, y1, x2, y2):
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


SITE = rect(0, 0, 20, 30)
SOUTH = {"name": "S", "points": rect(-10, -8, 30, 0), "legal_width": 8}
PART = {"name": "A", "points": rect(5, 4, 15, 14), "height_m": 36}
NO_PARTS = ()


def check(site, roads, parts=(PART,), gw=None, port=None, **kw):
    # Confirm the measured-width choice so these cases exercise the drawing and the calculations.
    roads = [{"width_basis": "least"} | road for road in roads]
    kw = {"volume_control": True, "method_15": "both", "ratio": 1.5, "roads_confirmed": True} | kw
    return tool.check_height_ratio_impl(gw, port, site if isinstance(site, dict) else {"points": site}, list(roads),
                                        list(parts), **kw)


def near(a, b, tol=1e-3):
    return math.isclose(a, b, abs_tol=tol)


def areas(out):
    got: dict = {}
    for z in out["zones"]:
        got[z["road"]] = got.get(z["road"], 0.0) + z["area"]
    return got


def box(name, x1, y1, x2, y2, h):
    return {"name": name, "points": rect(x1, y1, x2, y2), "height_m": h}


def said(out):
    return " ".join(out["warnings"] + [w for r in out["roads"] for w in r["warnings"]])


# ------------------------------------------------------------ 1. slivers at the site corners

@pytest.mark.parametrize("over", [0, 0.001, 0.05, 0.3, -0.05, -0.3])
def test_fill_drawn_slightly_into_or_off_the_site(over):
    out = check(SITE, [SOUTH | {"points": rect(-10, -8, 30, over)}], [box("A", 1, 10, 19, 20, 40)])
    road, part = out["roads"][0], out["parts"][0]["art164"]
    assert road["L"] == 20 and road["lines"] == [[[0, 0], [20, 0]]]
    assert part["D"] == 10 and part["allowed"] == 64.8                 # 3.6 x (8 + 10)
    assert near(out["art164"]["shadow"][0]["As"], 18 * (40 / 3.6 - 10))
    assert ("off the site edge" in said(out)) == (abs(over) > 0.001)


@pytest.mark.parametrize("over", [0, 0.05])
def test_sliver_of_the_widest_road_does_not_move_the_zones(over):
    out = check(rect(0, 0, 40, 50), [{"name": "S", "points": rect(-10, -15, 50, over), "legal_width": 15},
                                     {"name": "N", "points": rect(-10, 50, 50, 58), "legal_width": 8}],
                [box("A", 15, 44, 25, 49, 40)])
    # N: 10 - 4 = 6 m deep, 40 x 6 = 240; the part is 1 m from it: 3.6 x (8 + 1) = 32.4
    assert near(areas(out)["N"], 240) and out["parts"][0]["art164"]["allowed"] == 32.4
    assert out["parts"][0]["art164"]["road"] == "N" and out["art164"]["slope_within_limit"] is False


def test_exact_fill_past_a_corner_that_is_not_square():
    # the side leaves the corner at 1, 4, 10 or 30 degrees to the road line and the fill runs on past it: the side lies
    # within the tolerance for a while, which must not count as frontage
    for degrees in (10, 30):
        t = math.radians(degrees)
        site = [[0, 0], [20, 0], [20 + 20 * math.cos(t), 20 * math.sin(t)], [20, 40], [0, 40]]
        out = check(site, [SOUTH | {"points": rect(-10, -8, 35, 0)}], [box("A", 2, 10, 18, 20, 40)])
        assert out["roads"][0]["L"] == 20 and out["parts"][0]["art164"]["D"] == 10, degrees
    for degrees in (1, 4):       # nearly straight on: unclear where the frontage ends, so it is asked
        t = math.radians(degrees)
        site = [[0, 0], [20, 0], [20 + 20 * math.cos(t), 20 * math.sin(t)], [20, 40], [0, 40]]
        with pytest.raises(HeightRatioError, match="runs away from the site edge"):
            check(site, [SOUTH | {"points": rect(-10, -8, 45, 0)}])
    lean = 30 * math.tan(math.radians(1))
    out = check([[0, 0], [20, 0], [20, 30], [-lean, 30]], [SOUTH], [box("A", 1, 10, 19, 20, 40)])
    assert out["roads"][0]["L"] == 20 and out["parts"][0]["art164"]["D"] == 10


def test_review_case_with_a_corner_that_is_not_square_and_a_notch():
    # oracle.py 11 60 notch, case 12: the line used to pick up 1 mm and 1 cm of the two sides
    ring = [[2.896, 1.829], [39.536, 2.468], [42.453, 39.318], [1.888, 37.084], [2.19, 26.507], [9.911, 26.728],
            [10.213, 16.152], [2.493, 15.931]]
    out = check(ring, [{"name": "R0", "points": [[2.79, 1.827], [39.642, 2.47], [39.958, -15.677], [3.107, -16.319]]}],
                NO_PARTS)
    assert out["roads"][0]["lines"] == [[[2.896, 1.829], [39.536, 2.468]]]


def test_short_end_pieces_are_dropped_and_listed():
    # a 5 cm jog of the survey at the corner, followed by the fill: it would swing the line by 45 degrees
    site = [[0, 0.05], [0.05, 0], [20, 0], [20, 30], [0, 30]]
    road = SOUTH | {"points": [[-10, 0.05], [0, 0.05], [0.05, 0], [30, 0], [30, -8], [-10, -8]]}
    out = check(site, [road], [box("A", 1, 10, 19, 20, 40)])
    info = out["roads"][0]
    assert info["lines"] == [[[0.05, 0], [20, 0]]] and out["parts"][0]["art164"]["D"] == 10
    assert near(info["left_out"][0]["length"], math.hypot(0.05, 0.05)) and "left out" in said(out)


# ------------------------------------------------------------ 2. corner cuts

def test_through_lots_have_no_corner_cut():
    roads = [{"name": "S", "points": rect(-10, -8, 30, 0), "legal_width": 8}]
    part = [box("A", 2, 2, 18, 8, 20)]
    out = check(rect(0, 0, 20, 10), roads + [{"name": "N", "points": rect(-10, 10, 30, 16), "legal_width": 6}], part)
    assert [r["L"] for r in out["roads"]] == [20, 20] and not any(r["chamfers"] for r in out["roads"])
    # the two roads not quite parallel: L used to become 490 m and the shadow limit 1960
    out = check([[0, 0], [20, 0], [20, 9.8], [0, 9]], roads + [
        {"name": "N", "points": [[0, 9], [20, 9.8], [20, 15.8], [0, 15]], "legal_width": 6}], part)
    assert out["roads"][0]["L"] == 20 and out["art164"]["shadow"][0]["limit"] == 80
    assert near(out["roads"][1]["L"], math.hypot(20, 0.8)) and not any(r["chamfers"] for r in out["roads"])
    # 8 m wide, roads on three sides
    out = check(rect(0, 0, 8, 30), [{"name": "S", "points": rect(-10, -12, 18, 0), "legal_width": 12},
                                    {"name": "W", "points": rect(-8, -12, 0, 40), "legal_width": 8},
                                    {"name": "E", "points": rect(8, -12, 14, 40), "legal_width": 6}], NO_PARTS)
    assert [r["L"] for r in out["roads"]] == [8, 30, 30] and not any(r["chamfers"] for r in out["roads"])


def test_bent_frontage_is_not_a_corner_cut():
    site = [[0, 0], [8, 2], [30, 0], [30, 30], [0, 30]]
    out = check(site, [{"name": "S", "points": [[0, 0], [8, 2], [30, 0], [30, -10], [0, -10]], "legal_width": 10},
                       {"name": "W", "points": rect(-6, 0, 0, 30), "legal_width": 6}], NO_PARTS)
    south, west = out["roads"]
    assert near(south["L"], math.hypot(8, 2) + math.hypot(22, 2)) and west["L"] == 30
    assert not south["chamfers"] and not west["chamfers"]


CUT = [[3, 0], [30, 0], [30, 30], [0, 30], [0, 3]]
WEST = {"name": "W", "points": rect(-6, -10, 0, 40), "legal_width": 6}


@pytest.mark.parametrize("over", [0, 0.001, 0.05, -0.05])
def test_corner_cut_with_fills_slightly_off(over):
    out = check(CUT, [SOUTH | {"points": rect(-10, -8, 40, over)}, WEST | {"points": rect(-6, -10, over, 40)}], NO_PARTS)
    south, west = out["roads"]
    assert [south["length_actual"], south["L"], west["length_actual"], west["L"]] == [27, 30, 27, 30]
    assert south["chamfers"][0]["meet"] == [0, 0]


def test_corner_cut_that_the_fill_follows_is_asked():
    flush = [[-10, -8], [40, -8], [40, 0], [3, 0], [0, 3], [-10, 3]]
    with pytest.raises(HeightRatioError, match="could be a corner cut"):
        check(CUT, [SOUTH | {"points": flush}, WEST | {"points": rect(-6, 3, 0, 40)}], NO_PARTS)


def test_rounded_corner_is_a_corner_cut():
    # radius 4 about (4, 4), from (0, 4) to (4, 0), as Archicad gives an arc; the fills have square corners
    site = {"points": [[0, 4], [4, 0], [30, 0], [30, 30], [0, 30]],
            "arcs": [{"begIndex": 0, "endIndex": 1, "arcAngle": math.pi / 2}]}
    out = check(site, [SOUTH | {"points": rect(-10, -8, 40, 0)}, WEST], [box("A", 5, 10, 25, 20, 30)])
    south, west = out["roads"]
    assert south["L"] == 30 and west["L"] == 30 and near(south["chamfers"][0]["length"], 2 * math.pi, 0.01)
    assert out["parts"][0]["art164"]["D"] in (5, 10)


# ------------------------------------------------------------ 3. a boundary that bends toward the building

BENT_SITE = [[0, 0], [10, 4], [20, 0], [20, 30], [0, 30]]
BENT_ROAD = {"name": "S", "points": [[0, -10], [20, -10], [20, 0], [10, 4], [0, 0]], "legal_width": 8}


def test_least_depth_between_two_corners():
    out = check(BENT_SITE, [BENT_ROAD], [box("A", 2, 5, 18, 15, 36)])
    part, shadow = out["parts"][0]["art164"], out["art164"]["shadow"][0]
    # the bend (10, 4) is 1 m below the south face: D = 1, allowed 3.6 x 9 = 32.4
    assert part["D"] == 1 and part["allowed"] == 32.4 and part["point"] == [10, 5] and part["within_limit"] is False
    assert shadow["deepest"]["depth_beyond_building_line"] == 9 and shadow["deepest"]["beyond_opposite_boundary"]


def test_shadow_enters_the_road_at_the_bend():
    out = check(BENT_SITE, [BENT_ROAD], [box("A", 2, 5, 18, 15, 10.8)])
    shadow = out["art164"]["shadow"][0]
    # moved 3 m square to either piece the south face comes down 3 x 10 / sqrt(116) = 2.7854 to y = 2.2146; over the
    # road it leaves a triangle under the bend, h = 4 - 2.2146, half its base h / 0.4
    h = 4 - (5 - 30 / math.sqrt(116))
    assert shadow["deepest"]["depth_beyond_building_line"] == 2 and near(shadow["As"], h * h / 0.4)


# ------------------------------------------------------------ 4. element types, as Tapir 3.2.0 answers

def model():
    def xy(points):
        return [{"x": x, "y": y} for x, y in points]
    m = FakeArchicad()
    m.add_element(g(1), "PolyLine", details={"coordinates": xy([[0, 0], [20, 0], [20, 30]])})
    m.add_element(g(2), "Spline", details={"coordinates": xy([[0, 0], [20, 0], [25, 15], [20, 30], [0, 30]])})
    m.add_element(g(3), "Wall", details={"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 20, "y": 0},
                                         "arcAngle": 1.0})
    m.add_element(g(4), "Line", details={"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 20, "y": 0}})
    m.add_element(g(5), "PolyLine", details={"coordinates": xy(SITE + SITE[:1])})
    return m


def test_only_the_listed_element_types_are_read():
    m = model()
    with pytest.raises(HeightRatioError, match="not closed"):
        check({"guid": g(1)}, [SOUTH], gw=m, port=1)
    with pytest.raises(ArchicadDataError, match="Spline"):
        check({"guid": g(2)}, [SOUTH], gw=m, port=1)
    for n, name in ((2, "Spline"), (3, "Wall")):
        with pytest.raises(ArchicadDataError, match=name):
            check(SITE, [{"name": "S", "frontage": {"guid": g(n)}, "legal_width": 8}], gw=m, port=1)
    out = check({"guid": g(5)}, [{"name": "S", "frontage": {"guid": g(4)}, "legal_width": 8}], gw=m, port=1)
    assert out["art164"]["shadow"][0]["As"] == 60 and [r["type"] for r in out["read_from_archicad"]] == ["PolyLine", "Line"]


def test_a_missing_type_is_not_accepted():
    class NoType(FakeArchicad):
        def _t_GetDetailsOfElements(self, p):
            return super()._t_GetDetailsOfElements(p | {"fields": ["details"]})
    m = NoType()
    m.add_element(g(1), "Hatch", details={"coordinates": [{"x": x, "y": y} for x, y in SITE]})
    with pytest.raises(ArchicadDataError, match="did not report"):
        check({"guid": g(1)}, [SOUTH], gw=m, port=1)


# ------------------------------------------------------------ 5. 9 m strips as in 圖 16-(2)

FIG_16_2 = [{"name": "W1", "points": rect(-20, -12, 60, 0), "legal_width": 12},
            {"name": "W2", "points": rect(-20, 60, 60, 66), "legal_width": 6},
            {"name": "W3", "points": rect(-4, -20, 0, 80), "legal_width": 4}]


def nine(part, roads=FIG_16_2):
    out = check(rect(0, 0, 40, 60), roads, [part], volume_control=False, method_15="article14")
    return out, out["parts"][0]["pieces"]


def test_9_m_strip_of_a_narrow_road_inside_the_zone_of_another():
    out, (piece,) = nine(box("A", 0, 49, 5, 52, 12))
    assert piece["road"] == "W2"
    limit = piece["art14_para2"]
    assert limit["road"] == "W3" and limit["part_reaches_it"] and limit["within_limit"] is False
    assert limit["depth_from_boundary"] == 1.5 and out["art14"]["para2_within_limit"] is False
    assert [r["road"] for r in limit["roads"]] == ["W2", "W3"]
    assert nine(box("A", 0, 49, 5, 52, 9))[0]["art14"]["para2_within_limit"] is True
    assert nine(box("A", 1.5, 49, 5, 52, 12))[0]["art14"]["para2_within_limit"] is True   # just clear of the strip


def test_no_9_m_strip_within_the_depth_of_the_widest_road_or_for_an_excluded_road():
    out, (piece,) = nine(box("A", 0, 10, 5, 13, 12))
    assert piece["road"] == "W1" and "art14_para2" not in piece and out["art14"]["para2_within_limit"] is True
    roads = [*FIG_16_2[:2], FIG_16_2[2] | {"exclude": True}]
    assert nine(box("A", 0, 54, 5, 57, 12), roads)[0]["art14"]["para2_within_limit"] is True


# ------------------------------------------------------------ 6. the opposite boundary as it is drawn

def ratio_distance(roads, part):
    row = check(SITE, roads, [part])["parts"][0]["opposite_ratio"]
    return row["distance"], row["allowed"], row["point"]


def test_opposite_boundary_round_a_corner_and_with_a_step():
    bend = [[-8, -8], [40, -8], [40, 0], [0, 0], [0, 40], [-8, 40]]
    assert ratio_distance([{"name": "R", "points": bend}], box("A", 0, 0, 5, 5, 10)) == (8, 12, [0, 0])
    # the far side steps from 12 m to 8 m just past the site: from (20, 0) it is 8 m away
    step = [[0, 0], [0, -12], [20, -12], [20, -8], [40, -8], [40, 0]]
    for ring in (step, step[::-1], step[2:] + step[:2]):
        assert ratio_distance([{"name": "R", "points": ring}], box("A", 10, 0, 20, 5, 15)) == (8, 12, [20, 0])
    given = {"name": "R", "frontage": [[0, 0], [20, 0]], "opposite": [[0, -12], [20, -12], [20, -8], [40, -8]]}
    assert ratio_distance([given], box("A", 10, 0, 20, 5, 15)) == (8, 12, [20, 0])


def test_the_ends_of_a_fill_are_not_the_opposite_boundary():
    # the fill ends at the site corners, its ends square or slanting across the road
    for ends in ([[0, 0], [20, 0], [20, -12], [0, -12]], [[0, 0], [20, 0], [17, -12], [3, -12]],
                 [[0, 0], [20, 0], [24, -12], [-4, -12]]):
        out = check(SITE, [{"name": "R", "points": ends}], [box("A", 0, 0, 20, 5, 10)])
        assert out["roads"][0]["width"] == 12 and out["parts"][0]["opposite_ratio"]["distance"] == 12
    # the near side runs on round the neighbour's corner before the fill ends
    wrap = [[-10, 0], [30, 0], [30, 20], [38, 20], [38, -8], [-10, -8]]
    out = check(SITE, [{"name": "R", "points": wrap}], [box("A", 10, 0, 20, 5, 10)])
    assert out["roads"][0]["measured"]["opposite"] == [[[-10, -8], [38, -8], [38, 20]]]
    assert out["parts"][0]["opposite_ratio"]["distance"] == 8


# ------------------------------------------------------------ 7. a boundary line given by the user

def test_only_the_part_of_the_line_on_the_site_counts():
    out = check(SITE, [{"name": "S", "frontage": [[-10, 0], [30, 0]], "legal_width": 8}], [box("A", 2, 0, 18, 10, 28.8)])
    shadow = out["art164"]["shadow"][0]
    assert out["roads"][0]["L"] == 20 and shadow["limit"] == 80 and shadow["As"] == 128
    assert shadow["within_limit"] is False and "40.000 m long" in said(out)


def test_line_away_from_the_site_is_refused():
    with pytest.raises(HeightRatioError, match="does not adjoin"):
        check(SITE, [{"name": "S", "frontage": [[0, -50], [20, -50]], "opposite": [[0, -58], [20, -58]], "legal_width": 8}])


# ------------------------------------------------------------ 8. drawing mistakes that are said

def test_drawing_mistakes_are_refused():
    def refused(match, *roads):
        with pytest.raises(HeightRatioError, match=match):
            check(SITE, roads)
    refused("covers 100.00 m2 of the site", SOUTH | {"points": rect(-10, -8, 30, 5)})
    refused("of the site and goes", SOUTH | {"points": rect(-10, -8, 30, 2), "legal_width": None})
    refused("same 20.000 m", SOUTH, {"name": "S2", "points": rect(-10, -6, 30, 0), "legal_width": 6})
    refused("6.000 m in the middle", SOUTH | {"points": [[-10, -8], [30, -8], [30, 0], [14, 0], [14, -3], [8, -3],
                                                         [8, 0], [-10, 0]]})
    refused("runs away from the site edge", {"name": "S", "points": [[0, 0], [0, -8], [20, -8], [20, -0.5]]})


def test_frontage_that_stops_inside_a_site_edge_is_said():
    out = check(SITE, [SOUTH | {"points": rect(-10, -8, 10, 0)}])
    assert out["roads"][0]["L"] == 10 and "only 10.000 m of the site edge" in said(out)


# ------------------------------------------------------------ 9. equal widths

def turn(points, angle, dx=0.0, dy=0.0):
    c, s = math.cos(angle), math.sin(angle)
    return [[x * c - y * s + dx, x * s + y * c + dy] for x, y in points]


def test_equal_measured_widths_follow_the_order_given():
    rnd = random.Random(4)
    for n in range(40):
        a = rnd.uniform(0, 2 * math.pi)
        roads = [{"name": "S", "points": turn(rect(-10, -10, 50, 0), a, 2e5 + n, 2.6e6)},
                 {"name": "W", "points": turn(rect(-10, -10, 0, 50), a, 2e5 + n, 2.6e6)}]
        for order in (roads, roads[::-1]):
            out = check(turn(rect(0, 0, 40, 40), a, 2e5 + n, 2.6e6), order, NO_PARTS)
            assert out["ranking"] == [r["name"] for r in order] and "equal width" in said(out)


# ------------------------------------------------------------ later items: nothing to check, outlines, heights

def test_no_part_on_the_site_is_not_a_pass():
    for parts in (NO_PARTS, [box("A", 50, 4, 60, 14, 100)]):
        out = check(SITE, [SOUTH], parts)
        assert out["nothing_to_check"] and out["art164"]["slope_within_limit"] is None
        assert out["art164"]["shadow"][0]["within_limit"] is None and out["art14"]["within_limit"] is None
        assert out["art14"]["para2_within_limit"] is None and out["opposite_ratio"]["within_limit"] is None
    assert "nothing_to_check" not in check(SITE, [SOUTH])


def test_outlines_that_cross_themselves_and_holes_outside_are_refused():
    with pytest.raises(HeightRatioError, match="crosses itself"):
        check([[0, 0], [20, 0], [2, 30], [20, 20]], [SOUTH])
    with pytest.raises(HeightRatioError, match="crosses itself"):
        check(SITE, [SOUTH | {"points": [[-10, 0], [30, -8], [30, 0], [-10, -12]]}])
    for hole in (rect(30, 0, 35, 5), rect(15, 10, 25, 12)):
        with pytest.raises(HeightRatioError, match="does not lie inside"):
            check({"points": SITE, "holes": [hole]}, [SOUTH])


def test_height_and_elevation_that_disagree():
    both = PART | {"top_elevation_m": 90}
    with pytest.raises(HeightRatioError, match="do not agree"):
        check(SITE, [SOUTH], [both], ground_level_m=0)
    assert check(SITE, [SOUTH], [both], ground_level_m=54)["parts"][0]["height"] == 36
    asked = check(SITE, [SOUTH], [both])
    assert asked["status"] == "needs_input" and "ground_level_m" in asked["questions"][0]


# ------------------------------------------------------------ random drawings up to 5 cm off

def figures(out):
    row = {}
    for r in out["roads"]:
        row["L", r["name"]] = r["L"]
        row["actual", r["name"]] = r["length_actual"]
        row["W", r["name"]] = r["width"]
    for name, area in areas(out).items():
        row["zone", name] = area
    for s in out["art164"]["shadow"]:
        row["As", s["road"]], row["limit", s["road"]] = s["As"], s["limit"]
    for p in out["parts"]:
        for key, sub in (("art164", "allowed"), ("art164", "D"), ("opposite_ratio", "distance")):
            row[key, sub, p["name"]] = p[key][sub]
    return row


def random_drawing(rnd, kind):
    """A four-sided site with a road on 1 to 4 sides, as (site, roads, parts); a road is its near side, its far side
    and its normal, so the near side can be drawn off the line."""
    w, d = rnd.uniform(20, 50), rnd.uniform(20, 50)
    corner = [(x + rnd.uniform(-3, 3), y + rnd.uniform(-3, 3)) for x, y in ((0, 0), (w, 0), (w, d), (0, d))]
    sides = rnd.sample(range(4), rnd.randint(1, 4))
    site, roads = [], []
    for n in range(4):
        a, b = corner[n], corner[(n + 1) % 4]
        ux, uy = (b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)
        both = kind == "cut" and n in sides and (n - 1) % 4 in sides
        if both:
            p = corner[n - 1]
            back = math.dist(p, a)
            c = rnd.uniform(1.5, 4)
            site += [[a[0] + (p[0] - a[0]) / back * c, a[1] + (p[1] - a[1]) / back * c], [a[0] + ux * c, a[1] + uy * c]]
        else:
            site.append(list(a))
        if n not in sides:
            continue
        near_side, normal = [a, b], (uy, -ux)
        if kind == "bend":
            k, out = rnd.uniform(0.3, 0.7), rnd.choice([-1, 1]) * rnd.uniform(1, 3)
            m = (a[0] + (b[0] - a[0]) * k + uy * out, a[1] + (b[1] - a[1]) * k - ux * out)
            near_side = [a, m, b]
            site.append(list(m))
        run = rnd.choice([0, rnd.uniform(0.5, 10)])
        u1 = [(near_side[1][i] - a[i]) / math.dist(a, near_side[1]) for i in (0, 1)]
        u2 = [(b[i] - near_side[-2][i]) / math.dist(b, near_side[-2]) for i in (0, 1)]
        near_side = [(a[0] - u1[0] * run, a[1] - u1[1] * run), *near_side[1:-1], (b[0] + u2[0] * run, b[1] + u2[1] * run)]
        width = rnd.uniform(4, 20)
        far = [(a[0] - ux * run + uy * (width + 4), a[1] - uy * run - ux * (width + 4)),
               (b[0] + ux * run + uy * (width + 4), b[1] + uy * run - ux * (width + 4))]
        roads.append({"name": f"R{n}", "near": near_side, "far": far, "normal": normal,
                      "legal_width": rnd.choice([None, round(width, 2)])})
    parts = []
    for n in range(rnd.randint(1, 2)):
        x, y = rnd.uniform(5, 0.5 * w), rnd.uniform(5, 0.5 * d)
        parts.append({"name": f"P{n}", "points": turn(rect(-2, -2, rnd.uniform(1, 6), rnd.uniform(1, 6)),
                                                      rnd.uniform(0, 3), x, y), "height_m": rnd.uniform(15, 90)})
    return site, roads, parts


@pytest.mark.parametrize("kind", ["plain", "cut", "bend"])
@pytest.mark.parametrize("seed", [1, 2])
def test_random_fills_up_to_5_cm_off_give_the_exact_figures_or_are_refused(kind, seed):
    rnd = random.Random(f"{kind}{seed}")
    same = refused = 0
    for case in range(25):
        site, roads, parts = random_drawing(rnd, kind)

        def drawn(offsets, angle=0.0, dx=0.0, dy=0.0):
            specs = []
            for road, off in zip(roads, offsets):
                nx, ny = road["normal"]
                side = [(x + nx * e, y + ny * e) for (x, y), e in zip(road["near"], off)]
                specs.append({"name": road["name"], "legal_width": road["legal_width"],
                              "points": turn([*side, *road["far"][::-1]], angle, dx, dy)})
            return check(turn(site, angle, dx, dy), specs,
                         [p | {"points": turn(p["points"], angle, dx, dy)} for p in parts])

        try:
            exact = figures(drawn([[0] * 3] * 4))
        except HeightRatioError:       # a drawing that is unclear when exact stays unclear
            refused += 1
            continue
        for big in (False, True):
            off = [[rnd.choice([0, 0.001, -0.001, rnd.uniform(-0.05, 0.05)]) for _ in range(3)] for _ in roads]
            place = (rnd.uniform(0, 6.28), 203456.7, 2654321.9) if big else (0.0, 0.0, 0.0)
            try:
                got = figures(drawn(off, *place))
            except HeightRatioError:
                refused += 1
                continue
            assert got.keys() == exact.keys(), (case, off)
            for key in exact:
                # at a bend the ends of these fills slant, so drawing the near side 5 cm off really moves the end of the
                # road by as much; a shadow cut off there changes with it. Seen over 550 drawings: up to 0.11 m2
                tol = 0.002 if key[0] != "As" else 0.15 if kind == "bend" else 0.02
                assert near(got[key], exact[key], tol), (case, key, got[key], exact[key], off)
            same += 1
    assert same >= 30 and refused <= 20, (same, refused)


# ------------------------------------------------------------ second review: what counts as road under a shadow

WHOLE = [box("A", 0, 0, 20, 4, 36)]      # as wide as the site, its shadow 36 / 3.6 = 10 m covers the 8 m road


def shadow_area(points, site=SITE, parts=WHOLE, **road):
    out = check(site, [{"name": "S", "points": points, **road}], parts)
    return out["art164"]["shadow"][0]["As"]


@pytest.mark.parametrize("seam", [0, 0.05, -0.05])
def test_island_and_notch_stay_open_when_the_near_side_is_off(seam):
    # 20 x 8 = 160 less the island 12 x 2 = 136
    assert near(shadow_area(rect(-2, -8, 22, seam), holes=[rect(4, -5, 16, -3)]), 136)
    # 160 less a notch 4 x 2 in the far side = 152
    notch = [[-2, -8], [8, -8], [8, -6], [12, -6], [12, -8], [22, -8], [22, seam], [-2, seam]]
    assert near(shadow_area(notch), 152)


@pytest.mark.parametrize("seam", [0, 0.05, -0.05])
def test_slanting_ends_of_the_fill(seam):
    # ends from (4, 0) to (6, -8) and from (16, 0) to (14, -8), the near side moved along them: (12 + 8) / 2 x 8 = 80
    assert near(shadow_area([[6, -8], [14, -8], [16 + seam / 4, seam], [4 - seam / 4, seam]]), 80, 0.01)


@pytest.mark.parametrize("seam", [0, 0.05, -0.05])
@pytest.mark.parametrize("end, area", [(30, 96), (21, 88), (20, 80)])
def test_beyond_the_site_only_the_length_that_is_drawn_counts(seam, end, area):
    # the east side leans out, so the part (x 10 to 22) casts past the corner (20, 0): 8 m times its length on the fill
    site = [[0, 0], [20, 0], [24, 30], [0, 30]]
    got = shadow_area(rect(-2, -8, end, seam), site, [box("A", 10, 15, 22, 20, 3.6 * 23)])
    assert near(got, area, 0.01)


# ------------------------------------------------------------ second review: corner cuts with lines and fills mixed

CUT_SITE = [[3, 0], [30, 0], [30, 30], [0, 30], [0, 3]]
SOUTH_WAYS = {"fill": {"points": rect(-10, -8, 40, 0)}, "line": {"frontage": [[3, 0], [30, 0]]}}
WEST_WAYS = {"fill": {"points": rect(-6, -10, 0, 40)}, "line": {"frontage": [[0, 30], [0, 3]]}}


def cut_roads(south, west):
    return [{"name": "S", "legal_width": 8, **south}, {"name": "W", "legal_width": 6, **west}]


@pytest.mark.parametrize("west", ["fill", "line"])
@pytest.mark.parametrize("south", ["fill", "line"])
def test_corner_cut_is_the_same_for_fills_and_lines(south, west):
    roads = cut_roads(SOUTH_WAYS[south], WEST_WAYS[west])
    out = check(CUT_SITE, roads, [box("A", 10, 10, 20, 20, 20)])
    # both run on 3 m to (0, 0): 27 + 3 = 30; limits 30 x 8 / 2 = 120 and 30 x 6 / 2 = 90
    for road, limit in zip(out["roads"], (120, 90)):
        assert road["length_actual"] == 27 and road["L"] == 30
        assert [c["meet"] for c in road["chamfers"]] == [[0, 0]]
        assert any("taken as a corner cut" in w for w in road["warnings"])
        assert [s["limit"] for s in out["art164"]["shadow"] if s["road"] == road["name"]] == [limit]
    off = check(CUT_SITE, roads, NO_PARTS, chamfer_max_m=0)
    assert [r["L"] for r in off["roads"]] == [27, 27] and not any(r["chamfers"] for r in off["roads"])


@pytest.mark.parametrize("west", ["fill", "line"])
def test_corner_piece_in_the_line_the_user_gives_belongs_to_that_road(west):
    out = check(CUT_SITE, cut_roads({"frontage": [[0, 3], [3, 0], [30, 0]]}, {
        "fill": {"points": rect(-6, 3, 0, 40)}, "line": WEST_WAYS["line"]}[west]), NO_PARTS)
    south, west_road = out["roads"]
    assert near(south["L"], 27 + math.hypot(3, 3)) and west_road["L"] == 27
    for road in (south, west_road):
        assert not road["chamfers"] and sum("not taken as a corner cut" in w for w in road["warnings"]) == 1


def test_curved_corner_in_the_line_the_user_gives_is_said_once():
    turn_in = [[4 - 4 * math.cos(math.radians(a)), 4 - 4 * math.sin(math.radians(a))] for a in range(0, 91, 10)]
    site = [*turn_in, [30, 0], [30, 30], [0, 30]]
    out = check(site, cut_roads({"frontage": [*turn_in, [30, 0]]}, {"frontage": [[0, 30], [0, 4]]}), NO_PARTS)
    # nine chords of 2 x 4 x sin 5 degrees and 26 m
    assert near(out["roads"][0]["L"], 26 + 72 * math.sin(math.radians(5))) and out["roads"][1]["L"] == 26
    for road in out["roads"]:
        assert sum("not taken as a corner cut" in w for w in road["warnings"]) == 1


def test_shadow_on_a_curved_frontage_says_it_is_a_little_low():
    bulge = {"begIndex": 0, "endIndex": 1, "arcAngle": 0.4}
    out = check({"points": SITE, "arcs": [bulge]}, [{"name": "S", "legal_width": 8, "points": [
        [0, 0], [20, 0], [20, -12], [0, -12]], "arcs": [bulge]}], arc_sagitta_m=0.01)
    assert "arc_sagitta_m" in said(out)
    assert "arc_sagitta_m" not in said(check(SITE, [SOUTH]))
    assert "arc_sagitta_m" not in said(check(BENT_SITE, [BENT_ROAD]))
