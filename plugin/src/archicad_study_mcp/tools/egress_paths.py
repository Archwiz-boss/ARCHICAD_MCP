"""Routes as a person walks them, for the repeated distance: straight wherever the line is free, turning only at the
real ends of walls, corners of zones and jambs of openings. Everything here is in metres on the real geometry; the
walking grid only says where the start points are.

Where one can walk is the zones and the openings of doors and passages. Outlines bound it and walls, taken as their
reference lines, cross it; a door or passage opens the wall it is in."""

from __future__ import annotations

import heapq
import math

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
OFF = 0.001  # a turn point stands this far off its corner
TOUCH = 0.01  # outlines closer than this count as touching
BUCKET = 1.0  # side of the squares the obstacles are sorted into
FEW = 48  # up to this many obstacles they are all tried
MAX_ROUTES = 3  # routes of about equal length kept for one start, e.g. round either end of a wall
SAME_WAY = 0.35  # two routes to one exit whose corners lie this close to each other are one way, whatever is between
FINER = 5  # parts a step is cut into where sight of the other route ends
TRIES = 12  # points of a chord tried for a way past the end of a wall when the nearest one is hidden


def same_wall(host: tuple, other: tuple) -> bool:
    """Whether a wall is the host itself as far as an opening goes: parallel, and either on the same line (the host
    continued, or drawn twice) or with the two bodies overlapping. Walls that only touch side by side are two walls.
    A wall is (begin, end, thickness) with the ends as {"x", "y"}."""
    (b, e, thick), (b2, e2, thick2) = host, other
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
    ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
    ln2 = math.hypot(e2["x"] - b2["x"], e2["y"] - b2["y"]) or 1.0
    if abs(ux * (e2["y"] - b2["y"]) - uy * (e2["x"] - b2["x"])) / ln2 > 0.02:
        return False
    off = max(abs(ux * (p["y"] - b["y"]) - uy * (p["x"] - b["x"])) for p in (b2, e2))
    return off <= max(0.02, (thick + thick2) / 2 - 0.01)


def _squares(ax: float, ay: float, bx: float, by: float) -> list:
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


def _sorted_by_square(segments: list) -> dict:
    found: dict = {}
    for s in segments:
        (ax, ay), (bx, by) = s
        for key in _squares(ax, ay, bx, by):
            found.setdefault(key, []).append(s)
    return found


def _inside(x: float, y: float, ring: list) -> bool:
    inside = False
    ax, ay = ring[-1]
    for bx, by in ring:
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
        ax, ay = bx, by
    return inside


class Area:
    """A union of polygons, each (outline, holes) with rings of (x, y)."""

    def __init__(self, shapes: list):
        self.shapes = shapes
        self._near: dict = {}
        for shape in shapes:
            xs, ys = [p[0] for p in shape[0]], [p[1] for p in shape[0]]
            for i in range(math.floor(min(xs) / BUCKET), math.floor(max(xs) / BUCKET) + 1):
                for j in range(math.floor(min(ys) / BUCKET), math.floor(max(ys) / BUCKET) + 1):
                    self._near.setdefault((i, j), []).append(shape)

    def covered(self, x: float, y: float) -> bool:
        return any(_inside(x, y, ring) and not any(_inside(x, y, hole) for hole in holes)
                   for ring, holes in self._near.get((math.floor(x / BUCKET), math.floor(y / BUCKET)), ()))


def _edges(shapes: list) -> list:
    return [(ring[i - 1], ring[i]) for outline, holes in shapes for ring in [outline, *holes]
            for i in range(len(ring)) if math.dist(ring[i - 1], ring[i]) > 1e-9]


