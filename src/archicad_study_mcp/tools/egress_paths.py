"""Routes as a person walks them over the walking grid, for the repeated distance: straight wherever the line is free,
turning only at corners. Lengths are in cells; a point (x, y) lies in the cell (int(x), int(y))."""

from __future__ import annotations

import heapq
import math
from typing import Callable

SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONALS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
MAX_ROUTES = 3  # routes of about equal length kept for one start, e.g. round either end of a wall
SAMPLE = 1.0  # cells between the places where a wall between two routes is looked for
# A route over the 8 grid directions is at most this much longer than the straight one, apart from a few cells of slack.
OCTILE, SLACK = 1.0824, 3.0
TURN = 0.49  # cells from a cell centre towards the obstacle where a route turns
JAMB = 1.5  # cells from an opening within which a turn belongs to its jamb
BITS = {side: 1 << i for i, side in enumerate(SIDES)}


class Space:
    """Where one can walk: the zone cells and the strips of doors and passages, minus what is closed."""

    def __init__(self, grid, closed_cells: set = frozenset(), closed_ways: set = frozenset()):
        self.owner, self.blocked = grid.owner, grid.blocked
        self.ways = {c: [w for w in ways if w not in closed_ways] for c, ways in grid.at_cell.items()}
        self.cells = (set(self.owner) | {c for c, ways in self.ways.items() if ways}) - set(closed_cells)
        self._clearance: dict | None = None
        self.open = {(x, y): sum(bit for (dx, dy), bit in BITS.items() if self._moves((x, y), (x + dx, y + dy)))
                     for x, y in self.cells}

    def _moves(self, a: tuple, b: tuple) -> bool:
        if b not in self.cells:
            return False
        own_a, own_b = self.owner.get(a), self.owner.get(b)
        if own_a is not None and own_b is not None and (a, b) not in self.blocked:
            return True
        # A strip is entered and left only from the zones it connects.
        return any(b in way.cells and (a, b) not in way.blocked
                   and (own_a is None or own_a in way.zones) and (own_b is None or own_b in way.zones)
                   for way in self.ways.get(a, ()))

    def step(self, a: tuple, b: tuple) -> bool:
        """Whether one gets from a cell straight into the next one."""
        return bool(self.open.get(a, 0) & BITS[(b[0] - a[0], b[1] - a[1])])

    def _around(self, c: tuple, dx: int, dy: int) -> bool:
        """Whether both ways round a grid corner into the diagonal neighbour are open."""
        open_, x_bit, y_bit = self.open, BITS[(dx, 0)], BITS[(0, dy)]
        first = open_.get(c, 0)
        return bool(first & x_bit and first & y_bit and open_.get((c[0] + dx, c[1]), 0) & y_bit
                    and open_.get((c[0], c[1] + dy), 0) & x_bit)

    def corners(self) -> dict:
        """Cells at the free end of something in the way, where alone a shortest route turns, each with the point it
        turns at: the grid corner next to the obstacle, just inside the cell. The cell centre would be up to a cell
        out from the wall end, which bends both routes apart and reports the repeated length too short."""
        found = {}
        for c in sorted(self.cells):
            past = [(dx, dy) for dx, dy in DIAGONALS
                    if self.step(c, (c[0] + dx, c[1])) and self.step(c, (c[0], c[1] + dy))
                    and not self._around(c, dx, dy)]
            if past:
                dx, dy = (sum(d[i] for d in past) / len(past) for i in (0, 1))
                found[c] = (c[0] + 0.5 + TURN * dx, c[1] + 0.5 + TURN * dy)
        return found

    @property
    def clearance(self) -> dict:
        """For every cell how many cells away the nearest cell is that has something next to it."""
        if self._clearance is None:
            tight = [c for c in self.cells if self.open[c] != 15
                     or not all(self._around(c, dx, dy) for dx, dy in DIAGONALS)]
            far, ring, n = dict.fromkeys(tight, 0), tight, 0
            while ring:
                n += 1
                following = []
                for x, y in ring:
                    for dx, dy in SIDES + DIAGONALS:
                        c = (x + dx, y + dy)
                        if c in self.cells and c not in far:
                            far[c] = n
                            following.append(c)
                ring = following
            self._clearance = far
        return self._clearance

    def sees(self, p: tuple, q: tuple) -> bool:
        """Whether the straight line between two points can be walked."""
        if q < p:
            p, q = q, p
        x, y, ex, ey = int(p[0]), int(p[1]), int(q[0]), int(q[1])
        if (x, y) == (ex, ey):
            return True
        clearance, open_ = self.clearance, self.open
        dx, dy = q[0] - p[0], q[1] - p[1]
        sx, sy = 1 if dx > 0 else -1, 1 if dy > 0 else -1
        x_bit, y_bit = BITS[(sx, 0)], BITS[(0, sy)]
        per_x, per_y = abs(1 / dx) if dx else math.inf, abs(1 / dy) if dy else math.inf
        next_x = ((x + 1 - p[0]) if dx > 0 else (p[0] - x)) * per_x if dx else math.inf
        next_y = ((y + 1 - p[1]) if dy > 0 else (p[1] - y)) * per_y if dy else math.inf
        while (x, y) != (ex, ey):
            free = clearance.get((x, y), 0)
            if free > max(abs(ex - x), abs(ey - y)):
                return True
            if free >= 3:  # nothing within this many cells: go on to the edge of that square at once
                reach = free - 1
                leave = min(((x + reach + 1 - p[0]) if dx > 0 else (p[0] - x + reach)) * per_x if dx else math.inf,
                            ((y + reach + 1 - p[1]) if dy > 0 else (p[1] - y + reach)) * per_y if dy else math.inf)
                leave = min(leave - 1e-9, 1.0)
                x, y = int(p[0] + dx * leave), int(p[1] + dy * leave)
                next_x = ((x + 1 - p[0]) if dx > 0 else (p[0] - x)) * per_x if dx else math.inf
                next_y = ((y + 1 - p[1]) if dy > 0 else (p[1] - y)) * per_y if dy else math.inf
                if leave == 1.0:
                    return True
            if min(next_x, next_y) > 1 + 1e-9:
                break
            if abs(next_x - next_y) < 1e-9:
                if not self._around((x, y), sx, sy):
                    return False
                x, y, next_x, next_y = x + sx, y + sy, next_x + per_x, next_y + per_y
            elif next_x < next_y:
                if not open_.get((x, y), 0) & x_bit:
                    return False
                x, next_x = x + sx, next_x + per_x
            else:
                if not open_.get((x, y), 0) & y_bit:
                    return False
                y, next_y = y + sy, next_y + per_y
        return True


