"""Curved, polygonal and curtain walls, for the repeated walking distance in check_walking_distance.

The walkable floor (egress_space) has no such walls, so a route can run straight through one. Nothing is blocked here:
this only tells which of them a route, or the line between two routes, really meets, so that no length is given there.
Method and limits: domain/walking-distance-archicad.md."""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable, Iterable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools.egress_routes import Line, _in_the_way, _within
from archicad_study_mcp.tools.egress_space import Sight, Space, distance, inside
from archicad_study_mcp.tools.openings import keyword_hit

DEEP = 0.02  # a route that gets no further than this past a wall line or into a wall only touches it
ON_IT = 0.002  # the same for where a route starts: closer than this it starts on the wall line, on neither side
CLEAR = DEEP / 2  # a route is taken this far clear of the corners it turns at: a wall often starts there or runs by
SNAP = 0.05  # a wall that ends this near the edge of the floor ends at it
CHANGE = 0.05  # a wall between two routes counts if it makes the repeated length this much shorter
THIN = 1.0  # a wall known by its 3D box only is taken as a line along it if the box is no wider than this
BEHIND = 0.3  # a route that ends at the open edge of a stair is followed this far into it
SEEN = (None, "Straight", "Trapezoid")
LISTED = 20  # so many walls whose position is not known are listed; the count is always complete
DOOR_WORDS = ["門", "door"]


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
        self.origin = (0.0, 0.0)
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
        xs, ys = [x for p in self.pieces for x, _ in p], [y for p in self.pieces for _, y in p]
        self.bounds = min(xs), min(ys), max(xs), max(ys)
        self.bulge = max(distance(p, self.line[0], self.line[-1]) for p in self.line) if self.kind == "curved_wall" else 0

    def ways(self) -> list[Opening]:
        if self._doors:
            ox, oy = self.origin
            self.openings += [Opening((x - ox, y - oy), along, width) for (x, y), along, width in self._doors()]
            self._doors = None
        return self.openings

    def off(self, p: tuple) -> float:
        return min(distance(p, a, b) for a, b in self.pieces)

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

    def stops(self, route: Line, cuts: list) -> bool:
        """Whether a route that crosses the pieces at these distances from its start goes through the wall anywhere but
        at a doorway."""
        def deepest(low: float, high: float) -> tuple:
            places = [low, (low + high) / 2, high, *(s for s in route.at if low < s < high)]
            return max((self.off(p), p) for p in map(route.point, places))

        cuts = [0.0, *sorted(cuts), route.length]
        while len(cuts) > 2:  # where it only gets to the wall, or a hair past it, it does not cross it
            shallow = next((n for n, (low, high) in enumerate(zip(cuts, cuts[1:])) if deepest(low, high)[0] <= (DEEP if n else ON_IT)), None)
            if shallow is None:
                break
            del cuts[max(shallow, 1):min(shallow + 2, len(cuts) - 1)]
        if self.ring:
            parts = [part for part in zip(cuts, cuts[1:]) if inside(*deepest(*part)[1], self.ring)]
        else:
            parts = [(s, s) for s in cuts[1:-1]]
        if not parts:
            return False
        for way in self.ways():
            at = [route.at[n] + t * math.dist(a, b) for n, (a, b) in enumerate(route.segments)
                  if (t := _meets(a, b, *way.line)) is not None]
            for s in at:
                part = min(parts, key=lambda part: max(part[0] - s, s - part[1]), default=None)
                if part and max(part[0] - s, s - part[1]) <= self.near(way):
                    parts.remove(part)
        return bool(parts)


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
        """Whether a point lies inside the body of a polygonal wall."""
        return any(wall.ring and inside(x, y, wall.ring) for wall in self.placed)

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
            for number, t in found:
                cuts.setdefault(number, []).append(route.at[n] + t * (route.at[n + 1] - route.at[n]))
        return {number for number, at in cuts.items() if self.placed[number].stops(route, at)}

    def close_to(self, space: Space) -> None:
        """Walls that stop a hair short of the edge of the floor are carried on to it."""
        for wall in self.placed:
            points = list(wall.ring or wall.line)
            for n in range(len(points)) if wall.ring else (0, len(points) - 1):
                x, y = points[n]
                near = [(distance((x, y), (ax, ay), (ax + ex, ay + ey)), ax, ay, ex, ey) for ax, ay, ex, ey in
                        space.outline.around(x - SNAP, y - SNAP, x + SNAP, y + SNAP)]
                size, ax, ay, ex, ey = min(near, default=(math.inf,) * 5)
                if not 1e-3 < size < SNAP:
                    continue
                t = max(0.0, min(1.0, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey)))
                edge = ax + ex * t, ay + ey * t
                if space.free((x + edge[0]) / 2, (y + edge[1]) / 2):
                    points[n] = edge
            wall.place(points)

    def _crossings(self, segment: tuple) -> list:
        (px, py), (qx, qy) = p, q = segment
        out = []
        for number, wall in enumerate(self.placed):
            x0, y0, x1, y1 = wall.bounds
            if max(px, qx) < x0 or min(px, qx) > x1 or max(py, qy) < y0 or min(py, qy) > y1:
                continue
            out += [(number, t) for a, b in wall.pieces if (t := _meets(p, q, a, b)) is not None]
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