def _pieces(edges: list, others: list, reach: float) -> list:
    """The edges cut where another edge crosses them or has an end within reach."""
    near = _sorted_by_square(others)
    out = []
    for a, b in edges:
        (ax, ay), (bx, by) = a, b
        dx, dy = bx - ax, by - ay
        square = dx * dx + dy * dy
        cuts = [0.0, 1.0]
        keys = set(_squares(ax, ay, bx, by))
        if reach > 1e-3:
            keys = {(i + p, j + q) for i, j in keys for p in (-1, 0, 1) for q in (-1, 0, 1)}
        for c, d in {s for key in keys for s in near.get(key, ())}:
            (cx, cy), (ex, ey) = c, d
            fx, fy = ex - cx, ey - cy
            den = dx * fy - dy * fx
            if abs(den) > 1e-12:
                t = ((cx - ax) * fy - (cy - ay) * fx) / den
                u = ((cx - ax) * dy - (cy - ay) * dx) / den
                if 0 < t < 1 and -1e-9 <= u <= 1 + 1e-9:
                    cuts.append(t)
            for px, py in (c, d):
                t = ((px - ax) * dx + (py - ay) * dy) / square
                if 0 < t < 1 and math.hypot(px - ax - dx * t, py - ay - dy * t) <= reach:
                    cuts.append(t)
        cuts.sort()
        length = math.sqrt(square)
        for low, high in zip(cuts, cuts[1:]):
            if (high - low) * length > 1e-6:
                out.append(((ax + dx * low, ay + dy * low), (ax + dx * high, ay + dy * high)))
    return out


def _boundary(shapes: list, area: Area, reach: float) -> list:
    """The edges of the union, each with the unit normal that points out of it."""
    edges = _edges(shapes)
    out, seen = [], set()
    for a, b in _pieces(edges, edges, reach):
        key = tuple(sorted((tuple(round(v, 6) for v in a), tuple(round(v, 6) for v in b))))
        if key in seen:
            continue
        seen.add(key)
        length = math.dist(a, b)
        nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        left = area.covered(mx + nx * TOUCH, my + ny * TOUCH)
        if left != area.covered(mx - nx * TOUCH, my - ny * TOUCH):
            out.append((a, b, (-nx, -ny) if left else (nx, ny)))
    return out


def _hit(p: tuple, way: tuple, far: float, near: dict) -> float | None:
    """How far along a unit direction from p the first segment is met, up to far."""
    q = (p[0] + way[0] * far, p[1] + way[1] * far)
    found = None
    for key in _squares(*p, *q):
        for (ax, ay), (bx, by) in near.get(key, ()):
            ex, ey = bx - ax, by - ay
            den = way[0] * ey - way[1] * ex
            if abs(den) < 1e-12:
                continue
            s = ((ax - p[0]) * ey - (ay - p[1]) * ex) / den
            u = ((ax - p[0]) * way[1] - (ay - p[1]) * way[0]) / den
            if 1e-9 < s <= far and -1e-9 <= u <= 1 + 1e-9 and (found is None or s < found):
                found = s
    return found


