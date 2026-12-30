"""Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項), for check_walking_distance.
Method, choices and limits: domain/walking-distance-archicad.md.

From every start cell the shortest grid paths to two different stairs are compared. Repeated is the longest stretch
that shortest paths to both can share, plus, after they part, whatever still lies within separation_m of the other
path without a wall in between. Where there is a choice the longer repeated length is taken."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Callable

from archicad_study_mcp.archicad import common as ac

STRAIGHT, DIAGONAL, SWITCH = 1_000_000, 1_414_214, 1  # integer step costs, so that equal lengths compare equal
CHUNK = 8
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

    def point(self, cell: tuple) -> dict:
        return {"x": round(self.xmin + (cell[0] + 0.5) * self.cell_m, 2),
                "y": round(self.ymin + (cell[1] + 0.5) * self.cell_m, 2)}

    def passable(self, a: tuple, b: tuple) -> bool:
        if a in self.owner and b in self.owner and (a, b) not in self.blocked:
            return True
        return any(b in way.cells for way in self.at_cell.get(a, ()))

    def clear(self, a: tuple, b: tuple) -> bool:
        """Whether the straight line between two cells crosses no wall."""
        a, b = min(a, b), max(a, b)
        n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        here = a
        for i in range(1, n + 1):
            there = (math.floor(a[0] + (b[0] - a[0]) * i / n + 0.5), math.floor(a[1] + (b[1] - a[1]) * i / n + 0.5))
            if not self.passable(here, there):
                return False
            here = there
        return True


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


class _Pair:
    """The comparison of the paths to two stairs."""

    def __init__(self, solver: "_Solver", u: int, v: int):
        self.s, self.u, self.v = solver, u, v
        du, dv = solver.fields[u], solver.fields[v]
        # trunk: the longest stretch from a node that a shortest path to u and one to v can walk together.
        self.trunk: dict = {}
        self.split: dict = {}
        self.after: dict = {}
        self.chosen: tuple = ({}, {})
        for node in sorted((n for n in du if n in dv), key=du.__getitem__):
            common = solver.successors(v, node)
            shared = [(cost + self.trunk[nxt], nxt) for nxt, cost in solver.successors(u, node).items() if nxt in common]
            if shared:
                length, nxt = min(shared, key=lambda s: (-s[0], _key(s[1])))
                self.trunk[node], self.split[node] = length, self.split[nxt]
            else:
                self.trunk[node], self.split[node] = 0, node

    def _path(self, node: tuple, side: int) -> tuple[list, list]:
        """The shortest path to one stair (side 0 is u, 1 is v) that keeps as close as it can to the other one."""
        mine, other = (self.u, self.v) if side == 0 else (self.v, self.u)
        d, d_other, chosen = self.s.fields[mine], self.s.fields[other], self.chosen[side]
        cells, lengths = [node[0]], []
        while d[node]:
            step = chosen.get(node)
            if step is None:
                options = self.s.successors(mine, node)
                nxt = min(options, key=lambda n: (d_other.get(n, math.inf), _key(n)))
                step = chosen[node] = (nxt, options[nxt] / STRAIGHT)
            node = step[0]
            lengths.append(step[1])
            cells.append(node[0])
        return cells, lengths

    def _near(self, cells: list, other: list) -> list[bool]:
        """For each cell of a path whether the other path passes within separation_m with no wall in between."""
        grid, reach = self.s.grid, self.s.reach
        limit = reach ** 2
        chunks = []
        for i in range(0, len(other), CHUNK):
            part = other[i:i + CHUNK]
            cx, cy = sum(c[0] for c in part) / len(part), sum(c[1] for c in part) / len(part)
            chunks.append((cx, cy, max(math.hypot(c[0] - cx, c[1] - cy) for c in part), i, part))

        def close(c: tuple, v: tuple) -> bool:
            return (c[0] - v[0]) ** 2 + (c[1] - v[1]) ** 2 <= limit and grid.clear(c, v)

        flags = [False] * len(cells)
        i = last = 0
        while i < len(cells):
            c = cells[i]
            # The paths mostly run side by side: try next to the last match first.
            hit = next((k for k in range(max(last - 1, 0), min(last + 3, len(other))) if close(c, other[k])), None)
            gap = math.inf  # no cell of the other path is nearer than this
            if hit is None:
                for cx, cy, radius, first, part in chunks:
                    nearest = math.hypot(c[0] - cx, c[1] - cy) - radius
                    gap = min(gap, nearest)
                    if nearest <= reach:
                        hit = next((first + k for k, v in enumerate(part) if close(c, v)), None)
                        if hit is not None:
                            break
            if hit is not None:
                flags[i], last = True, hit
                i += 1
            else:
                # A step is at most a diagonal, so the cells that cannot have come near yet are skipped.
                i += 1 + max(int((gap - reach - 1e-6) / math.sqrt(2)), 0)
        return flags

    def parted(self, node: tuple) -> dict:
        """What follows the split at a node: the length that still counts as repeated and where the paths separate."""
        if node in self.after:
            return self.after[node]
        sides = []
        paths = [self._path(node, 0), self._path(node, 1)]
        for (cells, lengths), (other, _) in (paths, paths[::-1]):
            near = self._near(cells, other)
            counted = [near[i] or near[i + 1] for i in range(len(lengths))]
            first = next((i for i, hit in enumerate(counted) if not hit), None)
            sides.append({"repeated": sum(length for length, hit in zip(lengths, counted) if hit),
                          "length": sum(lengths),
                          "separates_at": None if first is None else cells[first],
                          "rejoined": 0 if first is None else
                          sum(length for length, hit in zip(lengths[first:], counted[first:]) if hit)})
        shorter = min(sides, key=lambda s: (s["length"], s["separates_at"] is not None))
        self.after[node] = {"repeated": max(s["repeated"] for s in sides),
                            "rejoined": max(s["rejoined"] for s in sides),
                            "separates": shorter["separates_at"] is not None, "shorter": shorter["length"],
                            "separates_at": [s["separates_at"] for s in sides]}
        return self.after[node]


class _Solver:
    def __init__(self, grid: Grid, stairs: list[Stair], separation_m: float):
        self.grid, self.stairs = grid, stairs
        self.reach = separation_m / grid.cell_m + 1e-9
        self._successors: list[dict] = [{} for _ in stairs]
        self._pairs: dict = {}
        stair_cells = [{c for z in s.zones for c in grid.zone_cells[z]} for s in stairs]
        stair_ways = [{e.way for e in s.exits} for s in stairs]
        self.fields = []
        for n, stair in enumerate(stairs):
            # A path to one stair does not go through another one.
            cells = set().union(*(c for i, c in enumerate(stair_cells) if i != n)) - stair_cells[n]
            ways = set().union(*(w for i, w in enumerate(stair_ways) if i != n)) - stair_ways[n]
            sources = [(c, None) for c in sorted(stair_cells[n])]
            sources += [(c, e.way) for e in stair.exits for c in sorted(e.way.line)]
            self.fields.append(_field(grid, sources, lambda node, cells=cells, ways=ways:
                                      node[0] in cells if node[1] is None else node[1] in ways))

    def successors(self, stair: int, node: tuple) -> dict:
        """The next nodes on a shortest path from a node to a stair, with the cost of the step."""
        known = self._successors[stair]
        if node not in known:
            d = self.fields[stair]
            known[node] = {nxt: _cost(length) for length, nxt in self.grid.steps(node)
                           if d.get(nxt) == d[node] - _cost(length)}
        return known[node]

    def cell(self, cell: tuple, limit_m: float | None) -> dict | None:
        """The pair of stairs with the shortest repeated length from one cell; None if fewer than two can be reached."""
        node = (cell, None)
        allowance = self.grid.cell_m * math.sqrt(2)  # as for the walking distance, so that rounding never under-reports
        length = {n: d[node] / STRAIGHT * self.grid.cell_m + allowance
                  for n, d in enumerate(self.fields) if node in d}
        if len(length) < 2:
            return None
        within = [n for n in length if limit_m is None or length[n] <= limit_m]
        choice = sorted(within if len(within) >= 2 else length)
        best = None
        for i, u in enumerate(choice):
            for v in choice[i + 1:]:
                pair = self._pairs.get((u, v)) or self._pairs.setdefault((u, v), _Pair(self, u, v))
                after = pair.parted(pair.split[node])
                repeated = (pair.trunk[node] / STRAIGHT + after["repeated"]) * self.grid.cell_m + allowance
                repeated = min(repeated, max(length[u], length[v]))
                rank = (round(repeated, 6), round(max(length[u], length[v]), 6), u, v)
                if best is None or rank < best["rank"]:
                    # A way no longer than separation_m from the start cannot be seen to part; it is not called one.
                    separates = after["separates"] or \
                        pair.trunk[node] / STRAIGHT + after["shorter"] <= self.reach
                    best = {"rank": rank, "repeated": repeated, "pair": (u, v), "after": after,
                            "length": (length[u], length[v]), "separates": separates}
        return best


def repeated_distances(grid: Grid, ways: list, stair_zones: dict[str, str], exits: list[Exit],
                       zones: list[str], same_zone: Callable, groups: list[dict] | None,
                       limit_m: float | None, repeat_limit_m: float | None,
                       separation_m: float) -> tuple[dict, dict[str, dict]]:
    """The story summary and one result per zone in zones."""
    stairs, unknown = group_stairs(grid, ways, stair_zones, exits, groups, same_zone)
    if repeat_limit_m is not None:
        limit, basis = repeat_limit_m, "repeat_limit_m given by the user"
    elif limit_m is not None:
        limit, basis = limit_m / 2, "limit_m / 2 (建築技術規則建築設計施工編第 95 條第 2 項)"
    else:
        limit, basis = None, None
    listed = [{"name": s.name, "identity": s.identity, "zones": [stair_zones[z] for z in s.zones],
               "doors": [e.element_id or e.ref for e in s.exits if e.kind == "door"],
               "passages": [e.ref for e in s.exits if e.kind == "passage"]} for s in stairs]
    not_told = [{"kind": e.kind, "door": e.ref, "id": e.element_id} if e.kind == "door" else
                {"kind": e.kind, "passage": e.ref} for e in unknown]
    ambiguous = bool(unknown) or any(s.identity == "linked_stair_zones" for s in stairs)
    solver = _Solver(grid, stairs, separation_m) if stairs else None
    reasons = {
        "undetermined": ("Cannot tell whether the designated exits and connected stair zones are one stair or two "
                         "(exits_not_identified_as_stair, linked_stair_zones). Ask the user which belong to the same "
                         "stair and pass stair_groups."),
        "one_stair": "Only one stair can be reached, so there is no second path to compare. This is not a pass.",
        "no_stair": "No stair can be reached. This is not a pass.",
    }
    status = "computed" if len(stairs) >= 2 else "undetermined" if ambiguous else \
        "one_stair" if stairs else "no_stair"
    unknown_field = _field(grid, [(c, e.way) for e in unknown for c in sorted(e.way.line)], lambda node: False)

    rows: dict[str, dict] = {}
    for z in zones:
        cells = sorted(grid.zone_cells[z])
        worst = worst_cell = None
        missing: list = []
        for c in cells:
            found = solver.cell(c, limit_m) if len(stairs) >= 2 else None
            if found is None:
                missing.append(c)
            elif worst is None or found["repeated"] > worst["repeated"]:
                worst, worst_cell = found, c
        row: dict = {}
        if worst is None:
            reached = [sum((c, None) in d for d in (solver.fields if solver else [])) for c in cells]
            if not cells:
                row["status"], row["reason"] = "undetermined", "The zone is smaller than one cell."
            else:
                if len(stairs) >= 2:
                    kind = "undetermined" if any((c, None) in unknown_field for c in cells) else \
                        "one_stair" if any(reached) else "no_stair"
                else:
                    kind = status if any(reached) or any((c, None) in unknown_field for c in cells) else "no_stair"
                row["status"], row["reason"] = kind, reasons[kind]
        else:
            u, v = worst["pair"]
            after = worst["after"]
            row = {"status": "computed", "max_repeated_m": round(worst["repeated"], 2),
                   "start_point": grid.point(worst_cell), "stairs": [stairs[u].name, stairs[v].name],
                   "path_lengths_m": [round(x, 2) for x in worst["length"]],
                   "separates_at": [None if c is None else grid.point(c) for c in after["separates_at"]],
                   "rejoined_m": round(after["rejoined"] * grid.cell_m, 2)}
            if not worst["separates"]:
                row["status"] = "no_separate_route"
                row["reason"] = ("The two paths never get further apart than separation_m: the whole way to the nearer "
                                 "of these stairs counts as repeated. This is not a second route.")
            if limit is not None and worst["repeated"] > limit:
                row["over_limit_by_m"] = round(worst["repeated"] - limit, 2)
            if limit_m is not None and max(worst["length"]) > limit_m:
                row["longer_path_over_walking_limit_by_m"] = round(max(worst["length"]) - limit_m, 2)
            if missing:
                row["status"] = "incomplete"
                row["reason"] = ("Some places in this zone cannot reach two stairs, so max_repeated_m covers the "
                                 "other places only. This is not a pass.")
                row["cells_without_two_stairs"] = len(missing)
                row["point_without_two_stairs"] = grid.point(missing[0])
        rows[z] = row
    summary = {"status": status, "separation_m": separation_m, "limit_m": limit, "limit_basis": basis,
               "stairs": listed, "exits_not_identified_as_stair": not_told,
               "note": ("Repeated walking distance to two stairs (建築技術規則建築設計施工編第 95 條第 2 項); whether "
                        "that paragraph applies to this building is for the architect. From each start cell: the "
                        "longest stretch shortest paths to two stairs can share, plus what stays within separation_m "
                        "of the other path without a wall between, also after they part; grid_allowance_m is added. A "
                        "path to one stair does not go through another. With three or more stairs, the pair with the "
                        "shortest repeated length is taken for each start cell, among the stairs within limit_m of "
                        "walking when at least two are (path_lengths_m and stairs say which). separation_m is this "
                        "tool's approximation, not a figure from the code. Review data only, never a verdict.")}
    if status != "computed":
        summary["reason"] = reasons[status]
    elif unknown:
        summary["warning"] = ("exits_not_identified_as_stair are not counted as a second stair; give stair_groups if "
                              "they are stairs, otherwise the repeated length may be too long.")
    return summary, rows