def _door_panels(gw, port: int, guid: str) -> list:
    """The doors in a curtain wall as (middle, direction, width): panels that reach down to the floor and whose class
    has a word for a door in its name. A curtain wall has no Door elements."""
    try:
        subs = gw.tapir(port, "GetSubelementsOfHierarchicalElements", {"elements": [ac.eid(guid)]}).get("subelements")
        panels = [ac.guid_of(p) for p in ((subs or [{}])[0].get("cWallPanels") or [])]
        rows = ac.details_of(gw, port, panels, ["details"]) if panels else []
    except Exception:  # without its panels the wall has no known door: paths through it are given up
        return []
    out = []
    for row in rows:
        d = row.get("details") or {}
        points = d.get("polygonCoordinates") or []
        if d.get("isHidden") or len(points) < 3 or not keyword_hit(d.get("className"), DOOR_WORDS) or \
                min(p.get("z", 0.0) for p in points) > 0.5:
            continue
        a, b = max((((p["x"], p["y"]), (q["x"], q["y"])) for p in points for q in points), key=lambda pq: math.dist(*pq))
        if (width := math.dist(a, b)) > 1e-3:
            out.append((((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((b[0] - a[0]) / width, (b[1] - a[1]) / width), width))
    return out


def read(gw, port: int, story: int) -> list[UnseenWall]:
    """The walls of a story that are neither straight nor trapezoid, and its curtain walls. One whose data cannot be
    read has no position; its story is not known then either."""
    found, ask = [], []
    for etype in ("Wall", "CurtainWall"):
        guids = ac.elements_by_type(gw, port, etype)
        for guid, row in zip(guids, ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "details"])):
            name = row.get("id")
            if "error" in row or row.get("floorIndex") is None:
                found.append(UnseenWall(guid, name, "unreadable_curtain_wall" if etype == "CurtainWall" else
                                        "unreadable_wall"))
                continue
            if int(row["floorIndex"]) != story:
                continue
            d = row.get("details") or {}
            b, e = ((float(p["x"]), float(p["y"])) if p else None for p in (d.get("begCoordinate"), d.get("endCoordinate")))
            angle, thickness = float(d.get("arcAngle") or 0.0), float(d.get("begThickness") or 0.3)
            if etype == "CurtainWall":
                line = [(float(p["x"]), float(p["y"])) for p in d.get("referenceLine") or []]
                line = [p for n, p in enumerate(line) if not n or p != line[n - 1]]
                wall = UnseenWall(guid, name, "curtain_wall", line if len(line) > 1 else None, thickness=0.2,
                                  doors=lambda guid=guid: _door_panels(gw, port, guid))
            elif d.get("geometryType") not in SEEN:
                wall = UnseenWall(guid, name, "polygonal_wall", ring=_outline(d), thickness=thickness)
            elif b and e and abs(angle) <= 1e-9:
                continue  # the walkable floor has this one
            else:
                wall = UnseenWall(guid, name, "curved_wall" if abs(angle) > 1e-9 else "wall",
                                  _arc(b, e, angle) if b and e and b != e else None, thickness=thickness)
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
            wall.box = box.get("boundingBox3D") if isinstance(box, dict) else None
            if wall.box and wall.line:  # the box shows to which side the wall bulges
                wall.line = min((wall.line, _arc(b, e, -angle)), key=lambda line: round(_fits(line, wall.box), 3))
            elif wall.box:
                wall.line = _along_box(wall.box)
    return found
