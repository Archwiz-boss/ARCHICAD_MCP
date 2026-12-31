"""Curved, polygonal and curtain walls, for the repeated walking distance in check_walking_distance.

The walkable floor (egress_space) has no such walls, so a route can run straight through one. Nothing is blocked here:
this only tells which of them a route, or the line between two routes, really meets, so that no length is given there.
Method and limits: domain/walking-distance-archicad.md."""

from __future__ import annotations

import heapq
import math
from collections import Counter
from typing import Callable, Iterable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools.egress_routes import Line, _in_the_way, _within
from archicad_study_mcp.tools.egress_space import Sight, Space, distance, inside
from archicad_study_mcp.tools.openings import keyword_hit

ASIDE = 0.02  # a route only brushes a wall if people get past the wall no further than this from the route
GRID = ASIDE / 8  # the way past is looked for in steps of this size
ON_IT = 0.002  # a point this near the face of a wall is on the wall, on neither side of it
CLEAR = 0.001  # a route is taken this far clear of the corners it turns at: a wall often starts there or runs by
SNAP = 0.05  # a wall that ends this near the edge of the floor ends at it
CHANGE = 0.05  # a wall between two routes counts if it makes the repeated length this much shorter
THIN = 1.0  # a wall known by its 3D box only is taken as a line along it if the box is no wider than this
BEHIND = 0.3  # a route that ends at the open edge of a stair is followed this far into it
SEEN = (None, "Straight", "Trapezoid")
LISTED = 20  # so many walls whose position is not known are listed; the count is always complete
DOOR_WORDS = ["門", "door"]
DATA_ERRORS = (AttributeError, IndexError, KeyError, TypeError, ValueError, ZeroDivisionError)  # incomplete data


class Opening:
    """A doorway in one of these walls: its middle, the direction of the wall there and its width."""

    def __init__(self, at: tuple, along: tuple, width: float):
        self.at, self.along, self.width = at, along, width
        half = width / 2 + 2e-3
        self.line = tuple((at[0] + along[0] * s, at[1] + along[1] * s) for s in (-half, half))


