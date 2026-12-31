"""Plane overlays of polygons with straight edges, for the height ratio check. Pure Python, no Archicad.

Every ring is cut where it meets another ring, the plane is divided into faces, and the caller labels each face from
one point inside it. Areas are sums of signed ring areas, so they are exact for straight edges up to rounding; arcs
are replaced by chords before they come here (see arc_points). Work in coordinates near the origin: the caller moves
large map coordinates first.
"""

from __future__ import annotations

import math
from typing import Callable, Hashable, Iterable

Point = tuple[float, float]
Ring = list[Point]

TOL = 1e-7  # metres: points closer than this are one point


def ring_area(ring: Ring) -> float:
    """Signed area: positive when the ring runs counter-clockwise."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def in_rings(p: Point, rings: Iterable[Ring]) -> bool:
    """Even-odd: inside an outline and outside its holes."""
    x, y = p
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def in_any(p: Point, pieces: Iterable[list[Ring]]) -> bool:
    return any(in_rings(p, piece) for piece in pieces)


def point_segment(p: Point, a: Point, b: Point) -> tuple[float, float]:
    """(distance, position 0..1) of the point of segment a-b nearest to p."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ll = dx * dx + dy * dy
    t = 0.0 if ll == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ll))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t


def arc_points(b: Point, e: Point, angle: float, sagitta: float = 0.001) -> list[Point]:
    """Points on an arc from b to e, both included. A positive angle runs counter-clockwise, as Tapir gives it.
    The chords stay within `sagitta` of the arc, inside it."""
    if abs(angle) < 1e-9 or b == e:
        return [b, e]
    k = 0.5 / math.tan(angle / 2)
    cx, cy = (b[0] + e[0]) / 2 - (e[1] - b[1]) * k, (b[1] + e[1]) / 2 + (e[0] - b[0]) * k
    radius = math.dist((cx, cy), b)
    step = 2 * math.acos(max(-1.0, 1 - min(sagitta, radius) / radius)) if radius > 0 else abs(angle)
    parts = max(2, math.ceil(abs(angle) / max(step, 1e-6)))
    out = [b]
    for n in range(1, parts):
        t = angle * n / parts
        out.append((cx + (b[0] - cx) * math.cos(t) - (b[1] - cy) * math.sin(t),
                    cy + (b[0] - cx) * math.sin(t) + (b[1] - cy) * math.cos(t)))
    return out + [e]


def clean_ring(points: Iterable[Point]) -> Ring:
    """Without repeated points (also first = last) and without points on a straight run between their neighbours."""
    ring: Ring = []
    for p in points:
        if not ring or math.dist(p, ring[-1]) > TOL:
            ring.append((float(p[0]), float(p[1])))
    while len(ring) > 1 and math.dist(ring[0], ring[-1]) <= TOL:
        ring.pop()
    changed = True
    while changed and len(ring) > 3:
        changed = False
        for i in range(len(ring)):
            a, b, c = ring[i - 1], ring[i], ring[(i + 1) % len(ring)]
            cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            dot = (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])
            if abs(cross) <= 1e-12 * max(1.0, math.dist(a, b) * math.dist(b, c)) and dot > 0:
                del ring[i]
                changed = True
                break
    return ring


class _Points:
    def __init__(self) -> None:
        self.xy: list[Point] = []
        self.cells: dict[tuple[int, int], list[int]] = {}

    def add(self, p: Point) -> int:
        cx, cy = math.floor(p[0] / TOL), math.floor(p[1] / TOL)
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for n in self.cells.get((i, j), ()):
                    if math.dist(self.xy[n], p) <= TOL:
                        return n
        self.xy.append(p)
        self.cells.setdefault((cx, cy), []).append(len(self.xy) - 1)
        return len(self.xy) - 1


def _node(rings: Iterable[Ring]) -> tuple[list[Point], set[tuple[int, int]]]:
    """Cut every edge where it meets another. Returns the points and the edges between them, each edge once."""
    reg = _Points()
    segs = set()
    for ring in rings:
        ids = [reg.add(p) for p in ring]
        for a, b in zip(ids, ids[1:] + ids[:1]):
            if a != b:
                segs.add((min(a, b), max(a, b)))
    segs = sorted(segs, key=lambda s: min(reg.xy[s[0]][0], reg.xy[s[1]][0]))
    cuts: list[set[int]] = [set(s) for s in segs]
    box = [(min(reg.xy[a][0], reg.xy[b][0]), max(reg.xy[a][0], reg.xy[b][0]),
            min(reg.xy[a][1], reg.xy[b][1]), max(reg.xy[a][1], reg.xy[b][1])) for a, b in segs]
    active: list[int] = []
    for k, (ia, ib) in enumerate(segs):
        a, b = reg.xy[ia], reg.xy[ib]
        active = [m for m in active if box[m][1] >= box[k][0] - TOL]
        for m in active:
            if box[m][3] < box[k][2] - TOL or box[m][2] > box[k][3] + TOL:
                continue
            ic, id_ = segs[m]
            c, d = reg.xy[ic], reg.xy[id_]
            touched = False
            for n, p, (u, v), target in ((ic, c, (a, b), k), (id_, d, (a, b), k), (ia, a, (c, d), m), (ib, b, (c, d), m)):
                if point_segment(p, u, v)[0] <= TOL:
                    cuts[target].add(n)
                    touched = True
            d1 = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            d2 = (b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0])
            d3 = (d[0] - c[0]) * (a[1] - c[1]) - (d[1] - c[1]) * (a[0] - c[0])
            d4 = (d[0] - c[0]) * (b[1] - c[1]) - (d[1] - c[1]) * (b[0] - c[0])
            if not touched and d1 * d2 < 0 and d3 * d4 < 0:
                t = d1 / (d1 - d2)
                n = reg.add((c[0] + t * (d[0] - c[0]), c[1] + t * (d[1] - c[1])))
                cuts[k].add(n)
                cuts[m].add(n)
        active.append(k)
    edges = set()
    for (ia, ib), on in zip(segs, cuts):
        a, b = reg.xy[ia], reg.xy[ib]
        line = sorted(on, key=lambda n: (reg.xy[n][0] - a[0]) * (b[0] - a[0]) + (reg.xy[n][1] - a[1]) * (b[1] - a[1]))
        for u, v in zip(line, line[1:]):
            if u != v:
                edges.add((min(u, v), max(u, v)))
    return reg.xy, edges


