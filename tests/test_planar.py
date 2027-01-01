"""The plane overlay behind the height ratio check, against areas worked out by hand and against a grid."""

import math
import random

from archicad_study_mcp.tools import planar as pl


def rect(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def areas(rings, classify):
    return {k: s.area for k, s in pl.overlay(rings, classify).items()}


def test_two_rectangles_split_into_three_parts():
    a, b = rect(0, 0, 4, 3), rect(2, 1, 6, 5)
    got = areas([a, b], lambda p: (pl.in_rings(p, [a]), pl.in_rings(p, [b])) if pl.in_rings(p, [a]) or pl.in_rings(p, [b]) else None)
    # overlap 2 x 2 = 4; a alone 12 - 4 = 8; b alone 16 - 4 = 12
    assert got == {(True, True): 4.0, (True, False): 8.0, (False, True): 12.0}


def test_shared_edges_and_a_hole():
    site, hole, left = rect(0, 0, 10, 10), rect(4, 4, 6, 6), rect(-5, 0, 5, 10)
    shapes = pl.overlay([site, hole, left], lambda p: ("in" if pl.in_rings(p, [left]) else "out")
                        if pl.in_rings(p, [site, hole]) else None)
    # left half 50 less half the hole 2; right half the same
    assert math.isclose(shapes["in"].area, 48) and math.isclose(shapes["out"].area, 48)
    whole = pl.overlay([site, hole, left], lambda p: 1 if pl.in_rings(p, [site, hole]) else None)[1]
    assert math.isclose(whole.area, 96) and len(whole.polygons()) == 1 and len(whole.polygons()[0]["holes"]) == 1
    assert len(whole.polygons()[0]["outline"]) == 4  # the cut by the third rectangle leaves no extra points


def test_union_of_overlapping_pieces_counts_once():
    pieces = [rect(0, 0, 2, 2), rect(1, 0, 3, 2), rect(1, 1, 2, 4), rect(0, 0, 2, 2)]
    got = areas(pieces, lambda p: 1 if any(pl.in_rings(p, [r]) for r in pieces) else None)
    assert math.isclose(got[1], 6 + 2)  # 3 x 2 strip and the 1 x 2 above it


def test_arc_points_stay_within_the_sagitta():
    pts = pl.arc_points((10, 0), (0, 10), math.pi / 2, 0.001)
    assert all(math.isclose(math.hypot(*p), 10) for p in pts)
    worst = max(10 - math.hypot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:]))
    assert 0 < worst <= 0.001


def test_random_overlays_match_a_grid():
    rnd = random.Random(7)
    worst = 0.0
    for _ in range(20):
        shapes = []
        for _ in range(rnd.randint(2, 5)):
            cx, cy, r, n = rnd.uniform(0, 10), rnd.uniform(0, 10), rnd.uniform(1, 5), rnd.randint(3, 7)
            turn = rnd.uniform(0, 6)
            shapes.append([(cx + r * math.cos(turn + 2 * math.pi * k / n), cy + r * math.sin(turn + 2 * math.pi * k / n))
                           for k in range(n)])
        def count(p):
            return sum(pl.in_rings(p, [s]) for s in shapes) or None
        got = areas(shapes, count)
        step = 0.1
        grid: dict = {}
        for i in range(-60, 160):
            for j in range(-60, 160):
                c = count(((i + 0.5) * step, (j + 0.5) * step))
                if c:
                    grid[c] = grid.get(c, 0) + step * step
        for k in set(got) | set(grid):  # an overlap smaller than a cell can miss every grid point
            worst = max(worst, abs(got.get(k, 0.0) - grid.get(k, 0.0)))
        # the grid is only good to about perimeter x step; the exact sum must match the shoelace areas
        assert math.isclose(sum(k * a for k, a in got.items()), sum(abs(pl.ring_area(s)) for s in shapes), rel_tol=1e-9)
    assert worst < 1.0
