"""Walking distance review data (batch 3e). Method: domain/walking-distance-archicad.md.

An approximate grid path: walkable cells are inside zone polygons (holes excluded), zones connect only through doors,
distances follow 8-neighbour moves. Evidence for review with a pending status, never a verdict."""

from __future__ import annotations

import heapq
import math
import re
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools import egress_repeat
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.review import STATUS
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _relations, _sides, zone_overlaps

STAIR_KEYWORDS = ["樓梯", "梯間", "安全梯", "特別安全梯", "stair"]
# Lifts are not stairs, but 「電梯間」 holds the default keyword 「梯間」: these words are left out before the default
# keywords are matched. Keywords the user gives are matched as written.
LIFT_WORDS = re.compile(r"電梯|升降機|昇降機|(?<![a-z])(?:elevator|lift)s?(?![a-z])", re.IGNORECASE)
MAX_CELLS = 400_000
MAX_REPEAT_CELLS = 80_000  # walkable cells; the repeated distance compares two paths from every one of them
SILL_MAX_M = 0.05
HEAD_MIN_M = 1.8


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
    """A door or a given passage: a strip of cells through one wall, its host. A path enters and leaves the strip only
    from the zones it connects, so it cannot step out of one door and into the next one along the outside of the
    building. The strip opens its host wall only: any other wall it reaches still blocks."""

    def __init__(self, cells: set, line: set, at: tuple, direction: tuple, width: float, zones: set, host: tuple):
        self.cells, self.line, self.at, self.dir, self.width, self.zones = cells, line, at, direction, width, zones
        self.host = host  # (begin, end, thickness) of the wall the opening is in
        self.exit = False
        self.facing: list = []
        self.blocked: set = set()  # moves within the strip that would cross another wall

    def faces(self, other: "_Way") -> bool:
        """Whether two ways lie behind each other in parallel walls, as in a wall modelled in two layers."""
        (ux, uy), (vx, vy) = self.dir, other.dir
        dx, dy = other.at[0] - self.at[0], other.at[1] - self.at[1]
        shared = (self.width + other.width) / 2 - abs(dx * ux + dy * uy)
        return abs(ux * vy - uy * vx) < 0.2 and abs(dx * uy - dy * ux) > 0.02 and shared > 0.3


def _same_wall(host: tuple, other: tuple) -> bool:
    """Whether a wall is the host itself as far as an opening goes: parallel, and either on the same line (the host
    continued, or drawn twice) or with the two bodies overlapping. Walls that only touch side by side are two walls."""
    (b, e, thick), (b2, e2, thick2) = host, other
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
    ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
    ln2 = math.hypot(e2["x"] - b2["x"], e2["y"] - b2["y"]) or 1.0
    if abs(ux * (e2["y"] - b2["y"]) - uy * (e2["x"] - b2["x"])) / ln2 > 0.02:
        return False
    off = max(abs(ux * (p["y"] - b["y"]) - uy * (p["x"] - b["x"])) for p in (b2, e2))
    return off <= max(0.02, (thick + thick2) / 2 - 0.01)


def _wall_crossings(segs: list, cell_m: float, xmin: float, ymin: float, walk: set,
                    passable: Callable | None = None) -> set:
    """Moves between neighbouring cells that cross the reference line of a wall. passable(wall number, point) says
    where a wall does not count, for the moves inside the strip of a door or passage."""
    def into_neighbour(p: dict, own: int) -> float:
        """A wall that stops at the face of another one is continued through that wall's thickness, so that a path
        cannot slip past its end inside the other wall."""
        return max((t for i, (b, e, t) in enumerate(segs) if i != own and _distance(p, b, e) <= t + 0.05), default=0.0)

    blocked = set()
    for number, (b, e, _) in enumerate(segs):
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        at_b, at_e = into_neighbour(b, number), into_neighbour(e, number)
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
                    along = ((mid[0] - ax) * (bx - ax) + (mid[1] - ay) * (by - ay)) / ll
                    if 0.0 <= along <= 1.0:
                        if passable and passable(number, (xmin + (ax + (bx - ax) * along) * cell_m,
                                                          ymin + (ay + (by - ay) * along) * cell_m)):
                            continue
                        blocked.add((c, n))
                        blocked.add((n, c))
    return blocked