class UnseenWall:
    """line: points along the wall. ring: the outline of its body, instead of line. Metres in project coordinates until
    move() is called. Neither: the position could not be read."""

    def __init__(self, guid: str, name: str | None, kind: str, line: list | None = None, ring: list | None = None,
                 thickness: float = 0.3, box: dict | None = None, doors: Callable | None = None):
        self.guid, self.name, self.kind, self.thickness, self.box = guid, name, kind, thickness, box
        self.line, self.ring = line, ring
        self.openings: list[Opening] = []
        self.doors_unread = False  # a panel that may be a door could not be read
        self.origin = (0.0, 0.0)
        self.plugs: list = []  # gaps between the ends of the wall and the edge of the floor, too narrow to count
        self._doors = doors  # reads the doors that are part of the wall itself; asked only if a route meets it

    @property
    def placed(self) -> bool:
        return bool(self.line or self.ring)

    def move(self, origin: tuple) -> None:
        self.origin = origin
        ox, oy = origin
        self.place([(x - ox, y - oy) for x, y in self.line or self.ring])

    def place(self, points: list) -> None:
        if self.ring:
            self.ring = points
            pieces = list(zip(points, [*points[1:], points[0]]))
        else:
            self.line = points
            pieces = list(zip(points, points[1:]))
        self.pieces = [(a, b) for a, b in pieces if math.dist(a, b) > 1e-6]
        self._sides()
        xs, ys = [x for p in self.pieces for x, _ in p], [y for p in self.pieces for _, y in p]
        self.bounds = min(xs), min(ys), max(xs), max(ys)
        self.bulge = max(distance(p, self.line[0], self.line[-1]) for p in self.line) if self.kind == "curved_wall" else 0

    def ways(self) -> list[Opening]:
        if self._doors:
            ox, oy = self.origin
            found, self.doors_unread = self._doors()
            self.openings += [Opening((x - ox, y - oy), along, width) for (x, y), along, width in found]
            self._doors = None
        return self.openings

    def off(self, p: tuple) -> float:
        return min(distance(p, a, b) for a, b in self.pieces)

    def in_doorway(self, p: tuple) -> bool:
        """Whether a point in the body of a polygonal wall is in a doorway: within the width of a door (and ASIDE beside
        it), in the part of the body that the line across the wall there meets nearest to the door."""
        for way in self.ways():
            (ux, uy), (x, y) = way.along, way.at
            s, t = (p[0] - x) * ux + (p[1] - y) * uy, (p[1] - y) * ux - (p[0] - x) * uy
            if abs(s) > way.width / 2 + ASIDE:
                continue
            cuts = []  # where the line across the wall at s meets the faces, as distances from the door line
            for a, b in self.pieces:
                (sa, ta), (sb, tb) = (((q[0] - x) * ux + (q[1] - y) * uy - s, (q[1] - y) * ux - (q[0] - x) * uy)
                                      for q in (a, b))
                if (sa > 0) != (sb > 0):
                    cuts.append(ta + (tb - ta) * sa / (sa - sb))
            cuts.sort()
            parts = list(zip(cuts[::2], cuts[1::2]))
            if parts:
                low, high = min(parts, key=lambda part: max(part[0], -part[1], 0.0))
                if low - ON_IT <= t <= high + ON_IT and max(low, -high, 0.0) <= self.near(way):
                    return True
        return False

    def deep(self, route: Line) -> bool:
        """Whether a route gets further than ASIDE into the body of a polygonal wall anywhere but in a doorway."""
        x0, y0, x1, y1 = self.bounds
        for a, b in route.segments or [(route.points[0], route.points[0])]:
            if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
                continue
            size, walked = math.dist(a, b), 0.0
            while True:
                share = walked / size if size else 0.0
                p = a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share
                off, within = self.off(p), inside(*p, self.ring)
                if within and off > ASIDE and not self.in_doorway(p):
                    return True
                if walked >= size:
                    break
                # the depth grows by no more than the way walked, so this much cannot be missed
                walked = min(size, walked + max(0.001, ASIDE - off if within else ASIDE + off))
        return False

    def less_doorways(self, pieces: list) -> list:
        out = pieces
        for way in self.ways():
            (ux, uy), (x, y), near = way.along, way.at, self.near(way)
            rest = []
            for a, b in out:
                low, high = ((p[0] - x) * ux + (p[1] - y) * uy for p in (a, b))
                if low == high or distance(way.at, a, b) > near:
                    rest.append((a, b))
                    continue
                first, last = sorted((s - low) / (high - low) for s in (-way.width / 2, way.width / 2))
                for t0, t1 in ((0.0, min(first, 1.0)), (max(last, 0.0), 1.0)):
                    if t1 > t0:
                        rest.append(tuple((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in (t0, t1)))
            out = rest
        return out

    def near(self, way: Opening) -> float:
        """How far from the place of a doorway the wall can be met by a route that uses it: a door in a curved wall is
        placed on the chord."""
        return 2 * self.bulge + self.thickness + way.width

    def _sides(self) -> None:
        """Closed walks along the faces, each with the open side on the left: once round the wall. Along a line that is
        out on one side and back on the other; one that closes on itself has an inside and an outside."""
        points = [self.pieces[0][0], *(b for _, b in self.pieces)]
        if self.ring:
            turn = sum(a[0] * b[1] - b[0] * a[1] for a, b in self.pieces)
            walks = [points if turn < 0 else points[::-1]]
        elif len(points) > 3 and math.dist(points[0], points[-1]) < SNAP:
            walks = [points, points[::-1]]
        else:
            walks = [points + points[-2::-1]]
        self.walks = [Line(walk) for walk in walks]
        self.starts = [0.0]
        for a, b in self.pieces:
            self.starts.append(self.starts[-1] + math.dist(a, b))

    def faces(self, piece: int, at: tuple, leftwards: bool) -> list:
        """Where a route that crosses a piece at a point meets the faces: (walk, how far along it), for a line first the
        side it comes from, then the other. leftwards: it gets to the left of the piece."""
        along, whole = self.starts[piece] + math.dist(self.pieces[piece][0], at), self.starts[-1]
        if self.ring:
            forward = self.walks[0].points[0] == self.pieces[0][0] and self.walks[0].points[1] == self.pieces[0][1]
            return [(0, along if forward else whole - along)]
        left, right = ((0, along), (1, whole - along)) if len(self.walks) == 2 else ((0, along), (0, 2 * whole - along))
        return [right, left] if leftwards else [left, right]

    def corner(self, at: tuple) -> tuple:
        """The place on the faces of a corner or an end of the wall. A route through the gap there (plugs) meets it."""
        n, p = min(((n, p) for n, piece in enumerate(self.pieces) for p in piece), key=lambda item: math.dist(item[1], at))
        return self.faces(n, p, True)[0]

    def way_past(self, route: Line, one: tuple, two: tuple) -> float | None:
        """The length of the walk along the faces from where a route first meets the wall to where it leaves it, each
        given as (distance along the route, walk, distance along that), if it stays within ASIDE of the route. How
        thick the wall is makes no difference: from the middle of a wall the walk leads round one of its ends."""
        (t0, walk, s0), (t1, other, s1) = one, two
        if walk != other:
            return None
        line = self.walks[walk]
        for on in (1, -1):
            size = (on * (s1 - s0)) % line.length
            corners = sorted((d, p) for p, s in zip(line.points[:-1], line.at)
                             if 1e-9 < (d := (on * (s - s0)) % line.length) < size - 1e-9)
            stops, near = [(0.0, route.point(t0)), *corners, (size, route.point(t1))], True
            for (d0, p), (d1, q) in zip(stops, stops[1:]):
                steps = max(1, math.ceil((d1 - d0) / ASIDE))
                near = all(min(distance((p[0] + (q[0] - p[0]) * n / steps, p[1] + (q[1] - p[1]) * n / steps), a, b)
                               for a, b in route.segments) <= ASIDE for n in range(1, steps + 1))
                if not near:
                    break
            if near:
                return size
        return None

    def stops(self, route: Line, met: list, free: Callable) -> bool:
        """Whether a route that meets the faces at these places goes through the wall anywhere but at a doorway.
        free(t0, t1, size): whether people get from one place on the route to another close beside it, by a way of about
        this length."""
        met = [(t, *face) for t, faces in sorted(met, key=lambda item: item[0]) for face in faces]
        entries = range(0, len(met), 2)

        def clear(t: float, to: float) -> float:
            """A place on the route from t towards the next one where it meets the wall, clear of the wall if possible."""
            best, most, step = t, -1.0, GRID / 4
            while most < 2 * GRID and step < abs(to - t):
                s = t + math.copysign(step, to - t)
                if (off := self.off(route.point(s))) > most:
                    best, most = s, off
                step *= 1.5
            return best if most > 0 else (t + to) / 2

        def past(k: int, j: int, size: float) -> bool:
            return free(clear(met[k][0], met[k - 1][0] if k else 0.0),
                        clear(met[j][0], met[j + 1][0] if j + 1 < len(met) else route.length), size)

        doors = set()  # the entry of every passage through a doorway
        for way in self.ways():
            for n, (a, b) in enumerate(route.segments):
                t = _meets(a, b, *way.line)
                through = t is not None
                if not through:  # close by its side: the way beside the route decides
                    if (t := _brushes(a, b, *way.line)) is None:
                        continue
                at = route.at[n] + t * math.dist(a, b)

                def off(k: int) -> float:
                    return max(met[k][0] - at, at - (met[k + 1][0] if k + 1 < len(met) else route.length))

                k = min((k for k in entries if k not in doors), key=off, default=None)
                if k is not None and off(k) <= self.near(way) and (
                        through or k + 1 < len(met) and past(k, k + 1, max(0.0, off(k)) + ASIDE)):
                    doors.add(k)
        reached = {0}
        for k in entries:
            if k not in reached:
                continue
            if k in doors:
                reached.add(k + 2)
            for j in reversed(range(k + 1, len(met), 2)):  # the furthest first: that settles it
                if len(met) in reached:
                    return False
                if j + 1 not in reached and (size := self.way_past(route, met[k], met[j])) is not None and \
                        past(k, j, size):
                    reached.add(j + 1)
        return not any(k >= len(met) for k in reached)


def _named(wall: UnseenWall) -> dict:
    return {"guid": wall.guid, "id": wall.name, "kind": wall.kind}


def _side(p: tuple, a: tuple, b: tuple) -> bool:
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0


def _meets(p: tuple, q: tuple, a: tuple, b: tuple) -> float | None:
    """Where on p-q (as a fraction) it crosses a-b. A point on a line counts as left of it, so that a path through the
    corner of two pieces crosses one of them, not none or both."""
    if _side(p, a, b) == _side(q, a, b) or _side(a, p, q) == _side(b, p, q):
        return None
    dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], b[0] - a[0], b[1] - a[1]
    turn = dx * ey - dy * ex
    return max(0.0, min(1.0, ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / turn)) if turn else None


