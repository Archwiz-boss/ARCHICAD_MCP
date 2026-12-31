"""Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項), for check_walking_distance.
Method, choices and limits: domain/walking-distance-archicad.md.

From every start cell the shortest routes to two different stairs are drawn as a person walks them (egress_paths) and
compared: repeated is whatever lies within separation_m of the other route without a wall in between. Where routes of
about equal length exist, the longer repeated length is taken. Only stairs within the walking limit are paired, and two
pairs are reported: the one that repeats least and the two nearest stairs."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools import egress_paths

STRAIGHT, DIAGONAL, SWITCH = 1_000_000, 1_414_214, 1  # integer step costs, so that equal lengths compare equal
TIE_CELLS = 0.5  # routes this close in length count as equal: a person may walk either
SEPARATION_M = 2.0  # project default; the code gives no figure for when two routes count as separate
WIDE_EXAMPLE = "about 10.2 m with separation_m 2 and 20.9 m with 6."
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
class Grid:
    cell_m: float
    xmin: float
    ymin: float
    owner: dict
    zone_cells: dict
    blocked: set
    at_cell: dict
    steps: Callable  # node -> [(length in cells, next node)]; a node is (cell, way) with way None inside a zone
    outlines: dict  # zone -> (outline, holes), rings of (x, y) in metres from (xmin, ymin)
    walls: list  # (begin, end, thickness) of the straight walls, project metres

    def point(self, cell: tuple) -> dict:
        return {"x": round(self.xmin + (cell[0] + 0.5) * self.cell_m, 2),
                "y": round(self.ymin + (cell[1] + 0.5) * self.cell_m, 2)}

    def place(self, point: tuple) -> dict:
        """Project coordinates of a point given in metres from (xmin, ymin)."""
        return {"x": round(self.xmin + point[0], 2), "y": round(self.ymin + point[1], 2)}

    def middle(self, cell: tuple) -> tuple:
        """The centre of a cell in metres from (xmin, ymin)."""
        return ((cell[0] + 0.5) * self.cell_m, (cell[1] + 0.5) * self.cell_m)


def _linked(grid: Grid, ways: list, a: str, b: str) -> bool:
    """Whether people get from one stair zone straight into the other: the zones overlap, touch with no wall between
    them, or one door or passage opens into both."""
    other = set(grid.zone_cells[b])
    for c in grid.zone_cells[a]:
        if c in other:
            return True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n in other and (c, n) not in grid.blocked:
                    return True
    return any(a in way.zones and b in way.zones for way in ways)


def group_stairs(grid: Grid, ways: list, stair_zones: dict[str, str], exits: list[Exit],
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
            if _linked(grid, ways, a, b):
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


def _field(grid: Grid, sources: list, closed: Callable) -> dict:
    """Distance in integer cost from every node to the nearest source."""
    best = {n: 0 for n in sources}
    heap = [(0, i, n) for i, n in enumerate(best)]
    count = len(heap)
    while heap:
        d, _, node = heapq.heappop(heap)
        if d > best[node]:
            continue
        for length, nxt in grid.steps(node):
            new = d + _cost(length)
            if new < best.get(nxt, math.inf) and not closed(nxt):
                best[nxt] = new
                count += 1
                heapq.heappush(heap, (new, count, nxt))
    return best


def _cost(length: float) -> int:
    return SWITCH if length == 0 else STRAIGHT if length == 1 else DIAGONAL


def _key(node: tuple) -> tuple:
    """Orders nodes by their place only, so that ties do not depend on the order in which elements were read."""
    cell, way = node
    return (cell, ()) if way is None else (cell, (way.at, way.dir, way.width))


class _Solver:
    def __init__(self, grid: Grid, ways: list, stairs: list[Stair], separation_m: float):
        self.grid, self.stairs = grid, stairs
        cell_m = grid.cell_m
        origin = (grid.xmin, grid.ymin)
        openings = [(way.at, way.dir, way.width, way.host[:3]) for way in ways]
        lines = egress_paths.wall_lines(grid.walls, [], origin)
        scene = egress_paths.walkable(list(grid.outlines.values()), openings, grid.walls, lines, origin, cell_m)
        self.compare = egress_paths.Comparison(scene, separation_m + 1e-9, min(cell_m, 0.25))
        stair_cells = [{c for z in s.zones for c in grid.zone_cells[z]} for s in stairs]
        stair_ways = [{e.way for e in s.exits} for s in stairs]

        def across(way) -> tuple:
            return tuple((way.at[0] - grid.xmin + way.dir[0] * s, way.at[1] - grid.ymin + way.dir[1] * s)
                         for s in (-way.width / 2, way.width / 2))

        self.fields, self.routes, self.inside, self._sources = [], [], [], []
        self._found: list[dict] = [{} for _ in stairs]
        self.on_grid: set = set()  # start cells whose route could only be taken from the grid
        for n, stair in enumerate(stairs):
            # A path to one stair does not go through another one.
            cells = set().union(*(c for i, c in enumerate(stair_cells) if i != n)) - stair_cells[n]
            shut = set().union(*(w for i, w in enumerate(stair_ways) if i != n)) - stair_ways[n]
            sources = [(c, None) for c in sorted(stair_cells[n])]
            sources += [(c, e.way) for e in stair.exits for c in sorted(e.way.line)]
            self._sources.append(sources)
            self.fields.append(_field(grid, sources, lambda node, cells=cells, shut=shut:
                                      node[0] in cells if node[1] is None else node[1] in shut))
            own = [grid.outlines[z] for z in stair.zones]
            others = [s for z, s in grid.outlines.items() if not any(z in s2.zones for s2 in stairs)]
            targets = [across(w) for w in sorted(stair_ways[n], key=lambda w: (w.at, w.dir, w.width))]
            targets += egress_paths.open_edges(own, others, lines) if own else []
            barriers = [(ring[i - 1], ring[i]) for m, other in enumerate(stairs) if m != n for z in other.zones
                        for ring in [grid.outlines[z][0], *grid.outlines[z][1]] for i in range(len(ring))]
            barriers += [across(w) for w in sorted(shut, key=lambda w: (w.at, w.dir, w.width))]
            space = scene.with_barriers(barriers) if barriers else scene
            self.routes.append(egress_paths.Routes(space, targets, TIE_CELLS * cell_m))
            self.inside.append(egress_paths.Area(own))

    def _grid_route(self, stair: int, start: tuple) -> egress_paths.Polyline:
        """The walking grid's own route, pulled straight where the line is free: for a start the geometry does not
        connect to the stair although the grid does."""
        field = self.fields[stair]
        node, cells = (start, None), [start]
        while field[node]:
            node = min((nxt for length, nxt in self.grid.steps(node) if field.get(nxt) == field[node] - _cost(length)),
                       key=_key)
            if node[0] != cells[-1]:
                cells.append(node[0])
        scene = self.routes[stair].scene
        points, i = [self.grid.middle(cells[0])], 0
        while i < len(cells) - 1:
            j = len(cells) - 1
            while j > i + 1 and not scene.sees(points[-1], self.grid.middle(cells[j])):
                j = i + max((j - i) * 3 // 4, 1)
            points.append(self.grid.middle(cells[j]))
            i = j
        return egress_paths.Polyline(points)

    def _from(self, stair: int, cell: tuple) -> list:
        found = self._found[stair]
        if cell not in found:
            routes, p = self.routes[stair], self.grid.middle(cell)
            if self.inside[stair].covered(*p):
                found[cell] = [egress_paths.Polyline([p])]
                return found[cell]
            if routes.scene.touches(p):  # a centre on a wall line: take one side of it
                p = (p[0] + 2e-4, p[1] + 1.3e-4)
            least, most = 0.0, math.inf
            for dx, dy in egress_paths.SIDES:  # a neighbour in sight bounds this length from both sides
                near = (cell[0] + dx, cell[1] + dy)
                if near in found and (near, stair) not in self.on_grid:  # a grid route bounds nothing
                    q = found[near][0].points[0]
                    if routes.scene.sees(p, q):
                        step = math.dist(p, q)
                        least = max(least, found[near][0].length - step)
                        most = min(most, found[near][0].length + step)
            lines = routes.from_point(p, least, most)
            if not lines:
                self.on_grid.add((cell, stair))
                lines = [self._grid_route(stair, cell)]
            found[cell] = lines
        return found[cell]

    def _metres(self, length: float) -> float:
        # One cell diagonal is added, as for the walking distance: the start points are a cell apart.
        return length + self.grid.cell_m * math.sqrt(2)

    def lengths(self, cell: tuple) -> list[tuple]:
        """(walking length in metres, stair) for every stair that can be reached from a cell, the nearest first."""
        return sorted((self._metres(self._from(n, cell)[0].length), n)
                      for n, d in enumerate(self.fields) if (cell, None) in d)

    def _rank(self, cell: tuple, u: int, v: int) -> tuple:
        """The repeated length of one pair of stairs from one cell, with what is needed to report it."""
        pair = None
        # Of routes about equally short, those that stay together longest count.
        for a in self._from(u, cell):
            for b in self._from(v, cell):
                sides = [self.compare.together(a, b), self.compare.together(b, a)]
                together = max(s["repeated"] for s in sides)
                if pair is None or together > pair[0] + 1e-9:
                    pair = (together, sides, a, b)
        together, sides, a, b = pair
        lengths = (self._metres(a.length), self._metres(b.length))
        repeated = min(self._metres(together), max(lengths))
        # A route that is away from the other for less than a cell in all, e.g. inside its own doorway, never leaves it.
        parted = [None if line.length - side["repeated"] <= self.grid.cell_m else side["separates_at"]
                  for line, side in zip((a, b), sides)]
        return (round(repeated, 6), round(max(lengths), 6), u, v), {
            "repeated": repeated, "pair": (u, v), "sides": sides, "parted": parted, "length": lengths}

    def value(self, cell: tuple, pairs: list, pick: Callable) -> dict:
        """The pair that pick (min: repeats least; max: of equally near pairs, repeats most) takes of pairs."""
        return pick((self._rank(cell, u, v) for u, v in pairs), key=lambda found: found[0])[1]

    def bound(self, cell: tuple, pairs: list, pick: Callable) -> float:
        """No less than the repeated length value() finds for the same pairs, and cheap."""
        return pick(max(min(self._metres(max(self.compare.at_most(a, b), self.compare.at_most(b, a))),
                            self._metres(max(a.length, b.length)))
                        for a in self._from(u, cell) for b in self._from(v, cell))
                    for u, v in pairs)

    def worst(self, cells: list, pairs: dict, pick: Callable) -> tuple[dict, tuple]:
        """The cell with the longest repeated length, the first one of equals. Only cells whose bound could still
        reach it are worked out with the walls in between."""
        best = best_cell = None
        for negative, c in sorted((-round(self.bound(c, pairs[c], pick), 6), c) for c in cells):
            if best is not None and -negative < round(best["repeated"], 6):
                break
            found = self.value(c, pairs[c], pick)
            if best is None or (round(found["repeated"], 6), best_cell) > (round(best["repeated"], 6), c):
                best, best_cell = found, c
        return best, best_cell


def _within(length: float, limit_m: float | None) -> bool:
    """Equal to the walking limit is within it (第 93 條: 不得超過)."""
    return limit_m is None or round(length, 6) <= round(limit_m, 6)


def _nearest_pairs(within: list) -> list:
    """The two nearest stairs; all such pairs if some are equally near."""
    two = [round(within[0][0], 6), round(within[1][0], 6)]
    return sorted(tuple(sorted((u, v))) for i, (a, u) in enumerate(within) for b, v in within[i + 1:]
                  if [round(a, 6), round(b, 6)] == two)


def _lacking(grid: Grid, stairs: list, over: list, unreached: list, limit_m: float | None) -> dict:
    """The points with only one stair: whether a second one is too far or has no path, with an example each."""
    out: dict = {}
    if over:  # (cell, nearest, second): the example is where the second stair is farthest
        cell, (near, u), (far, v) = max(over, key=lambda item: (item[2][0], [-x for x in item[0]]))
        out["second_over_limit"] = {
            "points": len(over), "at": grid.point(cell), "nearest_stair": stairs[u].name, "walking_m": round(near, 2),
            "second_stair": stairs[v].name, "second_walking_m": round(far, 2),
            "second_over_limit_by_m": round(far - limit_m, 2),
            "smallest_second_over_limit_by_m": round(min(item[2][0] for item in over) - limit_m, 2)}
    if unreached:
        cell, (near, u) = unreached[0]
        out["no_second_path"] = {"points": len(unreached), "at": grid.point(cell), "nearest_stair": stairs[u].name,
                                 "walking_m": round(near, 2)}
    return out


def _stranded(grid: Grid, stairs: list, over: list, unreached: list, limit_m: float | None) -> dict:
    """The points with no stair at all: all too far, or no path."""
    out: dict = {}
    if over:
        cell, (near, u) = max(over, key=lambda item: (item[1][0], [-x for x in item[0]]))
        out["all_over_limit"] = {"points": len(over), "at": grid.point(cell), "nearest_stair": stairs[u].name,
                                 "walking_m": round(near, 2), "over_limit_by_m": round(near - limit_m, 2)}
    if unreached:
        out["no_path"] = {"points": len(unreached), "at": grid.point(unreached[0])}
    return out


def _report(grid: Grid, stairs: list, found: dict, cell: tuple, limit: float | None) -> dict:
    u, v = found["pair"]
    parted = found["parted"]
    out = {"status": "computed", "stairs": [stairs[u].name, stairs[v].name],
           "path_lengths_m": [round(x, 2) for x in found["length"]],
           "max_repeated_m": round(found["repeated"], 2), "start_point": grid.point(cell),
           "separates_at": [None if c is None else grid.place(c) for c in parted],
           "rejoined_m": round(max(s["rejoined"] for s in found["sides"]), 2)}
    if not any(parted):
        out["status"] = "no_separate_route"
        out["reason"] = ("Neither path ever gets further than separation_m from the other: they count as repeated all "
                         "the way. This is not a second route.")
    if limit is not None and found["repeated"] > limit:
        out["over_limit_by_m"] = round(found["repeated"] - limit, 2)
    return out


def repeated_distances(grid: Grid, ways: list, stair_zones: dict[str, str], exits: list[Exit],
                       zones: list[str], same_zone: Callable, groups: list[dict] | None,
                       limit_m: float | None, repeat_limit_m: float | None,
                       separation_m: float | None) -> tuple[dict, dict[str, dict]]:
    """The story summary and one result per zone in zones."""
    stairs, unknown = group_stairs(grid, ways, stair_zones, exits, groups, same_zone)
    separation = SEPARATION_M if separation_m is None else separation_m
    if repeat_limit_m is not None:
        limit, basis = repeat_limit_m, "repeat_limit_m given by the user"
    elif limit_m is not None:
        limit, basis = limit_m / 2, "limit_m / 2 (建築技術規則建築設計施工編第 95 條第 2 項)"
    else:
        limit, basis = None, None
    listed = [{"name": s.name, "identity": s.identity, "zones": [stair_zones[z] for z in s.zones],
               "doors": sorted(e.element_id or e.ref for e in s.exits if e.kind == "door"),
               "passages": [e.ref for e in s.exits if e.kind == "passage"]} for s in stairs]
    not_told = [{"kind": e.kind, "door": e.ref, "id": e.element_id} if e.kind == "door" else
                {"kind": e.kind, "passage": e.ref}
                for e in sorted(unknown, key=lambda e: (e.kind, e.element_id, str(e.ref)))]
    ambiguous = bool(unknown) or any(s.identity == "linked_stair_zones" for s in stairs)
    solver = _Solver(grid, ways, stairs, separation) if stairs else None
    reasons = {
        "undetermined": ("Cannot tell whether the designated exits and connected stair zones are one stair or two "
                         "(exits_not_identified_as_stair, linked_stair_zones). Ask the user which belong to the same "
                         "stair and pass stair_groups."),
        "one_stair": ("Nowhere here are there two stairs to compare: at most one (within limit_m of walking, if "
                      "given). There is no repeated length. This is not a pass."),
        "no_stair": "No stair can be reached (within limit_m of walking, if given). This is not a pass.",
    }
    status = "computed" if len(stairs) >= 2 else "undetermined" if ambiguous else \
        "one_stair" if stairs else "no_stair"
    unknown_field = _field(grid, [(c, e.way) for e in unknown for c in sorted(e.way.line)], lambda node: False)

    rows: dict[str, dict] = {}
    for z in zones:
        cells = sorted(grid.zone_cells[z])
        within: dict = {}
        one_over, one_unreached, none_over, none_unreached = [], [], [], []
        for c in cells:
            found = solver.lengths(c) if solver else []
            near = [item for item in found if _within(item[0], limit_m)]
            if len(near) >= 2:
                within[c] = near
            elif near and len(found) > 1:
                one_over.append((c, near[0], found[1]))
            elif near:
                one_unreached.append((c, near[0]))
            elif found:
                none_over.append((c, found[0]))
            else:
                none_unreached.append(c)
        one, none = len(one_over) + len(one_unreached), len(none_over) + len(none_unreached)
        row: dict = {"status": "computed", "sample_points": len(cells), "points_with_two_stairs": len(within),
                     "points_with_one_stair": one, "points_with_no_stair": none}
        if one:
            row["one_stair_points"] = _lacking(grid, stairs, one_over, one_unreached, limit_m)
        if none:
            row["no_stair_points"] = _stranded(grid, stairs, none_over, none_unreached, limit_m)
        if solver:
            fallen = sum(any((c, n) in solver.on_grid for n in range(len(stairs))) for c in cells)
            if fallen:  # say so: these lengths are not from the drawn geometry
                row["points_on_grid_route"] = fallen
        if not cells:
            row["status"], row["reason"] = "undetermined", "The zone is smaller than one cell."
        elif not within:
            reached = one or none_over
            lacking = [c for c in cells if (c, None) in unknown_field]
            kind = "undetermined" if lacking or (ambiguous and len(stairs) < 2 and reached) else \
                "one_stair" if one else "no_stair"
            row["status"], row["reason"] = kind, reasons[kind]
        else:
            # Two readings, side by side; which one applies is for the architect.
            every = {c: sorted(tuple(sorted((u, v))) for i, (_, u) in enumerate(near) for _, v in near[i + 1:])
                     for c, near in within.items()}
            least, least_cell = solver.worst(list(within), every, min)
            row["least_repeated_pair"] = _report(grid, stairs, least, least_cell, limit)
            same = {"same_as_least_repeated_pair": True}
            if all(len(near) == 2 for near in within.values()):
                row["nearest_pair"] = same
            else:
                nearest, nearest_cell = solver.worst(
                    list(within), {c: _nearest_pairs(near) for c, near in within.items()}, max)
                report = _report(grid, stairs, nearest, nearest_cell, limit)
                row["nearest_pair"] = same if report == row["least_repeated_pair"] else report
            if len(within) < len(cells):
                row["status"] = "incomplete"
                row["reason"] = (f"Of {len(cells)} sample points, {one} have only one stair and {none} none (within "
                                 "limit_m of walking, if given), so the repeated lengths cover the other "
                                 f"{len(within)} points only. This is not a pass for the zone.")
            else:
                row["status"] = row["least_repeated_pair"]["status"]
        rows[z] = row
    summary = {"status": status, "separation_m": separation,
               "separation_basis": ("專案預設值，條文沒有規定 (project default; the code states no figure)"
                                    if separation_m is None else
                                    "使用者指定，條文沒有規定 (given by the user; the code states no figure)"),
               "limit_m": limit, "limit_basis": basis,
               "walking_limit_check": (
                   "沒有給上限，未檢查第二座是否在距離內 (no limit_m: every reachable stair is paired)"
                   if limit_m is None else
                   f"只有步行距離在 {limit_m:g} m 以內（含等於）的樓梯才列入兩座 (limit_m, compared with the straightened "
                   "walking length in path_lengths_m)"),
               "stairs": listed, "exits_not_identified_as_stair": not_told,
               "note": ("Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項); whether "
                        "that paragraph applies to this building is for the architect. From each start cell the "
                        "shortest routes to two stairs are straight where the line is free and turn only at the drawn wall "
                        "ends, zone corners and door edges (the grid places the start points; points_on_grid_route, "
                        "if present, counts starts whose route had to be taken from the grid); "
                        "what lies within separation_m of the other route with no wall between counts as repeated, "
                        "also after they have parted; grid_allowance_m is added, also to path_lengths_m, which can "
                        "therefore differ from max_walking_m (grid). Where routes of about equal length exist, the "
                        "longer repeated length is taken. least_repeated_pair takes for each point the two stairs "
                        "that repeat least, nearest_pair the two nearest; neither is chosen for you. Check: two "
                        "routes further apart than separation_m count as separate even in one corridor or room, so "
                        "the figure can be far shorter than the shared space. Example: a 6 m wide, 20 m long corridor "
                        "with two stair doors about 5 m apart in its end wall gives " + WIDE_EXAMPLE + " A route to "
                        "one stair does not go through another. separation_m is this tool's approximation, not a "
                        "figure from the code. Review data only, never a verdict.")}
    # "computed" means some zone got a length; two recognised stairs that no zone can both use are not that.
    if status == "computed" and rows and not any(r["points_with_two_stairs"] for r in rows.values()):
        kinds = {r["status"] for r in rows.values()}
        status = summary["status"] = next(k for k in ("undetermined", "one_stair", "no_stair") if k in kinds)
    if status != "computed":
        summary["reason"] = reasons[status]
    elif unknown:
        summary["warning"] = ("exits_not_identified_as_stair are not counted as a second stair; give stair_groups if "
                              "they are stairs, otherwise the repeated length may be too long.")
    return summary, rows