def _strip_crossings(way: _Way, segs: list, cell_m: float, xmin: float, ymin: float) -> set:
    """The moves within the strip of a way that another wall blocks: not the host, and not the wall of a way facing it
    (a wall modelled in two layers), where that way has its opening."""
    xs = [c[0] for c in way.cells]
    ys = [c[1] for c in way.cells]
    low = (xmin + (min(xs) - 1) * cell_m, ymin + (min(ys) - 1) * cell_m)
    high = (xmin + (max(xs) + 2) * cell_m, ymin + (max(ys) + 2) * cell_m)
    near = [w for w in segs
            if min(w[0]["x"], w[1]["x"]) - w[2] <= high[0] and max(w[0]["x"], w[1]["x"]) + w[2] >= low[0]
            and min(w[0]["y"], w[1]["y"]) - w[2] <= high[1] and max(w[0]["y"], w[1]["y"]) + w[2] >= low[1]
            and not _same_wall(way.host, w)]
    if not near:
        return set()
    # A wall that stops at another one is continued through it, so every wall is needed to work out the ends.
    keep = {id(w) for w in near}

    def passable(number: int, point: tuple) -> bool:
        wall = segs[number]
        if id(wall) not in keep:
            return True
        return any(_same_wall(other.host, wall)
                   and abs((point[0] - other.at[0]) * other.dir[0] + (point[1] - other.at[1]) * other.dir[1])
                   <= other.width / 2 + cell_m / 2 for other in way.facing)

    return _wall_crossings(segs, cell_m, xmin, ymin, way.cells, passable)


def _story_label(idx: int | None, story_names: dict[int, str]) -> str:
    if idx is None:
        return "unknown story"
    return f"{story_names.get(idx, f'index {idx}')} (index {idx})"