def _brushes(p: tuple, q: tuple, a: tuple, b: tuple) -> float | None:
    """Where on p-q (as a fraction) it is nearest to a-b, which it does not cross, if that is within ASIDE."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    found = [(distance(p, a, b), 0.0), (distance(q, a, b), 1.0)]
    for end in (a, b):
        t = ((end[0] - p[0]) * dx + (end[1] - p[1]) * dy) / ((dx * dx + dy * dy) or 1.0)
        if 0 < t < 1:
            found.append((math.dist(end, (p[0] + dx * t, p[1] + dy * t)), t))
    off, t = min(found)
    return t if off <= ASIDE else None


def _clear_of_corners(points: list) -> list:
    """A taut route turns round what lies on the inner side of the turn: every corner is moved to the outer side."""
    out = [points[0]]
    for a, p, b in zip(points, points[1:], points[2:]):
        back, on = math.dist(p, a) or 1.0, math.dist(p, b) or 1.0
        dx, dy = (a[0] - p[0]) / back + (b[0] - p[0]) / on, (a[1] - p[1]) / back + (b[1] - p[1]) / on
        size = math.hypot(dx, dy)
        out.append((p[0] - dx / size * CLEAR, p[1] - dy / size * CLEAR) if size > 1e-9 else p)
    return [*out, points[-1]]


class Unseen:
    """These walls on one story. compare and the routes come from the solver of egress_repeat."""

    def __init__(self, walls: Iterable[UnseenWall], cell_m: float, origin: tuple):
        self.walls = list(walls)
        self.cell_m = cell_m
        self.placed = [w for w in self.walls if w.placed]
        for wall in self.placed:
            wall.move(origin)
        self.origin = origin
        self.points: Counter = Counter()  # number of a wall -> the start points given up for it
        self.edges: Sight | None = None  # what bounds the walkable floor
        self.barriers: list = []  # (number of a wall, its pieces that can stand between two routes)
        self.sight: Sight | None = None
        self._met: dict = {}
        self._between: dict = {}

    def add_door(self, wall_guid: str, at: tuple, along: tuple, width: float) -> None:
        for wall in self.placed:
            if wall.guid.lower() == wall_guid.lower():
                wall.openings.append(Opening(at, along, width))

    def kind_at(self, x: float, y: float) -> str | None:
        """The kind of wall at a point in project coordinates, as the reasons of only_on_walking_grid name it."""
        p = x - self.origin[0], y - self.origin[1]
        for wall in self.walls:
            box, reach = wall.box, self.cell_m
            if wall.placed:
                there = wall.off(p) <= reach + (wall.thickness if wall.line else 0.0) or \
                    bool(wall.ring) and inside(*p, wall.ring)
            else:
                there = bool(box) and box["xMin"] - reach <= x <= box["xMax"] + reach and \
                    box["yMin"] - reach <= y <= box["yMax"] + reach
            if there:
                return "curtain_wall" if wall.kind == "curtain_wall" else "curved_or_polygonal_wall"
        return None

    def holds(self, x: float, y: float) -> bool:
        """Whether a point lies in or on one of the walls."""
        p = (x, y)
        return any(wall.bounds[0] - ON_IT <= x <= wall.bounds[2] + ON_IT and
                   wall.bounds[1] - ON_IT <= y <= wall.bounds[3] + ON_IT and
                   (bool(wall.ring) and inside(x, y, wall.ring) or wall.off(p) <= ON_IT) for wall in self.placed)

    def met_by(self, line: Line, end: tuple | None = None) -> set:
        """The numbers of the walls a route goes through other than at a doorway. end: a point past its last one."""
        if not line.segments:
            return set()
        route = Line(_clear_of_corners(line.points + ([end] if end else [])))
        cuts: dict = {}
        for n, segment in enumerate(route.segments):
            if n < 2:  # the rest of a route is shared by many starts
                found = self._crossings(segment)
            elif (found := self._met.get(segment)) is None:
                found = self._met[segment] = self._crossings(segment)
            for number, t, faces in found:
                cuts.setdefault(number, []).append((route.at[n] + t * (route.at[n + 1] - route.at[n]), faces))
        return {number for number, met in cuts.items()
                if self.placed[number].stops(route, met, lambda *way: self._way_beside(route, *way))}

    def not_clear_of(self, line: Line) -> set:
        """The numbers of the walls a walking route is not clear of. A polygonal wall has a body: the route goes into it
        further than ASIDE somewhere that is not a doorway, or goes through it from one side to the other, however thin
        it is. A route that only starts or ends in the
        body or on a face, no deeper than that, brushes it."""
        out = {n for n, wall in enumerate(self.placed) if wall.ring and wall.deep(line)}
        for n in self.met_by(line) - out:
            wall = self.placed[n]
            if wall.ring:
                points = line.points[:]
                for end in (0, -1):  # leave out the stretch at either end in or on the body
                    while points and (inside(*points[end], wall.ring) or wall.off(points[end]) <= ON_IT):
                        del points[end]
                if len(points) < len(line.points) and (len(points) < 2 or n not in self.met_by(Line(points))):
                    continue
            out.add(n)
        return out

    def _way_beside(self, route: Line, s0: float, s1: float, size: float) -> bool:
        """Whether a way leads from one place on a route to another within ASIDE of it that crosses no wall and no edge of
        the floor. Looked for on a small grid; every step is checked, so no wall is too thin for it."""
        p, q = route.point(s0), route.point(s1)
        first, last = max(0.0, s0 - size - ASIDE), min(route.length, s1 + size + ASIDE)
        part = [route.point(first), *(c for c, s in zip(route.points, route.at) if first < s < last), route.point(last)]
        part = list(zip(part, part[1:]))
        x0, x1 = min(p[0] for ab in part for p in ab) - ASIDE, max(p[0] for ab in part for p in ab) + ASIDE
        y0, y1 = min(p[1] for ab in part for p in ab) - ASIDE, max(p[1] for ab in part for p in ab) + ASIDE
        solid = [((x, y), (x + ex, y + ey)) for x, y, ex, ey in self.edges.around(x0, y0, x1, y1)] if self.edges else []
        for wall in self.placed:
            solid += [(a, b) for a, b in [*wall.less_doorways(wall.pieces), *wall.plugs]
                      if min(a[0], b[0]) <= x1 and max(a[0], b[0]) >= x0 and min(a[1], b[1]) <= y1 and
                      max(a[1], b[1]) >= y0]

        def step(a: tuple, b: tuple) -> bool:
            return all(_meets(a, b, c, d) is None for c, d in solid)

        # The grid is turned a little, so that its points do not lie in line with the walls.
        across, up = GRID * math.cos(0.3), GRID * math.sin(0.3)

        def node(i: int, j: int) -> tuple:
            return p[0] + i * across - j * up, p[1] + i * up + j * across

        seen, todo = {(0, 0)}, [(math.dist(p, q), 0, 0)]
        while todo:
            _, i, j = heapq.heappop(todo)
            here = node(i, j)
            if math.dist(here, q) <= 1.5 * GRID and step(here, q):
                return True
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                other = i + di, j + dj
                if other in seen:
                    continue
                there = node(*other)
                if min(distance(there, a, b) for a, b in part) <= ASIDE and step(here, there):
                    seen.add(other)
                    heapq.heappush(todo, (math.dist(there, q), *other))
        return False

    def close_to(self, space: Space) -> None:
        """Walls that stop a hair short of the edge of the floor are carried on to it."""
        self.edges = space.outline
        self._met.clear()  # crossings found so far do not have the plugs added here
        for wall in self.placed:
            points = list(wall.ring or wall.line)
            for n in range(len(points)) if wall.ring else (0, len(points) - 1):
                x, y = points[n]
                near = [(distance((x, y), (ax, ay), (ax + ex, ay + ey)), ax, ay, ex, ey) for ax, ay, ex, ey in
                        space.outline.around(x - SNAP, y - SNAP, x + SNAP, y + SNAP)]
                size, ax, ay, ex, ey = min(near, default=(math.inf,) * 5)
                if not 1e-9 < size < SNAP:
                    continue
                t = max(0.0, min(1.0, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey)))
                edge = ax + ex * t, ay + ey * t
                middle = (x + edge[0]) / 2, (y + edge[1]) / 2
                if size < CLEAR:  # it does end there: the outline is drawn a hair outside the zones
                    wall.plugs.append(((x, y), edge))
                elif not space.free(*middle):
                    continue
                elif wall.ring and (inside(*middle, wall.ring) or wall.off(middle) < 1e-6):
                    points[n] = edge  # the wall runs on past the edge: only what is on the floor counts
                else:
                    wall.plugs.append(((x, y), edge))
            wall.place(points)

    def _crossings(self, segment: tuple) -> list:
        (px, py), (qx, qy) = p, q = segment
        out = []
        for number, wall in enumerate(self.placed):
            out += [(number, t, [wall.corner(a)] * 2) for a, b in wall.plugs if (t := _meets(p, q, a, b)) is not None]
            x0, y0, x1, y1 = wall.bounds
            if max(px, qx) < x0 or min(px, qx) > x1 or max(py, qy) < y0 or min(py, qy) > y1:
                continue
            for n, (a, b) in enumerate(wall.pieces):
                if (t := _meets(p, q, a, b)) is not None:
                    at = px + (qx - px) * t, py + (qy - py) * t
                    out.append((number, t, wall.faces(n, at, _side(q, a, b))))
        return out

    def stand_between(self, cells: Iterable, reach: float) -> None:
        """Finds the pieces that can stand between two routes no more than reach apart: those with floor on both sides.
        Curtain walls round the building have none outside. cells: (x, y) of the middles of the cells of all zones."""
        size, floor = max(self.cell_m, 0.25), {}
        for x, y in cells:
            floor.setdefault((int(x // size), int(y // size)), (x, y))
        around = math.ceil((reach + 0.5) / size)
        self.reach, self.barriers = reach, []
        for number, wall in enumerate(self.placed):
            keep = []
            for a, b in wall.pieces:
                parts = max(1, math.ceil(math.dist(a, b) / 0.5))
                for n in range(parts):
                    c, d = (tuple(a[i] + (b[i] - a[i]) * (n + k) / parts for i in (0, 1)) for k in (0, 1))
                    gx, gy = int((c[0] + d[0]) / 2 // size), int((c[1] + d[1]) / 2 // size)
                    near = (p for i in range(-around, around + 1) for j in range(-around, around + 1)
                            if (p := floor.get((gx + i, gy + j))))
                    if len({_side(p, c, d) for p in near}) == 2:
                        keep.append((c, d))
            if keep and (keep := wall.less_doorways(keep)):
                self.barriers.append((number, keep))
        self.sight = Sight([piece for _, keep in self.barriers for piece in keep]) if self.barriers else None

    def may_part(self, a: Line, b: Line) -> bool:
        """Whether one of the walls could stand between two routes where they are within reach. Cheap."""
        if not self.sight:
            return False
        for i, own in enumerate(a.segments):
            for j, other in enumerate(b.segments):
                if i and j:
                    if (own, other) not in self._between:
                        self._between[own, other] = self._parted(own, other)
                    if self._between[own, other]:
                        return True
                elif self._parted(own, other):
                    return True
        return False

    def may_matter(self, a: list, b: list) -> bool:
        """The same for all segments of two bundles of routes, and whether a wall crosses one of them."""
        return any(self._crossings(segment) for segment in a + b) or \
            self.sight is not None and any(self._parted(own, other) for own in a for other in b)

    def _parted(self, own: tuple, other: tuple) -> bool:
        if own[0] == own[1] or other[0] == other[1] or (part := _within(*own, *other, self.reach)) is None:
            return False
        ends = []
        for (a, b), share in ((own, part), (other, _within(*other, *own, self.reach) or (0.0, 1.0))):
            ends += [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in share]
        xs, ys = [p[0] for p in ends], [p[1] for p in ends]
        items = self.sight.around(min(xs), min(ys), max(xs), max(ys))
        return bool(items) and bool(_in_the_way(tuple(ends), items))

    def report(self) -> dict:
        """For the story: the walls that points were given up for, and those that were not looked at."""
        unread = [w for w in self.walls if not w.placed]
        return {"count": len(self.walls),
                "in_the_way": [self.listed(n) | {"points": self.points[n]} for n in sorted(
                    self.points, key=lambda n: (-self.points[n], self.placed[n].guid))],
                "not_included": {"count": len(unread), "walls": [_named(w) for w in unread[:LISTED]]},
                "doors_in_curtain_walls": [
                    {"guid": w.guid, "id": w.name, "x": round(way.at[0] + self.origin[0], 2),
                     "y": round(way.at[1] + self.origin[1], 2), "width_m": round(way.width, 2)}
                    for w in self.placed if w.kind == "curtain_wall" for way in w.openings]}

    def listed(self, number: int) -> dict:
        return _named(self.placed[number])

    def warnings(self) -> list[str]:
        unread = [w for w in self.walls if not w.placed]
        out = []
        if self.points:
            out.append("Repeated distance: paths meet curved, polygonal or curtain walls, which do not block here. No "
                       "length is given for those points (unseen_walls.in_the_way). max_walking_m goes through these "
                       "walls too and can be too short.")
        if unread:
            out.append(f"Repeated distance: the position of {len(unread)} wall(s) could not be read. They were not "
                       "included, so a path may go through one (unseen_walls.not_included).")
        return out


def _arc(b: tuple, e: tuple, angle: float) -> list:
    """Points along an arc from b to e. A positive angle runs counter-clockwise, as in polygonArcs."""
    k = 0.5 / math.tan(angle / 2)
    x, y = (b[0] + e[0]) / 2 - (e[1] - b[1]) * k, (b[1] + e[1]) / 2 + (e[0] - b[0]) * k
    radius = math.dist((x, y), b)
    parts = max(4, math.ceil(abs(angle) / (2 * math.sqrt(2 * 0.002 / max(radius, 0.01)))))  # within 2 mm of the arc
    turns = [angle * n / parts for n in range(1, parts)]
    return [b, *((x + (b[0] - x) * math.cos(t) - (b[1] - y) * math.sin(t),
                  y + (b[0] - x) * math.sin(t) + (b[1] - y) * math.cos(t)) for t in turns), e]


def _outline(details: dict) -> list | None:
    points = [(float(p["x"]), float(p["y"])) for p in details.get("polygonOutline") or []]
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        return None
    turns = {}
    for arc in details.get("polygonArcs") or []:
        turns[arc["begIndex"], arc["endIndex"]] = arc["arcAngle"]
        turns[arc["endIndex"], arc["begIndex"]] = -arc["arcAngle"]
    out = []
    for n, p in enumerate(points):
        m = (n + 1) % len(points)
        angle = turns.get((n, m)) or 0.0
        out += _arc(p, points[m], angle)[:-1] if abs(angle) > 1e-9 and p != points[m] else [p]
    return out


def _fits(line: list, box: dict) -> float:
    xs, ys = [x for x, _ in line], [y for _, y in line]
    return abs(min(xs) - box["xMin"]) + abs(max(xs) - box["xMax"]) + abs(min(ys) - box["yMin"]) + \
        abs(max(ys) - box["yMax"])


def _along_box(box: dict) -> list | None:
    """The middle of a thin box, lengthwise."""
    x0, y0, x1, y1 = (float(box[k]) for k in ("xMin", "yMin", "xMax", "yMax"))
    if min(x1 - x0, y1 - y0) > THIN or max(x1 - x0, y1 - y0) < 1e-3:
        return None
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y), (x1, y)] if x1 - x0 >= y1 - y0 else [(x, y0), (x, y1)]


def _door_panels(gw, port: int, guid: str) -> tuple[list, bool]:
    """The doors in a curtain wall as (middle, direction, width): panels that reach down to the floor and whose class
    has a word for a door in its name. A curtain wall has no Door elements. Also: whether a panel that may be a door
    could not be read."""
    try:
        subs = gw.tapir(port, "GetSubelementsOfHierarchicalElements", {"elements": [ac.eid(guid)]}).get("subelements")
        panels = [ac.guid_of(p) for p in ((subs or [{}])[0].get("cWallPanels") or [])]
        rows = ac.details_of(gw, port, panels, ["details"]) if panels else []
    except Exception:  # without its panels the wall has no known door: paths through it are given up
        return [], True
    out, unread = [], False
    for row in rows:
        try:
            d = row["details"]
            if d.get("isHidden") or not keyword_hit(d["className"], DOOR_WORDS):
                continue
            points = [tuple(float(p[key]) for key in ("x", "y", "z")) for p in d["polygonCoordinates"]]
            if len(points) < 3:
                raise ValueError("no outline")
        except DATA_ERRORS:  # a panel that cannot be read is no door: paths through it are given up
            unread = True
            continue
        if min(z for _, _, z in points) > 0.5:
            continue
        a, b = max(((p[:2], q[:2]) for p in points for q in points), key=lambda pq: math.dist(*pq))
        if (width := math.dist(a, b)) > 1e-3:
            out.append((((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((b[0] - a[0]) / width, (b[1] - a[1]) / width), width))
    return out, unread


def _usable(points: list | None) -> list | None:
    """The points of a wall, if they give it any length."""
    return points if points and any(math.dist(a, b) > 1e-6 for a, b in zip(points, points[1:])) else None


def _box(row) -> dict | None:
    """A 3D box with all four sides in plan, or nothing."""
    try:
        box = row.get("boundingBox3D")
        for key in ("xMin", "yMin", "xMax", "yMax"):
            float(box[key])
    except DATA_ERRORS:
        return None
    return box


def read(gw, port: int, story: int, walls: tuple | None = None, failed: list | None = None) -> list[UnseenWall]:
    """The walls of a story that are neither straight nor trapezoid, and its curtain walls. One whose data cannot be
    read has no position; its story is not known then either. walls: (guids, rows) of the Wall elements, if already
    read with these fields. failed: if given, a failure to list or read the curtain walls is put in it and the other
    walls are still returned."""
    found, ask = [], []
    for etype in ("Wall", "CurtainWall"):
        if etype == "Wall" and walls:
            guids, rows = walls
        else:
            try:
                guids = ac.elements_by_type(gw, port, etype)
                rows = ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "details"])
            except Exception as error:
                if failed is None or etype != "CurtainWall":
                    raise
                failed.append(error)
                continue
        for guid, row in zip(guids, rows):
            name = row.get("id")
            if "error" in row or row.get("floorIndex") is None:
                found.append(UnseenWall(guid, name, "unreadable_curtain_wall" if etype == "CurtainWall" else
                                        "unreadable_wall"))
                continue
            if int(row["floorIndex"]) != story:
                continue
            b = e = None
            angle = 0.0
            try:
                d = row.get("details") or {}
                b, e = ((float(p["x"]), float(p["y"])) if p else None
                        for p in (d.get("begCoordinate"), d.get("endCoordinate")))
                angle, thickness = float(d.get("arcAngle") or 0.0), float(d.get("begThickness") or 0.3)
                if etype == "CurtainWall":
                    line = [(float(p["x"]), float(p["y"])) for p in d.get("referenceLine") or []]
                    line = [p for n, p in enumerate(line) if not n or p != line[n - 1]]
                    wall = UnseenWall(guid, name, "curtain_wall", _usable(line), thickness=0.2,
                                      doors=lambda guid=guid: _door_panels(gw, port, guid))
                elif d.get("geometryType") not in SEEN:
                    ring = _outline(d)
                    wall = UnseenWall(guid, name, "polygonal_wall", ring=ring if _usable(ring) else None,
                                      thickness=thickness)
                elif b and e and abs(angle) <= 1e-9:
                    continue  # the walkable floor has this one
                else:
                    wall = UnseenWall(guid, name, "curved_wall" if abs(angle) > 1e-9 else "wall",
                                      _usable(_arc(b, e, angle)) if b and e and b != e else None, thickness=thickness)
            except DATA_ERRORS:  # data that is incomplete gives no position
                kind = "curtain_wall" if etype == "CurtainWall" else "wall"
                wall = UnseenWall(guid, name, kind)
            found.append(wall)
            if not wall.placed or wall.kind == "curved_wall":
                ask.append((wall, b, e, angle))
    if ask:
        try:
            rows = gw.tapir(port, "Get3DBoundingBoxes", {"elements": [ac.eid(w.guid) for w, *_ in ask]})
            boxes = rows.get("boundingBoxes3D") or []
        except Exception:  # without boxes a wall keeps the position it has, if any
            boxes = []
        for (wall, b, e, angle), box in zip(ask, boxes if len(boxes) == len(ask) else []):
            wall.box = _box(box)
            if wall.box and wall.line and b and e:  # the box shows to which side the wall bulges
                wall.line = min((wall.line, _arc(b, e, -angle)), key=lambda line: round(_fits(line, wall.box), 3))
            elif wall.box:
                wall.line = _usable(_along_box(wall.box))
    return found
