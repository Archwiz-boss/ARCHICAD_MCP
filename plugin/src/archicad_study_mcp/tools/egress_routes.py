"""Shortest routes in a walkable space (egress_space) and how much of two routes runs together.

A shortest route is straight but for turns at corners of the space, round what sticks into it. Every way past the
obstacles, such as round either side of a wall, has exactly one such taut route, so routes that nothing separates never
appear twice and none has to be merged. Routes up to tie longer than the shortest all count.

They multiply: along a corridor each room with two doors can be walked through or past. Up to MAX_WAYS of them are
listed one by one. Where there are more (crowded), they are taken together as a Bundle: a network of steps from corner
to corner, in which the best pair is looked for and an upper bound for all pairs is worked out."""

from __future__ import annotations

import heapq
import math

from archicad_study_mcp.tools.egress_space import FULL, SLACK, Corner, Sight, Space, beyond, distance

REACH = 3 * SLACK  # a closed gap or a finish line is this much longer than drawn at both ends, into the wall
MAX_WAYS = 8  # so many ways of about equal length are listed one by one from one place; more are a Bundle
SHARES = 16  # a Bundle counts how much longer than the shortest a route is in so many parts of tie
STEP = 0.005  # where walls hide part of a route, the hidden part is found to this precision
HALF = math.pi
SAME = 1e-6


class Line:
    """A route as points, from a start (or a corner) to a finish line."""

    __slots__ = ("points", "segments", "at", "length")

    def __init__(self, points: list):
        self.points = points
        self.segments = list(zip(points, points[1:]))
        self.at = [0.0]
        for a, b in self.segments:
            self.at.append(self.at[-1] + math.dist(a, b))
        self.length = self.at[-1]

    def point(self, walked: float) -> tuple:
        for i, (a, b) in enumerate(self.segments):
            if self.at[i + 1] >= walked or i == len(self.segments) - 1:
                size = self.at[i + 1] - self.at[i]
                t = min((walked - self.at[i]) / size, 1.0) if size else 0.0
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        return self.points[0]


def _split(corners: list, lines: list) -> list:
    """(number of the corner, Corner) for the parts that lines ending on a corner leave of it, as far as a route can
    still turn there: whoever walks round the corner must not step over such a line."""
    out = []
    for n, c in enumerate(corners):
        cuts = [0.0, c.extent]
        for a, b in lines:
            if distance(c.at, a, b) <= REACH:
                cuts += [rel for p in (a, b) if math.dist(p, c.at) > REACH and (rel := c.turn(p)) is not None]
        cuts.sort()
        out += [(n, Corner(c.at, (c.start + low) % FULL, high - low)) for low, high in zip(cuts, cuts[1:])
                if high - low > HALF + 1e-6]
    return out


def _tangent(rel: float | None, corner: Corner) -> bool:
    """Whether a route that leaves a corner in this direction can have turned there."""
    return rel is not None and (rel >= HALF - 1e-6 or rel <= corner.extent - HALF + 1e-6)


class Web:
    """The corners of a space and which of them see each other, with the gaps that are too narrow closed or not."""

    def __init__(self, space: Space, gaps: bool = True):
        self.space = space
        self.shut = [(a, b) for a, b, _ in space.gaps] if gaps else []
        self.solid = space.outline.segments + [beyond(a, b, REACH) for a, b in self.shut]
        self.corners = [c for _, c in _split(space.corners, self.shut)]
        sight = Sight(self.solid)
        self.pairs = []
        for i, c in enumerate(self.corners):
            for j in range(i + 1, len(self.corners)):
                d = self.corners[j]
                if math.dist(c.at, d.at) > 1e-9 and _tangent(c.turn(d.at), c) and _tangent(d.turn(c.at), d) \
                        and sight.sees(c.at, d.at):
                    self.pairs.append((i, j))