def wall_lines(walls: list, openings: list, origin: tuple) -> list:
    """The reference lines of the walls as segments, without the openings. A wall that stops short of another one is
    carried on to it. openings holds (centre, unit direction along the wall, width, host wall) in project metres."""
    ox, oy = origin
    lines = [((b["x"] - ox, b["y"] - oy), (e["x"] - ox, e["y"] - oy), t) for b, e, t in walls]
    near = _sorted_by_square([(a, b) for a, b, _ in lines])
    reach = {(a, b): t for a, b, t in lines}

    def carried(end: tuple, other_end: tuple, own: tuple) -> tuple:
        length = math.dist(end, other_end)
        ux, uy = (end[0] - other_end[0]) / length, (end[1] - other_end[1]) / length
        i, j = math.floor(end[0] / BUCKET), math.floor(end[1] / BUCKET)
        best = 0.0
        for c, d in {s for p in (-1, 0, 1) for q in (-1, 0, 1) for s in near.get((i + p, j + q), ())}:
            if (c, d) == own:
                continue
            limit = reach[c, d] + 0.05
            ex, ey = d[0] - c[0], d[1] - c[1]
            den = ux * ey - uy * ex
            if abs(den) > 1e-9:  # crossing walls: on to the other one's line, where that is on the other wall
                s = ((c[0] - end[0]) * ey - (c[1] - end[1]) * ex) / den
                u = ((c[0] - end[0]) * uy - (c[1] - end[1]) * ux) / den
                size = math.hypot(ex, ey)
                if best < s <= limit and -limit / size <= u <= 1 + limit / size:
                    best = s
            elif abs((c[0] - end[0]) * uy - (c[1] - end[1]) * ux) <= 0.02:  # in line: close a small gap
                for q in (c, d):
                    s = (q[0] - end[0]) * ux + (q[1] - end[1]) * uy
                    if best < s <= limit:
                        best = s
        return (end[0] + ux * best, end[1] + uy * best)

    out = []
    for (a, b, t), wall in zip(lines, walls):
        length = math.dist(a, b)
        if length < 1e-6:
            continue
        a2, b2 = carried(a, b, (a, b)), carried(b, a, (a, b))
        dx, dy = b2[0] - a2[0], b2[1] - a2[1]
        long = math.hypot(dx, dy)
        ux, uy = dx / long, dy / long
        gaps = []
        for at, along, width, host in openings:
            if same_wall(host, wall):
                mid = (at[0] - ox - a2[0]) * ux + (at[1] - oy - a2[1]) * uy
                gaps.append((mid - width / 2, mid + width / 2))
        done = 0.0
        for low, high in sorted(gaps):
            if low > done and done < long:
                out.append(((a2[0] + ux * done, a2[1] + uy * done),
                            (a2[0] + ux * min(low, long), a2[1] + uy * min(low, long))))
            done = max(done, high)
        if done < long - 1e-9:
            out.append(((a2[0] + ux * done, a2[1] + uy * done), b2))
    return out


def _opening_shape(at: tuple, along: tuple, width: float, thickness: float, cap: float, zones: Area,
                   edges: dict) -> tuple:
    """The floor of a door or passage: as wide as it is, and across the wall as far as the zones on either side."""
    nx, ny = -along[1], along[0]
    depth = []
    for side in (1, -1):
        way = (nx * side, ny * side)
        found = []
        for k in range(5):
            s = (width - 0.02) * (k / 4 - 0.5)
            p = (at[0] + along[0] * s, at[1] + along[1] * s)
            if zones.covered(p[0] + way[0] * 1e-4, p[1] + way[1] * 1e-4):
                found.append(0.0)
            else:
                d = _hit(p, way, cap, edges)
                if d is not None:
                    found.append(d)
        depth.append((max(found) if found else thickness / 2) + 0.002)
    ends = [(at[0] + along[0] * s, at[1] + along[1] * s) for s in (-width / 2, width / 2)]
    return ([(ends[0][0] - nx * depth[1], ends[0][1] - ny * depth[1]),
             (ends[1][0] - nx * depth[1], ends[1][1] - ny * depth[1]),
             (ends[1][0] + nx * depth[0], ends[1][1] + ny * depth[0]),
             (ends[0][0] + nx * depth[0], ends[0][1] + ny * depth[0])], [])


