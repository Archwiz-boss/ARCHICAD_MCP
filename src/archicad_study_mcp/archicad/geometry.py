"""Plane geometry for takeoffs. All inputs and outputs are SI (metres, radians)."""

from __future__ import annotations

import math


def _pts(outline: list[dict]) -> list[tuple[float, float]]:
    pts = [(float(p["x"]), float(p["y"])) for p in outline or []]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts


def _arc_map(arcs: list[dict] | None) -> dict[tuple[int, int], float]:
    return {(int(a["begIndex"]), int(a["endIndex"])): float(a["arcAngle"]) for a in arcs or []}


def _edge_arc(arcs: dict[tuple[int, int], float], i: int, j: int) -> float:
    if (i, j) in arcs:
        return arcs[(i, j)]
    if (j, i) in arcs:
        return -arcs[(j, i)]
    return 0.0


def arc_length(chord: float, angle: float) -> float:
    a = abs(angle)
    if a < 1e-12 or chord == 0:
        return chord
    return chord * a / (2 * math.sin(a / 2))


def segment_area(chord: float, angle: float) -> float:
    a = abs(angle)
    if a < 1e-12 or chord == 0:
        return 0.0
    r = chord / (2 * math.sin(a / 2))
    return r * r / 2 * (a - math.sin(a))


def ring(outline: list[dict], arcs: list[dict] | None = None) -> tuple[float, float]:
    """(area, perimeter) of one closed ring, arcs included. Area is positive."""
    pts = _pts(outline)
    n = len(pts)
    if n < 3:
        return 0.0, 0.0
    amap = _arc_map(arcs)
    signed = 0.0
    perim = 0.0
    bulge = 0.0
    for i in range(n):
        j = (i + 1) % n
        (x1, y1), (x2, y2) = pts[i], pts[j]
        signed += x1 * y2 - x2 * y1
        chord = math.hypot(x2 - x1, y2 - y1)
        ang = _edge_arc(amap, i, j)
        perim += arc_length(chord, ang)
        # positive angle = arc on the right-hand side of i -> j
        bulge += math.copysign(segment_area(chord, ang), ang) if ang else 0.0
    signed /= 2
    ccw = signed > 0
    area = abs(signed) + (bulge if ccw else -bulge)
    return abs(area), perim


def polygon(outline: list[dict], arcs: list[dict] | None = None, holes: list[dict] | None = None) -> dict:
    """Area (outline minus holes) and perimeter (outline plus hole edges)."""
    area, perim = ring(outline, arcs)
    hole_area = hole_perim = 0.0
    for h in holes or []:
        ha, hp = ring(h.get("polygonOutline") or h.get("polygonCoordinates") or [], h.get("polygonArcs"))
        hole_area += ha
        hole_perim += hp
    return {"area_m2": area - hole_area, "perimeter_m": perim + hole_perim,
            "outline_perimeter_m": perim, "hole_perimeter_m": hole_perim}


def wall_length(details: dict) -> float | None:
    """Reference-line length of a straight or curved wall; None for shapes not handled."""
    b, e = details.get("begCoordinate"), details.get("endCoordinate")
    if not b or not e:
        return None
    chord = math.hypot(float(e["x"]) - float(b["x"]), float(e["y"]) - float(b["y"]))
    ang = details.get("arcAngle") or 0.0
    return arc_length(chord, float(ang))


def point_in_ring(x: float, y: float, outline: list[dict]) -> bool:
    """Even-odd test on the straight-edged outline (arcs ignored)."""
    pts = _pts(outline)
    inside = False
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def distance_to_ring(x: float, y: float, outline: list[dict]) -> float:
    """Shortest distance from a point to the straight edges of an outline (arcs treated as chords)."""
    pts = _pts(outline)
    best = math.inf
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % len(pts)]
        dx, dy = x2 - x1, y2 - y1
        ll = dx * dx + dy * dy
        t = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ll))
        best = min(best, math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)))
    return best


def _flat_edges(outline: list[dict], arcs: list[dict] | None) -> list[tuple[float, float, float, float]]:
    """The edges of a ring, with every arc divided into short straight pieces (about 5 degrees each)."""
    pts, amap = _pts(outline), _arc_map(arcs)
    out = []
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        (x1, y1), (x2, y2), ang = pts[i], pts[j], _edge_arc(amap, i, j)
        line = [(x1, y1)]
        if abs(ang) > 1e-9 and pts[i] != pts[j]:
            # A positive angle runs counter-clockwise, with the centre on the left-hand side of i -> j.
            k = 0.5 / math.tan(ang / 2)
            cx, cy = (x1 + x2) / 2 - (y2 - y1) * k, (y1 + y2) / 2 + (x2 - x1) * k
            n = math.ceil(abs(ang) / math.radians(5))
            for s in range(1, n):
                c, d = math.cos(ang * s / n), math.sin(ang * s / n)
                line.append((cx + (x1 - cx) * c - (y1 - cy) * d, cy + (x1 - cx) * d + (y1 - cy) * c))
        line.append((x2, y2))
        out += [(*a, *b) for a, b in zip(line, line[1:])]
    return out


def region_edges(details: dict) -> list[tuple[float, float, float, float]]:
    """All edges of a polygon with its holes, for shared_area."""
    out = _flat_edges(details.get("polygonOutline") or [], details.get("polygonArcs"))
    for h in details.get("holes") or []:
        out += _flat_edges(h.get("polygonOutline") or h.get("polygonCoordinates") or [], h.get("polygonArcs"))
    return out


def inside_region(x: float, y: float, edges: list[tuple]) -> bool:
    """Whether a point lies in a region given by region_edges, so outside its holes and with its arcs followed."""
    return sum((y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1) for x1, y1, x2, y2 in edges) % 2 == 1


def shared_area(a: list[tuple], b: list[tuple]) -> float:
    """Area that two regions (region_edges) have in common. Between two neighbouring heights of a corner or a crossing
    every edge is straight and none cross, so the width at half height gives the exact area of that strip."""
    if not a or not b:
        return 0.0

    def span(edges, k):
        return min(min(e[k], e[k + 2]) for e in edges), max(max(e[k], e[k + 2]) for e in edges)

    (ax0, ax1), (bx0, bx1), (ay0, ay1), (by0, by1) = span(a, 0), span(b, 0), span(a, 1), span(b, 1)
    lo, hi = max(ay0, by0), min(ay1, by1)
    if min(ax1, bx1) <= max(ax0, bx0) or hi <= lo:
        return 0.0
    ys = {lo, hi} | {y for e in a + b for y in (e[1], e[3])}
    for x1, y1, x2, y2 in a:
        for x3, y3, x4, y4 in b:
            den = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
            if den:
                t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / den
                if 0.0 <= t <= 1.0:
                    ys.add(y1 + t * (y2 - y1))
    levels = sorted(y for y in ys if lo <= y <= hi)

    def inside(edges, y):
        xs = sorted(x1 + (y - y1) * (x2 - x1) / (y2 - y1) for x1, y1, x2, y2 in edges if (y1 > y) != (y2 > y))
        return list(zip(xs[::2], xs[1::2]))

    total = 0.0
    for y0, y1 in zip(levels, levels[1:]):
        mid = (y0 + y1) / 2
        parts = inside(b, mid)
        total += (y1 - y0) * sum(max(0.0, min(q, s) - max(p, r)) for p, q in inside(a, mid) for r, s in parts)
    return total