class Routes:
    """The shortest routes from anywhere to one stair: to its finish lines, not through the closed lines."""

    def __init__(self, web: Web, finish: list, closed: list, tie: float):
        self.web, self.finish, self.tie = web, finish, tie
        lines = finish + closed
        self.sight = Sight(web.solid + [beyond(a, b, REACH) for a, b in lines])
        nodes = _split(web.corners, lines)
        self.corners = [c for _, c in nodes]
        of: dict = {}
        for n, (base, _) in enumerate(nodes):
            of.setdefault(base, []).append(n)
        across = Sight([beyond(a, b, REACH) for a, b in lines])
        self._next: list = [[] for _ in nodes]
        for i, j in web.pairs:
            if i not in of or j not in of or not across.sees(web.corners[i].at, web.corners[j].at):
                continue
            size = math.dist(web.corners[i].at, web.corners[j].at)
            for a in of[i]:
                for b in of[j]:
                    there, back = self.corners[a].turn(web.corners[j].at), self.corners[b].turn(web.corners[i].at)
                    if _tangent(there, self.corners[a]) and _tangent(back, self.corners[b]):
                        self._next[a].append((b, size, there, back))
                        self._next[b].append((a, size, back, there))
        self._follow()
        self._steps: list | None = None
        self._closed: dict = {}
        self._sight_from: dict = {}

    def _nearest(self, p: tuple, line: tuple) -> tuple:
        (ax, ay), (bx, by) = line
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
        q = (ax + dx * t, ay + dy * t)
        return math.dist(p, q), q

    def _follow(self) -> None:
        """For every corner the length to go and the taut routes from there, each with the direction it leaves in."""
        count = len(self.corners)
        self.to_go = [math.inf] * count
        self.tails: list = [[] for _ in range(count)]
        self.crowded = [False] * count  # more ways than are listed
        self._direct = direct = []
        for n, c in enumerate(self.corners):
            found = []
            for line in self.finish:
                size, q = self._nearest(c.at, line)
                if any(math.dist(q, other[1]) < SAME for other in found):  # two finish lines on top of each other
                    continue
                if size > 1e-9 and _tangent(rel := c.turn(q), c) and self.sight.sees(c.at, q):
                    found.append((size, q, rel, line))
                    self.to_go[n] = min(self.to_go[n], size)
            direct.append(found)
        heap = [(d, n) for n, d in enumerate(self.to_go) if d < math.inf]
        heapq.heapify(heap)
        self.order, done = [], [False] * count
        while heap:
            d, n = heapq.heappop(heap)
            if done[n]:
                continue
            done[n] = True
            self.order.append(n)
            for m, size, _, _ in self._next[n]:
                if d + size < self.to_go[m]:
                    self.to_go[m] = d + size
                    heapq.heappush(heap, (d + size, m))
        for n in self.order:  # nearest first: what a route goes on by is ready
            most, at = self.to_go[n] + self.tie, self.corners[n].at
            found = [(size, rel, Line([at, q]), line) for size, q, rel, line in direct[n] if size <= most]
            for m, size, there, back in self._next[n]:
                if size + self.to_go[m] > most:
                    continue
                self.crowded[n] |= self.crowded[m]
                found += [(size + tail.length, there, Line([at, *tail.points]), m) for rel, tail, to in self.tails[m]
                          if size + tail.length <= most
                          and self._turns(at, m, tail.points[1], back, rel, to, self.corners[n])]
            found.sort(key=lambda item: (item[0], item[2].points))
            self.crowded[n] |= len(found) > MAX_WAYS
            self.tails[n] = [(rel, line, to) for _, rel, line, to in found[:MAX_WAYS]]

    def _turns(self, p: tuple, n: int, q: tuple, back: float, rel: float, to, start: Corner | None = None) -> bool:
        """Whether a route from p really turns round corner n on its way to q, which is another corner or on a finish
        line (to). back is the direction towards p, start the corner p is, if any. A turn too slight to matter is left
        to the straight line past the corner, if there is one."""
        turn = abs(back - rel) - HALF
        if turn <= 1e-9:
            return False
        a, b = math.dist(p, self.corners[n].at), math.dist(self.corners[n].at, q)
        if turn > 0.1 or a * b / (a + b) * turn > SLACK:
            return True
        if isinstance(to, tuple):
            q = self._nearest(p, to)[1]
        elif not _tangent(self.corners[to].turn(p), self.corners[to]):
            return True
        return not (start is None or _tangent(start.turn(q), start)) or not self.sight.sees(p, q)

    def from_point(self, p: tuple, least: float = 0.0, most: float = math.inf) -> tuple[list, bool]:
        """The taut routes from a point, the shortest first, and whether there are more ways than were followed. least
        and most, if known from a neighbouring point, bound the shortest length and save looking further."""
        queue: list = []
        for line in self.finish:
            size, q = self._nearest(p, line)
            if size <= most + self.tie and not any(math.dist(q, other[2]) < SAME for other in queue):
                queue.append((size, -1, q))
        for n in self.order:
            to_go = self.to_go[n]
            if to_go > most + self.tie:
                break
            total = math.dist(p, self.corners[n].at) + to_go
            if least - 1e-6 <= total <= most + self.tie:
                queue.append((total, n, None))
        heapq.heapify(queue)
        best, found, crowded = math.inf, [], False
        seen: list = []  # (corner, direction back) and points on finish lines in sight, the nearest to the finish first
        while queue:
            total, n, q = heapq.heappop(queue)
            if total > best + self.tie:
                break
            if n < 0:
                if self.sight.sees(p, q):
                    best = min(best, total)
                    found.append(Line([p, q]))
                    seen.append((-1, q))
                continue
            corner = self.corners[n]
            back = corner.turn(p)
            if not _tangent(back, corner) or not self.sight.sees(p, corner.at):
                continue
            crowded |= self.crowded[n]
            seen.append((n, back))
            for rel, tail, to in self.tails[n]:
                if self._turns(p, n, tail.points[1], back, rel, to):
                    line = Line([p, *tail.points])
                    if line.length <= best + self.tie:
                        best = min(best, line.length)
                        found.append(line)
        if not found and (least > 0 or most < math.inf):
            return self.from_point(p)
        found = sorted((line for line in found if line.length <= best + self.tie),
                       key=lambda line: (line.length, line.points))
        self._sight_from[p] = seen
        return found[:MAX_WAYS], crowded or len(found) > MAX_WAYS

    def steps(self) -> list:
        """All steps of routes, from a corner to the next or to a finish line, that are on a way not more than tie
        longer than the shortest from that corner; every one after those it can lead to."""
        if self._steps is None:
            steps: list = []
            of: dict = {}
            for n in self.order:
                most, at = self.to_go[n] + self.tie, self.corners[n].at
                own = [Step((at, q), size, rel, line, (), size) for size, q, rel, line in self._direct[n]
                       if size <= most]
                for m, size, there, back in self._next[n]:
                    if size + self.to_go[m] <= most and m in of:
                        after = tuple(k for k in of[m] if self._turns(at, m, steps[k].segment[1], back, steps[k].leaves,
                                                                      steps[k].to, self.corners[n]))
                        if after and (go := size + min(steps[k].go for k in after)) <= most:
                            own.append(Step((at, self.corners[m].at), size, there, m, after, go))
                of[n] = range(len(steps), len(steps) + len(own))
                steps += own
            self._steps, self._of = steps, of
        return self._steps

    def bundle(self, p: tuple, best: float) -> "Bundle":
        """All routes that are not more than tie longer than the shortest, whose length is given, from a point that
        from_point() was asked about."""
        steps, most, first = self.steps(), best + self.tie + 1e-9, []
        for n, back in self._sight_from[p]:
            if n < 0:
                size = math.dist(p, back)
                if size <= most:
                    first.append(Step((p, back), size, 0.0, back, (), size))
                continue
            corner = self.corners[n]
            size = math.dist(p, corner.at)
            if size + self.to_go[n] > most:
                continue
            after = tuple(k for k in self._of[n]
                          if self._turns(p, n, steps[k].segment[1], back, steps[k].leaves, steps[k].to))
            if after and (go := size + min(steps[k].go for k in after)) <= most:
                first.append(Step((p, corner.at), size, 0.0, n, after, go))
        return Bundle(self, first, best)

    def closure(self, after: frozenset) -> tuple:
        """Everything some steps can lead to, themselves included, every step after those it leads to."""
        if after not in self._closed:
            seen, todo = set(after), list(after)
            while todo:
                for k in self._steps[todo.pop()].after:
                    if k not in seen:
                        seen.add(k)
                        todo.append(k)
            self._closed[after] = tuple(sorted(seen))
        return self._closed[after]