def walkable(zones: list, openings: list, walls: list, lines: list, origin: tuple, cell_m: float) -> "Scene":
    """The space to walk in. zones are (outline, holes) in metres from origin; openings and walls are in project
    metres, as for wall_lines; lines are the wall lines before any opening is cut. Zones less than a cell apart with
    no wall between are joined, as the walking grid joins them."""
    ox, oy = origin
    zone_area = Area(zones)
    edges = _sorted_by_square(_edges(zones))
    shapes = list(zones)
    for at, along, width, host in openings:
        shapes.append(_opening_shape((at[0] - ox, at[1] - oy), along, width, host[2], host[2] + 2 * cell_m,
                                     zone_area, edges))
    area = Area(shapes)
    walls_near = _sorted_by_square(lines)
    every = _sorted_by_square(_edges(shapes))
    bridges = []
    for a, b, out in _boundary(shapes, area, cell_m):
        far = []
        for part in (0.02, 0.5, 0.98):
            p = (a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part)
            met = _hit((p[0] + out[0] * 1e-4, p[1] + out[1] * 1e-4), out, cell_m, every)
            if met is None or _hit((p[0] - out[0] * 1e-4, p[1] - out[1] * 1e-4), out, met + 2e-4, walls_near) \
                    is not None:
                break
            far.append(met)
        if len(far) == 3:
            d = max(far) + 0.002
            bridges.append(([(a[0] - out[0] * 0.001, a[1] - out[1] * 0.001),
                             (b[0] - out[0] * 0.001, b[1] - out[1] * 0.001),
                             (b[0] + out[0] * d, b[1] + out[1] * d), (a[0] + out[0] * d, a[1] + out[1] * d)], []))
    if bridges:
        shapes += bridges
        area = Area(shapes)
    rim = [(a, b) for a, b, _ in _boundary(shapes, area, 1e-6)]
    return Scene(rim + wall_lines(walls, openings, origin), area)


def open_edges(own: list, others: list, lines: list) -> list:
    """Where one walks straight from another zone into one of the zones own, with no wall on the line."""
    mine, beyond = Area(own), Area(others)
    walls_near = _sorted_by_square(lines)
    out = []
    for a, b in _pieces(_edges(own), _edges(others) + _edges(own), 1e-6):
        length = math.dist(a, b)
        nx, ny = -(b[1] - a[1]) / length, (b[0] - a[0]) / length
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        for side in (1, -1):
            x, y = mx + nx * side * TOUCH, my + ny * side * TOUCH
            if not mine.covered(x, y) and beyond.covered(x, y):
                on_wall = any(_from_segment((mx, my), c, d) < 1e-4
                              for key in _squares(mx, my, mx, my) for c, d in walls_near.get(key, ()))
                if not on_wall:
                    out.append((a, b))
                break
    return out


def _from_segment(p: tuple, a: tuple, b: tuple) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    square = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / square)) if square else 0.0
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


