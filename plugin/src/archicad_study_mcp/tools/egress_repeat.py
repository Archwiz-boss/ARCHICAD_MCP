"""Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項), for check_walking_distance.
Method, choices and limits: domain/walking-distance-archicad.md.

From every start point the shortest routes to two different stairs through the walkable floor (egress_space,
egress_routes) are compared: repeated is whatever lies within separation_m of the other route without a wall in
between. Of routes of about equal length the pair with the longest repeated length is taken. Only stairs within the
walking limit are paired, and two pairs are reported: the one that repeats least and the two nearest stairs."""

from __future__ import annotations

import heapq
import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools.egress_routes import MAX_WAYS, Bundle, Comparison, Line, Routes, Step, Web
from archicad_study_mcp.tools.egress_space import Space, SpaceError, distance
from archicad_study_mcp.tools.egress_unseen import BEHIND, CHANGE, Unseen

TIE_CELLS = 0.5  # routes this close in length count as equal: a person may walk either
SEPARATION_M = 2.0  # project default; the code gives no figure for when two routes count as separate
MIN_CLEAR_M = 0.6  # project default; the code gives no figure for how narrow a gap people still walk through
LISTED = 20  # so many places or walls are listed; the count is always complete
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
WIDE_EXAMPLE = "about 10.2 m with separation_m 2 and 20.8 m with 6."
GROUP_KEYS = {"name", "zones", "doors", "passages"}


@dataclass
class Exit:
    """A designated exit door or passage. leads holds the stair zones it opens into."""

    kind: str
    ref: str | int
    element_id: str
    way: object
    leads: set = field(default_factory=set)


@dataclass
class Stair:
    name: str
    identity: str
    zones: list
    exits: list


@dataclass
class Floor:
    """The story as the repeated distance needs it. Lengths are in metres from origin, in project coordinates."""

    cell_m: float
    origin: tuple
    zone_cells: dict  # zone guid -> [(column, row)]
    make_space: Callable  # () -> Space; may raise SpaceError
    wall_names: list  # {"guid", "id"} of every wall by its number
    grid_path: Callable  # cell -> the cells of its path to the nearest exit on the walking grid, [] without one
    zone_name: Callable  # cell -> label of the zone the walking grid has it in, or None
    unseen: Unseen  # the curved, polygonal and curtain walls, which make_space() leaves out

    def middle(self, cell: tuple) -> tuple:
        return ((cell[0] + 0.5) * self.cell_m, (cell[1] + 0.5) * self.cell_m)

    def place(self, point: tuple) -> dict:
        """Project coordinates of a point given in metres from the origin."""
        return {"x": round(self.origin[0] + point[0], 2), "y": round(self.origin[1] + point[1], 2)}

    def point(self, cell: tuple) -> dict:
        return self.place(self.middle(cell))


def _linked(space: Space, ways: list, a: str, b: str) -> bool:
    """Whether people get from one stair zone straight into the other: the zones overlap, touch with no wall between
    them, or one door or passage opens into both."""
    return any(a in way.zones and b in way.zones for way in ways) or \
        bool({(a, b), (b, a)} & set(space.touching_zones())) or \
        any(free and {a, b} <= space.face_zones[face] for face, free in space.is_free.items())