class Step:
    """One straight piece of a route: which way it leaves its corner, where to, what can follow and how far it is to go
    from its start."""

    __slots__ = ("segment", "size", "leaves", "to", "after", "go", "box")

    def __init__(self, segment: tuple, size: float, leaves: float, to, after: tuple, go: float):
        self.segment, self.size, self.leaves, self.to, self.after, self.go = segment, size, leaves, to, after, go
        (ax, ay), (bx, by) = segment
        self.box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


class Bundle:
    """All routes from one point to one stair of about the shortest length."""

    def __init__(self, routes: Routes, first: list, best: float):
        self.routes, self.first, self.best = routes, first, best
        self.after = frozenset(k for s in first for k in s.after)
        self.rest = routes.closure(self.after)

    def longest(self, first: list, rest: dict) -> float:
        """The most weight one route can gather, whatever its length."""
        steps, most = self.routes.steps(), {}
        for k in self.rest:
            most[k] = rest[k] + max((most[t] for t in steps[k].after), default=0.0)
        return max(w + max((most[t] for t in s.after), default=0.0) for w, s in zip(first, self.first))

    def heaviest(self, first: list, rest: dict, up: bool) -> tuple[float, Line]:
        """The route that gathers the most weight without getting more than tie longer than the shortest. How much
        longer is counted in parts, rounded up, so that the route holds, or down, so that no weight is missed."""
        steps, part = self.routes.steps(), self.routes.tie / SHARES

        def parts(extra: float) -> int:
            return max(0, math.ceil(extra / part - 1e-6) if up else math.floor(extra / part + 1e-6))

        table: dict = {}

        def follow(step: Step, weight: float) -> list:
            """For every number of parts left at the start of a step: (weight, next step, its parts left)."""
            if not step.after:
                return [(weight, None, 0)] * (SHARES + 1)
            ways = [(parts(step.size + steps[t].go - step.go), t) for t in step.after]
            return [max(((weight + table[t][left - cost][0], -t, left - cost) for cost, t in ways if cost <= left),
                        default=(-math.inf, None, 0)) for left in range(SHARES + 1)]

        for k in self.rest:
            table[k] = follow(steps[k], rest[k])
        found: tuple = (-math.inf,)
        for weight, step in zip(first, self.first):
            left = SHARES - parts(step.go - self.best)
            if left >= 0 and (row := follow(step, weight)[left])[0] > found[0]:
                found = (row[0], step, row)
        if len(found) == 1:
            return 0.0, Line([])
        points, row = list(found[1].segment), found[2]
        while row[1] is not None:
            points.append(steps[-row[1]].segment[1])
            row = table[-row[1]][row[2]]
        return found[0], Line(points)