class Scene:
    """Obstacles that block sight, within an area."""

    def __init__(self, segments: list, area: Area):
        self.segments, self.area = segments, area
        self._near: dict = {}
        items = [(ax, ay, bx - ax, by - ay) for (ax, ay), (bx, by) in segments]
        for item, ((ax, ay), (bx, by)) in zip(items, segments):
            for key in _squares(ax, ay, bx, by):
                self._near.setdefault(key, []).append(item)
        self._all = items if len(items) <= FEW else None  # few enough to try them all: quicker than sorting them out

    def with_barriers(self, more: list) -> "Scene":
        return Scene(self.segments + more, self.area)

    def sees(self, p: tuple, q: tuple) -> bool:
        """Whether the straight line between two points can be walked."""
        px, py = p
        dx, dy = q[0] - px, q[1] - py
        squares = (self._all,) if self._all is not None else map(self._near.get, _squares(px, py, q[0], q[1]))
        for items in squares:
            for ax, ay, ex, ey in items or ():
                den = dx * ey - dy * ex
                if den:
                    wx, wy = ax - px, ay - py
                    if 1e-9 < (wx * ey - wy * ex) / den < 1 - 1e-9 and \
                            -1e-9 <= (wx * dy - wy * dx) / den <= 1 + 1e-9:
                        return False
        return True

    def empty(self, x0: float, y0: float, x1: float, y1: float) -> bool:
        """Whether nothing at all stands in a box."""
        for i in range(math.floor(x0 / BUCKET), math.floor(x1 / BUCKET) + 1):
            for j in range(math.floor(y0 / BUCKET), math.floor(y1 / BUCKET) + 1):
                for ax, ay, ex, ey in self._near.get((i, j), ()):
                    if min(ax, ax + ex) <= x1 and max(ax, ax + ex) >= x0 and min(ay, ay + ey) <= y1 and \
                            max(ay, ay + ey) >= y0:
                        return False
        return True

    def stands_within(self, ring: list) -> bool:
        """Whether an end of an obstacle lies inside a closed line of walked points. No walked line crosses an obstacle,
        so anything between two routes has an end there."""
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        for i in range(math.floor(x0 / BUCKET), math.floor(x1 / BUCKET) + 1):
            for j in range(math.floor(y0 / BUCKET), math.floor(y1 / BUCKET) + 1):
                for ax, ay, ex, ey in self._near.get((i, j), ()):
                    for p in ((ax, ay), (ax + ex, ay + ey)):
                        if x0 < p[0] < x1 and y0 < p[1] < y1 and _inside(p[0], p[1], ring) and \
                                all(_from_segment(p, a, b) > 1e-4 for a, b in zip(ring, ring[1:] + ring[:1])):
                            return True
        return False

    def touches(self, p: tuple) -> bool:
        key = (math.floor(p[0] / BUCKET), math.floor(p[1] / BUCKET))
        return any(_from_segment(p, (ax, ay), (ax + ex, ay + ey)) < 1e-6 for ax, ay, ex, ey in self._near.get(key, ()))

    def corners(self) -> list:
        """The points where alone a shortest route turns: just off every end or corner that sticks into the free
        space, that is where the obstacles leave more than a half turn open."""
        ends: dict = {}
        for a, b in self.segments:
            for p, q in ((a, b), (b, a)):
                key = (round(p[0], 5), round(p[1], 5))
                ends.setdefault(key, (p, []))[1].append(math.atan2(q[1] - p[1], q[0] - p[0]))
        found = []
        for key in sorted(ends):
            p, angles = ends[key]
            square = (math.floor(p[0] / BUCKET), math.floor(p[1] / BUCKET))
            for ax, ay, ex, ey in self._near.get(square, ()):  # an end resting on the middle of another line
                if _from_segment(p, (ax, ay), (ax + ex, ay + ey)) < 1e-5 and \
                        min(math.dist(p, (ax, ay)), math.dist(p, (ax + ex, ay + ey))) > 1e-5:
                    angles += [math.atan2(ey, ex), math.atan2(-ey, -ex)]
            angles.sort()
            for first, then in zip(angles, angles[1:] + [angles[0] + 2 * math.pi]):
                gap = then - first
                if gap > math.pi + 0.01:
                    # Off a free end one stands to either side, not on the line of the wall: a route along the wall
                    # then passes another wall that meets it on that side.
                    turns = (-math.pi / 4, math.pi / 4) if gap > 2 * math.pi - 0.01 else (0.0,)
                    for turn in turns:
                        way = first + gap / 2 + turn
                        w = (p[0] + OFF * math.cos(way), p[1] + OFF * math.sin(way))
                        if self.area.covered(*w) and not self.touches(w):
                            found.append(w)
        return found


class Polyline:
    def __init__(self, points: list, key: int = 0):
        self.points, self.key = points, key  # key: which exit the route ends at
        self.segments = list(zip(points, points[1:]))
        self.at = [0.0]
        for a, b in self.segments:
            self.at.append(self.at[-1] + math.dist(a, b))
        self.length = self.at[-1]

    def point(self, walked: float) -> tuple:
        i = 0
        while i < len(self.segments) - 1 and self.at[i + 1] < walked:
            i += 1
        if not self.segments:
            return self.points[0]
        (a, b), span = self.segments[i], self.at[i + 1] - self.at[i]
        t = (walked - self.at[i]) / span if span else 0.0
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _one_way(scene: Scene, a: Polyline, b: Polyline) -> bool:
    """Whether two routes from one point to one exit are the same way: nothing stands between them (e.g. through either
    side of one doorway), or they run close together."""
    if a.key != b.key:
        return False
    close = all(min(_from_segment(p, c, d) for c, d in (there.segments or [(there.points[0], there.points[0])]))
                <= SAME_WAY for here, there in ((a, b), (b, a)) for p in here.points[1:])
    return close or not scene.stands_within(a.points + b.points[::-1])