def group_stairs(space: Space, ways: list, stair_zones: dict[str, str], exits: list[Exit],
                 groups: list[dict] | None, same_zone: Callable) -> tuple[list[Stair], list[Exit]]:
    """Which stair zones and exits are one stair. stair_zones maps guid to label. Returns the stairs and the exits that
    cannot be told apart: designated, leading into no stair zone and in no group of the user."""
    zone_order = sorted(stair_zones, key=lambda z: (stair_zones[z], z.lower()))
    assigned: dict[tuple, int] = {}
    names: list[str] = []

    def assign(item: tuple, n: int, what: str) -> None:
        if assigned.setdefault(item, n) != n:
            raise ac.ArchicadDataError(f"stair_groups: {what} is in two groups.")

    for n, group in enumerate(groups or []):
        if not isinstance(group, dict) or set(group) - GROUP_KEYS:
            raise ac.ArchicadDataError("Each entry of stair_groups takes name, zones, doors and passages only.")
        names.append(str(group.get("name") or f"stair group {n + 1}"))
        if not any(group.get(k) for k in ("zones", "doors", "passages")):
            raise ac.ArchicadDataError(f"stair_groups: group {names[-1]!r} has no zones, doors or passages.")
        for ref in group.get("zones") or []:
            guid = same_zone(ref)
            hits = [guid] if guid in stair_zones else [z for z in zone_order if stair_zones[z] == ref]
            if len(hits) != 1:
                why = "matches several stair zones; pass the zone GUID" if hits else \
                    "is not a stair zone on this story; see stair_zone_keywords"
                raise ac.ArchicadDataError(f"stair_groups: zone {ref!r} {why}.")
            assign(("z", hits[0]), n, f"zone {ref!r}")
        for ref in group.get("doors") or []:
            doors = [i for i, e in enumerate(exits) if e.kind == "door"]
            hits = [i for i in doors if str(exits[i].ref).lower() == str(ref).lower()] or \
                [i for i in doors if exits[i].element_id == ref]
            if len(hits) != 1:
                why = "matches several exit doors; pass the door GUID" if hits else \
                    "is not a designated exit door on this story; pass it in exit_doors"
                raise ac.ArchicadDataError(f"stair_groups: door {ref!r} {why}.")
            assign(("e", hits[0]), n, f"door {ref!r}")
        for ref in group.get("passages") or []:
            hits = [i for i, e in enumerate(exits) if e.kind == "passage" and e.ref == ref]
            if not hits:
                raise ac.ArchicadDataError(f"stair_groups: passage {ref!r} is not the index (from 0) of a passage with "
                                           "exit true.")
            assign(("e", hits[0]), n, f"passage {ref!r}")
    if len(set(names)) != len(names):
        raise ac.ArchicadDataError("stair_groups: two groups have the same name.")

    links: dict[tuple, set] = {("z", z): set() for z in zone_order}
    links.update({("e", i): set() for i in range(len(exits))})

    def link(a: tuple, b: tuple) -> None:
        links[a].add(b)
        links[b].add(a)

    for i, e in enumerate(exits):
        for z in e.leads:
            if ("e", i) in assigned and ("z", z) in assigned and assigned[("e", i)] != assigned[("z", z)]:
                raise ac.ArchicadDataError(f"stair_groups: {e.kind} {e.ref!r} opens into stair zone "
                                           f"{stair_zones[z]!r}, which is in another group.")
            link(("e", i), ("z", z))
    for n, a in enumerate(zone_order):
        for b in zone_order[n + 1:]:
            if _linked(space, ways, a, b):
                link(("z", a), ("z", b))

    members: list[list] = [[item for item, g in assigned.items() if g == n] for n in range(len(names))]
    own: list[list] = []
    unknown: list[Exit] = []
    seen: set = set(assigned)
    # Zones first: an exit that joins two groups leads from one stair into another and is nobody's way in.
    for start in [("z", z) for z in zone_order] + [("e", i) for i in range(len(exits))]:
        if start in seen:
            continue
        part, todo, next_to = [], [start], set()
        seen.add(start)
        while todo:
            item = todo.pop()
            part.append(item)
            for other in links[item]:
                if other in assigned:
                    next_to.add(assigned[other])
                elif other not in seen and (start[0] == "e" or other[0] == "z" or not _between(links[other], assigned)):
                    seen.add(other)
                    todo.append(other)
        if len(next_to) == 1:
            members[next_to.pop()] += part
        elif len(next_to) > 1:
            if any(kind == "z" for kind, _ in part):
                zones = sorted(stair_zones[z] for kind, z in part if kind == "z")
                raise ac.ArchicadDataError(f"stair_groups: stair zone(s) {zones} connect two groups; put them in one.")
        elif any(kind == "z" for kind, _ in part):
            own.append(part)
        else:
            unknown += [exits[i] for _, i in part]

    def build(name: str, identity: str, part: list) -> Stair:
        return Stair(name, identity, sorted((z for k, z in part if k == "z"), key=zone_order.index),
                     [exits[i] for i in sorted(i for k, i in part if k == "e")])

    stairs = [build(names[n], "stair_groups", part) for n, part in enumerate(members)]
    taken = set(names)
    for part in own:
        zones = sorted((z for k, z in part if k == "z"), key=zone_order.index)
        name = base = " + ".join(stair_zones[z] for z in zones)
        n = 1
        while name in taken:
            n += 1
            name = f"{base} ({n})"
        taken.add(name)
        stairs.append(build(name, "linked_stair_zones" if len(zones) > 1 else "stair_zone", part))
    return stairs, unknown


def _between(linked: set, assigned: dict) -> bool:
    """An exit whose stair zones already belong to different groups."""
    return len({assigned[z] for z in linked if z in assigned}) > 1


