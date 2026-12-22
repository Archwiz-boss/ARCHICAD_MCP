"""Walking distance review data (batch 3e). Method: domain/walking-distance-archicad.md.

An approximate grid path: walkable cells are inside zone polygons (holes excluded), zones connect only through doors,
distances follow 8-neighbour moves. Evidence for review with a pending status, never a verdict."""

from __future__ import annotations

import heapq
import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.review import STATUS
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _relations, _sides

STAIR_KEYWORDS = ["樓梯", "梯間", "安全梯", "特別安全梯", "stair"]
MAX_CELLS = 400_000
SILL_MAX_M = 0.05
HEAD_MIN_M = 1.8
OVERLAP_MIN_M2 = 0.25


def _distance(p: dict, b: dict, e: dict) -> float:
    dx, dy = e["x"] - b["x"], e["y"] - b["y"]
    t = max(0.0, min(1.0, ((p["x"] - b["x"]) * dx + (p["y"] - b["y"]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(p["x"] - b["x"] - t * dx, p["y"] - b["y"] - t * dy)


def _floor_windows(gw, port, idx: int, zones: set[str]) -> dict[str, list[dict]]:
    """Windows that start at floor level and are high enough to walk through, per zone on either side. A shop front is
    often modelled as a window; whether it is a way out is for the architect to say, so they are only listed."""
    if not zones:
        return {}
    guids, rows, _ = _on_story(gw, port, "Window", idx, ["type", "id", "floorIndex", "details"])
    tall = [g for g in guids if isinstance((d := rows[g].get("details") or {}).get("sillHeight"), (int, float))
            and d["sillHeight"] <= SILL_MAX_M and float(d.get("height") or 0.0) >= HEAD_MIN_M]
    owners = list({(rows[g]["details"].get("ownerElementId") or {}).get("guid") for g in tall} - {None})
    walls = dict(zip(owners, ac.details_of(gw, port, owners, ["details"]))) if owners else {}
    out: dict[str, list[dict]] = {}
    for g, rel in _relations(gw, port, tall, "openingRelations").items():
        d = rows[g]["details"]
        item = {"window": g, "id": rows[g].get("id"), "width_m": d.get("width"), "height_m": d.get("height")}
        w = (walls.get((d.get("ownerElementId") or {}).get("guid")) or {}).get("details") or {}
        b, e, c = w.get("begCoordinate"), w.get("endCoordinate"), d.get("centerOffset")
        if b and e and isinstance(c, (int, float)) and abs(w.get("arcAngle") or 0.0) <= 1e-9:
            ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
            item |= {"x": round(b["x"] + (e["x"] - b["x"]) / ln * c, 3),
                     "y": round(b["y"] + (e["y"] - b["y"]) / ln * c, 3)}
        for z in set(_sides(rel)) & zones:
            out.setdefault(z, []).append(item)
    return out


def _straight_walls(gw, port, idx: int) -> list[tuple[dict, dict, float]]:
    walls, rows, _ = _on_story(gw, port, "Wall", idx, ["type", "floorIndex", "details"])
    segs = []
    for w in walls:
        d = rows[w].get("details") or {}
        b, e = d.get("begCoordinate"), d.get("endCoordinate")
        if b and e and d.get("geometryType") in (None, "Straight", "Trapezoid") and \
                abs(d.get("arcAngle") or 0.0) <= 1e-9:
            segs.append((b, e, float(d.get("begThickness") or 0.3)))
    return segs


class _Way:
    """A door or a given passage: a strip of cells through one wall. A path enters and leaves the strip only from the
    zones it connects, so it cannot step out of one door and into the next one along the outside of the building."""

    def __init__(self, cells: set, line: set, at: tuple, direction: tuple, width: float, zones: set):
        self.cells, self.line, self.at, self.dir, self.width, self.zones = cells, line, at, direction, width, zones
        self.exit = False
        self.facing: list = []

    def faces(self, other: "_Way") -> bool:
        """Whether two ways lie behind each other in parallel walls, as in a wall modelled in two layers."""
        (ux, uy), (vx, vy) = self.dir, other.dir
        dx, dy = other.at[0] - self.at[0], other.at[1] - self.at[1]
        shared = (self.width + other.width) / 2 - abs(dx * ux + dy * uy)
        return abs(ux * vy - uy * vx) < 0.2 and abs(dx * uy - dy * ux) > 0.02 and shared > 0.3


def _wall_crossings(segs: list, cell_m: float, xmin: float, ymin: float, walk: set) -> set:
    """Moves between neighbouring cells that cross the reference line of a wall. Doors and passages are handled by _Way."""
    def into_neighbour(p: dict, own: int) -> float:
        """A wall that stops at the face of another one is continued through that wall's thickness, so that a path
        cannot slip past its end inside the other wall."""
        return max((t for i, (b, e, t) in enumerate(segs) if i != own and _distance(p, b, e) <= t + 0.05), default=0.0)

    blocked = set()
    for n, (b, e, _) in enumerate(segs):
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        at_b, at_e = into_neighbour(b, n), into_neighbour(e, n)
        b = {"x": b["x"] - ux * at_b, "y": b["y"] - uy * at_b}
        e = {"x": e["x"] + ux * at_e, "y": e["y"] + uy * at_e}
        ax, ay, bx, by = ((b["x"] - xmin) / cell_m, (b["y"] - ymin) / cell_m,
                          (e["x"] - xmin) / cell_m, (e["y"] - ymin) / cell_m)
        steps = max(1, math.ceil(math.hypot(bx - ax, by - ay) * 2))
        near = {(int(ax + (bx - ax) * k / steps) + i, int(ay + (by - ay) * k / steps) + j)
                for k in range(steps + 1) for i in (-1, 0, 1) for j in (-1, 0, 1)} & walk

        def side(c):
            v = (bx - ax) * (c[1] + 0.5 - ay) - (by - ay) * (c[0] + 0.5 - ax)
            return v > 0

        for c in near:
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    n = (c[0] + i, c[1] + j)
                    if n not in walk or side(c) == side(n):
                        continue
                    # Both cell centres project onto the wall, not beyond its ends.
                    ll = (bx - ax) ** 2 + (by - ay) ** 2 or 1.0
                    mid = ((c[0] + n[0] + 1) / 2, (c[1] + n[1] + 1) / 2)
                    if 0.0 <= ((mid[0] - ax) * (bx - ax) + (mid[1] - ay) * (by - ay)) / ll <= 1.0:
                        blocked.add((c, n))
                        blocked.add((n, c))
    return blocked


def check_walking_distance_impl(gw: ArchicadGateway, port: int, story: str | int, cell_m: float = 0.25,
                                limit_m: float | None = None, stair_zone_keywords: list[str] | None = None,
                                exit_door_keywords: list[str] | None = None,
                                exclude_zone_keywords: list[str] | None = None,
                                passages: list[dict] | None = None) -> dict:
    if cell_m < 0.1:
        raise ac.ArchicadDataError("cell_m must be at least 0.1 m.")
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    zones, zrows, zbad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    zinfo = {}
    for z in zones:
        d = zrows[z].get("details") or {}
        if len(d.get("polygonOutline") or []) >= 3:
            zinfo[z] = {"label": f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(),
                        "outline": d["polygonOutline"], "holes": [h.get("polygonOutline") or [] for h in d.get("holes") or []]}
    stairs = {z for z, i in zinfo.items() if keyword_hit(i["label"], stair_zone_keywords or STAIR_KEYWORDS)}
    pts = [p for i in zinfo.values() for p in i["outline"]]
    if not pts:
        raise ac.ArchicadDataError("No zone polygons on this story.")
    xmin, ymin = min(p["x"] for p in pts) - 1, min(p["y"] for p in pts) - 1
    nx = int((max(p["x"] for p in pts) + 1 - xmin) / cell_m) + 1
    ny = int((max(p["y"] for p in pts) + 1 - ymin) / cell_m) + 1
    if nx * ny > MAX_CELLS:
        raise ac.ArchicadDataError(f"Grid of {nx * ny} cells is too large; use a larger cell_m.")
    owner: dict[tuple[int, int], str] = {}  # one zone per cell, for walking
    zone_cells: dict[str, list[tuple[int, int]]] = {z: [] for z in zinfo}  # every zone keeps all its cells
    shared: dict[tuple[str, str], int] = {}
    cell_zones: dict[tuple[int, int], list[str]] = {}
    for z, i in zinfo.items():
        xs = [p["x"] for p in i["outline"]]
        ys = [p["y"] for p in i["outline"]]
        for gx in range(int((min(xs) - xmin) / cell_m), int((max(xs) - xmin) / cell_m) + 1):
            for gy in range(int((min(ys) - ymin) / cell_m), int((max(ys) - ymin) / cell_m) + 1):
                cx, cy = xmin + (gx + 0.5) * cell_m, ymin + (gy + 0.5) * cell_m
                if geo.point_in_ring(cx, cy, i["outline"]) and not any(geo.point_in_ring(cx, cy, h) for h in i["holes"]):
                    owner.setdefault((gx, gy), z)
                    zone_cells[z].append((gx, gy))
                    for other in cell_zones.setdefault((gx, gy), []):
                        shared[(other, z)] = shared.get((other, z), 0) + 1
                    cell_zones[(gx, gy)].append(z)
    # doors: bridge cells across the owner wall at the door centre
    doors, door_rows, dbad = _on_story(gw, port, "Door", idx, ["type", "id", "floorIndex", "details"])
    rels = _relations(gw, port, doors, "openingRelations")
    wall_guids = list({(door_rows[d].get("details") or {}).get("ownerElementId", {}).get("guid") for d in doors} - {None})
    walls = dict(zip(wall_guids, ac.details_of(gw, port, wall_guids, ["details"]))) if wall_guids else {}
    def cell(x: float, y: float) -> tuple[int, int]:
        return int((x - xmin) / cell_m), int((y - ymin) / cell_m)

    def span(b: dict, e: dict, offset: float, width: float, thickness: float,
             zones: list[str]) -> _Way:
        """The way through a wall at this place, between the given zones and those in
        front of it on either side."""
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        px, py = b["x"] + ux * offset, b["y"] + uy * offset
        reach = thickness + 2 * cell_m
        half = max(width / 2 - cell_m / 2, 0.0)
        steps = max(1, int(reach * 2 / (cell_m / 2)))
        across = max(1, math.ceil(half * 2 / (cell_m / 2)))
        along = [half * (2 * k / across - 1) for k in range(across + 1)]
        cells = {cell(px - uy * tn + ux * s, py + ux * tn + uy * s) for s in along
                 for tn in (reach * (2 * k / steps - 1) for k in range(steps + 1))}
        line = {cell(px + ux * s, py + uy * s) for s in along}
        # Zones in front of the opening on either side of the wall: cells whose centre lies within its width and next to
        # the wall. Archicad names one zone per side, but a door can open onto two, and zones can cover each other.
        front: dict[tuple[int, bool], tuple[float, tuple[int, int]]] = {}
        for c0 in cells:
            dx, dy = xmin + (c0[0] + 0.5) * cell_m - px, ymin + (c0[1] + 0.5) * cell_m - py
            s, tn = dx * ux + dy * uy, dy * ux - dx * uy
            if c0 in owner and abs(s) < width / 2 and abs(tn) <= thickness + cell_m:
                key = (math.floor(s / cell_m), tn > 0)
                front[key] = min(front.get(key, (math.inf, c0)), (abs(tn), c0))
        return _Way(cells | line, line, (px, py), (ux, uy), width,
                    set(zones) | {z for _, c0 in front.values() for z in cell_zones[c0]})

    ways: list[_Way] = []
    door_report = []
    for dgid in doors:
        dd = door_rows[dgid].get("details") or {}
        w = walls.get((dd.get("ownerElementId") or {}).get("guid"), {}).get("details") or {}
        b, e = w.get("begCoordinate"), w.get("endCoordinate")
        c = dd.get("centerOffset")
        if not b or not e or not isinstance(c, (int, float)):
            continue
        rel = rels.get(dgid) or {}
        sides = [x for x in ((rel.get("fromRoom") or {}).get("guid"), (rel.get("toRoom") or {}).get("guid")) if x]
        is_exit = (len(sides) == 1) or any(s in stairs for s in sides) or \
            (exit_door_keywords and keyword_hit((dd.get("libPart") or {}).get("name"), exit_door_keywords))
        # The way out ends on the door line itself, never in front of it: the cells before the door count as distance.
        way = span(b, e, c, float(dd.get("width") or 0.8), float(w.get("begThickness") or 0.3), sides)
        way.exit = bool(is_exit)
        ways.append(way)
        door_report.append({"door": dgid, "exit": bool(is_exit),
                            "zones": sorted(zinfo[z]["label"] for z in way.zones if z in zinfo)})
    segs = _straight_walls(gw, port, idx)
    passage_report = []
    for n, p in enumerate(passages or []):
        x, y, width = (p.get(k) for k in ("x", "y", "width_m"))
        if not all(isinstance(v, (int, float)) for v in (x, y, width)) or width <= 0:
            raise ac.ArchicadDataError("Each passage needs x, y and a positive width_m in metres.")
        near = min(segs, key=lambda w: _distance(p, w[0], w[1]) - w[2], default=None)
        if near is None or _distance(p, near[0], near[1]) > near[2] + 0.3:
            raise ac.ArchicadDataError(f"No straight wall at passage ({x}, {y}). Give a point on the wall that people "
                                       "walk through, in project metres.")
        b, e, thickness = near
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        way = span(b, e, (x - b["x"]) * ux + (y - b["y"]) * uy, width, thickness, [])
        way.exit = bool(p.get("exit"))
        ways.append(way)
        passage_report.append({"x": x, "y": y, "width_m": width, "exit": way.exit, "assumed": True,
                               "zones": sorted(zinfo[z]["label"] for z in way.zones)})
    ignored = _on_story(gw, port, "Opening", idx, ["type", "floorIndex"])[0]
    connected = {z for way in ways for z in way.zones}  # zones that a door or a given passage reaches
    walk = set(owner).union(*(way.cells for way in ways))
    blocked = _wall_crossings(segs, cell_m, xmin, ymin, set(owner))
    at_cell: dict[tuple[int, int], list[_Way]] = {}
    for way in ways:
        way.facing = [o for o in ways if o is not way and way.faces(o)]
        for c0 in way.cells:
            at_cell.setdefault(c0, []).append(way)
    # A place on a path is a cell plus the way it is in; None means inside a zone. Stair zones are destinations.
    start = [(c, None) for z in stairs for c in zone_cells[z]] + [(c, way) for way in ways if way.exit for c in way.line]
    if not start:
        raise ac.ArchicadDataError("No exits found: name stair zones (stair_zone_keywords) or exit doors.")
    best: dict[tuple, float] = {n: 0.0 for n in start}
    heap = [(0.0, i, n) for i, n in enumerate(start)]  # i keeps the heap from comparing ways
    count = len(heap)
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0)] + [(a, b, math.sqrt(2)) for a in (1, -1) for b in (1, -1)]
    while heap:
        dcur, _, node = heapq.heappop(heap)
        if dcur > best.get(node, math.inf):
            continue
        (x, y), way = node
        steps = []
        if way is None:
            steps += [(0.0, ((x, y), o)) for o in at_cell.get((x, y), ()) if owner[(x, y)] in o.zones]
        else:
            if owner.get((x, y)) in way.zones:
                steps.append((0.0, ((x, y), None)))
            steps += [(0.0, ((x, y), o)) for o in way.facing if (x, y) in o.cells]
        for ax, ay, w in moves:
            nb = (x + ax, y + ay)
            if nb not in (owner if way is None else way.cells):
                continue
            if ax and ay and ((x + ax, y) not in walk or (x, y + ay) not in walk):
                continue  # no corner cutting through walls
            if way is None and ((x, y), nb) in blocked:
                continue  # zones that touch along a wall are still connected only through its doors
            steps.append((w * cell_m, (nb, way)))
        for length, nxt in steps:
            if dcur + length < best.get(nxt, math.inf):
                best[nxt] = dcur + length
                count += 1
                heapq.heappush(heap, (dcur + length, count, nxt))
    dist = {c: v for (c, way), v in best.items() if way is None}
    # Distances run between cell centres; add the two half cells at the ends so that rounding never under-reports.
    allowance = cell_m * math.sqrt(2)
    overlaps = [{"zones": [zinfo[a]["label"], zinfo[b]["label"]], "guids": [a, b], "shared_m2": round(n * cell_m ** 2, 1)}
                for (a, b), n in shared.items() if n * cell_m ** 2 >= OVERLAP_MIN_M2]
    overlaps.sort(key=lambda o: -o["shared_m2"])
    rows = []
    for z, i in zinfo.items():
        if z in stairs or (exclude_zone_keywords and keyword_hit(i["label"], exclude_zone_keywords)):
            continue
        cells = zone_cells[z]
        if not cells:
            rows.append({"zone": i["label"], "guid": z, "warning": "smaller than one cell"})
            continue
        reach = [dist.get(c) for c in cells]
        if any(r is None for r in reach):
            worst = None
        else:
            worst = max(reach) + allowance
        far = max(cells, key=lambda c: dist.get(c, math.inf))
        row = {"zone": i["label"], "guid": z, "max_walking_m": None if worst is None else round(worst, 2),
               "farthest_point": {"x": round(xmin + (far[0] + 0.5) * cell_m, 2), "y": round(ymin + (far[1] + 0.5) * cell_m, 2)}}
        if worst is None:
            row["warning"] = ("no path to an exit (check doors and zone boundaries)"
                              if z in connected or any(owner[c] in connected for c in cells) else
                              "no path to an exit: no door touches this zone. If people walk through an empty "
                              "opening, a gap or past a low wall there, give that point in passages")
        elif limit_m is not None and worst > limit_m:
            row["over_limit_by_m"] = round(worst - limit_m, 2)
        rows.append(row)
    no_door = {r["guid"] for r in rows if r.get("max_walking_m", 0) is None and r["guid"] not in connected
               and not any(owner[c] in connected for c in zone_cells[r["guid"]])}
    windows = _floor_windows(gw, port, idx, no_door)
    for row in rows:
        if row["guid"] in windows:
            row["floor_level_windows"] = windows[row["guid"]]
            row["warning"] += (". It has windows that start at floor level (floor_level_windows): ask whether one of "
                               "them is used as a door. If so, give its x, y and width_m in passages, with exit true "
                               "if it leads outside")
    rows.sort(key=lambda r: -(math.inf if r.get("max_walking_m") is None else r["max_walking_m"]))
    return {"story": {"index": idx, "name": st.get("name")}, "status": STATUS, "cell_m": cell_m, "limit_m": limit_m,
            "grid_allowance_m": round(allowance, 3),
            "warnings": ac.zone_layer_warnings(gw, port, idx) + ([
                f"{len(overlaps)} pairs of zones cover the same place (overlapping_zones). Such zones count as one space "
                "here, and their areas count twice in totals. Check whether they are meant to overlap."] if overlaps else []),
            "overlapping_zones": overlaps,
            "zones": rows, "stair_zones": sorted(zinfo[s]["label"] for s in stairs), "doors": door_report,
            "passages": passage_report, "opening_elements_ignored": len(ignored),
            "unreadable": zbad + dbad,
            "note": ("Approximate: grid path at cell_m resolution inside zone polygons, through doors only, from every "
                     "cell of a zone to the line of the nearest exit door (a door to a stair zone, an exterior door, "
                     "a keyword exit door) or a stair zone. grid_allowance_m (one cell diagonal) is included, so the "
                     "result errs on the long side. Straight walls block the "
                     "way except at doors and at the given passages; elements of the Opening tool are only counted "
                     "(opening_elements_ignored). A passage is the user's assumption: whether the model has an "
                     "opening there is not checked, and it is an exit only with exit true. Furniture, corridor width and "
                     "code-specific measuring rules are not applied; error is about one cell per turn.")}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_walking_distance(port: int, story: str, cell_m: float = 0.25, limit_m: float | None = None,
                               stair_zone_keywords: list[str] | None = None,
                               exit_door_keywords: list[str] | None = None,
                               exclude_zone_keywords: list[str] | None = None,
                               passages: list[dict] | None = None) -> dict:
        """Walking distance review data for one story: approximate shortest path on a grid from every part of each
        zone, through doors, to the nearest exit (stair zones, doors into them, exterior doors, keyword exit doors);
        reports the worst distance per zone and the farthest point, flagged against limit_m if given. passages
        ([{"x", "y", "width_m", "exit"}], project metres) adds ways through a wall that are not doors; exit true
        when it leads outside. They are the user's assumption and are not checked against the model. Read-only;
        status is always pending, never a verdict."""
        return check_walking_distance_impl(gateway_provider(), port, story, cell_m, limit_m, stair_zone_keywords,
                                           exit_door_keywords, exclude_zone_keywords, passages)

    return add_tools(server, [(check_walking_distance, "Check Walking Distance")])