def centre(c: tuple) -> tuple:
    return (c[0] + 0.5, c[1] + 0.5)


def _groups(cells: list, gap: int) -> dict:
    """Number the clusters of cells that lie within gap cells of each other."""
    number: dict = {}
    left = set(cells)
    for first in sorted(cells):
        if first not in left:
            continue
        left.discard(first)
        number[first], todo = len(number), [first]
        while todo:
            x, y = todo.pop()
            for dx in range(-gap, gap + 1):
                for dy in range(-gap, gap + 1):
                    c = (x + dx, y + dy)
                    if c in left:
                        left.discard(c)
                        number[c] = number[first]
                        todo.append(c)
    return number


class Polyline:
    def __init__(self, points: list, key: tuple = ()):
        self.points, self.key = points, key  # key: which corners and which exit the route goes by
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


class Routes:
    """The shortest straightened routes from anywhere in a space to a set of target cells."""

    def __init__(self, space: Space, targets: set, bound: dict, grid_route: Callable, tolerance: float,
                 openings: dict):
        """bound maps each cell to the length of its grid route, which no shortest route exceeds by more than a
        little; grid_route gives that route as cells, used when no corner of the graph is in sight. openings maps a
        target cell of a door or passage to the two ends of its real opening, which the cells only approximate."""
        self.space, self.bound, self.grid_route, self.tolerance = space, bound, grid_route, tolerance
        self.openings = openings
        self.to_go: dict = {t: 0.0 for t in targets}
        self.via: dict = {t: [] for t in targets}  # the next corners on routes about as short as the shortest one
        self.turns = space.corners()
        waiting = [c for c in self.turns if c not in self.to_go and c in bound]
        self.exits = _groups(list(targets), 1)  # the cells of one door or opening are one exit
        self.places = _groups(waiting, 3)  # the cells around one end of a wall are one corner
        heap = [(0.0, t) for t in sorted(targets)]
        done: set = set()
        while heap:
            d, u = heapq.heappop(heap)
            if u in done:
                continue
            done.add(u)
            pu, at = centre(u), self.at(u)
            for v in waiting:
                if v in done:
                    continue
                new = d + math.dist(at, self.turns[v])
                best = self.to_go.get(v, math.inf)
                if (new <= best + tolerance and new <= bound[v] + tolerance + SLACK
                        and space.sees(pu, centre(v))):
                    self.via.setdefault(v, []).append((new, u))
                    if new < best:
                        self.to_go[v] = new
                        heapq.heappush(heap, (new, v))
        self.order = sorted(self.to_go, key=lambda v: (self.to_go[v], v))
        self._tails: dict = {}
        for v in self.order:  # nearest first, so a long chain of corners needs no deep recursion
            self._tail(v)
        self._length: dict = {}  # shortest route length of the starts worked out so far

    def at(self, v: tuple) -> tuple:
        """Where a route passes a vertex: a target is the cell itself, elsewhere the turning point."""
        return centre(v) if v in self.exits else self.turns[v]

    def _tail(self, v: tuple) -> list[tuple]:
        """Routes from a vertex to a target as (corners and target, key), the shortest first."""
        if v not in self._tails:
            found, seen = [], set()
            for total, u in sorted(self.via.get(v, ())):
                if total <= self.to_go[v] + self.tolerance and len(found) < MAX_ROUTES:
                    cells, key = self._tail(u)[0]
                    # A corner right at the exit is the same way in as going straight to the exit.
                    if v in self.places and math.dist(v, cells[-1]) > 4:
                        key = (self.places[v], *key)
                    if key not in seen:
                        seen.add(key)
                        # Turns that are not needed are dropped here, once for all the starts that use this tail.
                        kept = [v, *cells]
                        i = 1
                        while i < len(kept) - 1:
                            if self.space.sees(centre(kept[i - 1]), centre(kept[i + 1])):
                                del kept[i]
                                i = max(i - 1, 1)
                            else:
                                i += 1
                        found.append((kept, key))
            self._tails[v] = found or [([v], (-1 - self.exits[v],))]
        return self._tails[v]

    def _pulled(self, cells: list) -> list:
        """A grid route pulled tight: from each place on to the farthest one of it that is in sight."""
        points, i = [centre(cells[0])], 0
        while i < len(cells) - 1:  # a grid route: cell centres throughout
            j = len(cells) - 1
            while j > i + 1 and not self.space.sees(points[-1], centre(cells[j])):
                j = i + max((j - i) * 3 // 4, 1)
            points.append(centre(cells[j]))
            i = j
        return points

    def _line(self, points: list, end: tuple, key: tuple = ()) -> Polyline:
        """A route whose last leg goes to the nearest point of the opening, not just to a cell centre in it. A turn
        right at the jamb is left out: it comes from the cells, and bends the line a person would aim at the door."""
        if len(points) > 1 and end in self.openings:
            (ax, ay), (bx, by) = self.openings[end]
            dx, dy = bx - ax, by - ay

            def nearest(px: float, py: float) -> tuple:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
                return (ax + dx * t, ay + dy * t)

            def clear(p: tuple) -> bool:
                """Whether the way from p to the opening is free, the last cells inside the door wall apart."""
                q = nearest(*p)
                length = math.dist(p, q)
                part = max(length - JAMB - 0.5, 0.0) / length if length else 0.0
                return self.space.sees(p, (p[0] + (q[0] - p[0]) * part, p[1] + (q[1] - p[1]) * part))

            while (len(points) > 2 and math.dist(points[-2], nearest(*points[-2])) <= JAMB
                   and clear(points[-3])):
                points = [*points[:-2], points[-1]]
            if clear(points[-2]):
                points = [*points[:-1], nearest(*points[-2])]
        return Polyline(points, key)

    def from_cell(self, start: tuple) -> list[Polyline]:
        """The shortest route from a cell, and routes by other corners or exits no more than tolerance longer."""
        here, limit = centre(start), self.bound[start] + self.tolerance + SLACK
        # No route is shorter than this, so nearer corners are behind something.
        least = self.bound[start] / OCTILE - SLACK
        for dx, dy in SIDES:  # one cell further on cannot save more than that one cell
            near = (start[0] + dx, start[1] + dy)
            if near in self._length and self.space.step(start, near):
                least = max(least, self._length[near] - 1.75)
                limit = min(limit, self._length[near] + 1 + SLACK)
        options = []
        for v in self.order:
            to_go = self.to_go[v]
            if to_go > limit:
                break
            total = math.dist(here, self.at(v)) + to_go
            if least <= total <= limit:
                options.append((total, v))
        options.sort()
        best, found, seen, exits = math.inf, [], set(), set()
        for total, v in options:
            # One cell of slack: going to the real opening changes a length by less than that.
            if total > best + self.tolerance + 1:
                break
            # Past the tolerance only another exit can still matter: its real opening may be nearer than its cells.
            tails = [t for t in self._tail(v) if t[1] not in seen
                     and (total <= best + self.tolerance or t[1][-1] not in exits)]
            if not tails or not self.space.sees(here, centre(v)):
                continue
            best = min(best, total)
            for cells, key in tails:
                seen.add(key)
                exits.add(key[-1])
                path = [start] + [c for c in cells if c != start]
                # A person turns only where the straight line is not free.
                while len(path) > 2 and self.space.sees(here, centre(path[2])):
                    del path[1]
                points = [here] + [self.at(c) for c in path[1:]]
                if tuple(points) not in seen:
                    seen.add(tuple(points))
                    found.append(self._line(points, cells[-1], key))
        if not found:
            cells = self.grid_route(start)
            found = [self._line(self._pulled(cells), cells[-1])]
        found.sort(key=lambda line: (line.length, line.points))
        self._length[start] = found[0].length
        return [line for line in found if line.length <= found[0].length + self.tolerance][:MAX_ROUTES]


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


def _sighted(space: Space, p: tuple, b0: tuple, b1: tuple, reach: float) -> bool:
    """Whether some point of segment b within reach of p is in sight of it."""
    dx, dy = b1[0] - b0[0], b1[1] - b0[1]
    square = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - b0[0]) * dx + (p[1] - b0[1]) * dy) / square)) if square else 0.0
    q = (b0[0] + dx * t, b0[1] + dy * t)
    d = math.dist(p, q)
    if d > reach + 1e-6:
        return False
    if space.sees(p, q):
        return True
    # The nearest point may be behind the end of a wall while one further along is in sight.
    spread = math.sqrt(max(reach * reach - d * d, 0.0) / square) if square else 0.0
    return bool(spread) and any(space.sees(p, (b0[0] + dx * s, b0[1] + dy * s))
                                for s in (max(t - spread, 0.0), min(t + spread, 1.0)))


def _against(route: Polyline) -> list:
    """The segments of a route; a route that starts on its exit is a point."""
    return route.segments or [(route.points[0], (route.points[0][0] + 1e-6, route.points[0][1]))]


class Comparison:
    """How much of one route lies within reach of another with no wall between."""

    def __init__(self, space: Space, reach: float):
        self.space, self.reach = space, reach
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

        half = (high - low) * length / 2
        middle = at((low + high) / 2)
        if self.space.clearance.get((int(middle[0]), int(middle[1])), 0) >= half + self.reach + 1:
            return [part]  # nothing anywhere near that could be in between
        n = max(math.ceil((high - low) * length / SAMPLE), 1)
        marks = [low + (high - low) * i / n for i in range(n + 1)]
        seen = [_sighted(self.space, at(t), b0, b1, self.reach) for t in marks]
        parts: list = []
        for i in range(n):
            if seen[i] or seen[i + 1]:
                if parts and parts[-1][1] >= marks[i]:
                    parts[-1] = (parts[-1][0], marks[i + 1])
                else:
                    parts.append((marks[i], marks[i + 1]))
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
