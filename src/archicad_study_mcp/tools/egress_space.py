"""Where a person can walk on one story, as polygons, for the repeated distance (egress_repeat).

The space is every zone, plus the floor of each walkable door or passage through its wall, minus the bodies of the
straight walls. A door or passage opens only the walls it is said to open. Gaps narrower than min_clear_m are closed,
except the doorways themselves. Coordinates are in metres and are not rounded to a grid.

All outlines are cut where they meet into a plane division, and each of its faces is walkable or not as a whole, so
the edge of the space is always closed. What cannot be resolved raises SpaceError; it never becomes a missing wall or
extra floor in silence."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

TOL = 1e-4  # points closer than this are one point
SLACK = 2e-4  # sight may graze an obstacle by this much, so that walking along a wall or round its corner is free
LINE = 1e-3  # thickness given to a wall whose body could not be read: its reference line blocks
CLEAR_TOL = 2e-3  # a gap counts as narrower than min_clear_m only by more than this: an equal one stays open
JOIN = 0.01  # zones up to this far apart, with no wall between, touch
CARRY = 0.05  # a wall that stops this far short of the face of another one is carried on to it
BUCKET = 1.0  # side of the squares that segments are sorted into
FEW = 48  # up to this many segments they are all tried
FULL = 2 * math.pi


class SpaceError(Exception):
    """The drawing cannot be resolved into one consistent walkable space. wall is the number of the wall in question
    and at the place, where there is one."""

    def __init__(self, message: str, wall: int | None = None, at: tuple | None = None):
        super().__init__(message)
        self.wall, self.at = wall, at


@dataclass(frozen=True)
class Wall:
    """A straight wall: its reference line, its thickness and how far the middle of its body lies to the left of the
    line (start to end). centre None: not known, and the reference line alone blocks."""

    begin: tuple
    end: tuple
    thickness: float
    centre: float | None


@dataclass(frozen=True)
class Opening:
    """A door or passage. at is its middle on the reference line of its host wall, along the unit direction of that
    line; opens are the numbers of the walls it opens. two_sided: it is known to lead from one zone into another."""

    at: tuple
    along: tuple
    width: float
    thickness: float
    centre: float | None
    opens: frozenset
    label: str = ""
    two_sided: bool = False

    def place(self, s: float, n: float) -> tuple:
        """The point s along the host wall and n to the left of its reference line, from the middle of the opening."""
        (x, y), (ux, uy) = self.at, self.along
        return (x + ux * s - uy * n, y + uy * s + ux * n)

    def frame(self, p: tuple) -> tuple:
        dx, dy = p[0] - self.at[0], p[1] - self.at[1]
        ux, uy = self.along
        return dx * ux + dy * uy, dy * ux - dx * uy

    def rectangle(self, low: float, high: float) -> list:
        half = self.width / 2
        return [self.place(-half, low), self.place(half, low), self.place(half, high), self.place(-half, high)]


def squares(ax: float, ay: float, bx: float, by: float) -> list:
    """The squares of side BUCKET that a segment passes."""
    if bx < ax:
        ax, ay, bx, by = bx, by, ax, ay
    floor = math.floor
    first, last = floor((ax - 1e-6) / BUCKET), floor((bx + 1e-6) / BUCKET)
    low, high = (ay, by) if ay <= by else (by, ay)
    bottom, top = floor((low - 1e-6) / BUCKET), floor((high + 1e-6) / BUCKET)
    if first == last:
        return [(first, j) for j in range(bottom, top + 1)]
    if bottom == top or bx - ax <= 1e-9:
        return [(i, j) for i in range(first, last + 1) for j in range(bottom, top + 1)]
    slope = (by - ay) / (bx - ax)
    out = []
    for i in range(first, last + 1):
        x0, x1 = i * BUCKET - 1e-6, (i + 1) * BUCKET + 1e-6
        y0 = ay + slope * ((x0 if x0 > ax else ax) - ax)
        y1 = ay + slope * ((x1 if x1 < bx else bx) - ax)
        if y1 < y0:
            y0, y1 = y1, y0
        out += [(i, j) for j in range(floor((y0 - 1e-6) / BUCKET), floor((y1 + 1e-6) / BUCKET) + 1)]
    return out


class Index:
    """Numbered segments, sorted by place."""

    def __init__(self, segments: list):
        self.segments = segments
        self.near: dict = {}
        for n, ((ax, ay), (bx, by)) in enumerate(segments):
            for key in squares(ax, ay, bx, by):
                self.near.setdefault(key, []).append(n)

    def around(self, x0: float, y0: float, x1: float, y1: float) -> set:
        """Numbers of the segments that may touch a box."""
        found: set = set()
        for i in range(math.floor(x0 / BUCKET), math.floor(x1 / BUCKET) + 1):
            for j in range(math.floor(y0 / BUCKET), math.floor(y1 / BUCKET) + 1):
                found.update(self.near.get((i, j), ()))
        return found

    def ray(self, p: tuple, way: tuple, far: float, skip: int = -1) -> tuple | None:
        """(distance, number) of the first segment met from p in a unit direction, up to far."""
        size = min(1.0, far)
        while True:
            best = None
            for key in squares(p[0], p[1], p[0] + way[0] * size, p[1] + way[1] * size):
                for n in self.near.get(key, ()):
                    if n == skip:
                        continue
                    (ax, ay), (bx, by) = self.segments[n]
                    ex, ey = bx - ax, by - ay
                    den = way[0] * ey - way[1] * ex
                    if den == 0:
                        continue
                    s = ((ax - p[0]) * ey - (ay - p[1]) * ex) / den
                    u = ((ax - p[0]) * way[1] - (ay - p[1]) * way[0]) / den
                    if 1e-9 < s <= size and -1e-9 <= u <= 1 + 1e-9 and (best is None or s < best[0]):
                        best = (s, n)
            if best or size >= far:
                return best
            size = min(size * 4, far)


class Sight:
    """Whether a straight line meets none of a set of segments. A line may start or end on one."""

    def __init__(self, segments: list):
        self.segments = segments
        items = [(ax, ay, bx - ax, by - ay) for (ax, ay), (bx, by) in segments]
        self.all = items if len(items) <= FEW else None  # few enough to try them all: quicker than sorting them out
        self.near: dict = {}
        for item, ((ax, ay), (bx, by)) in zip(items, segments):
            for key in squares(ax, ay, bx, by):
                self.near.setdefault(key, []).append(item)

    def sees(self, p: tuple, q: tuple) -> bool:
        px, py = p
        dx, dy = q[0] - px, q[1] - py
        groups = (self.all,) if self.all is not None else map(self.near.get, squares(px, py, q[0], q[1]))
        for items in groups:
            for ax, ay, ex, ey in items or ():
                den = dx * ey - dy * ex
                if den:
                    wx, wy = ax - px, ay - py
                    if 1e-9 < (wx * ey - wy * ex) / den < 1 - 1e-9 and \
                            -1e-9 <= (wx * dy - wy * dx) / den <= 1 + 1e-9:
                        return False
        return True

    def around(self, x0: float, y0: float, x1: float, y1: float) -> list:
        """The segments, as (x, y, dx, dy), whose own box meets a box."""
        if self.all is not None:
            items = self.all
        else:
            items = {item for i in range(math.floor(x0 / BUCKET), math.floor(x1 / BUCKET) + 1)
                     for j in range(math.floor(y0 / BUCKET), math.floor(y1 / BUCKET) + 1)
                     for item in self.near.get((i, j), ())}
        return [(ax, ay, ex, ey) for ax, ay, ex, ey in items
                if min(ax, ax + ex) <= x1 and max(ax, ax + ex) >= x0
                and min(ay, ay + ey) <= y1 and max(ay, ay + ey) >= y0]


def distance(p: tuple, a: tuple, b: tuple) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / square)) if square else 0.0
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


def inside(x: float, y: float, ring: list) -> bool:
    found = False
    ax, ay = ring[-1]
    for bx, by in ring:
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            found = not found
        ax, ay = bx, by
    return found


class _Shapes:
    """Named polygons, each a list of rings (an outline and its holes), sorted by place."""

    def __init__(self, shapes: list):
        self.shapes = shapes
        self.near: dict = {}
        for n, (_, rings) in enumerate(shapes):
            xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
            for i in range(math.floor(min(xs) / BUCKET), math.floor(max(xs) / BUCKET) + 1):
                for j in range(math.floor(min(ys) / BUCKET), math.floor(max(ys) / BUCKET) + 1):
                    self.near.setdefault((i, j), []).append(n)

    def at(self, x: float, y: float) -> list:
        """The names of the shapes that cover a point."""
        return [self.shapes[n][0] for n in self.near.get((math.floor(x / BUCKET), math.floor(y / BUCKET)), ())
                if sum(inside(x, y, ring) for ring in self.shapes[n][1]) % 2]


def _ring_edges(ring: list) -> list:
    return [(ring[i - 1], ring[i]) for i in range(len(ring))]


class _Division:
    """The plane divided by segments: points, the pieces between them, and the faces the pieces enclose."""

    def __init__(self, segments: list):
        self.points: list = []
        self._places: dict = {}
        pieces = {(min(a, b), max(a, b)) for a, b in ((self._point(p), self._point(q)) for p, q in segments) if a != b}
        for _ in range(12):
            cut = self._cut(sorted(pieces))
            if cut is None:
                break
            pieces = cut
        else:
            raise SpaceError("outlines that nearly coincide cannot be told apart")
        self.pieces = sorted(pieces)
        self._number = {piece: n for n, piece in enumerate(self.pieces)}
        self._trace()

    def _point(self, p: tuple) -> int:
        """The number of a point; one within TOL that is already there is used."""
        i, j = math.floor(p[0] / TOL), math.floor(p[1] / TOL)
        near = [n for a in (-1, 0, 1) for b in (-1, 0, 1) for n in self._places.get((i + a, j + b), ())
                if math.dist(p, self.points[n]) <= TOL]
        if near:
            return min(near, key=lambda n: (math.dist(p, self.points[n]), n))
        self.points.append(p)
        self._places.setdefault((i, j), []).append(len(self.points) - 1)
        return len(self.points) - 1

    def _cut(self, pieces: list) -> set | None:
        """The pieces cut where they meet each other, or None when they only meet at their ends."""
        points = self.points
        index = Index([(points[a], points[b]) for a, b in pieces])
        cuts: dict = {}
        pairs = {(m, n) for group in index.near.values() for k, m in enumerate(group) for n in group[k + 1:]}
        for m, n in sorted(pairs):
            touched = False
            for one, two in ((m, n), (n, m)):
                a, b = pieces[one]
                (ax, ay), (bx, by) = points[a], points[b]
                dx, dy = bx - ax, by - ay
                square = dx * dx + dy * dy
                for v in pieces[two]:
                    if v in (a, b):
                        touched = True
                        continue
                    px, py = points[v]
                    t = ((px - ax) * dx + (py - ay) * dy) / square
                    # Less than TOL: in a tiny triangle two corners could each cut the side of the other for ever.
                    if 0 < t < 1 and math.hypot(px - ax - dx * t, py - ay - dy * t) <= 0.7 * TOL:
                        cuts.setdefault(one, set()).add((t, v))
                        touched = True
            if touched:
                continue
            (a, b), (c, d) = pieces[m], pieces[n]
            (ax, ay), (bx, by), (cx, cy), (ex, ey) = points[a], points[b], points[c], points[d]
            den = (bx - ax) * (ey - cy) - (by - ay) * (ex - cx)
            if not den:
                continue
            t = ((cx - ax) * (ey - cy) - (cy - ay) * (ex - cx)) / den
            u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / den
            if 0 < t < 1 and 0 < u < 1:
                v = self._point((ax + (bx - ax) * t, ay + (by - ay) * t))
                cuts.setdefault(m, set()).add((t, v))
                cuts.setdefault(n, set()).add((u, v))
        if not cuts:
            return None
        out = set()
        for n, (a, b) in enumerate(pieces):
            chain = [a, *(v for _, v in sorted(cuts.get(n, ()))), b]
            out.update((min(u, v), max(u, v)) for u, v in zip(chain, chain[1:]) if u != v)
        return out

    def _trace(self) -> None:
        """Faces, each to the left of its half-edges."""
        points = self.points
        around: dict = {}
        for a, b in self.pieces:
            around.setdefault(a, []).append(b)
            around.setdefault(b, []).append(a)
        for v, others in around.items():
            x, y = points[v]
            others.sort(key=lambda o: math.atan2(points[o][1] - y, points[o][0] - x))
        turn = {v: {o: i for i, o in enumerate(others)} for v, others in around.items()}
        self.around = around
        cycle: dict = {}
        cycles: list = []
        for a, b in self.pieces:
            for start in ((a, b), (b, a)):
                if start in cycle:
                    continue
                edge, chain = start, []
                while edge not in cycle:
                    cycle[edge] = len(cycles)
                    chain.append(edge)
                    u, v = edge
                    edge = (v, around[v][turn[v][u] - 1])
                if edge != start:
                    raise SpaceError("the outlines do not close")
                cycles.append(chain)
        parent = list(range(len(cycles)))

        def find(n: int) -> int:
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        # The outer side of each connected part lies in a face of what surrounds it.
        part: dict = {}
        for v in around:
            if v in part:
                continue
            part[v], todo = v, [v]
            while todo:
                for o in around[todo.pop()]:
                    if o not in part:
                        part[o] = v
                        todo.append(o)
        area = [sum(points[u][0] * points[v][1] - points[v][0] * points[u][1] for u, v in chain) / 2
                for chain in cycles]
        rim: dict = {}
        for n, chain in enumerate(cycles):
            p = part[chain[0][0]]
            if p not in rim or area[n] < area[rim[p]]:
                rim[p] = n
        if len(around) - len(self.pieces) + len(cycles) != 2 * len(rim):  # Euler, part by part
            raise SpaceError("the outlines cross in a way that cannot be resolved")
        lefts = {}
        for v, p in part.items():
            if p not in lefts or points[v] < points[lefts[p]]:
                lefts[p] = v
        outer = len(cycles)  # stands for the unbounded face
        parent.append(outer)
        for p, v in lefts.items():
            x, y = points[v]
            best = None
            for a, b in self.pieces:
                if part[a] == p:
                    continue
                (ax, ay), (bx, by) = points[a], points[b]
                if (ay > y) != (by > y):
                    at = ax + (y - ay) * (bx - ax) / (by - ay)
                    if at < x and (best is None or at > best[0]):
                        best = (at, (b, a) if by > ay else (a, b))  # its left side looks towards +x
            parent[find(rim[p])] = find(outer if best is None else cycle[best[1]])
        self.outside = find(outer)
        self.face = {edge: find(n) for edge, n in cycle.items()}
        self.edges: dict = {}
        for edge, f in self.face.items():
            self.edges.setdefault(f, []).append(edge)

    def samples(self, face: int, index: Index) -> list:
        """Up to three points inside a face, each with the width of the face there, the widest first."""
        points, number = self.points, self._number
        edges = sorted(self.edges[face], key=lambda e: (-round(math.dist(points[e[0]], points[e[1]]), 9), e))
        found = []
        for a, b in edges[:3]:
            (ax, ay), (bx, by) = points[a], points[b]
            size = math.dist((ax, ay), (bx, by))
            way = (-(by - ay) / size, (bx - ax) / size)
            mid = ((ax + bx) / 2, (ay + by) / 2)
            hit = index.ray(mid, way, 1e4, number[min(a, b), max(a, b)])
            if hit:
                found.append((hit[0], (mid[0] + way[0] * hit[0] / 2, mid[1] + way[1] * hit[0] / 2)))
        return sorted(found, reverse=True)


@dataclass(frozen=True)
class Corner:
    """A corner of the space that sticks into it. The free directions run counterclockwise from start over extent,
    which is more than half a turn: only there does a shortest route turn."""

    at: tuple
    start: float
    extent: float

    def turn(self, p: tuple) -> float | None:
        """The direction towards p, counted from start, or None if it does not lead into the free space."""
        rel = (math.atan2(p[1] - self.at[1], p[0] - self.at[0]) - self.start) % FULL
        if rel > self.extent:
            if rel - self.extent < 1e-3:  # along the wall itself, give or take the snapping of points
                return self.extent
            return 0.0 if FULL - rel < 1e-3 else None
        return rel


def beyond(a: tuple, b: tuple, by: float) -> tuple:
    """A segment made longer at both ends, to reach into what it ends on."""
    size = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / size * by, (b[1] - a[1]) / size * by
    return (a[0] - ux, a[1] - uy), (b[0] + ux, b[1] + uy)


class Space:
    """The walkable space of one story."""

    def __init__(self, zones: dict, walls: list, openings: list, reach_m: float, min_clear_m: float):
        """zones maps a name to its rings (outline, then holes). reach_m is how much further than its wall is thick a
        door or passage looks for the zone it opens into."""
        self.zones, self.walls, self.openings, self.min_clear = zones, walls, openings, min_clear_m
        self._zones = _Shapes([(z, rings) for z, rings in zones.items()])
        self.bodies = [self._body(n) for n in range(len(walls))]
        self._bodies = _Shapes([(n, [ring]) for n, ring in enumerate(self.bodies)])
        self._open: dict = {}  # wall number -> the openings that open it
        for o in openings:
            for n in o.opens:
                self._open.setdefault(n, []).append(o)
        zone_edges = Index([e for rings in zones.values() for ring in rings for e in _ring_edges(ring)])
        self.depths = [(self._depth(o, -1, reach_m, zone_edges), self._depth(o, 1, reach_m, zone_edges))
                       for o in openings]
        self.floors = [o.rectangle(*d) for o, d in zip(openings, self.depths)]
        self._floors = _Shapes([(n, [ring]) for n, ring in enumerate(self.floors)])
        self._bridges = _Shapes(self._joined())
        self._presumed = _Shapes(self._in_strips())
        self._divide()
        self.corners = self._corners()
        self.outline = Sight(self._relaxed())
        self._verify()
        self.gaps = self._narrow()  # [(a, b, clear width)]: closed, a route may not cross them

    # What covers a point

    def zones_at(self, x: float, y: float) -> frozenset:
        return frozenset(self._zones.at(x, y)) | frozenset(self._bridges.at(x, y))

    def walls_at(self, x: float, y: float) -> list:
        """The walls whose body stands at a point, where no opening opens them."""
        return self._shut(self._bodies.at(x, y), x, y)

    def free(self, x: float, y: float) -> bool:
        if self.walls_at(x, y):
            return False
        return bool(self._zones.at(x, y) or self._bridges.at(x, y)) or \
            bool(self._floors.at(x, y)) and not self._shut(self._presumed.at(x, y), x, y)

    def _shut(self, walls: list, x: float, y: float) -> list:
        """Those of some walls that no opening opens at a point."""
        return [n for n in walls if not any(abs(o.frame((x, y))[0]) <= o.width / 2 for o in self._open.get(n, ()))]

    # The parts

    def _body(self, number: int, presumed: bool = False) -> list:
        wall = self.walls[number]
        length = math.dist(wall.begin, wall.end)
        if length < 10 * TOL:
            raise SpaceError(f"wall number {number} has no length", number, wall.begin)
        ux, uy = (wall.end[0] - wall.begin[0]) / length, (wall.end[1] - wall.begin[1]) / length
        a = self._carried(number, wall.begin, (-ux, -uy))
        b = self._carried(number, wall.end, (ux, uy))
        middle = wall.centre or 0.0
        half = max(LINE if wall.centre is None and not presumed else wall.thickness, LINE) / 2
        return [(p[0] - uy * n, p[1] + ux * n) for p, n in ((a, middle - half), (b, middle - half), (b, middle + half),
                                                            (a, middle + half))]

    def _in_strips(self) -> list:
        """The walls whose body could not be read and that the strip of an opening elsewhere runs into, with the body
        they have if the reference line is in the middle. Outside the zones only what opens such a wall leads through
        it: the strip of another door does not make its body floor."""
        out: dict = {}
        for o, ring in zip(self.openings, self.floors):
            for n, wall in enumerate(self.walls):
                if wall.centre is not None or n in o.opens or n in out:
                    continue
                body = self._body(n, presumed=True)
                if all(min(p[k] for p in body) <= max(p[k] for p in ring) and
                       max(p[k] for p in body) >= min(p[k] for p in ring) for k in (0, 1)):
                    out[n] = body
        return [(n, [ring]) for n, ring in sorted(out.items())]

    def _carried(self, own: int, end: tuple, way: tuple) -> tuple:
        """The end of a wall that stops at, or just short of, another one, taken on to the line of that wall."""
        best = 0.0
        for n, other in enumerate(self.walls):
            limit = other.thickness + CARRY
            if n == own or distance(end, other.begin, other.end) > limit:
                continue
            (cx, cy), (ex, ey) = other.begin, (other.end[0] - other.begin[0], other.end[1] - other.begin[1])
            size = math.hypot(ex, ey)
            den = way[0] * ey - way[1] * ex
            if abs(den) > 0.02 * size:
                s = ((cx - end[0]) * ey - (cy - end[1]) * ex) / den
                u = ((cx - end[0]) * way[1] - (cy - end[1]) * way[0]) / den
                if best < s <= limit and -limit / size <= u <= 1 + limit / size:
                    best = s
            elif abs((cx - end[0]) * way[1] - (cy - end[1]) * way[0]) <= 0.02:  # in line: close a small gap
                for q in (other.begin, other.end):
                    s = (q[0] - end[0]) * way[0] + (q[1] - end[1]) * way[1]
                    if best < s <= CARRY:
                        best = s
        return (end[0] + way[0] * best, end[1] + way[1] * best)

    def _depth(self, o: Opening, side: int, reach_m: float, edges: Index) -> float:
        """How far to one side of the reference line the floor of an opening goes: to the zone there, or, where there
        is none, to the face of the wall. The farthest of five places across the width counts."""
        face = 0.0 if o.centre is None else o.centre + side * o.thickness / 2
        way = (-o.along[1] * side, o.along[0] * side)
        found = []
        for k in range(5):
            p = o.place((o.width - 0.02) * (k / 4 - 0.5), face)
            if self._zones.at(p[0] + way[0] * 2 * TOL, p[1] + way[1] * 2 * TOL):
                found.append(0.0)
                continue
            hit = edges.ray(p, way, max(o.thickness + reach_m - face * side, TOL))
            if hit:
                found.append(hit[0])
        if found:  # never less than the thickness that a mere line blocks with
            return face + side * max(*found, 2 * LINE if o.centre is None else 0.0)
        return side * o.thickness / 2 if o.centre is None else face

    def _joined(self) -> list:
        """The narrow strips between zones that touch but for a small gap, each named after one of the two."""
        edges = [(z, e) for z, rings in self.zones.items() for ring in rings for e in _ring_edges(ring)
                 if math.dist(*e) > JOIN]
        index = Index([e for _, e in edges])
        out = []
        for n, (z, (a, b)) in enumerate(edges):
            size = math.dist(a, b)
            ux, uy = (b[0] - a[0]) / size, (b[1] - a[1]) / size
            for m in index.around(min(a[0], b[0]) - JOIN, min(a[1], b[1]) - JOIN,
                                  max(a[0], b[0]) + JOIN, max(a[1], b[1]) + JOIN):
                other, ends = edges[m]
                if m <= n or other == z:
                    continue
                (s0, d0), (s1, d1) = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy,
                                             (p[1] - a[1]) * ux - (p[0] - a[0]) * uy) for p in ends)
                low, high = max(s0, 0.0), min(s1, size)
                if high - low <= JOIN or max(abs(d0), abs(d1)) > JOIN or max(abs(d0), abs(d1)) <= TOL:
                    continue
                at = [(s, d0 + (d1 - d0) * (s - s0) / (s1 - s0)) for s in (low, high)]
                out.append((z, [[(a[0] + ux * low, a[1] + uy * low), (a[0] + ux * high, a[1] + uy * high),
                                 *((a[0] + ux * s - uy * d, a[1] + uy * s + ux * d) for s, d in reversed(at))]]))
        return out

    # The division into walkable faces

    def _divide(self) -> None:
        rings = [ring for zone in self.zones.values() for ring in zone] + self.floors + self.bodies
        rings += [ring for shapes in (self._bridges, self._presumed) for _, shape in shapes.shapes for ring in shape]
        segments = [e for ring in rings for e in _ring_edges(ring)]
        for n, opened in self._open.items():
            deep = 1.5 * self.walls[n].thickness + CARRY
            for o in opened:  # the jambs that an opening leaves in a wall
                far = 1.5 * o.thickness + deep
                segments += [(o.place(s, -far), o.place(s, far)) for s in (-o.width / 2, o.width / 2)]
        self.division = division = _Division(segments)
        points = division.points
        index = Index([(points[a], points[b]) for a, b in division.pieces])
        self.face_zones: dict = {}
        self.is_free = {division.outside: False}
        for face in sorted(division.edges):
            if face == division.outside:
                self.face_zones[face] = frozenset()
                continue
            samples = division.samples(face, index)
            if not samples:
                raise SpaceError("a part of the plan is not closed")
            answers = [self.free(*p) for _, p in samples]
            if any(answer != answers[0] for answer, (wide, _) in zip(answers, samples) if wide > 20 * TOL):
                raise SpaceError("cannot tell whether the floor is walkable where outlines nearly coincide",
                                 at=samples[0][1])
            self.is_free[face] = answers[0]
            self.face_zones[face] = self.zones_at(*samples[0][1])
        self.rings = self._rings()
        if not self.rings:
            raise SpaceError("no walkable floor")

    def _rings(self) -> list:
        """The edge of the free space as closed rings, the free side on the left."""
        division, points = self.division, self.division.points
        rim = {(u, v) for u, v in division.face
               if self.is_free[division.face[u, v]] and not self.is_free[division.face[v, u]]}
        ends: dict = {}
        for u, v in rim:
            ends.setdefault(u, set()).add(v)
        rings, done = [], set()
        for start in sorted(rim):
            if start in done:
                continue
            edge, chain = start, []
            while edge not in done:
                done.add(edge)
                u, v = edge
                chain.append(points[v])
                around = division.around[v]
                at = around.index(u)
                # Clockwise from where one came, over the free side, to the next edge of the space.
                following = next((w for w in (around[at - k] for k in range(1, len(around) + 1))
                                  if (v, w) in rim or (w, v) in rim), None)
                if following is None or (v, following) not in rim:
                    raise SpaceError("the edge of the walkable floor does not close")
                edge = (v, following)
            if edge != start:
                raise SpaceError("the edge of the walkable floor does not close")
            rings.append(self._plain(chain))
        return [ring for ring in rings if len(ring) >= 3]

    @staticmethod
    def _plain(ring: list) -> list:
        """A ring without the points that lie on a straight line."""
        ring = list(ring)
        changed = True
        while changed and len(ring) > 3:
            changed = False
            out: list = []
            for i, p in enumerate(ring):
                a, b = out[-1] if out else ring[i - 1], ring[(i + 1) % len(ring)]
                ahead = (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1])
                if ahead > 0 and distance(p, a, b) <= TOL / 5 and len(ring) - i + len(out) > 3:
                    changed = True
                else:
                    out.append(p)
            ring = out
        return ring

    def _corners(self) -> list:
        found = []
        for ring in self.rings:
            for i, v in enumerate(ring):
                before, after = ring[i - 1], ring[(i + 1) % len(ring)]
                start = math.atan2(after[1] - v[1], after[0] - v[0])
                extent = (math.atan2(before[1] - v[1], before[0] - v[0]) - start) % FULL or FULL
                if extent > math.pi + 1e-6:
                    found.append(Corner(v, start, extent))
        return sorted(found, key=lambda c: (c.at, c.start))

    def _relaxed(self) -> list:
        """The edge of the space moved SLACK into what is solid. It stays closed."""
        out = []
        for ring in self.rings:
            moved = []
            for i, v in enumerate(ring):
                a, b = ring[i - 1], ring[(i + 1) % len(ring)]
                p, q = math.dist(a, v), math.dist(v, b)
                n1 = ((v[1] - a[1]) / p, -(v[0] - a[0]) / p)  # to the right, where it is solid
                n2 = ((b[1] - v[1]) / q, -(b[0] - v[0]) / q)
                x, y = n1[0] + n2[0], n1[1] + n2[1]
                share = SLACK / max(1 + n1[0] * n2[0] + n1[1] * n2[1], 0.05)
                if abs(x) + abs(y) < 1e-6:  # it turns back on itself
                    x, y, share = (v[0] - a[0]) / p, (v[1] - a[1]) / p, -SLACK
                moved.append((v[0] + x * share, v[1] + y * share))
            out += [(a, b) for a, b in _ring_edges(moved) if a != b]
        return out

    # Checks on the result

    def _verify(self) -> None:
        """Every opening lets one through unless another wall stands in it, and no wall is open but at its openings.
        unreached: openings that should lead into a zone on either side but find none on one."""
        self.unreached = []
        for o, (low, high) in zip(self.openings, self.depths):
            across = [(o.width - 0.02) * (k / 16 - 0.5) for k in range(17)]
            if o.two_sided and not all(any(self.zones_at(*o.place(s, n)) for s in across)
                                       for n in (low - 2 * LINE, high + 2 * LINE)):
                self.unreached.append(o.label)
            tries = [(o.place(s, low + LINE), o.place(s, high - LINE)) for s in across]
            if any(self.free(*p) and self.free(*q) and self.outline.sees(p, q) for p, q in tries):
                continue
            if not any(self._stands_between(p, q, o.opens) for p, q in tries):
                raise SpaceError(f"the two sides of {o.label or 'an opening'} are not connected, and no wall explains it",
                                 at=o.at)
        for n, wall in enumerate(self.walls):
            size = math.dist(wall.begin, wall.end)
            ux, uy = (wall.end[0] - wall.begin[0]) / size, (wall.end[1] - wall.begin[1]) / size
            off = 2 * LINE + (0.0 if wall.centre is None else wall.thickness / 2)
            middle = wall.centre or 0.0
            count = max(2, min(40, math.ceil(size / 0.25)))
            for k in range(count):
                s = size * (k + 0.5) / count
                x, y = wall.begin[0] + ux * s - uy * middle, wall.begin[1] + uy * s + ux * middle
                if any(abs(o.frame((x, y))[0]) < o.width / 2 + 0.005 for o in self._open.get(n, ())):
                    continue
                p, q = (x - uy * off, y + ux * off), (x + uy * off, y - ux * off)
                if self.outline.sees(p, q) and (self.free(*p) or self.free(*q)):
                    raise SpaceError(f"wall number {n} does not block where it should", n, (x, y))

    def _stands_between(self, p: tuple, q: tuple, opens: frozenset) -> bool:
        size = math.dist(p, q)
        steps = max(2, math.ceil(size / (LINE / 2))) if size < 2 else 4000
        return any(n not in opens for k in range(steps + 1) for shapes in (self._bodies, self._presumed)
                   for n in shapes.at(p[0] + (q[0] - p[0]) * k / steps, p[1] + (q[1] - p[1]) * k / steps))

    # Gaps too narrow to walk through

    def _in_doorway(self, p: tuple, q: tuple) -> bool:
        """Whether the narrow place between two points is the doorway itself: it lies within the thickness of the host
        wall, or runs from jamb to jamb. What stands in front of a door is not part of the doorway."""
        for o, (low, high) in zip(self.openings, self.depths):
            (s, n), (s2, n2) = o.frame(p), o.frame(q)
            half = o.width / 2 + 10 * TOL
            if max(abs(s), abs(s2)) > half:
                continue
            if o.centre is None:  # the body is on one side or the other, up to the zones there
                near, far = max(low, -o.thickness), min(high, o.thickness)
            else:
                near, far = o.centre - o.thickness / 2, o.centre + o.thickness / 2
            if min(n, n2) >= near - 10 * TOL and max(n, n2) <= far + 10 * TOL:
                return True
            if abs(abs(s - s2) - o.width) <= 20 * TOL and min(n, n2) >= low - 10 * TOL and max(n, n2) <= high + 10 * TOL:
                return True
        return False

    def _beside_a_doorway(self, *ends: tuple) -> bool:
        return any(abs(s) <= o.width / 2 + 10 * TOL and low - 10 * TOL <= n <= high + 10 * TOL
                   for o, (low, high) in zip(self.openings, self.depths) for s, n in map(o.frame, ends))

    def _narrow(self) -> list:
        """The gaps narrower than min_clear_m, each as the shortest line across it.

        A gap is where the distance to what is solid is smallest along the way through. There a circle touches it on
        two opposite sides and holds nothing else; its diameter is the clear width, and joins a corner to another
        corner or to an edge. Whoever goes through the gap crosses it."""
        if self.min_clear <= CLEAR_TOL:
            return []
        edges = [e for ring in self.rings for e in _ring_edges(ring)]
        index = Index(edges)
        turns = {c.at for c in self.corners}
        limit = self.min_clear - CLEAR_TOL
        found: dict = {}
        for c in self.corners:
            v = c.at
            for n in index.around(v[0] - limit, v[1] - limit, v[0] + limit, v[1] + limit):
                a, b = edges[n]
                if v in (a, b):
                    continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                t = ((v[0] - a[0]) * dx + (v[1] - a[1]) * dy) / (dx * dx + dy * dy)
                q = a if t <= 1e-9 else b if t >= 1 - 1e-9 else (a[0] + dx * t, a[1] + dy * t)
                size = math.dist(v, q)
                if size >= limit or size < 1e-9 or (q in (a, b) and q not in turns):
                    continue
                key = (min(v, q), max(v, q))
                mid = ((v[0] + q[0]) / 2, (v[1] + q[1]) / 2)
                if key in found or not self.free(*mid):
                    continue
                half = size / 2 * (1 - 1e-6) - 1e-9
                if any(distance(mid, *edges[m]) < half for m in
                       index.around(mid[0] - half, mid[1] - half, mid[0] + half, mid[1] + half)):
                    continue
                if not self._in_doorway(v, q):
                    found[key] = size
        return self._closed(sorted((*key, size) for key, size in found.items()), edges) if found else []

    def _closed(self, gaps: list, edges: list) -> list:
        """Which gaps to close. A place too narrow for anyone to stand in, such as a niche, keeps one way out, so that
        a start in it is not cut off; as it has only one, nobody walks through it. That is the widest one, but one
        beside a doorway only if there is no other: the place belongs to the room, not to what is behind the door."""
        division = _Division(edges + [(a, b) for a, b, _ in gaps])
        points = division.points
        lines = Index([(a, b) for a, b, _ in gaps])
        pieces = []
        for a, b in division.pieces:
            mid = ((points[a][0] + points[b][0]) / 2, (points[a][1] + points[b][1]) / 2)
            on = [n for n in lines.around(mid[0] - TOL, mid[1] - TOL, mid[0] + TOL, mid[1] + TOL)
                  if distance(mid, gaps[n][0], gaps[n][1]) <= 2 * TOL
                  and max(distance(points[a], *gaps[n][:2]), distance(points[b], *gaps[n][:2])) <= 2 * TOL]
            if on:
                gap = gaps[min(on, key=lambda n: gaps[n][2])]
                pieces.append((self._beside_a_doorway(*gap[:2]), gap[2], a, b))
        index = Index([(points[a], points[b]) for a, b in division.pieces])
        parent: dict = {}
        wide: dict = {}
        for _, _, a, b in pieces:
            for face in (division.face[a, b], division.face[b, a]):
                if face not in parent:
                    parent[face] = face
                    samples = division.samples(face, index)
                    wide[face] = not samples or not self.free(*samples[0][1]) or self._holds_a_person(division, face)

        def find(f: int) -> int:
            while parent[f] != f:
                f = parent[f]
            return f

        # A gap of hardly more than TOL can vanish in the division, its two ends taken as one point: it stays closed.
        out = [gap for gap in gaps if gap[2] <= 3 * TOL]
        for _, size, a, b in sorted(pieces, key=lambda piece: (piece[0], -round(piece[1], 6), points[piece[2]],
                                                               points[piece[3]])):
            one, two = find(division.face[a, b]), find(division.face[b, a])
            if size <= 3 * TOL:
                continue
            if one != two and not (wide[one] and wide[two]):
                parent[one] = two
                wide[two] = wide[one] or wide[two]
            else:
                out.append((points[a], points[b], size))
        return sorted(out)

    def _holds_a_person(self, division: _Division, face: int) -> bool:
        """Whether a circle min_clear_m across, with its middle in a face, fits between what is solid. It may reach over
        a gap at the rim of the face: nothing solid is that near beyond a gap."""
        points = division.points
        edges = [(points[a], points[b]) for a, b in division.edges[face]]
        need = (self.min_clear - CLEAR_TOL) / 2
        xs, ys = [p[0] for e in edges for p in e], [p[1] for e in edges for p in e]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        solid = [(a, b) for (a, b), (u, v) in zip(edges, division.edges[face])
                 if not self.free((a[0] + b[0]) / 2 + (b[1] - a[1]) / math.dist(a, b) * 3 * TOL,
                                  (a[1] + b[1]) / 2 - (b[0] - a[0]) / math.dist(a, b) * 3 * TOL)]

        def room(x: float, y: float) -> tuple[float, float]:
            """The distance to what is solid, and how far the point lies outside the face."""
            within = False
            for (ax, ay), (bx, by) in edges:
                if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                    within = not within
            # The ends of the gaps at the rim are corners of what is solid.
            return (min(min((distance((x, y), a, b) for a, b in solid), default=math.inf),
                        min(math.dist((x, y), a) for a, _ in edges)),
                    0.0 if within else min(distance((x, y), a, b) for a, b in edges))

        half = max(min(x1 - x0, y1 - y0) / 2, need / 4)
        todo = []

        def add(x: float, y: float, half: float) -> bool:
            clear, off = room(x, y)
            if clear + half * math.sqrt(2) >= need and off <= half * math.sqrt(2):
                heapq.heappush(todo, (off - clear - half * math.sqrt(2), x, y, half))
            return clear >= need and not off

        for i in range(math.ceil((x1 - x0) / (2 * half))):
            for j in range(math.ceil((y1 - y0) / (2 * half))):
                if add(x0 + (2 * i + 1) * half, y0 + (2 * j + 1) * half, half):
                    return True
        while todo:
            _, x, y, half = heapq.heappop(todo)
            half /= 2
            if half < CLEAR_TOL / 8:
                return True  # as good as equal, which is wide enough
            for dx in (-half, half):
                for dy in (-half, half):
                    if add(x + dx, y + dy, half):
                        return True
        return False

    # What routes need

    def borders(self, own: frozenset | set) -> list:
        """The segments where one walks straight from outside a set of zones into it."""
        division, points = self.division, self.division.points
        out = []
        for a, b in division.pieces:
            one, two = division.face[a, b], division.face[b, a]
            if self.is_free[one] and self.is_free[two] and \
                    bool(self.face_zones[one] & own) != bool(self.face_zones[two] & own):
                out.append((points[a], points[b]))
        return out

    def touching_zones(self) -> list:
        """The pairs of zones between which one walks with no door, passage or wall between."""
        division, found = self.division, set()
        for a, b in division.pieces:
            one, two = division.face[a, b], division.face[b, a]
            if self.is_free[one] and self.is_free[two]:
                left, right = self.face_zones[one], self.face_zones[two]
                if left and right and not left & right:
                    found.update((min(u, v), max(u, v)) for u in left for v in right)
        return sorted(found)