class _Solver:
    def __init__(self, floor: Floor, space: Space, ways: list, stairs: list[Stair], separation_m: float):
        self.floor, self.space, self.stairs = floor, space, stairs
        self.compare = Comparison(space, separation_m + 1e-9)
        self.web = Web(space)
        self.zones = [set(s.zones) for s in stairs]
        # A route ends where it gets to the stair: at the line of a door or passage, or at the edge of the open zone.
        self.finish = [[self.across(w) for w in sorted({e.way for e in s.exits}, key=lambda w: (w.at, w.dir, w.width))]
                       + (space.borders(set(s.zones)) if s.zones else []) for s in stairs]
        self.tie = TIE_CELLS * floor.cell_m
        self.routes = [self._routes(self.web, n) for n in range(len(stairs))]
        self._found: list[dict] = [{} for _ in stairs]
        self._bundles: list[dict] = [{} for _ in stairs]
        self._past_gaps: dict = {}
        self._shared: dict = {}
        self.edges = [self._edges(set(s.zones)) for s in stairs]
        self.compare_unseen: dict = {}  # number of an unseen wall, None for all of them -> Comparison with it in place
        if floor.unseen.placed:
            floor.unseen.close_to(space)
            floor.unseen.stand_between((floor.middle(c) for cells in floor.zone_cells.values() for c in cells),
                                       self.compare.reach)
            for number, pieces in floor.unseen.barriers:
                self.compare_unseen[number] = Comparison(space, self.compare.reach, pieces)
            if self.compare_unseen:
                self.compare_unseen[None] = Comparison(space, self.compare.reach,
                                                       [p for _, pieces in floor.unseen.barriers for p in pieces])

    def _edges(self, zones: set) -> list:
        """The open edges of a stair, each with the way into the stair."""
        out = []
        for a, b in self.space.borders(zones) if zones else []:
            size = math.dist(a, b)
            nx, ny = (a[1] - b[1]) / size, (b[0] - a[0]) / size
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            turn = 1 if zones & self.space.zones_at(x + nx * 0.02, y + ny * 0.02) else -1
            out.append((a, b, (nx * turn, ny * turn)))
        return out

    def across(self, way) -> tuple:
        """The line of a door or passage, on the reference line of its wall."""
        (x, y), (ux, uy), (ox, oy) = way.at, way.dir, self.floor.origin
        return tuple((x - ox + ux * s, y - oy + uy * s) for s in (-way.width / 2, way.width / 2))

    def _routes(self, web: Web, n: int) -> Routes:
        """Routes to one stair. They do not go through another one."""
        own = set(self.finish[n])
        others = [line for m, lines in enumerate(self.finish) if m != n for line in lines if line not in own]
        return Routes(web, self.finish[n], others, self.tie)

    def _from(self, stair: int, cell: tuple) -> tuple[list, bool]:
        found = self._found[stair]
        if cell not in found:
            p = self.floor.middle(cell)
            if self.zones[stair] & self.space.zones_at(*p):
                found[cell] = [Line([p])], False
                return found[cell]
            routes = self.routes[stair]
            least, most = 0.0, math.inf
            for dx, dy in SIDES:  # a neighbour in sight bounds this length from both sides
                near = found.get((cell[0] + dx, cell[1] + dy))
                if near and near[0]:
                    q, length = near[0][0].points[0], near[0][0].length
                    if routes.sight.sees(p, q):
                        step = math.dist(p, q)
                        least, most = max(least, length - step), min(most, length + step)
            found[cell] = routes.from_point(p, least, most)
        return found[cell]

    def _metres(self, length: float) -> float:
        # One cell diagonal is added, as for the walking distance: the start points are a cell apart.
        return length + self.floor.cell_m * math.sqrt(2)

    def seen(self, cells) -> list:
        """The cells routes were looked for from."""
        return [c for c in cells if all(c in found for found in self._found)]

    def shortest(self, stair: int, cell: tuple) -> Line:
        return self._from(stair, cell)[0][0]

    def lengths(self, cell: tuple) -> list[tuple]:
        """(walking length in metres, stair) for every stair that can be reached from a cell, the nearest first."""
        return sorted((self._metres(lines[0].length), n) for n in range(len(self.stairs))
                      if (lines := self._from(n, cell)[0]))

    def crowded(self, cell: tuple, *stairs: int) -> bool:
        """Whether more ways of about equal length lead to one of the stairs than are listed one by one."""
        return any(self._from(n, cell)[1] for n in stairs)

    def _bundle(self, stair: int, cell: tuple) -> Bundle:
        found = self._bundles[stair]
        if cell not in found:
            found.clear()  # only the one at hand: there are thousands
            p, line = self.floor.middle(cell), self._from(stair, cell)[0][0]
            found[cell] = self.routes[stair].bundle(p, line.length) if line.segments else \
                Bundle(self.routes[stair], [Step((p, p), 0.0, 0.0, None, (), 0.0)], 0.0)
        return found[cell]

    def _rank(self, cell: tuple, u: int, v: int) -> tuple:
        """The repeated length of one pair of stairs from one cell, with what is needed to report it."""
        pair = None
        # Of routes about equally short, those that stay together longest count.
        to_u, to_v = self._from(u, cell)[0], self._from(v, cell)[0]
        most = None
        if self.crowded(cell, u, v):
            most, *one = self.compare.best_pair(self._bundle(u, cell), self._bundle(v, cell))
            pairs = [(math.inf, *one), (math.inf, to_u[0], to_v[0])]
        else:
            pairs = [(0.0, to_u[0], to_v[0])] if len(to_u) == len(to_v) == 1 else [
                (max(x, y), a, b) for x, a in [(self.compare.near_any(a, to_v), a) for a in to_u]
                for y, b in [(self.compare.near_any(b, to_u), b) for b in to_v]]
        for bound, a, b in sorted(pairs, key=lambda item: -round(item[0], 9)):
            if pair and bound <= pair[0]:
                break
            if pair and max(self.compare.at_most(a, b), self.compare.at_most(b, a)) <= pair[0]:
                continue
            sides = [self.compare.together(a, b), self.compare.together(b, a)]
            together = max(s["repeated"] for s in sides)
            if pair is None or together > pair[0] + 1e-9:
                pair = (together, sides, a, b)
        together, sides, a, b = pair
        lengths = (self._metres(a.length), self._metres(b.length))
        at_least = min(self._metres(together), max(lengths))
        # Not every pair of a bundle was compared: what none of them exceeds is reported, if it is close enough.
        repeated = at_least if most is None else max(at_least, min(
            self._metres(most), self._metres(max(to_u[0].length, to_v[0].length) + self.tie)))
        # A route that is away from the other for less than a cell in all, e.g. inside its own doorway, never leaves it.
        parted = [None if line.length - side["repeated"] <= self.floor.cell_m else side["separates_at"]
                  for line, side in zip((a, b), sides)]
        return (round(repeated, 6), round(max(lengths), 6), u, v), {
            "repeated": repeated, "at_least": at_least, "pair": (u, v), "sides": sides, "parted": parted,
            "length": lengths, "lines": (a, b)}

    def value(self, cell: tuple, pairs: list, pick: Callable) -> dict:
        """The pair that pick (min: repeats least; max: of equally near pairs, repeats most) takes of pairs. sure:
        whether its repeated length is known to half a cell."""
        ranked = [self._rank(cell, u, v) for u, v in pairs]
        found = pick(ranked, key=lambda found: found[0])[1]
        at_least = pick(other["at_least"] for _, other in ranked)
        return {**found, "sure": found["repeated"] - at_least <= self.tie + 1e-6}

    def bound(self, cell: tuple, pairs: list, pick: Callable, rough: bool = False) -> float:
        """No less than the repeated length value() finds for the same pairs, and cheap: as if no wall stood between.
        rough is cheaper still: the length of the longer route."""
        def of(u: int, v: int) -> float:
            to_u, to_v = self._from(u, cell)[0], self._from(v, cell)[0]
            longest = max(to_u[-1].length, to_v[-1].length)
            if self.crowded(cell, u, v):
                longest = max(to_u[0].length, to_v[0].length) + self.tie
                return self._metres(longest if rough else min(longest, self.compare.bound(
                    self._bundle(u, cell), self._bundle(v, cell))))
            return self._metres(longest if rough else min(longest, max(
                *(self.compare.near_any(a, to_v) for a in to_u), *(self.compare.near_any(b, to_u) for b in to_v))))
        return pick(of(u, v) for u, v in pairs)

    def unseen_on(self, stair: int, line: Line) -> set:
        """The walls outside the walkable floor (curved, polygonal, curtain walls) that a route to a stair goes
        through. A route that ends at the open edge of a stair is followed into it: the wall can stand on the edge."""
        end = next(((line.points[-1][0] + nx * BEHIND, line.points[-1][1] + ny * BEHIND)
                    for a, b, (nx, ny) in self.edges[stair] if distance(line.points[-1], a, b) < 1e-3), None)
        return self.floor.unseen.met_by(line, end)

    def _bundles_may_matter(self, cell: tuple, u: int, v: int) -> bool:
        """Whether any route of two crowded stairs could meet such a wall. What many starts share is kept."""
        a, b = self._bundle(u, cell), self._bundle(v, cell)
        first, rest = [], []
        for bundle in (a, b):
            steps = bundle.routes.steps()
            first.append([s.segment for s in bundle.first])
            rest.append([steps[k].segment for k in bundle.rest])
        key, matter = (u, a.after, v, b.after), self.floor.unseen.may_matter
        if key not in self._shared:
            self._shared[key] = matter(*rest)
        return self._shared[key] or matter(first[0], first[1] + rest[1]) or matter(rest[0], first[1])

    def unseen_for(self, cell: tuple, pairs: list, pick: Callable) -> set:
        """The same for the two routes that value() takes, with the walls between them that would change the length."""
        met: dict = {}  # stair -> for each of the routes to it the walls it goes through
        for n in {n for pair in pairs for n in pair}:
            met[n] = [self.unseen_on(n, line) for line in self._from(n, cell)[0]]
        shut = {n for n, walls in met.items() if all(walls) and not self.crowded(cell, n)}
        if all(shut & set(pair) for pair in pairs):
            return set().union(*(walls for n in shut for walls in met[n]))
        if not any(any(walls) for walls in met.values()) and not any(
                self._bundles_may_matter(cell, u, v) if self.crowded(cell, u, v) else
                any(self.floor.unseen.may_part(a, b) for a in self._from(u, cell)[0] for b in self._from(v, cell)[0])
                for u, v in pairs):
            return set()
        found = self.value(cell, pairs, pick)
        (a, b), (u, v) = found["lines"], found["pair"]
        walls = self.unseen_on(u, a) | self.unseen_on(v, b)
        if self.floor.unseen.may_part(a, b):
            def changed(number: int | None) -> bool:
                compare = self.compare_unseen[number]
                without = max(side["repeated"] for side in found["sides"])
                return without - max(compare.together(*lines)["repeated"] for lines in ((a, b), (b, a))) > CHANGE
            if changed(None):
                numbers = [n for n in self.compare_unseen if n is not None]
                walls |= {n for n in numbers if changed(n)} or set(numbers)
        return walls

    def worst(self, cells: list, pairs: dict, pick: Callable) -> tuple[dict | None, tuple | None, list]:
        """The cell with the longest repeated length, the first one of equals, and the cells that might have a longer
        one but for which it could not be determined. Only cells whose bound could still reach the longest are worked
        out with the walls in between."""
        best = best_cell = None
        unsure = []
        queue = [(-round(self.bound(c, pairs[c], pick, rough=True), 6), c, True) for c in cells]
        heapq.heapify(queue)
        while queue:
            negative, c, rough = heapq.heappop(queue)
            if best is not None and -negative < round(best["repeated"], 6):
                break
            if rough:
                heapq.heappush(queue, (-round(self.bound(c, pairs[c], pick), 6), c, False))
                continue
            found = self.value(c, pairs[c], pick)
            if not found["sure"]:
                unsure.append((round(found["repeated"], 6), c))
            elif best is None or (round(found["repeated"], 6), best_cell) > (round(best["repeated"], 6), c):
                best, best_cell = found, c
        return best, best_cell, [c for most, c in unsure if best is None or most > round(best["repeated"], 6)]

    def gaps_in_the_way(self, cell: tuple) -> list:
        """For a cell that cannot get to some stair: the closed gaps on the way it would take with none closed."""
        out: list = []
        for n in range(len(self.stairs)):
            if self._from(n, cell)[0]:
                continue
            if n not in self._past_gaps:
                self._past_gaps[n] = self._routes(Web(self.space, gaps=False), n)
            lines, _ = self._past_gaps[n].from_point(self.floor.middle(cell))
            if lines:
                out += [gap for gap in self.space.gaps
                        if any(_cross(p, q, gap[0], gap[1]) for p, q in lines[0].segments) and gap not in out]
        return out