def _add(scene: Scene, kept: list, line: Polyline) -> None:
    """Keep the shortest few routes that go different ways."""
    for i, other in enumerate(kept):
        if _one_way(scene, line, other):
            if line.length < other.length:
                kept[i] = line
                kept.sort(key=lambda r: r.length)
            return
    kept.append(line)
    kept.sort(key=lambda r: r.length)
    del kept[MAX_ROUTES:]


class Routes:
    """The shortest routes from anywhere in a scene to a set of target segments."""

    def __init__(self, scene: Scene, targets: list, tie: float):
        """targets are (from, to) segments to be reached at any point; routes within tie of the shortest are kept."""
        self.scene, self.targets, self.tie = scene, targets, tie
        self.turns = scene.corners()
        direct = [self._straight(v) for v in self.turns]
        to_go = [min((d for d, _, _ in found), default=math.inf) for found in direct]
        via: list[list] = [[] for _ in self.turns]
        heap = [(d, i) for i, d in enumerate(to_go) if d < math.inf]
        heapq.heapify(heap)
        done = [False] * len(self.turns)
        order = []
        while heap:
            d, u = heapq.heappop(heap)
            if done[u]:
                continue
            done[u] = True
            order.append(u)
            pu = self.turns[u]
            for v, pv in enumerate(self.turns):
                if done[v]:
                    continue
                new = d + math.dist(pu, pv)
                if new <= to_go[v] + tie and scene.sees(pv, pu):
                    via[v].append((new, u))
                    if new < to_go[v]:
                        to_go[v] = new
                        heapq.heappush(heap, (new, v))
        self.to_go, self.order = to_go, order
        self.tails: list[list] = [[] for _ in self.turns]
        for v in order:  # nearest first: the tails a tail goes on by are ready
            kept: list = []
            here = self.turns[v]
            for d, q, key in direct[v]:
                if d <= to_go[v] + tie:
                    _add(scene, kept, Polyline([here, q], key))
            for total, u in sorted(via[v]):
                if total > to_go[v] + tie:
                    break
                for tail in self.tails[u]:
                    line = self._taut([here, *tail.points], tail.key)
                    if line.length <= to_go[v] + tie:
                        _add(scene, kept, line)
            self.tails[v] = kept

    def _taut(self, points: list, key: int) -> Polyline:
        """A person turns only where the straight line is not free."""
        while len(points) > 2 and self.scene.sees(points[0], points[2]):
            del points[1]
        return Polyline(points, key)

    def _nearest(self, p: tuple, target: tuple) -> tuple:
        """(distance, point) of the nearest point of a target, kept just clear of its ends."""
        (ax, ay), (bx, by) = target
        dx, dy = bx - ax, by - ay
        square = dx * dx + dy * dy
        clear = min(0.003 / math.sqrt(square), 0.5)
        t = max(clear, min(1 - clear, ((p[0] - ax) * dx + (p[1] - ay) * dy) / square))
        q = (ax + dx * t, ay + dy * t)
        return math.dist(p, q), q

    def _straight(self, p: tuple) -> list:
        """(distance, point, target) for the targets whose nearest point is in sight. Where it is hidden the shortest
        way turns at a corner, which the graph has, so no other point of the target needs trying."""
        found = []
        for key, target in enumerate(self.targets):
            d, q = self._nearest(p, target)
            if self.scene.sees(p, q):
                found.append((d, q, key))
        return found

    def from_point(self, p: tuple, least: float = 0.0, most: float = math.inf) -> list[Polyline]:
        """The shortest route from a point, and routes by other ways no more than tie longer; empty if there is none.
        least and most, if known from a neighbouring point, bound the shortest length and save looking further."""
        queue = []  # (length, turn or -1, target, point of the target)
        for key, target in enumerate(self.targets):
            d, q = self._nearest(p, target)
            if d <= most + self.tie:
                queue.append((d, -1, key, q))
        for v in self.order:
            to_go = self.to_go[v]
            if to_go > most + self.tie:
                break
            total = math.dist(p, self.turns[v]) + to_go
            if least - 1e-6 <= total <= most + self.tie:
                queue.append((total, v, -1, None))
        heapq.heapify(queue)
        best, found = math.inf, []
        while queue:
            total, v, key, q = heapq.heappop(queue)
            if total > best + self.tie:
                break
            if v < 0:
                if self.scene.sees(p, q):
                    best = min(best, total)
                    _add(self.scene, found, Polyline([p, q], key))
            elif self.scene.sees(p, self.turns[v]):
                for tail in self.tails[v]:
                    line = self._taut([p, *tail.points], tail.key)
                    if line.length <= best + self.tie:
                        best = min(best, line.length)
                        _add(self.scene, found, line)
        if not found and (least > 0 or most < math.inf):
            return self.from_point(p)
        return [line for line in found if line.length <= best + self.tie]


