"""Height ratio geometry against cases worked out by hand. Every case writes its hand calculation next to the
figure it checks. Method: domain/height-ratio-archicad.md."""

import math

import pytest

from archicad_study_mcp.tools import height_ratio_core as hr


def rect(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def close(a, b, tol=1e-6):
    return math.isclose(a, b, abs_tol=tol)


SITE = [rect(0, 0, 20, 30)]            # 20 m along the road, 30 m deep
SOUTH8 = {"name": "S", "polygon": [rect(-10, -8, 30, 0)], "legal_width": 8}


def run(site, roads, parts, **kw):
    kw = {"volume_control": True, "method_15": "both", "ratio": 1.5} | kw
    return hr.review(site, roads, [{"name": n, "rings": [r], "height": h} for n, r, h in parts], **kw)


def zone_areas(out):
    got: dict = {}
    for z in out["zones"]:
        got[z["road"]] = got.get(z["road"], 0.0) + z["area"]
    return got


# ------------------------------------------------------------ one road

def test_one_road_rectangle_on_the_building_line():
    out = run(SITE, [SOUTH8], [("A", rect(2, 0, 18, 10), 28.8)])
    road = out["roads"][0]
    # the fill is 8 m wide along the whole 20 m of the south edge
    assert close(road["measured"]["least"]["width"], 8) and close(road["measured"]["mean_along_site"], 8)
    assert close(road["L"], 20) and out["zones"][0]["kind"] == "only_road" and close(out["site_area"], 600)
    part = out["parts"][0]
    # 第 164 條: D = 0, allowed = 3.6 x (8 + 0) = 28.8 = H, exactly at the limit
    assert close(part["art164"]["allowed"], 28.8) and close(part["art164"]["margin"], 0)
    assert part["art164"]["within_limit"] and part["art164"]["point"][1] == 0
    # 第 14 條: 1.5 x 8 + 6 = 18 < 28.8
    assert close(part["art14"]["allowed"], 18) and not part["art14"]["within_limit"]
    # opposite boundary: nearest distance 8 + 0, 1.5 x 8 = 12
    assert close(part["opposite_ratio"]["allowed"], 12) and close(part["opposite_ratio"]["distance"], 8)
    # shadow: depth 28.8 / 3.6 = 8 m, exactly to the opposite boundary; As = 16 x 8 = 128; limit 20 x 8 / 2 = 80
    sh = out["art164"]["shadow"][0]
    assert close(sh["As"], 128) and close(sh["limit"], 80) and not sh["within_limit"]
    assert close(sh["deepest"]["depth_beyond_building_line"], 8) and not sh["deepest"]["beyond_opposite_boundary"]


def test_one_road_set_back():
    # set back 4 m, H = 36: allowed 3.6 x (8 + 4) = 43.2; shadow depth 36 / 3.6 - 4 = 6 m; As = 10 x 6 = 60 <= 80
    out = run(SITE, [SOUTH8], [("A", rect(5, 4, 15, 14), 36)])
    part, sh = out["parts"][0], out["art164"]["shadow"][0]
    assert close(part["art164"]["allowed"], 43.2) and close(part["art164"]["D"], 4)
    assert close(sh["As"], 60) and sh["within_limit"] and close(sh["margin"], 20)
    assert close(sh["deepest"]["depth_beyond_building_line"], 6)
    # opposite boundary: 1.5 x (8 + 4) = 18
    assert close(part["opposite_ratio"]["allowed"], 18)


def test_shadow_area_exactly_at_the_limit_and_just_over():
    # 16 m wide on the line, depth 5: As = 16 x 5 = 80 = 20 x 8 / 2; H = 5 x 3.6 = 18
    at = run(SITE, [SOUTH8], [("A", rect(2, 0, 18, 10), 18)])["art164"]["shadow"][0]
    assert close(at["As"], 80) and at["within_limit"] and close(at["margin"], 0)
    over = run(SITE, [SOUTH8], [("A", rect(2, 0, 18, 10), 18.036)])["art164"]["shadow"][0]
    assert close(over["As"], 16 * 5.01) and not over["within_limit"]


def test_shadow_beyond_the_opposite_boundary_counts_only_on_the_road():
    # H = 36 on the line: depth 10 > 8. On the road only 8 m counts: As = 16 x 8 = 128; over by 2 m
    out = run(SITE, [SOUTH8], [("A", rect(2, 0, 18, 10), 36)])
    sh = out["art164"]["shadow"][0]
    assert close(sh["As"], 128) and sh["deepest"]["beyond_opposite_boundary"] and close(sh["deepest"]["over_by"], 2)
    assert not out["art164"]["slope_within_limit"]


def test_open_space_opposite_doubles_the_limit_only_when_stated():
    road = SOUTH8 | {"open_space_opposite": True}
    sh = run(SITE, [road], [("A", rect(2, 0, 18, 10), 28.8)])["art164"]["shadow"][0]
    # limit 20 x 8 = 160 >= 128
    assert close(sh["limit"], 160) and sh["within_limit"] and sh["limit_formula"] == "L x Sw"


def test_two_buildings_of_different_height_overlap_once():
    # low: x 0..12 on the line, H 18 -> depth 5; tall: x 8..20, set back 2, H 28.8 -> depth 8 - 2 = 6
    # on the road: 12 x 5 + 12 x 6 - overlap 4 x 5 = 60 + 72 - 20 = 112
    out = run(SITE, [SOUTH8], [("low", rect(0, 0, 12, 8), 18), ("tall", rect(8, 2, 20, 12), 28.8)])
    assert close(out["art164"]["shadow"][0]["As"], 112)


def test_l_shaped_building():
    # L: 16 x 4 slab on the line plus a 6 x 8 wing behind, H 18: only the front edge reaches the road. As = 16 x 5
    ell = [(2, 0), (18, 0), (18, 4), (8, 4), (8, 12), (2, 12)]
    out = run(SITE, [SOUTH8], [("L", ell, 18)])
    assert close(out["art164"]["shadow"][0]["As"], 80)
    # the wing corner at y = 12: allowed 3.6 x (8 + 12) = 72
    far = [p for p in out["parts"][0]["pieces"][0]["points"] if p["point"][1] == 12][0]
    assert close(far["art164"]["allowed"], 72)


def test_road_of_6_m_and_the_9_m_depth():
    road = {"name": "S", "polygon": [rect(-10, -6, 30, 0)], "legal_width": 6}
    # 第 14 條: 1.5 x 6 + 6 = 15; 第 2 項: centre line is 3 m out, so 3.5 - 3 = 0.5 m inside the boundary
    out = run(SITE, [road], [("front", rect(2, 0.2, 18, 8), 12), ("back", rect(2, 0.5, 18, 8), 12)],
              volume_control=False, method_15="article14")
    front, back = (p["pieces"][0] for p in out["parts"])
    assert close(front["art14"]["allowed"], 15) and front["art14"]["within_limit"]
    assert close(front["art14_para2"]["depth_from_boundary"], 0.5)
    assert front["art14_para2"]["part_reaches_it"] and front["art14_para2"]["within_limit"] is False
    assert not back["art14_para2"]["part_reaches_it"] and back["art14_para2"]["within_limit"] is None
    assert not out["art14"]["para2_within_limit"] and "opposite_ratio" not in out


def test_slanted_building_line():
    # the road boundary runs from (0, 0) to (20, 10); road 8 m wide on its south-east side
    ux, uy = 20 / math.hypot(20, 10), 10 / math.hypot(20, 10)
    site = [[(0, 0), (20, 10), (20, 40), (0, 40)]]
    far = [(20 + 8 * uy, 10 - 8 * ux), (8 * uy, -8 * ux)]
    road = {"name": "R", "polygon": [[(0, 0), (20, 10), *far]], "legal_width": 8}
    out = run(site, [road], [("A", rect(5, 15, 15, 25), 30)])
    # nearest corner (15, 15): D = |20 x 15 - 10 x 15| / sqrt(500) = 150 / 22.3607 = 6.7082
    part = out["parts"][0]
    assert close(part["art164"]["D"], 150 / math.sqrt(500)) and part["art164"]["point"] == [15, 15]
    assert close(part["art164"]["allowed"], 3.6 * (8 + 150 / math.sqrt(500)))
    assert close(out["roads"][0]["L"], math.sqrt(500))
    # shadow: 30 / 3.6 = 8.3333 m square to the line; the building is 6.7082 m and more away. The part of the
    # square within 8.3333 m of the line is a triangle at corner (15, 15) with height h = 8.3333 - 6.7082 = 1.6251
    # measured square to the line; its sides run along x and y, so its area is h^2 / (2 sin a cos a) with
    # tan a = 1/2: h^2 / 0.8. That triangle moved to the line lies on the road: As = 1.6251^2 / 0.8 = 3.3013
    h = 30 / 3.6 - 150 / math.sqrt(500)
    assert close(out["art164"]["shadow"][0]["As"], h * h / 0.8, 1e-6)


def test_opposite_boundary_not_parallel_uses_the_least_distance():
    # site-side line y = 0; opposite boundary from (-10, -6) to (30, -10): the road widens to the east.
    road = {"name": "S", "polygon": [[(-10, 0), (-10, -6), (30, -10), (30, 0)]]}
    out = run(SITE, [road], [("A", rect(0, 0, 10, 10), 9)], method_15="opposite_ratio")
    info = out["roads"][0]
    # width square to the site line: 7 at x = 0 and 9 at x = 20, mean 8; no legal width, so the least 7 is used
    assert close(info["measured"]["least"]["width"], 7) and close(info["measured"]["greatest"]["width"], 9)
    assert close(info["measured"]["mean_along_site"], 8) and close(info["width"], 7)
    assert info["estimated_from_shapes"] and "not the legal width" in info["width_basis"]
    # corner (0, 0): square to the site line the road is 7 m, but the least distance to the opposite line is
    # 7 x cos(atan(0.1)) = 7 / sqrt(1.01) = 6.9653; allowed = 1.5 x 6.9653
    part = out["parts"][0]["opposite_ratio"]
    assert close(part["distance"], 7 / math.sqrt(1.01)) and close(part["allowed"], 10.5 / math.sqrt(1.01))
    assert part["point"] == [0, 0]


# ------------------------------------------------------------ 第 16 條 zones

def four_roads(w1=20, w2=12, w3=8, w4=6, size=60.0):
    """A square site with a road on each side, as in 圖 16-(1): W1 north, W2 west, W3 east, W4 south."""
    s = size
    return [rect(0, 0, s, s)], [
        {"name": "W1", "polygon": [rect(-30, s, s + 30, s + w1)], "legal_width": w1},
        {"name": "W2", "polygon": [rect(-w2, -30, 0, s + 30)], "legal_width": w2},
        {"name": "W3", "polygon": [rect(s, -30, s + w3, s + 30)], "legal_width": w3},
        {"name": "W4", "polygon": [rect(-30, -w4, s + 30, 0)], "legal_width": w4}]


def test_four_roads_as_in_figure_16_1():
    site, roads = four_roads()
    out = run(site, roads, [])
    assert out["ranking"] == ["W1", "W2", "W3", "W4"]
    # B1: 2 x 20 = 40 > 30, so 30 m deep from the north: 60 x 30 = 1800
    # below it (y < 30) the centre bands are: west 10 - 6 = 4 m, east 10 - 4 = 6 m, south 10 - 3 = 7 m
    # W2 takes what lies within 2 x 12 = 24 m of the west boundary: the west band 4 x 30 = 120
    #   and the south band from x = 4 to 24: 20 x 7 = 140 -> 260
    # W3 within 2 x 8 = 16 m of the east boundary: the east band 6 x 30 = 180 and the south band x 44..54: 10 x 7 -> 250
    # W4 within 2 x 6 = 12 m of the south boundary: the rest of the south band x 24..44: 20 x 7 = 140
    # everything else returns to W1: 3600 - 260 - 250 - 140 = 2950
    got = zone_areas(out)
    assert close(got["W2"], 260) and close(got["W3"], 250) and close(got["W4"], 140) and close(got["W1"], 2950)
    assert "differs_from_knowledge_base" not in out
    kinds = {(z["road"], z["kind"]): z["area"] for z in out["zones"]}
    assert close(kinds["W1", "within_widest"], 1800) and close(kinds["W1", "beyond_all"], 1150)


def test_own_centre_band_reading_differs():
    site, roads = four_roads()
    got = zone_areas(run(site, roads, [], scope="own"))
    # each road keeps only its own centre band: W2 4 x 30 = 120; W3 6 x 30 = 180 less nothing;
    # W4 the south band 7 m deep between them, x 4..54 = 50 x 7 = 350
    assert close(got["W2"], 120) and close(got["W3"], 180) and close(got["W4"], 350)


def test_narrow_road_leaves_land_the_knowledge_base_gives_to_the_last_road():
    # W1 = 10 north (2 W = 20), W2 = 3 west: its centre band is 10 - 1.5 = 8.5 m deep, twice its width only 6 m
    site = [rect(0, 0, 30, 50)]
    roads = [{"name": "W1", "polygon": [rect(-20, 50, 50, 60)], "legal_width": 10},
             {"name": "W2", "polygon": [rect(-3, -20, 0, 70)], "legal_width": 3}]
    out = run(site, roads, [])
    got = zone_areas(out)
    # below y = 30: W2 takes 6 x 30 = 180. The strip from 6 to 8.5 m, 2.5 x 30 = 75, is in the centre band but
    # beyond 2 W2: 第 16 條第 3 款 gives it to W1; the knowledge base gives it to W2.
    assert close(got["W2"], 180) and close(got["W1"], 1500 - 180)
    diff = out["differs_from_knowledge_base"]
    assert close(diff["area"], 75) and diff["given_to"] == "W1" and diff["knowledge_base_gives_to"] == "W2"


def test_site_shallower_than_twice_the_widest_road_as_in_figure_16_3():
    # d = 25 <= 2 W1 = 30 and <= 30: the whole site takes W1
    site = [rect(0, 0, 40, 25)]
    roads = [{"name": "W1", "polygon": [rect(-20, 25, 60, 40)], "legal_width": 15},
             {"name": "W2", "polygon": [rect(-6, -20, 0, 60)], "legal_width": 6}]
    got = zone_areas(run(site, roads, []))
    assert close(got["W1"], 1000) and "W2" not in got


def test_three_roads_under_7_m_as_in_figure_16_2():
    # W1 = 12 south, W2 = 6 north, W3 = 4 west; site 40 x 60
    site = [rect(0, 0, 40, 60)]
    roads = [{"name": "W1", "polygon": [rect(-20, -12, 60, 0)], "legal_width": 12},
             {"name": "W2", "polygon": [rect(-20, 60, 60, 66)], "legal_width": 6},
             {"name": "W3", "polygon": [rect(-4, -20, 0, 80)], "legal_width": 4}]
    out = run(site, roads, [("north", rect(10, 59.6, 20, 60), 12), ("west", rect(0, 40, 5, 45), 12)],
              volume_control=False, method_15="article14")
    got = zone_areas(out)
    # W1: 24 m deep, 40 x 24 = 960. Above y = 24: north band 10 - 3 = 7 m (y 53..60), west band 10 - 2 = 8 m.
    # W2 within 12 m of the north boundary: north band 40 x 7 = 280 and the west band y 48..53: 8 x 5 = 40 -> 320
    # W3 within 8 m of the west boundary: west band y 24..48: 8 x 24 = 192
    # W1 keeps the rest: 2400 - 320 - 192 = 1888
    assert close(got["W2"], 320) and close(got["W3"], 192) and close(got["W1"], 1888)
    north, west = (p["pieces"][0] for p in out["parts"])
    # H2' and H3': 3.5 - 3 = 0.5 m from the north boundary, 3.5 - 2 = 1.5 m from the west boundary
    assert north["road"] == "W2" and close(north["art14_para2"]["depth_from_boundary"], 0.5)
    assert north["art14_para2"]["part_reaches_it"] and close(north["art14"]["allowed"], 15)
    assert west["road"] == "W3" and close(west["art14_para2"]["depth_from_boundary"], 1.5)
    assert close(west["art14"]["allowed"], 12) and west["art14_para2"]["within_limit"] is False


def test_existing_lane_excluded_as_in_figure_14_3():
    # W1 = 12 north, W2 = 6 planned road west, W3 = 5 existing lane south which the user excludes (第 8 條)
    site = [rect(0, 0, 30, 50)]
    roads = [{"name": "W1", "polygon": [rect(-20, 50, 50, 62)], "legal_width": 12},
             {"name": "W2", "polygon": [rect(-6, -20, 0, 70)], "legal_width": 6},
             {"name": "W3", "polygon": [rect(-20, -5, 50, 0)], "legal_width": 5, "exclude": True}]
    out = run(site, roads, [])
    got = zone_areas(out)
    # W1 24 m deep: 30 x 24 = 720; W2: 7 m band below it, 7 x 26 = 182; the rest stays with W1, nothing for W3
    assert close(got["W2"], 182) and close(got["W1"], 1500 - 182) and "W3" not in got
    assert out["roads"][2]["excluded"] and out["ranking"] == ["W1", "W2"]


def test_two_roads_meeting_at_a_slant():
    # W1 = 10 along the south edge y = 0; W2 = 6 along the west edge, which leans: from (0, 0) to (10, 40)
    site = [[(0, 0), (40, 0), (40, 40), (10, 40)]]
    nx, ny = -40 / math.hypot(10, 40), 10 / math.hypot(10, 40)   # outward normal of the west edge
    west = [(0, 0), (10, 40), (10 + 6 * nx, 40 + 6 * ny), (6 * nx, 6 * ny)]
    roads = [{"name": "W1", "polygon": [rect(-20, -10, 60, 0)], "legal_width": 10},
             {"name": "W2", "polygon": [west], "legal_width": 6}]
    got = zone_areas(run(site, roads, []))
    # W1: y <= 20. W2: above y = 20, within 10 - 3 = 7 m of the west edge: a parallelogram with horizontal width
    # 7 / cos(a), a = atan(10/40): 7 x sqrt(17) / 4 = 7.2155, height 20 -> 144.31
    assert close(got["W2"], 20 * 7 * math.sqrt(17) / 4)
    assert close(got["W1"] + got["W2"], 1400)   # trapezoid (40 + 30) / 2 x 40


def test_equal_widths_one_road_six_roads_and_a_site_with_a_hole():
    site, roads = four_roads(10, 10, 8, 6)
    out = run(site, roads, [])
    assert "equal width" in out["warnings"][0] and out["ranking"][:2] == ["W1", "W2"]
    assert run(site, roads, [], road_order=["W2", "W1", "W3", "W4"])["ranking"][0] == "W2"
    with pytest.raises(hr.HeightRatioError):
        run(site, roads, [], road_order=["W2", "W1"])
    # six roads: a hexagon, one road per side, widths 20 down to 5
    hexagon = [(40 * math.cos(math.pi / 3 * k), 40 * math.sin(math.pi / 3 * k)) for k in range(6)]
    six = [{"name": f"R{k}", "frontage": [[hexagon[k], hexagon[(k + 1) % 6]]], "legal_width": 20 - 3 * k}
           for k in range(6)]
    got = zone_areas(run([hexagon], six, []))
    assert close(sum(got.values()), 1.5 * math.sqrt(3) * 40 * 40) and "R0" in got and len(got) >= 5
    # a hole in the site is left out of every zone
    holed = [rect(0, 0, 20, 30), rect(8, 10, 12, 14)]
    assert close(run(holed, [SOUTH8], [])["site_area"], 600 - 16)


def test_notched_site():
    # an L-shaped site: the notch is the north-east corner. W1 = 10 south, W2 = 6 west
    site = [[(0, 0), (40, 0), (40, 25), (20, 25), (20, 50), (0, 50)]]
    roads = [{"name": "W1", "polygon": [rect(-20, -10, 60, 0)], "legal_width": 10},
             {"name": "W2", "polygon": [rect(-6, -20, 0, 70)], "legal_width": 6}]
    got = zone_areas(run(site, roads, []))
    # W1: 20 m deep, 800. W2: 7 m wide from y = 20 to 50: 210. Rest to W1: 5 x 40 + 25 x 20 - 210 + ... = 1500 - 210
    assert close(got["W2"], 210) and close(got["W1"], 40 * 25 + 20 * 25 - 210)


def test_building_across_two_zones_is_checked_against_each_road():
    site = [rect(0, 0, 30, 50)]
    roads = [{"name": "W1", "polygon": [rect(-20, 50, 50, 60)], "legal_width": 10},
             {"name": "W2", "polygon": [rect(-6, -20, 0, 70)], "legal_width": 6}]
    # W1 zone: y >= 30. W2 zone: x <= 7 below y = 30. The building x 2..12, y 20..40 lies in three pieces.
    out = run(site, roads, [("A", rect(2, 20, 12, 40), 30)], method_15="none")
    pieces = {(p["road"], p["zone"]): p for p in out["parts"][0]["pieces"]}
    # in W2's zone the nearest point to W2 is x = 2: 3.6 x (6 + 2) = 28.8 < 30
    w2 = pieces["W2", "within_next"]
    assert close(w2["area"], 5 * 10) and close(w2["art164"]["allowed"], 28.8) and not w2["art164"]["within_limit"]
    # in W1's band the nearest point to W1 is y = 40: 3.6 x (10 + 10) = 72
    assert close(pieces["W1", "within_widest"]["art164"]["allowed"], 72)
    # the piece beyond both (x 7..12, y 20..30) goes back to W1: nearest y = 30, 3.6 x (10 + 20) = 108
    assert close(pieces["W1", "beyond_all"]["art164"]["allowed"], 108)
    # shadow on W2 from its own zone only: depth 30 / 3.6 - 2 = 6.3333 over 10 m -> 63.33, beyond the 6 m road:
    # only 6 m counts: 60. Whole building: the same strip but 20 m long: 120
    by_zone = {s["road"]: s for s in out["art164"]["shadow"]}
    whole = {s["road"]: s for s in out["art164"]["shadow_whole_building"]}
    assert close(by_zone["W2"]["As"], 60) and close(whole["W2"]["As"], 120)
    assert by_zone["W2"]["deepest"]["beyond_opposite_boundary"]


# ------------------------------------------------------------ road shapes

def test_corner_cut_runs_both_roads_on_to_where_they_meet():
    # a 5 m x 5 m corner cut at the south-west corner; roads south (10) and west (8)
    site = [[(5, 0), (40, 0), (40, 30), (0, 30), (0, 5)]]
    roads = [{"name": "S", "polygon": [rect(-20, -10, 60, 0)], "legal_width": 10},
             {"name": "W", "polygon": [rect(-8, -20, 0, 50)], "legal_width": 8}]
    out = run(site, roads, [])
    south, west = out["roads"]
    # actual 35 and 25; run on to the meeting point (0, 0): 40 and 30
    assert close(south["length_actual"], 35) and close(south["length_to_corner_meet"], 40) and close(south["L"], 40)
    assert close(west["length_actual"], 25) and close(west["length_to_corner_meet"], 30)
    assert close(south["chamfers"][0]["length"], math.sqrt(50)) and south["chamfers"][0]["meet"] == [0, 0]
    assert close(run(site, roads, [], length_basis="actual")["roads"][0]["L"], 35)
    assert close(run(site, roads, [], chamfer_max=0)["roads"][0]["length_to_corner_meet"], 35)
    # the cut belongs to neither road: zones are measured from the two straight lines
    got = zone_areas(out)
    # W: below... S is widest: 20 m deep. W: 10 - 4 = 6 m band above y = 20: 6 x 10 = 60
    assert close(got["W"], 60)


def test_corner_cut_where_the_roads_meet_at_a_slant():
    # south edge along y = 0, west edge leaning from (0, 0) to (10, 40); cut 4 m off each
    k = 4 / math.hypot(10, 40)
    site = [[(4, 0), (40, 0), (40, 40), (10, 40), (10 * k, 40 * k)]]
    nx, ny = -40 / math.hypot(10, 40), 10 / math.hypot(10, 40)
    west = [(-5, -20), (15, 60), (15 + 6 * nx, 60 + 6 * ny), (-5 + 6 * nx, -20 + 6 * ny)]
    roads = [{"name": "S", "polygon": [rect(-20, -10, 60, 0)], "legal_width": 10},
             {"name": "W", "polygon": [west], "legal_width": 6}]
    south, w = run(site, roads, [])["roads"]
    assert close(south["length_actual"], 36) and close(south["length_to_corner_meet"], 40)
    assert close(w["length_actual"], math.hypot(10, 40) - 4) and close(w["length_to_corner_meet"], math.hypot(10, 40))
    assert all(abs(v) < 1e-6 for v in w["chamfers"][0]["meet"])


def test_bent_road_measured_as_it_is_and_straightened():
    # the site-side line bends at (20, 0): (0, 0) -> (20, 0) -> (40, 5); the fill is 8 m wide square to each piece
    u = (20 / math.hypot(20, 5), 5 / math.hypot(20, 5))
    far = [(40 + 8 * u[1], 5 - 8 * u[0]), (20 + 8 * u[1] * 0, -8), (0, -8)]
    far[1] = (20 + 8 * math.tan(math.atan2(5, 20) / 2), -8)   # where the two offset lines meet
    site = [[(0, 0), (20, 0), (40, 5), (40, 40), (0, 40)]]
    road = {"name": "R", "polygon": [[(0, 0), (20, 0), (40, 5), *far]]}
    out = run(site, [road], [])
    info = out["roads"][0]
    assert close(info["measured"]["least"]["width"], 8) and close(info["length_actual"], 20 + math.hypot(20, 5))
    straight = info["straightened"]
    # head to tail: (0, 0) to (40, 5), length sqrt(1625) = 40.311; the bend is 20 x 5 / 40.311 = 2.4807 m off it
    assert close(straight["length"], math.sqrt(1625)) and close(straight["largest_offset"], 100 / math.sqrt(1625))
    used = run(site, [road | {"straighten": True}], [])["roads"][0]
    assert close(used["L"], math.sqrt(1625)) and close(used["width"], straight["width"])
    assert len(used["lines"][0]) == 2


def test_fill_with_a_side_street_and_a_gap():
    # the fill is 0.2 m away from the site (a sliver of leftover land) and has a side street opposite x 8..12
    fill = [(-10, -0.2), (-10, -8.2), (8, -8.2), (8, -30), (12, -30), (12, -8.2), (30, -8.2), (30, -0.2)]
    out = run(SITE, [{"name": "S", "polygon": [fill]}], [])
    info = out["roads"][0]
    # width from the site line: 8.2 where the road is, 30 across the side street
    assert close(info["measured"]["least"]["width"], 8.2) and close(info["measured"]["greatest"]["width"], 30)
    assert any("varies" in w for w in info["warnings"]) and close(info["length_actual"], 20)
    # mean along the site: (16 x 8.2 + 4 x 30) / 20 = 12.56
    assert close(info["measured"]["mean_along_site"], 12.56)
    with pytest.raises(hr.HeightRatioError, match="does not adjoin"):
        run(SITE, [{"name": "S", "polygon": [rect(-10, -9, 30, -1)]}], [])


def test_road_from_several_fills_is_refused_as_two_names_but_lines_can_be_given():
    # the user can always give the boundary line and the width instead of a fill
    road = {"name": "S", "frontage": [[(0, 0), (20, 0)]], "legal_width": 8}
    out = run(SITE, [road], [("A", rect(2, 0, 18, 10), 28.8)])
    assert close(out["art164"]["shadow"][0]["As"], 128) and out["roads"][0]["measured"] is None
    with pytest.raises(hr.HeightRatioError, match="legal_width"):
        run(SITE, [{"name": "S", "frontage": [[(0, 0), (20, 0)]]}], [])
    with pytest.raises(hr.HeightRatioError, match="own name"):
        run(SITE, [road, road], [])


def test_green_belt_in_the_road_is_capped_at_twice_the_near_side():
    # 第 14 條第 1 項第 5 款: near side 8, the far side 12: 8 + 12 = 20 but at most 2 x 8 = 16
    out = run(SITE, [SOUTH8 | {"other_side_width": 12}], [])
    assert close(out["roads"][0]["width"], 16) and close(out["roads"][0]["article_14_item_5"]["sum"], 20)


def test_whole_fill_mean():
    assert close(hr.whole_fill_mean([rect(0, 0, 50, 6)]), 6)


# ------------------------------------------------------------ one road drawn as several fills

def south_parcels(cuts, gap=0.0, far=-8.0):
    """The 8 m south road as parcels side by side, cut at the x values given, each pair `gap` apart."""
    xs = [-10, *cuts, 30]
    return [[rect(a + (gap / 2 if n else 0), far, b - (gap / 2 if n < len(xs) - 2 else 0), 0)]
            for n, (a, b) in enumerate(zip(xs, xs[1:]))]


def test_road_of_three_parcels_equals_one_fill():
    one = run(SITE, [SOUTH8], [("A", rect(5, 4, 15, 14), 36)])
    out = run(SITE, [{"name": "S", "polygons": south_parcels([5, 12]), "legal_width": 8}],
              [("A", rect(5, 4, 15, 14), 36)])
    road = out["roads"][0]
    # three parcels 15 + 7 + 18 = 40 m long and 8 m wide: one area of 320 m2, one outline, no gap closed
    assert road["merged_fills"] == {"fills": 3, "joined_into_one_area": True, "widest_gap_closed": 0.0,
                                    "area": pytest.approx(320), "outlines": 1}
    # the parcel lines inside the road are no opposite boundary: the width is 8 m all along, and L = 20
    assert close(road["measured"]["least"]["width"], 8) and close(road["measured"]["greatest"]["width"], 8)
    assert close(road["L"], 20) and road["measured"]["no_opposite_length"] == 0
    assert close(out["art164"]["shadow"][0]["As"], one["art164"]["shadow"][0]["As"]) and close(
        out["art164"]["shadow"][0]["As"], 60)


def test_parcels_with_small_gaps_and_overlaps_are_joined_and_reported():
    # 0.1 m slivers between the parcels: closed, and said so
    out = run(SITE, [{"name": "S", "polygons": south_parcels([5, 12], gap=0.1)}], [])
    road = out["roads"][0]
    assert close(road["merged_fills"]["widest_gap_closed"], 0.1) and close(road["merged_fills"]["area"], 320)
    assert any("gaps up to 0.100 m" in w for w in road["warnings"])
    assert close(road["measured"]["least"]["width"], 8) and close(road["measured"]["greatest"]["width"], 8)
    # overlapping parcels count once: x -10..8 and 6..30
    over = run(SITE, [{"name": "S", "polygons": [[rect(-10, -8, 8, 0)], [rect(6, -8, 30, 0)]]}], [])["roads"][0]
    assert close(over["merged_fills"]["area"], 320) and over["merged_fills"]["widest_gap_closed"] == 0
    # parcels of different depth: the road narrows from 8 m to 6 m at x = 10, least 6, mean (10 x 8 + 10 x 6) / 20 = 7
    step = run(SITE, [{"name": "S", "polygons": [[rect(-10, -8, 10, 0)], [rect(10, -6, 30, 0)]]}], [])["roads"][0]
    assert close(step["measured"]["least"]["width"], 6) and close(step["measured"]["mean_along_site"], 7)
    # a single fill in the list is the same as one fill
    assert "merged_fills" not in run(SITE, [{"name": "S", "polygons": [[rect(-10, -8, 30, 0)]]}], [])["roads"][0]


def test_parcels_too_far_apart_are_named_not_dropped():
    # a 1 m gap is more than gap_m = 0.3: refused, with the fills and the distance
    with pytest.raises(hr.HeightRatioError) as err:
        run(SITE, [{"name": "S", "polygons": south_parcels([5, 12], gap=1.0)}], [])
    text = str(err.value)
    assert "[[1], [2], [3]]" in text and "1.000 m apart" in text and "gap_m = 0.3" in text
    assert "Nothing was left out" in text
    # two join, the third is far away on the other side of the site
    with pytest.raises(hr.HeightRatioError, match=r"\[\[1, 2\], \[3\]\]"):
        run(SITE, [{"name": "S", "polygons": [[rect(-10, -8, 8, 0)], [rect(8, -8, 30, 0)], [rect(-10, 30, 30, 38)]]}],
            [])
    # the user can accept the gap by raising gap_m
    out = run(SITE, [{"name": "S", "polygons": south_parcels([5, 12], gap=1.0)}], [], gap=1.2)
    assert close(out["roads"][0]["merged_fills"]["widest_gap_closed"], 1.0)


def test_parcels_in_any_order_turned_and_moved_give_the_same_road():
    parts = [("A", rect(5, 4, 15, 14), 36)]
    base = run(SITE, [{"name": "S", "polygons": south_parcels([5, 12], gap=0.1)}], parts)

    def turned(ring, reverse):
        c, s = math.cos(0.7), math.sin(0.7)
        pts = [(x * c - y * s + 250000.0 - 250000.0 + 300, x * s + y * c - 120) for x, y in ring]
        return pts[::-1] if reverse else pts

    for order, reverse in (((2, 0, 1), False), ((1, 2, 0), True)):
        parcels = south_parcels([5, 12], gap=0.1)
        got = hr.review([turned(SITE[0], reverse)],
                        [{"name": "S", "polygons": [[turned(parcels[k][0], reverse)] for k in order]}],
                        [{"name": "A", "rings": [turned(parts[0][1], reverse)], "height": 36}],
                        volume_control=True, method_15="both", ratio=1.5)
        for a, b in ((got["roads"][0]["width"], base["roads"][0]["width"]),
                     (got["roads"][0]["L"], base["roads"][0]["L"]),
                     (got["roads"][0]["merged_fills"]["area"], base["roads"][0]["merged_fills"]["area"]),
                     (got["roads"][0]["merged_fills"]["widest_gap_closed"], 0.1),
                     (got["art164"]["shadow"][0]["As"], base["art164"]["shadow"][0]["As"]),
                     (got["parts"][0]["art164"]["allowed"], base["parts"][0]["art164"]["allowed"])):
            assert close(a, b, 1e-6)


def test_l_shaped_road_from_two_parcels_at_a_corner():
    # the south road and the piece of it that runs on past the corner are two parcels meeting along x = 20
    out = run(SITE, [{"name": "S", "polygons": [[rect(-10, -8, 20, 0)], [rect(20, -8, 40, 0)]], "legal_width": 8},
                     {"name": "E", "polygons": [[rect(20, 0, 26, 15)], [rect(20, 15, 26, 40)]], "legal_width": 6}], [])
    south, east = out["roads"]
    assert close(south["L"], 20) and close(east["L"], 30) and close(east["measured"]["least"]["width"], 6)