def _cross(p: tuple, q: tuple, a: tuple, b: tuple) -> bool:
    """Whether two segments meet, their ends included."""
    def side(p: tuple, q: tuple, r: tuple) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(p, q, a) * side(p, q, b) <= 1e-9 and side(a, b, p) * side(a, b, q) <= 1e-9


def _within(length: float, limit_m: float | None) -> bool:
    """Equal to the walking limit is within it (第 93 條: 不得超過)."""
    return limit_m is None or round(length, 6) <= round(limit_m, 6)


def _nearest_pairs(within: list) -> list:
    """The two nearest stairs; all such pairs if some are equally near."""
    two = [round(within[0][0], 6), round(within[1][0], 6)]
    return sorted(tuple(sorted((u, v))) for i, (a, u) in enumerate(within) for b, v in within[i + 1:]
                  if [round(a, 6), round(b, 6)] == two)


def _lacking(floor: Floor, stairs: list, over: list, unreached: list, limit_m: float | None) -> dict:
    """The points with only one stair: whether a second one is too far or has no path, with an example each."""
    out: dict = {}
    if over:  # (cell, nearest, second): the example is where the second stair is farthest
        cell, (near, u), (far, v) = max(over, key=lambda item: (item[2][0], [-x for x in item[0]]))
        out["second_over_limit"] = {
            "points": len(over), "at": floor.point(cell), "nearest_stair": stairs[u].name, "walking_m": round(near, 2),
            "second_stair": stairs[v].name, "second_walking_m": round(far, 2),
            "second_over_limit_by_m": round(far - limit_m, 2),
            "smallest_second_over_limit_by_m": round(min(item[2][0] for item in over) - limit_m, 2)}
    if unreached:
        cell, (near, u) = unreached[0]
        out["no_second_path"] = {"points": len(unreached), "at": floor.point(cell), "nearest_stair": stairs[u].name,
                                 "walking_m": round(near, 2)}
    return out