def _reach(a0: tuple, a1: tuple, b0: tuple, b1: tuple, reach: float) -> tuple | None:
    """The part (as fractions) of segment a that lies within reach of segment b. It is one interval."""
    dx, dy = a1[0] - a0[0], a1[1] - a0[1]
    square = dx * dx + dy * dy
    bx, by = b1[0] - b0[0], b1[1] - b0[1]
    long = math.hypot(bx, by)
    low, high = math.inf, -math.inf
    for cx, cy in (b0, b1):  # within reach of an end of b
        ox, oy = a0[0] - cx, a0[1] - cy
        half = ox * dx + oy * dy
        left = half * half - square * (ox * ox + oy * oy - reach * reach)
        if left >= 0:
            root = math.sqrt(left)
            low, high = min(low, (-half - root) / square), max(high, (-half + root) / square)
    if long:  # beside b: how far along b and how far off it both change evenly along a
        ux, uy = bx / long, by / long
        lo, hi = -math.inf, math.inf
        for value, rate, least, most in (
                ((a0[0] - b0[0]) * ux + (a0[1] - b0[1]) * uy, dx * ux + dy * uy, 0.0, long),
                ((a0[1] - b0[1]) * ux - (a0[0] - b0[0]) * uy, dy * ux - dx * uy, -reach, reach)):
            if abs(rate) < 1e-12:
                if not least - 1e-9 <= value <= most + 1e-9:
                    lo, hi = 1.0, 0.0
            else:
                first, second = (least - value) / rate, (most - value) / rate
                lo, hi = max(lo, min(first, second)), min(hi, max(first, second))
        if lo <= hi:
            low, high = min(low, lo), max(high, hi)
    low, high = max(low, 0.0), min(high, 1.0)
    return (low, high) if high > low else None


def _sighted(scene: Scene, p: tuple, b0: tuple, b1: tuple, reach: float) -> bool:
    """Whether some point of segment b within reach of p is in sight of it."""
    dx, dy = b1[0] - b0[0], b1[1] - b0[1]
    square = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - b0[0]) * dx + (p[1] - b0[1]) * dy) / square)) if square else 0.0
    q = (b0[0] + dx * t, b0[1] + dy * t)
    d = math.dist(p, q)
    if d > reach + 1e-6:
        return False
    if scene.sees(p, q):
        return True
    # The nearest point may be behind the end of a wall while one further along is in sight.
    spread = math.sqrt(max(reach * reach - d * d, 0.0) / square) if square else 0.0
    low, high = max(t - spread, 0.0), min(t + spread, 1.0)
    return high > low and any(scene.sees(p, (b0[0] + dx * s, b0[1] + dy * s))
                              for s in (low + (high - low) * k / TRIES for k in range(TRIES + 1)))


def _against(route: Polyline) -> list:
    """The segments of a route; a route that starts on its exit is a point."""
    return route.segments or [(route.points[0], (route.points[0][0] + 1e-6, route.points[0][1]))]