def _resolve_exit_doors(gw: ArchicadGateway, port: int, exit_doors: list[str] | None,
                        doors: list[str], door_rows: dict[str, dict], other_doors: dict[str, dict],
                        walls: dict[str, dict], rels: dict[str, dict | None], zinfo: dict[str, dict],
                        same_zone: Callable, idx: int, story_names: dict[int, str]) -> dict[str, str]:
    """Resolve user-designated exit door references (GUID or Element ID) to canonical door GUIDs on this story.
    Raises ArchicadDataError on missing, non-door, wrong-story, ambiguous, or unplaceable doors."""
    if not exit_doors:
        return {}
    st_label = _story_label(idx, story_names)
    on_story_by_guid = {d.lower(): d for d in doors}
    other_by_guid = {d.lower(): d for d in other_doors}
    on_story_by_id: dict[str, list[str]] = {}
    for d in doors:
        did = door_rows[d].get("id")
        if did:
            on_story_by_id.setdefault(did, []).append(d)
    other_by_id: dict[str, list[str]] = {}
    for d, row in other_doors.items():
        did = row.get("id")
        if did:
            other_by_id.setdefault(did, []).append(d)

    def door_pos(dgid: str) -> tuple[float, float] | None:
        dd = door_rows[dgid].get("details") or {}
        w = walls.get((dd.get("ownerElementId") or {}).get("guid"), {}).get("details") or {}
        b, e, c = w.get("begCoordinate"), w.get("endCoordinate"), dd.get("centerOffset")
        if not b or not e or not isinstance(c, (int, float)):
            return None
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        return (b["x"] + (e["x"] - b["x"]) / ln * c, b["y"] + (e["y"] - b["y"]) / ln * c)

    resolved: dict[str, str] = {}
    for raw_ref in exit_doors:
        if not isinstance(raw_ref, str) or not raw_ref.strip():
            raise ac.ArchicadDataError("Each entry in exit_doors must be a non-empty door GUID or Element ID.")
        ref = raw_ref.strip()
        if ac.GUID_RE.match(ref):
            low = ref.lower()
            if low in on_story_by_guid:
                dgid = on_story_by_guid[low]
            elif low in other_by_guid:
                og = other_by_guid[low]
                ofloor = other_doors[og].get("floorIndex")
                oid = other_doors[og].get("id") or "(no id)"
                olabel = _story_label(None if ofloor is None else int(ofloor), story_names)
                raise ac.ArchicadDataError(f"Exit door {ref!r} (id={oid}) is on story {olabel}, not on {st_label}.")
            else:
                row = ac.details_of(gw, port, [ref], ["type", "id", "floorIndex"])[0]
                if "error" not in row:
                    etype = row.get("type")
                    if etype != "Door":
                        raise ac.ArchicadDataError(f"Exit door {ref!r} is a {etype}, not a Door.")
                    ofloor = row.get("floorIndex")
                    olabel = _story_label(None if ofloor is None else int(ofloor), story_names)
                    raise ac.ArchicadDataError(f"Exit door {ref!r} is on story {olabel}, not on {st_label}.")
                raise ac.ArchicadDataError(f"Exit door {ref!r} not found.")
        else:
            hits = on_story_by_id.get(raw_ref) or (on_story_by_id.get(ref) if ref != raw_ref else None) or []
            if len(hits) == 1:
                dgid = hits[0]
            elif len(hits) > 1:
                cands = []
                for h in hits:
                    pos = door_pos(h)
                    pstr = f" at ({round(pos[0], 3)}, {round(pos[1], 3)})" if pos else ""
                    hsides = [same_zone(x) for x in _sides(rels.get(h))]
                    hzones = sorted(zinfo[z]["label"] for z in hsides if z in zinfo)
                    cands.append(f"guid={h}{pstr} zones={hzones}")
                raise ac.ArchicadDataError(
                    f"Exit door ID {ref!r} matches {len(hits)} doors on story {st_label}: "
                    f"{'; '.join(cands)}. Pass the door GUID instead."
                )
            else:
                ohits = other_by_id.get(raw_ref) or (other_by_id.get(ref) if ref != raw_ref else None) or []
                if ohits:
                    where = sorted({
                        _story_label(None if other_doors[og].get("floorIndex") is None
                                     else int(other_doors[og]["floorIndex"]), story_names)
                        for og in ohits
                    })
                    raise ac.ArchicadDataError(
                        f"Exit door ID {ref!r} is not on story {st_label}; found on other story/stories: "
                        f"{', '.join(where)}."
                    )
                raise ac.ArchicadDataError(f"Exit door {ref!r} not found on story {st_label}.")
        if door_pos(dgid) is None:
            raise ac.ArchicadDataError(
                f"Exit door {ref!r} (guid={dgid}) is on story {st_label}, but its host wall geometry or "
                "centerOffset is missing so it cannot be placed on the grid."
            )
        resolved.setdefault(dgid, ref)
    return resolved