def _within(a0: tuple, a1: tuple, b0: tuple, b1: tuple, reach: float) -> tuple | None:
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


def _between(a: tuple, b: tuple, t: float) -> tuple:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _hull(quad: tuple) -> list:
    """The lines (x, y, dx, dy) along the sides of the hull of four points, all four on the left."""
    out = []
    for i, (px, py) in enumerate(quad):
        for j, (qx, qy) in enumerate(quad):
            dx, dy = qx - px, qy - py
            if (dx or dy) and all(k == i or k == j or dx * (y - py) - dy * (x - px) >= 0
                                  for k, (x, y) in enumerate(quad)):
                out.append((px, py, dx, dy))
    return out


def _in_the_way(quad: tuple, items: list) -> list:
    """The segments that are not clear of the hull of four points (two segments): no line separates them."""
    hull = _hull(quad)
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = quad
    out = []
    for item in items:
        ax, ay, ex, ey = item
        for px, py, dx, dy in hull:
            side = dx * (ay - py) - dy * (ax - px)
            if side < 0 and side + dx * ey - dy * ex < 0:
                break
        else:
            a, b = ex * (y0 - ay) - ey * (x0 - ax), ex * (y1 - ay) - ey * (x1 - ax)
            c, d = ex * (y2 - ay) - ey * (x2 - ax), ex * (y3 - ay) - ey * (x3 - ax)
            if not (a > 0 and b > 0 and c > 0 and d > 0 or a < 0 and b < 0 and c < 0 and d < 0):
                out.append(item)
    return out