def _stranded(floor: Floor, stairs: list, over: list, unreached: list, limit_m: float | None) -> dict:
    """The points with no stair at all: all too far, or no path."""
    out: dict = {}
    if over:
        cell, (near, u) = max(over, key=lambda item: (item[1][0], [-x for x in item[0]]))
        out["all_over_limit"] = {"points": len(over), "at": floor.point(cell), "nearest_stair": stairs[u].name,
                                 "walking_m": round(near, 2), "over_limit_by_m": round(near - limit_m, 2)}
    if unreached:
        out["no_path"] = {"points": len(unreached), "at": floor.point(unreached[0])}
    return out


def _report(floor: Floor, stairs: list, found: dict, cell: tuple, limit: float | None) -> dict:
    u, v = found["pair"]
    parted = found["parted"]
    out = {"status": "computed", "stairs": [stairs[u].name, stairs[v].name],
           "path_lengths_m": [round(x, 2) for x in found["length"]],
           "max_repeated_m": round(found["repeated"], 2), "start_point": floor.point(cell),
           "separates_at": [None if c is None else floor.place(c) for c in parted],
           "rejoined_m": round(max(s["rejoined"] for s in found["sides"]), 2)}
    if not any(parted):
        out["status"] = "no_separate_route"
        out["reason"] = ("Neither path ever gets further than separation_m from the other: they count as repeated all "
                         "the way. This is not a second route.")
    if limit is not None and found["repeated"] > limit:
        out["over_limit_by_m"] = round(found["repeated"] - limit, 2)
    return out


APART = {
    "narrow_gap": ("The gap there is narrower than repeat_min_clear_m and counts as closed for the repeated distance."),
    "curved_or_polygonal_wall": "A curved or polygonal wall stands there; the walking grid does not see such walls.",
    "curtain_wall": "A curtain wall stands there; the walking grid does not see curtain walls.",
    "gap_between_zones": "The zones do not meet there and no wall stands between; the walking grid steps over the gap.",
    "grid_rounding": "The walking grid steps past something there that is smaller than its cells.",
}
REMEDY = ("The repeated distance does not go through there although max_walking_m does, so the two figures do not agree. "
          "passages cannot help: a passage has to lie on a straight wall. If people do walk through there, extend the "
          "outline of one zone to meet the other just at that place (zones within 1 cm of each other count as "
          "connected) and run again, or measure by hand; with a curved, polygonal or curtain wall there no length "
          "is given even then. If nobody can walk there, max_walking_m is too short.")
GAP_NOTE = ("These gaps are closed because they are narrower than repeat_min_clear_m ({clear:g} m). max_walking_m still "
            "goes through them, so the two figures may not agree. If people do walk through, run again with a smaller "
            "repeat_min_clear_m.")


def _gap(floor: Floor, gap: tuple) -> dict:
    (ax, ay), (bx, by), size = gap
    return {**floor.place(((ax + bx) / 2, (ay + by) / 2)), "clear_m": round(size, 3)}