def check_walking_distance_impl(gw: ArchicadGateway, port: int, story: str | int, cell_m: float = 0.25,
                                limit_m: float | None = None, stair_zone_keywords: list[str] | None = None,
                                exit_door_keywords: list[str] | None = None,
                                exit_doors: list[str] | None = None,
                                exclude_zone_keywords: list[str] | None = None,
                                passages: list[dict] | None = None, repeated_distance: bool = False,
                                stair_groups: list[dict] | None = None, repeat_limit_m: float | None = None,
                                repeat_separation_m: float | None = None) -> dict:
    if cell_m < 0.1:
        raise ac.ArchicadDataError("cell_m must be at least 0.1 m.")
    if not repeated_distance and (stair_groups, repeat_limit_m, repeat_separation_m) != (None, None, None):
        raise ac.ArchicadDataError("stair_groups, repeat_limit_m and repeat_separation_m belong to the repeated "
                                   "distance: set repeated_distance to true.")
    if repeat_limit_m is not None and not repeat_limit_m > 0:
        raise ac.ArchicadDataError("repeat_limit_m must be greater than 0.")
    if repeat_separation_m is not None and not repeat_separation_m >= cell_m:
        raise ac.ArchicadDataError("repeat_separation_m must be at least cell_m.")
    table = ac.stories(gw, port)
    st = resolve_story(gw, port, story, table)
    idx = int(st["index"])
    story_names = {int(s["index"]): s.get("name") or f"index {s['index']}"
                   for s in table if s.get("index") is not None}
    zones, zrows, zbad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    zinfo = {}
    for z in zones:
        d = zrows[z].get("details") or {}
        if len(d.get("polygonOutline") or []) >= 3:
            zinfo[z] = {"label": f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(),
                        "outline": d["polygonOutline"], "holes": [h.get("polygonOutline") or [] for h in d.get("holes") or []]}
    default_stairs = stair_zone_keywords is None
    stair_kw = STAIR_KEYWORDS if default_stairs else list(stair_zone_keywords)
    same_zone = ac.guid_spelling(zinfo)
    stair_hits: dict[str, str] = {}
    lifts: list[str] = []  # zones that match the default keywords only through a word for a lift
    for z, i in zinfo.items():
        hit = keyword_hit(LIFT_WORDS.sub(" ", i["label"]) if default_stairs else i["label"], stair_kw)
        if hit:
            stair_hits[z] = hit
        elif default_stairs and keyword_hit(i["label"], stair_kw):
            lifts.append(z)
    # The user may still say that one of them is a stair, in stair_groups.
    named = [ref for group in stair_groups or [] if isinstance(group, dict) for ref in group.get("zones") or []]
    for z in [z for z in lifts if any(same_zone(ref) == z or zinfo[z]["label"] == ref for ref in named)]:
        stair_hits[z] = "stair_groups"
        lifts.remove(z)
    stairs = set(stair_hits)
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
                    cell_zones.setdefault((gx, gy), []).append(z)
    if repeated_distance and len(owner) > MAX_REPEAT_CELLS:
        raise ac.ArchicadDataError(f"{len(owner)} walkable cells are too many for the repeated distance; use a larger "
                                   "cell_m (0.5) or leave repeated_distance off.")
    # doors: bridge cells across the owner wall at the door centre
    other_doors: dict[str, dict] = {}
    doors, door_rows, dbad = _on_story(gw, port, "Door", idx, ["type", "id", "floorIndex", "details"], other_doors)
    rels = _relations(gw, port, doors, "openingRelations")
    wall_guids = list({(door_rows[d].get("details") or {}).get("ownerElementId", {}).get("guid") for d in doors} - {None})
    walls = dict(zip(wall_guids, ac.details_of(gw, port, wall_guids, ["details"]))) if wall_guids else {}
    designated_doors = _resolve_exit_doors(gw, port, exit_doors, doors, door_rows, other_doors, walls, rels,
                                           zinfo, same_zone, idx, story_names)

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
                    set(zones) | {z for _, c0 in front.values() for z in cell_zones[c0]}, (b, e, thickness))

    ways: list[_Way] = []
    exit_ways: list[egress_repeat.Exit] = []
    door_report = []
    undesignated_exterior_doors = []
    doors_without_zone_relation = []
    exits_report = [
        {
            "kind": "stair_zone",
            "guid": z,
            "zone": zinfo[z]["label"],
            "basis": "stair_groups" if stair_hits[z] == "stair_groups" else
                     "default_stair_zone_keywords" if default_stairs else "stair_zone_keywords",
            "matched_keyword": None if stair_hits[z] == "stair_groups" else stair_hits[z],
            "auto_detected": default_stairs and stair_hits[z] != "stair_groups",
        }
        for z in sorted(stairs, key=lambda s: zinfo[s]["label"])
    ]
    touched_by_blocked_door: set[str] = set()
    touched_by_unrelated_door: set[str] = set()

    for dgid in doors:
        dd = door_rows[dgid].get("details") or {}
        w = walls.get((dd.get("ownerElementId") or {}).get("guid"), {}).get("details") or {}
        b, e = w.get("begCoordinate"), w.get("endCoordinate")
        c = dd.get("centerOffset")
        if not b or not e or not isinstance(c, (int, float)):
            continue
        sides = [same_zone(x) for x in _sides(rels.get(dgid))]
        # The way out ends on the door line itself, never in front of it: the cells before the door count as distance.
        way = span(b, e, c, float(dd.get("width") or 0.8), float(w.get("begThickness") or 0.3), sides)
        px, py = round(way.at[0], 3), round(way.at[1], 3)
        door_id = door_rows[dgid].get("id") or ""
        libpart = (dd.get("libPart") or {}).get("name")
        door_zones = sorted(zinfo[z]["label"] for z in way.zones if z in zinfo)

        basis: list[str] = []
        if dgid in designated_doors:
            basis.append("exit_doors")
        kw_hit = keyword_hit(libpart, exit_door_keywords) if exit_door_keywords else None
        if kw_hit:
            basis.append(f"exit_door_keywords:{kw_hit}")
        if any(s in stairs for s in sides):
            basis.append("door_to_stair_zone (default_stair_zone_keywords)" if default_stairs
                         else "door_to_stair_zone (stair_zone_keywords)")

        is_exit = bool(basis)
        one_sided = len(sides) == 1
        blocked_ext = one_sided and not is_exit
        # With no zone relation it is unknown whether the door is inside or outside, so the zones found next to it in
        # plan do not make it a way through.
        unrelated = not sides and not is_exit
        way.exit = is_exit
        listed = {"door": dgid, "id": door_id, "libpart": libpart, "x": px, "y": py, "zones": door_zones}
        if unrelated:
            touched_by_unrelated_door.update(z for z in way.zones if z in zinfo)
            doors_without_zone_relation.append(listed)
        elif blocked_ext:
            # Undesignated one-sided (exterior) doors are not exits and are blocked during pathfinding so paths cannot
            # step outside through them or use them as shortcuts.
            touched_by_blocked_door.update(z for z in way.zones if z in zinfo)
            undesignated_exterior_doors.append(listed)
        else:
            ways.append(way)
            if is_exit:
                leads = [s for s in sides if s in stairs] or ([] if sides else [s for s in way.zones if s in stairs])
                exit_ways.append(egress_repeat.Exit("door", dgid, door_id, way, set(leads)))

        entry = {"door": dgid, "id": door_id, "libpart": libpart, "x": px, "y": py,
                 "exit": is_exit, "zones": door_zones}
        if basis:
            entry["exit_basis"] = basis
        if blocked_ext:
            entry["blocked_as_undesignated_exterior"] = True
        if unrelated:
            entry["blocked_as_no_zone_relation"] = True
        door_report.append(entry)
        if is_exit:
            auto_only = default_stairs and basis == ["door_to_stair_zone (default_stair_zone_keywords)"]
            exits_report.append({
                "kind": "door",
                "door": dgid,
                "id": door_id,
                "libpart": libpart,
                "x": px,
                "y": py,
                "zones": door_zones,
                "basis": basis,
                "auto_detected": auto_only,
            })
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
        pzones = sorted(zinfo[z]["label"] for z in way.zones if z in zinfo)
        passage_report.append({"x": x, "y": y, "width_m": width, "exit": way.exit, "assumed": True,
                               "zones": pzones})
        if way.exit:
            exit_ways.append(egress_repeat.Exit("passage", n, "", way, way.zones & stairs))
            exits_report.append({
                "kind": "passage",
                "x": x,
                "y": y,
                "width_m": width,
                "zones": pzones,
                "basis": "passages (exit: true)",
                "auto_detected": False,
            })
    ignored = _on_story(gw, port, "Opening", idx, ["type", "floorIndex"])[0]
    connected = {z for way in ways for z in way.zones}  # zones that a walkable door or a given passage reaches
    walk = set(owner).union(*(way.cells for way in ways))
    blocked = _wall_crossings(segs, cell_m, xmin, ymin, set(owner))
    at_cell: dict[tuple[int, int], list[_Way]] = {}
    for way in ways:
        way.facing = [o for o in ways if o is not way and way.faces(o)]
        for c0 in way.cells:
            at_cell.setdefault(c0, []).append(way)
    for way in ways:
        way.blocked = _strip_crossings(way, segs, cell_m, xmin, ymin)
    # A place on a path is a cell plus the way it is in; None means inside a zone. Stair zones are destinations.
    start = [(c, None) for z in stairs for c in zone_cells[z]] + [(c, way) for way in ways if way.exit for c in way.line]
    def door_list(items: list[dict]) -> str:
        return "; ".join(f"id={d['id'] or '(no id)'} guid={d['door']} at ({d['x']}, {d['y']}) zones={d['zones']}"
                         for d in items)

    if not start:
        msg = ("No designated exits found on this story. Specify exit doors with exit_doors (door GUID or Element ID) "
               "or exit_door_keywords, mark a passage with exit: true, or match stair zones with stair_zone_keywords.")
        if undesignated_exterior_doors:
            msg += f" Candidate exterior doors (one-sided, not designated): {door_list(undesignated_exterior_doors)}."
        if doors_without_zone_relation:
            msg += (" Doors with no zone relation, blocked: Archicad did not report which zone they belong to (a zone "
                    "may not reach the wall, its layer may be hidden, or no zone is placed there). Ask the user to "
                    "check them, and pass one in exit_doors if it is a way out: "
                    f"{door_list(doors_without_zone_relation)}.")
        raise ac.ArchicadDataError(msg)
    best: dict[tuple, float] = {n: 0.0 for n in start}
    heap = [(0.0, i, n) for i, n in enumerate(start)]  # i keeps the heap from comparing ways
    count = len(heap)
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0)] + [(a, b, math.sqrt(2)) for a in (1, -1) for b in (1, -1)]

    def steps_from(node: tuple) -> list[tuple[float, tuple]]:
        """The next places a path can go from a node, with the length of the step in cells."""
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
            if ((x, y), nb) in (blocked if way is None else way.blocked):
                continue  # zones that touch along a wall are still connected only through its doors
            steps.append((w, (nb, way)))
        return steps

    while heap:
        dcur, _, node = heapq.heappop(heap)
        if dcur > best.get(node, math.inf):
            continue
        for w, nxt in steps_from(node):
            length = w * cell_m
            if dcur + length < best.get(nxt, math.inf):
                best[nxt] = dcur + length
                count += 1
                heapq.heappush(heap, (dcur + length, count, nxt))
    dist = {c: v for (c, way), v in best.items() if way is None}
    # Distances run between cell centres; add the two half cells at the ends so that rounding never under-reports.
    allowance = cell_m * math.sqrt(2)
    overlaps, overlap_warnings = zone_overlaps({z: zrows[z]["details"] for z in zinfo})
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
            near = {z} | {owner[c] for c in cells}
            if near & connected:
                row["warning"] = "no path to an exit (check doors and zone boundaries)"
                if near & touched_by_unrelated_door:
                    row["warning"] += (". Door(s) next to it have no zone relation and are blocked "
                                       "(doors_without_zone_relation)")
            elif near & touched_by_unrelated_door:
                row["warning"] = ("no path to an exit (door(s) next to this zone have no zone relation and are "
                                  "blocked; see doors_without_zone_relation)")
            elif near & touched_by_blocked_door:
                row["warning"] = ("no path to an exit (only undesignated exterior door(s) touch this zone; "
                                  "pass them in exit_doors or exit_door_keywords if they are designated exits)")
            else:
                row["warning"] = ("no path to an exit: no door touches this zone. If people walk through an empty "
                                  "opening, a gap or past a low wall there, give that point in passages")
        elif limit_m is not None and worst > limit_m:
            row["over_limit_by_m"] = round(worst - limit_m, 2)
        rows.append(row)
    with_door = connected | touched_by_blocked_door | touched_by_unrelated_door
    no_door = {r["guid"] for r in rows if r.get("max_walking_m", 0) is None
               and not ({r["guid"]} | {owner[c] for c in zone_cells[r["guid"]]}) & with_door}
    windows = _floor_windows(gw, port, idx, no_door)
    for row in rows:
        if row["guid"] in windows:
            row["floor_level_windows"] = windows[row["guid"]]
            row["warning"] += (". It has windows that start at floor level (floor_level_windows): ask whether one of "
                               "them is used as a door. If so, give its x, y and width_m in passages, with exit true "
                               "if it leads outside")
    rows.sort(key=lambda r: -(math.inf if r.get("max_walking_m") is None else r["max_walking_m"]))
    door_warnings = []
    if lifts:
        door_warnings.append(
            f"Not taken as stairs, because their names match the default stair keywords only through a word for a lift "
            f"(電梯, 升降機, 昇降機, elevator, lift): {sorted(zinfo[z]['label'] for z in lifts)}. If one of them is a "
            "stair, name it with stair_zone_keywords, or with stair_groups for the repeated distance.")
    if doors_without_zone_relation:
        door_warnings.append(
            f"{len(doors_without_zone_relation)} door(s) are blocked during pathfinding because Archicad did not report "
            "which zone they belong to (doors_without_zone_relation). A zone may not reach the wall, its layer may be "
            "hidden, or no zone is placed there: ask the user to check. Their zones only name the zones found next to "
            "the door in plan. Distances may be too long, or a path missing. Pass a door that is a way out in "
            "exit_doors. For one that people walk through inside the building, fix the zones and run again, or give its "
            "x, y and width_m in passages.")
    repeated = None
    if repeated_distance:
        grid = egress_repeat.Grid(cell_m, xmin, ymin, owner, zone_cells, blocked, at_cell, steps_from)
        repeated, per_zone = egress_repeat.repeated_distances(
            grid, ways, {z: zinfo[z]["label"] for z in stairs}, exit_ways, [r["guid"] for r in rows], same_zone,
            stair_groups, limit_m, repeat_limit_m, repeat_separation_m)
        for row in rows:
            row["repeated"] = per_zone[row["guid"]]
        repeated["zones_lacking_a_second_stair"] = [
            row["zone"] for row in rows
            if row["repeated"]["points_with_two_stairs"] < row["repeated"]["sample_points"]]
    out = {"story": {"index": idx, "name": st.get("name")}, "status": STATUS, "cell_m": cell_m, "limit_m": limit_m,
            "grid_allowance_m": round(allowance, 3),
            "warnings": ac.zone_layer_warnings(gw, port, idx) + overlap_warnings + door_warnings,
            "overlapping_zones": overlaps,
            "zones": rows, "stair_zones": sorted(zinfo[s]["label"] for s in stairs),
            "exits": exits_report,
            "undesignated_exterior_doors": undesignated_exterior_doors,
            "doors_without_zone_relation": doors_without_zone_relation,
            "doors": door_report,
            "passages": passage_report, "opening_elements_ignored": len(ignored),
            "unreadable": zbad + dbad,
            "note": ("Approximate: grid path at cell_m resolution inside zone polygons, through doors only, from every "
                     "cell of a zone to the line of the nearest designated exit (stair zones matching stair_zone_keywords "
                     "or the default stair keywords, doors into them, doors designated via exit_doors or exit_door_keywords, "
                     "and passages with exit true). Check exits for every recognized exit and its basis (auto_detected is "
                     "true when matched only by the default stair keywords). One-sided doors that are not designated are "
                     "not counted as exits and are blocked during pathfinding so paths cannot exit through them; they are "
                     "listed in undesignated_exterior_doors for the user to review. Doors that are not designated and "
                     "for which Archicad reports no zone are blocked too and listed in doors_without_zone_relation; "
                     "they are not known to be exterior doors. grid_allowance_m (one cell diagonal) "
                     "is included, so the result errs on the long side. Straight walls block the way except at walkable "
                     "doors and at the given passages, each of which opens only the wall it is in; elements of the Opening tool are only counted "
                     "(opening_elements_ignored). A passage is the user's assumption: whether the model has an "
                     "opening there is not checked, and it is an exit only with exit true. Furniture, corridor width and "
                     "code-specific measuring rules are not applied; error is about one cell per turn.")}
    if repeated is not None:
        out["repeated_distance"] = repeated
    return out


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_walking_distance(port: int, story: str, cell_m: float = 0.25, limit_m: float | None = None,
                               stair_zone_keywords: list[str] | None = None,
                               exit_door_keywords: list[str] | None = None,
                               exit_doors: list[str] | None = None,
                               exclude_zone_keywords: list[str] | None = None,
                               passages: list[dict] | None = None, repeated_distance: bool = False,
                               stair_groups: list[dict] | None = None, repeat_limit_m: float | None = None,
                               repeat_separation_m: float | None = None) -> dict:
        """Walking distance review data for one story: approximate shortest path on a grid from every part of each
        zone, through interior doors, to the nearest designated exit only (stair zones matched by stair_zone_keywords
        or default stair keywords, doors into them, doors designated via exit_doors by GUID or Element ID, doors whose
        library part matches exit_door_keywords, and passages with exit true). One-sided exterior doors that are not
        designated are blocked and listed in undesignated_exterior_doors. Doors that are not designated and have no
        zone relation in Archicad (a zone may not reach the wall, be hidden or be missing) are blocked too and listed
        in doors_without_zone_relation; ask the user about them and do not call them exterior. exits lists every
        recognized exit and its basis. The default stair keywords ignore words for a lift (電梯, 升降機, 昇降機,
        elevator, lift), so 「電梯間」 is not a stair and 「樓梯電梯間」 is; such zones are named in warnings. Reports the worst distance per zone and the farthest point, flagged against limit_m if given. passages
        ([{"x", "y", "width_m", "exit"}], project metres) adds ways through a wall that are not doors; exit true
        when it leads outside. They are the user's assumption and are not checked against the model.

        repeated_distance true adds, per zone and in repeated_distance, the repeated walking distance to two stairs
        (建築技術規則建築設計施工編第 95 條第 2 項; ask the user whether it applies). From each place the shortest routes to
        two stairs are straight where the line is free and turn at corners; what lies within repeat_separation_m
        (default 2 m, a project default, not in the code) of the other route with no wall between counts, also after
        they have parted and beyond the room door. Stairs farther than limit_m (the 第 93 條 walking limit; equal is
        within) are not paired: places with only one or no stair are counted and listed, get no length, and the zone
        is incomplete, one_stair or no_stair. Without limit_m nothing is filtered and the result says so. Two readings
        are listed per zone and neither is chosen: least_repeated_pair and nearest_pair (the two nearest stairs).
        Each stair zone is one stair with all its doors. Designated exits that lead into no stair zone, and stair
        zones that open into each other, are undetermined until stair_groups says which belong together:
        [{"name", "zones": [label or GUID], "doors": [GUID or Element ID], "passages": [index from 0]}].
        The repeated limit is repeat_limit_m, else limit_m / 2, else none. Two routes further apart than
        repeat_separation_m count as separate even in one wide corridor, so tell the user to check such places.

        Read-only; status is always pending, never a verdict."""
        return check_walking_distance_impl(gateway_provider(), port, story, cell_m, limit_m, stair_zone_keywords,
                                           exit_door_keywords, exit_doors, exclude_zone_keywords, passages,
                                           repeated_distance, stair_groups, repeat_limit_m, repeat_separation_m)

    return add_tools(server, [(check_walking_distance, "Check Walking Distance")])