def _hides_all(p0: tuple, p1: tuple, q0: tuple, q1: tuple, item: tuple) -> bool:
    """Whether one obstacle crosses every line from segment p to segment q. It does if it crosses the four outermost
    ones the same way round, as every test is linear in either end."""
    ax, ay, ex, ey = item
    turn = 1 if ex * (p0[1] - ay) - ey * (p0[0] - ax) > 0 else -1
    if turn < 0:
        ex, ey, ax, ay = -ex, -ey, ax + ex, ay + ey
    if ex * (p0[1] - ay) - ey * (p0[0] - ax) <= 0 or ex * (p1[1] - ay) - ey * (p1[0] - ax) <= 0 or \
            ex * (q0[1] - ay) - ey * (q0[0] - ax) >= 0 or ex * (q1[1] - ay) - ey * (q1[0] - ax) >= 0:
        return False
    for px, py in (p0, p1):
        for qx, qy in (q0, q1):
            side = (qx - px) * (ay - py) - (qy - py) * (ax - px)
            if side >= 0 or side + (qx - px) * ey - (qy - py) * ex <= 0:
                return False
    return True


def _seen(p: tuple, q0: tuple, q1: tuple, items: list) -> bool:
    """Whether any part of segment q can be seen from p past the obstacles: whether their shadows leave part of it."""
    size = math.dist(q0, q1)
    if size < 1e-3:
        q = _between(q0, q1, 0.5)
        return Sight([((x, y), (x + ex, y + ey)) for x, y, ex, ey in items]).sees(p, q) if items else True
    ux, uy = (q1[0] - q0[0]) / size, (q1[1] - q0[1]) / size
    px, py = p[0] - q0[0], p[1] - q0[1]
    along, height = px * ux + py * uy, py * ux - px * uy
    if abs(height) < 1e-6:  # p is in line with q: what is nearest can be seen first
        q = _between(q0, q1, max(0.0, min(1.0, along / size)))
        return Sight([((x, y), (x + ex, y + ey)) for x, y, ex, ey in items]).sees(p, q)
    shadows = []
    for x, y, ex, ey in items:
        x, y = x - q0[0], y - q0[1]
        s0, h0 = x * ux + y * uy, (y * ux - x * uy) / height  # h: 1 at p, 0 on the line of q
        ds, dh = ex * ux + ey * uy, (ey * ux - ex * uy) / height
        low, high = 0.0, 1.0  # the part of the obstacle with 0 <= h < 1
        if dh:
            t0, t1 = -h0 / dh, (1 - 1e-9 - h0) / dh
            low, high = max(low, min(t0, t1)), min(high, max(t0, t1))
        elif not 0 <= h0 < 1 - 1e-9:
            continue
        if low > high:
            continue
        ends = [along + (s0 + ds * t - along) / (1 - h0 - dh * t) for t in (low, high)]
        shadows.append((min(ends), max(ends)))
    done = 0.0
    for low, high in sorted(shadows):
        if low > done + 1e-3:
            return True
        done = max(done, high)
    return done < size - 1e-3