class Shape:
    """The faces of one label: rings (outlines counter-clockwise, holes clockwise) and their area."""

    def __init__(self) -> None:
        self.rings: list[Ring] = []

    @property
    def area(self) -> float:
        return sum(ring_area(r) for r in self.rings)

    def polygons(self) -> list[dict]:
        """Each outline with the holes that lie in it."""
        outer = sorted((r for r in self.rings if ring_area(r) > 0), key=ring_area)
        out = [{"outline": r, "holes": []} for r in outer]
        for hole in (r for r in self.rings if ring_area(r) < 0):
            a, b = hole[0], hole[1]
            p = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            for item in out:
                if in_rings(p, [item["outline"]]) or any(math.dist(p, q) <= TOL for q in item["outline"]):
                    item["holes"].append(hole)
                    break
        return out


def overlay(rings: Iterable[Ring], classify: Callable[[Point], Hashable | None]) -> dict[Hashable, Shape]:
    """Divide the plane by the rings and label every face with classify(a point inside it). Faces labelled None are
    left out; neighbouring faces with one label are joined."""
    xy, edges = _node([r for r in rings if len(r) >= 2])
    around: dict[int, list[int]] = {}
    for u, v in edges:
        around.setdefault(u, []).append(v)
        around.setdefault(v, []).append(u)
    place: dict[tuple[int, int], int] = {}
    for u, nbrs in around.items():
        nbrs.sort(key=lambda w: math.atan2(xy[w][1] - xy[u][1], xy[w][0] - xy[u][0]))
        for n, w in enumerate(nbrs):
            place[u, w] = n

    def turn(u: int, v: int, steps: int = 1) -> tuple[int, int]:
        """After u -> v, the edge out of v that is `steps` places clockwise from the way back."""
        nbrs = around[v]
        return v, nbrs[(place[v, u] - steps) % len(nbrs)]

    face: dict[tuple[int, int], int] = {}
    labels: list[Hashable | None] = []
    for start in [(u, v) for u, v in edges] + [(v, u) for u, v in edges]:
        if start in face:
            continue
        cycle, he = [], start
        while he not in face:
            face[he] = len(labels)
            cycle.append(he)
            he = turn(*he)
        labels.append(_label(xy, cycle, classify))

    out: dict[Hashable, Shape] = {}
    done: set[tuple[int, int]] = set()

    def edge_of(he: tuple[int, int], label: Hashable) -> bool:
        return labels[face[he]] == label and labels[face[he[1], he[0]]] != label

    for start in face:
        label = labels[face[start]]
        if label is None or start in done or not edge_of(start, label):
            continue
        ring, he = [], start
        while he not in done:
            done.add(he)
            ring.append(xy[he[0]])
            for steps in range(1, len(around[he[1]]) + 1):
                nxt = turn(he[0], he[1], steps)
                if edge_of(nxt, label):
                    he = nxt
                    break
        ring = clean_ring(ring)
        if len(ring) >= 3 and abs(ring_area(ring)) > 1e-12:
            out.setdefault(label, Shape()).rings.append(ring)
    return out


def _label(xy: list[Point], cycle: list[tuple[int, int]], classify: Callable[[Point], Hashable | None]):
    ring = [xy[u] for u, _ in cycle]
    signed = ring_area(ring)
    for u, v in sorted(cycle, key=lambda he: -math.dist(xy[he[0]], xy[he[1]]))[:8]:
        (x1, y1), (x2, y2) = xy[u], xy[v]
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= TOL:
            continue
        step = min(length * 1e-3, 1e-4)
        for _ in range(6):
            p = ((x1 + x2) / 2 - (y2 - y1) / length * step, (y1 + y2) / 2 + (x2 - x1) / length * step)
            if in_rings(p, [ring]) == (signed > 0):
                return classify(p)
            step /= 10
    return None