def _some(cells: list, most: int = 24) -> list:
    """A few of many cells, spread evenly."""
    return cells if len(cells) <= most else [cells[i * (len(cells) - 1) // (most - 1)] for i in range(most)]


def _only_on_grid(floor: Floor, solver: _Solver, cells: list) -> dict:
    """The points among those with no stair whose path on the walking grid gets to where there is one, and the places
    where that path leaves the floor drawn here."""
    seen: dict = {}  # cell -> the step (from, to) that leaves the floor, None if there is no such step
    for c in cells:
        passed, last, step = [], c, None
        for other in [c, *floor.grid_path(c)]:
            if other in seen:
                step = seen[other]
                break
            if solver.space.free(*floor.middle(other)):
                if solver.lengths(other):
                    step = (last, other)
                    break
                last = other
                passed.append(other)
        seen.update(dict.fromkeys(passed, step))
        seen[c] = step
    points = [c for c in cells if seen[c]]
    if not points:
        return {}
    places: dict = {}
    for a, b in dict.fromkeys(seen[c] for c in points):
        (ax, ay), (bx, by) = floor.middle(a), floor.middle(b)
        at = floor.place(((ax + bx) / 2, (ay + by) / 2))
        between = tuple(sorted({name for name in (floor.zone_name(a), floor.zone_name(b)) if name}))
        kind = "narrow_gap" if solver.gaps_in_the_way(a) else floor.unseen.kind_at(at["x"], at["y"]) or \
            ("gap_between_zones" if len(between) > 1 else "grid_rounding")
        places.setdefault((kind, between), at)
    listed = [{"kind": kind, **at, "between": list(between), "why": APART[kind]}
              for (kind, between), at in sorted(places.items())]
    out = {"points": len(points), "places": listed[:LISTED]}
    if any(kind != "narrow_gap" for kind, _ in places):
        out["note"] = REMEDY
    return out


def _zone_row(floor: Floor, solver: _Solver | None, stairs: list, z: str, limit_m: float | None, limit: float | None,
              unsure: Callable, ambiguous: bool, reasons: dict, min_clear_m: float) -> dict:
    """The result of one zone. unsure(cell): an exit that is no known stair can be reached from there."""
    every = sorted(floor.zone_cells[z])
    cells = [c for c in every if solver is None or
             solver.space.free(*floor.middle(c)) and not floor.unseen.holds(*floor.middle(c))]
    within: dict = {}
    hidden: dict = {}  # cells whose paths meet a wall that the floor leaves out -> the numbers of these walls
    one_over, one_unreached, none_over, none_unreached = [], [], [], []
    for c in cells:
        found = solver.lengths(c) if solver else []
        near = [item for item in found if _within(item[0], limit_m)]
        if len(near) < 2 and floor.unseen.placed and (walls := set().union(
                *(solver.unseen_on(n, solver.shortest(n, c)) for _, n in found[:2 if near else 1]))):
            hidden[c] = walls
        elif len(near) >= 2:
            within[c] = near
        elif near and len(found) > 1:
            one_over.append((c, near[0], found[1]))
        elif near:
            one_unreached.append((c, near[0]))
        elif found:
            none_over.append((c, found[0]))
        else:
            none_unreached.append(c)
    # Two readings, side by side; which one applies is for the architect.
    least = nearest = None
    crowded: set = set()
    if within:
        pairs = {c: sorted(tuple(sorted((u, v))) for i, (_, u) in enumerate(near) for _, v in near[i + 1:])
                 for c, near in within.items()}
        nearest_pairs = {c: _nearest_pairs(near) for c, near in within.items()}
        if floor.unseen.placed:
            for c, near in list(within.items()):
                walls = solver.unseen_for(c, pairs[c], min)
                if len(near) > 2:
                    walls |= solver.unseen_for(c, nearest_pairs[c], max)
                if walls:
                    hidden[c] = walls
                    del within[c]
    if within:
        least, least_cell, unsure_cells = solver.worst(list(within), pairs, min)
        crowded.update(unsure_cells)
        if any(len(near) > 2 for near in within.values()):
            nearest, nearest_cell, unsure_cells = solver.worst(list(within), nearest_pairs, max)
            crowded.update(unsure_cells)
    one, none = len(one_over) + len(one_unreached), len(none_over) + len(none_unreached)
    row: dict = {"status": "computed", "sample_points": len(cells),
                 "points_with_two_stairs": len(within) - len(crowded),
                 "points_with_one_stair": one, "points_with_no_stair": none}
    if crowded or hidden:
        row["points_not_determined"] = len(crowded) + len(hidden)
    if hidden:
        count = Counter(n for walls in hidden.values() for n in walls)
        floor.unseen.points.update(count)
        row["unseen_walls_in_the_way"] = [floor.unseen.listed(n) | {"points": count[n]} for n in sorted(
            count, key=lambda n: (-count[n], floor.unseen.placed[n].guid))]
    if len(cells) < len(every):
        row["points_inside_walls"] = len(every) - len(cells)
    if one:
        row["one_stair_points"] = _lacking(floor, stairs, one_over, one_unreached, limit_m)
    if none:
        row["no_stair_points"] = _stranded(floor, stairs, none_over, none_unreached, limit_m)
    if solver:
        cut_off = [c for c, _ in one_unreached] + none_unreached
        gaps = sorted({gap for c in _some(cut_off) for gap in solver.gaps_in_the_way(c)}) if solver.space.gaps else []
        if gaps:
            row["closed_gaps_in_the_way"] = {"places": [_gap(floor, gap) for gap in gaps[:LISTED]],
                                             "note": GAP_NOTE.format(clear=min_clear_m)}
        if stairs and (only := _only_on_grid(floor, solver, none_unreached)):
            row["only_on_walking_grid"] = only
    if not every:
        row["status"], row["reason"] = "undetermined", "The zone is smaller than one cell."
    elif not cells:
        row["status"], row["reason"] = "undetermined", ("Every sample point of the zone lies inside a wall. Nothing was "
                                                        "checked; this is not a pass.")
    elif within and least is None:
        row["status"], row["reason"] = "undetermined", reasons["crowded"]
    elif hidden and not within:
        row["status"], row["reason"] = "undetermined", f"At {len(hidden)} of {len(cells)} points: {reasons['unseen']}"
    elif not within:
        reached = one or none_over
        kind = "undetermined" if any(unsure(c) for c in cells) or (ambiguous and len(stairs) < 2 and reached) else \
            "one_stair" if one else "no_stair"
        row["status"], row["reason"] = kind, reasons[kind]
    else:
        row["least_repeated_pair"] = _report(floor, stairs, least, least_cell, limit)
        row["nearest_pair"] = {"same_as_least_repeated_pair": True}
        if any(len(near) > 2 for near in within.values()):
            report = {"status": "undetermined", "reason": reasons["crowded"]} if nearest is None else \
                _report(floor, stairs, nearest, nearest_cell, limit)
            if report != row["least_repeated_pair"]:
                row["nearest_pair"] = report
        if len(within) - len(crowded) < len(cells):
            row["status"] = "incomplete"
            more = f" At {len(crowded)} more the repeated length could not be determined: {reasons['crowded']}" \
                if crowded else ""
            if hidden:
                more += f" At {len(hidden)} more: {reasons['unseen']}"
            row["reason"] = (f"Of {len(cells)} sample points, {one} have only one stair and {none} none (within "
                             "limit_m of walking, if given), so the repeated lengths cover the other "
                             f"{len(within) - len(crowded)} points only. This is not a pass for the zone.{more}")
        else:
            row["status"] = row["least_repeated_pair"]["status"]
    return row


def _story_status(rows: dict, reasons: dict) -> tuple[str, str | None]:
    """The status of the story follows from those of its zones: what one of them lacks, the story lacks."""
    kinds = {r["status"] for r in rows.values()}
    if not rows:
        return "undetermined", ("No zone was checked: exclude_zone_keywords left out every zone that is not a stair, or "
                                "there is none. This is not a pass.")
    if any("least_repeated_pair" in r for r in rows.values()):
        if kinds <= {"computed", "no_separate_route"}:
            return "computed", None
        return "incomplete", "Some zones have points without a repeated length; see their status and reason. Not a pass."
    kind = next(k for k in ("undetermined", "no_stair", "one_stair") if k in kinds)
    if kind == "no_stair" and "one_stair" in kinds:
        return kind, ("At least one zone can reach no stair and no zone has two to compare (within limit_m of walking, "
                      "if given); see the status of each. This is not a pass.")
    return kind, next(r["reason"] for r in rows.values() if r["status"] == kind)


def repeated_distances(floor: Floor, ways: list, stair_zones: dict[str, str], exits: list[Exit],
                       zones: list[str], same_zone: Callable, groups: list[dict] | None,
                       limit_m: float | None, repeat_limit_m: float | None,
                       separation_m: float | None, min_clear_m: float | None = None,
                       not_given: str | None = None) -> tuple[dict, dict[str, dict]]:
    """The story summary and one result per zone in zones. not_given: why no length can be given for any of them."""
    separation = SEPARATION_M if separation_m is None else separation_m
    clear = MIN_CLEAR_M if min_clear_m is None else min_clear_m
    if repeat_limit_m is not None:
        limit, basis = repeat_limit_m, "repeat_limit_m given by the user"
    elif limit_m is not None:
        limit, basis = limit_m / 2, "limit_m / 2 (建築技術規則建築設計施工編第 95 條第 2 項)"
    else:
        limit, basis = None, None
    default, given = "專案預設值，條文沒有規定 (project default; the code states no figure)", \
        "使用者指定，條文沒有規定 (given by the user; the code states no figure)"
    summary = {"status": "undetermined", "separation_m": separation,
               "separation_basis": default if separation_m is None else given,
               "min_clear_m": clear, "min_clear_basis": default if min_clear_m is None else given,
               "limit_m": limit, "limit_basis": basis,
               "walking_limit_check": (
                   "沒有給上限，未檢查第二座是否在距離內 (no limit_m: every reachable stair is paired)"
                   if limit_m is None else
                   f"只有步行距離在 {limit_m:g} m 以內（含等於）的樓梯才列入兩座 (limit_m, compared with the straightened "
                   "walking length in path_lengths_m)")}
    def nothing(reason: str) -> tuple[dict, dict[str, dict]]:
        rows = {}
        for z in zones:
            count = len(floor.zone_cells[z])
            rows[z] = {"status": "undetermined", "sample_points": count, "points_with_two_stairs": 0,
                       "points_with_one_stair": 0, "points_with_no_stair": 0, "points_not_determined": count,
                       "reason": reason}
        return {**summary, "reason": reason}, rows

    if not_given:
        return nothing(not_given)
    try:
        space = floor.make_space()
    except SpaceError as problem:
        where = ""
        if problem.wall is not None:
            wall = floor.wall_names[problem.wall]
            where += f" (wall {' '.join(filter(None, (wall['id'], wall['guid'])))})"
        if problem.at is not None:
            where += " near x={x}, y={y}".format(**floor.place(problem.at))
        reason = (f"The walkable floor of this story could not be worked out: {problem}{where}. No repeated length is "
                  "given and nothing was checked; this is not a pass. Check the outlines of the zones, walls and doors "
                  "there.")
        return nothing(reason)

    stairs, unknown = group_stairs(space, ways, stair_zones, exits, groups, same_zone)
    listed = [{"name": s.name, "identity": s.identity, "zones": [stair_zones[z] for z in s.zones],
               "doors": sorted(e.element_id or e.ref for e in s.exits if e.kind == "door"),
               "passages": [e.ref for e in s.exits if e.kind == "passage"]} for s in stairs]
    not_told = [{"kind": e.kind, "door": e.ref, "id": e.element_id} if e.kind == "door" else
                {"kind": e.kind, "passage": e.ref}
                for e in sorted(unknown, key=lambda e: (e.kind, e.element_id, str(e.ref)))]
    ambiguous = bool(unknown) or any(s.identity == "linked_stair_zones" for s in stairs)
    solver = _Solver(floor, space, ways, stairs, separation)
    to_unknown = Routes(solver.web, [solver.across(e.way) for e in unknown], [], 0.0) if unknown else None
    reasons = {
        "undetermined": ("Cannot tell whether the designated exits and connected stair zones are one stair or two "
                         "(exits_not_identified_as_stair, linked_stair_zones). Ask the user which belong to the same "
                         "stair and pass stair_groups."),
        "one_stair": ("Nowhere here are there two stairs to compare: at most one (within limit_m of walking, if "
                      "given). There is no repeated length. This is not a pass."),
        "no_stair": "No stair can be reached (within limit_m of walking, if given). This is not a pass.",
        "crowded": (f"More than {MAX_WAYS} ways of about equal length lead to a stair, not every pair of them was "
                    "compared, and the longest found differs from the most it could be by more than half a cell. No "
                    "repeated length is given there. This is not a pass."),
        "unseen": ("the shortest path, or the line that shows whether a wall stands between the two paths, meets a "
                   "curved, polygonal or curtain wall (unseen_walls_in_the_way). Such walls do not block here, so no "
                   "length is given. This is not a pass; measure these by hand."),
    }

    def unsure(cell: tuple) -> bool:
        return to_unknown is not None and bool(to_unknown.from_point(floor.middle(cell))[0])

    rows = {z: _zone_row(floor, solver, stairs, z, limit_m, limit, unsure, ambiguous, reasons, clear) for z in zones}
    by_line = [n for n, wall in enumerate(space.walls) if wall.centre is None]
    summary |= {"stairs": listed, "exits_not_identified_as_stair": not_told,
                "closed_gaps": {"count": len(space.gaps),
                                "places": [_gap(floor, g) for g in sorted(space.gaps, key=lambda g: -g[2])[:LISTED]]},
                "zones_joined_without_door": [list(pair) for pair in space.touching_zones()],
                "walls_by_reference_line": {"count": len(by_line),
                                            "walls": [floor.wall_names[n] for n in by_line[:LISTED]]},
                "doors_without_a_zone_on_both_sides": space.unreached,
                "unseen_walls": floor.unseen.report(),
                "points_with_many_ways": sum(any(solver.crowded(c, n) for n in range(len(stairs)))
                                             for z in zones for c in solver.seen(floor.zone_cells[z])),
                "note": ("Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項); whether "
                         "that paragraph applies to this building is for the architect. The floor is the zones and the "
                         "doorways less the bodies of the straight walls; gaps narrower than min_clear_m are closed "
                         "(closed_gaps), doorways never. From each start point (a grid point on the floor) the "
                         "shortest routes to two stairs are straight where the line is free and turn only at corners of "
                         "that floor; "
                         "what lies within separation_m of the other route with no wall between counts as repeated, "
                         "also after they have parted; grid_allowance_m is added, also to path_lengths_m, which can "
                         "therefore differ from max_walking_m (grid). Where routes of about equal length exist, the "
                         "longer repeated length is taken. least_repeated_pair takes for each point the two stairs "
                         "that repeat least, nearest_pair the two nearest; neither is chosen for you. Check: two "
                         "routes further apart than separation_m count as separate even in one corridor or room, so "
                         "the figure can be far shorter than the shared space. Example: a 6 m wide, 20 m long corridor "
                         "with two stair doors about 5 m apart in its end wall gives " + WIDE_EXAMPLE + " A route to "
                         "one stair does not go through another. Zones in zones_joined_without_door meet with no wall "
                         "between and count as connected: have the user confirm. The bodies of walls in "
                         "walls_by_reference_line could not be read: their reference line blocks, without thickness, so "
                         "a gap beside one looks wider than it is. separation_m and min_clear_m are this tool's "
                         "approximations, not figures from the code. Review data only, never a verdict.")}
    summary["status"], reason = _story_status(rows, reasons)
    if reason:
        summary["reason"] = reason
    if unknown and summary["status"] in ("computed", "incomplete"):
        summary["warning"] = ("exits_not_identified_as_stair are not counted as a second stair; give stair_groups if "
                              "they are stairs, otherwise the repeated length may be too long.")
    return summary, rows