class Comparison:
    """How much of one route lies within reach of another with no wall between."""

    def __init__(self, space: Space, reach: float, more_walls: list | None = None):
        self.sight, self.reach = space.outline, reach
        if more_walls:
            self.sight = Sight(space.outline.segments + more_walls)
        self._kept: dict = {}  # the far ends of routes are shared by many starts
        self._open: dict = {}  # the same without regard to walls
        self._many: dict = {}  # and near any step of a bundle but the first ones

    def _near(self, a: tuple, b: tuple) -> list:
        """The parts (as fractions) of segment a near segment b."""
        (a0, a1), (b0, b1) = a, b
        if a == b:
            return [(0.0, 1.0)]
        part = _within(a0, a1, b0, b1, self.reach)
        if part is None:
            return []
        size = math.dist(a0, a1)
        parts: list = []

        def count(low: float, high: float) -> None:
            if parts and parts[-1][1] >= low - 1e-12:
                parts[-1] = (parts[-1][0], high)
            else:
                parts.append((low, high))

        def look(low: float, high: float, items: list | None) -> None:
            p0, p1 = _between(a0, a1, low), _between(a0, a1, high)
            against = _within(b0, b1, p0, p1, self.reach) if b0 != b1 else (0.0, 0.0)
            if against is None:
                return
            q0, q1 = _between(b0, b1, against[0]), _between(b0, b1, against[1])
            quad = (p0, p1, q0, q1)
            if items is None:
                xs, ys = [p[0] for p in quad], [p[1] for p in quad]
                items = self.sight.around(min(xs), min(ys), max(xs), max(ys))
            items = _in_the_way(quad, items)
            if not items:
                count(low, high)
                return
            if any(_hides_all(p0, p1, q0, q1, item) for item in items):
                return
            for q in ((q0, q1) if q0 != q1 else ()):  # one place that all of the part sees will do
                if math.dist(p0, q) <= self.reach and math.dist(p1, q) <= self.reach and \
                        not _in_the_way((p0, p1, q, q), items):
                    count(low, high)
                    return
            if (high - low) * size > STEP:
                middle = (low + high) / 2
                look(low, middle, items)
                look(middle, high, items)
                return
            for t in (low, (low + high) / 2, high):
                p = _between(a0, a1, t)
                here = _within(b0, b1, p, (p[0] + 1e-9, p[1]), self.reach) if b0 != b1 else (0.0, 0.0)
                if here and _seen(p, _between(b0, b1, here[0]), _between(b0, b1, here[1]), items):
                    count(low, high)
                    return

        look(*part, None)
        return parts

    @staticmethod
    def _against(route: Line) -> list:
        """The segments of a route; one that starts at its finish is a point."""
        return route.segments or [(route.points[0], route.points[0])]

    def near_any(self, route: Line, others: list) -> float:
        """No less than at_most() of a route and any one of the others."""
        far = {b: True for other in others for b in other.segments[1:]}
        return self._open_length(route, [(b, False) for other in others for b in self._against(other)[:1]] +
                                 [(b, True) for b in far])

    def _add(self, parts: list, step: Step, others: list, walls: bool) -> list:
        """The parts of a step near what they were near before or near some other segments, each given with its box."""
        reach, (x0, y0, x1, y1) = self.reach, step.box
        more = []
        for b, (u0, v0, u1, v1) in others:
            if u0 - reach <= x1 and v0 - reach <= y1 and u1 + reach >= x0 and v1 + reach >= y0:
                if step.segment == b:
                    return [(0.0, 1.0)]
                more += self._near(step.segment, b) if walls else \
                    [part] if (part := _within(*step.segment, *b, reach)) else []
        if not more:
            return parts
        out: list = []
        for low, high in sorted(parts + more):
            if out and low <= out[-1][1]:
                out[-1] = (out[-1][0], max(high, out[-1][1]))
            else:
                out.append((low, high))
        return out

    def weights(self, own: Bundle, other: Bundle, walls: bool) -> tuple[list, dict]:
        """For every step of a bundle, the first ones apart, its length near anything of another bundle."""
        steps, others = own.routes.steps(), other.routes.steps()
        rest = [(others[k].segment, others[k].box) for k in other.rest]
        first = [(s.segment, s.box) for s in other.first]
        kept = self._many.setdefault((id(other.routes), other.after, walls), {})
        out = {}
        for k in own.rest:
            step, key = steps[k], (id(own.routes), k)
            if key not in kept:
                kept[key] = self._add([], step, rest, walls)
            out[k] = step.size * sum(high - low for low, high in self._add(kept[key], step, first, walls))
        return [s.size * sum(high - low for low, high in self._add([], s, rest + first, walls)) if s.size else 0.0
                for s in own.first], out

    def weights_by(self, own: Bundle, route: Line) -> tuple[list, dict]:
        """The same against one route, with the walls."""
        steps = own.routes.steps()
        against = [(b, Step(b, 0.0, 0.0, None, (), 0.0).box) for b in self._against(route)]

        def near(step: Step) -> float:
            return step.size * sum(high - low for low, high in self._add([], step, against, True)) if step.size else 0.0

        return [near(s) for s in own.first], {k: near(steps[k]) for k in own.rest}

    def bound(self, a: Bundle, b: Bundle) -> float:
        """No less than at_most() of any route of one bundle and any of the other."""
        return max(own.longest(*self.weights(own, other, False)) for own, other in ((a, b), (b, a)))

    def best_pair(self, a: Bundle, b: Bundle) -> tuple[float, Line, Line]:
        """Two routes that stay together about as long as any two of the bundles do, and a length that no pair
        exceeds."""
        most, best = 0.0, None
        for own, other in ((a, b), (b, a)):
            weights = self.weights(own, other, True)
            most = max(most, own.heaviest(*weights, up=False)[0])
            route, last = own.heaviest(*weights, up=True)[1], -1.0
            for turn in range(6):  # the best answer to a route, then the best answer to that one, as long as it helps
                own, other = other, own
                length, answer = own.heaviest(*self.weights_by(own, route), up=True)
                if best is None or length > best[0] + 1e-9:
                    best = (length, answer, route) if own is a else (length, route, answer)
                if length <= last + 1e-6:
                    break
                last, route = length, answer
        return (most, best[1], best[2])

    def at_most(self, route: Line, other: Line) -> float:
        """together()["repeated"] as if there were no walls: never less than it, and much quicker."""
        return self._open_length(route, [(b, j > 0) for j, b in enumerate(self._against(other))])

    def _open_length(self, route: Line, against: list) -> float:
        """The length of route near some segments, walls or not. Those marked True are shared by many starts."""
        repeated = 0.0
        for i, a in enumerate(route.segments):
            if route.at[i + 1] == route.at[i]:
                continue
            parts = []
            for b, shared in against:
                if a == b:
                    parts = [(0.0, 1.0)]
                    break
                if i and shared:
                    if (a, b) not in self._open:
                        self._open[a, b] = _within(*a, *b, self.reach)
                    part = self._open[a, b]
                else:
                    part = _within(*a, *b, self.reach)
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

    def together(self, route: Line, other: Line) -> dict:
        """The length of route near the other one, where it first leaves it and how much comes back after that."""
        repeated = rejoined = 0.0
        first = None
        against = self._against(other)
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