class Comparison:
    """How much of one route lies within reach of another with no wall between."""

    def __init__(self, scene: Scene, reach: float, step: float):
        self.scene, self.reach, self.step = scene, reach, step  # step: between the places a wall is looked for
        self._kept: dict = {}  # the far ends of routes are shared by many starts
        self._open: dict = {}  # the same without regard to walls

    def _near(self, a: tuple, b: tuple) -> list:
        """The parts (as fractions) of segment a near segment b."""
        (a0, a1), (b0, b1) = a, b
        if a == b:
            return [(0.0, 1.0)]
        part = _reach(a0, a1, b0, b1, self.reach)
        if part is None:
            return []
        low, high = part
        length = math.dist(a0, a1)

        def at(t: float) -> tuple:
            return (a0[0] + (a1[0] - a0[0]) * t, a0[1] + (a1[1] - a0[1]) * t)

        first, last = at(low), at(high)
        if self.scene.empty(min(first[0], last[0]) - self.reach, min(first[1], last[1]) - self.reach,
                            max(first[0], last[0]) + self.reach, max(first[1], last[1]) + self.reach):
            return [part]  # nothing anywhere near that could be in between
        n = max(math.ceil((high - low) * length / self.step), 1)
        marks = [low + (high - low) * i / n for i in range(n + 1)]
        seen = [_sighted(self.scene, at(t), b0, b1, self.reach) for t in marks]
        parts: list = []

        def count(low: float, high: float) -> None:
            if parts and parts[-1][1] >= low:
                parts[-1] = (parts[-1][0], high)
            else:
                parts.append((low, high))

        for i in range(n):
            if seen[i] and seen[i + 1]:
                count(marks[i], marks[i + 1])
            elif seen[i] or seen[i + 1]:  # sight ends somewhere between: look closer, and count towards too long
                finer = [marks[i] + (marks[i + 1] - marks[i]) * k / FINER for k in range(FINER + 1)]
                near = [seen[i], *(_sighted(self.scene, at(t), b0, b1, self.reach) for t in finer[1:-1]), seen[i + 1]]
                for k in range(FINER):
                    if near[k] or near[k + 1]:
                        count(finer[k], finer[k + 1])
        return parts

    def at_most(self, route: Polyline, other: Polyline) -> float:
        """together()["repeated"] as if there were no walls: never less than it, and much quicker."""
        repeated = 0.0
        against = _against(other)
        for i, a in enumerate(route.segments):
            parts = []
            for j, b in enumerate(against):
                if a == b:
                    parts = [(0.0, 1.0)]
                    break
                if i and j:
                    if (a, b) not in self._open:
                        self._open[a, b] = _reach(*a, *b, self.reach)
                    part = self._open[a, b]
                else:
                    part = _reach(*a, *b, self.reach)
                if part:
                    parts.append(part)
            parts.sort()
            done = covered = 0.0
            for low, high in parts:
                if high > done:
                    covered += high - max(low, done)
                    done = high
            repeated += covered * (route.at[i + 1] - route.at[i])
        return repeated

    def together(self, route: Polyline, other: Polyline) -> dict:
        """The length of route near the other one, where it first leaves it and how much comes back after that."""
        repeated = rejoined = 0.0
        first = None
        against = _against(other)
        for i, a in enumerate(route.segments):
            start, length = route.at[i], route.at[i + 1] - route.at[i]
            if not length:
                continue
            parts: list = []
            for j, b in enumerate(against):
                if i and j:
                    if (a, b) not in self._kept:
                        self._kept[a, b] = self._near(a, b)
                    parts += self._kept[a, b]
                else:
                    parts += self._near(a, b)
            parts.sort()
            done = 0.0
            for low, high in parts:
                if low > done + 1e-6 and first is None:
                    first = start + done * length
                if high > done:
                    near = (high - max(low, done)) * length
                    repeated += near
                    if first is not None:
                        rejoined += near
                    done = high
            if done < 1 - 1e-6 and first is None:
                first = start + done * length
        return {"repeated": repeated, "rejoined": rejoined,
                "separates_at": None if first is None else route.point(first)}
