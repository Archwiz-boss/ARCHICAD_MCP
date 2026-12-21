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
from archicad_study_mcp.tools.takeoff import _on_story, _relations

STAIR_KEYWORDS = ["樓梯", "梯間", "安全梯", "特別安全梯", "stair"]
MAX_CELLS = 400_000


def check_walking_distance_impl(gw: ArchicadGateway, port: int, story: str | int, cell_m: float = 0.25,
                                limit_m: float | None = None, stair_zone_keywords: list[str] | None = None,
                                exit_door_keywords: list[str] | None = None,
                                exclude_zone_keywords: list[str] | None = None) -> dict:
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
    owner: dict[tuple[int, int], str] = {}
    for z, i in zinfo.items():
        xs = [p["x"] for p in i["outline"]]
        ys = [p["y"] for p in i["outline"]]
        for gx in range(int((min(xs) - xmin) / cell_m), int((max(xs) - xmin) / cell_m) + 1):
            for gy in range(int((min(ys) - ymin) / cell_m), int((max(ys) - ymin) / cell_m) + 1):
                cx, cy = xmin + (gx + 0.5) * cell_m, ymin + (gy + 0.5) * cell_m
                if geo.point_in_ring(cx, cy, i["outline"]) and not any(geo.point_in_ring(cx, cy, h) for h in i["holes"]):
                    owner[(gx, gy)] = z
    # doors: bridge cells across the owner wall at the door centre
    doors, door_rows, dbad = _on_story(gw, port, "Door", idx, ["type", "id", "floorIndex", "details"])
    rels = _relations(gw, port, doors, "openingRelations")
    wall_guids = list({(door_rows[d].get("details") or {}).get("ownerElementId", {}).get("guid") for d in doors} - {None})
    walls = dict(zip(wall_guids, ac.details_of(gw, port, wall_guids, ["details"]))) if wall_guids else {}
    bridges: dict[tuple[int, int], str] = {}
    exits: set[tuple[int, int]] = set()
    door_report = []
    for dgid in doors:
        dd = door_rows[dgid].get("details") or {}
        w = walls.get((dd.get("ownerElementId") or {}).get("guid"), {}).get("details") or {}
        b, e = w.get("begCoordinate"), w.get("endCoordinate")
        c = dd.get("centerOffset")
        if not b or not e or not isinstance(c, (int, float)):
            continue
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        px, py = b["x"] + ux * c, b["y"] + uy * c
        reach = float(w.get("begThickness") or 0.3) + 2 * cell_m
        half = max(float(dd.get("width") or 0.8) / 2 - cell_m / 2, 0.0)
        cells = set()
        steps = max(1, int(reach * 2 / (cell_m / 2)))
        for k in range(steps + 1):
            tn = -reach + 2 * reach * k / steps
            for sgn in (-1, 0, 1):
                sx, sy = px - uy * tn + ux * half * sgn, py + ux * tn + uy * half * sgn
                cells.add((int((sx - xmin) / cell_m), int((sy - ymin) / cell_m)))
        rel = rels.get(dgid) or {}
        sides = [x for x in ((rel.get("fromRoom") or {}).get("guid"), (rel.get("toRoom") or {}).get("guid")) if x]
        is_exit = (len(sides) == 1) or any(s in stairs for s in sides) or \
            (exit_door_keywords and keyword_hit((dd.get("libPart") or {}).get("name"), exit_door_keywords))
        for cell in cells:
            if cell not in owner:
                bridges[cell] = dgid
            if is_exit:
                exits.add(cell)
        door_report.append({"door": dgid, "exit": bool(is_exit), "zones": [zinfo[s]["label"] for s in sides if s in zinfo]})
    walk = set(owner) | set(bridges)
    # stair zones are destinations: their cells are exits too
    exits |= {c for c, z in owner.items() if z in stairs}
    exits &= walk
    if not exits:
        raise ac.ArchicadDataError("No exits found: name stair zones (stair_zone_keywords) or exit doors.")
    dist = {c: 0.0 for c in exits}
    heap = [(0.0, c) for c in exits]
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0)] + [(a, b, math.sqrt(2)) for a in (1, -1) for b in (1, -1)]
    while heap:
        dcur, (x, y) = heapq.heappop(heap)
        if dcur > dist.get((x, y), math.inf):
            continue
        for ax, ay, w in moves:
            nb = (x + ax, y + ay)
            if nb not in walk:
                continue
            if ax and ay and ((x + ax, y) not in walk or (x, y + ay) not in walk):
                continue  # no corner cutting through walls
            nd = dcur + w * cell_m
            if nd < dist.get(nb, math.inf):
                dist[nb] = nd
                heapq.heappush(heap, (nd, nb))
    rows = []
    for z, i in zinfo.items():
        if z in stairs or (exclude_zone_keywords and keyword_hit(i["label"], exclude_zone_keywords)):
            continue
        cells = [c for c, o in owner.items() if o == z]
        if not cells:
            rows.append({"zone": i["label"], "guid": z, "warning": "smaller than one cell"})
            continue
        reach = [dist.get(c) for c in cells]
        if any(r is None for r in reach):
            worst = None
        else:
            worst = max(reach)
        far = max(cells, key=lambda c: dist.get(c, math.inf))
        row = {"zone": i["label"], "guid": z, "max_walking_m": None if worst is None else round(worst, 2),
               "farthest_point": {"x": round(xmin + (far[0] + 0.5) * cell_m, 2), "y": round(ymin + (far[1] + 0.5) * cell_m, 2)}}
        if worst is None:
            row["warning"] = "no path to an exit (check doors and zone boundaries)"
        elif limit_m is not None and worst > limit_m:
            row["over_limit_by_m"] = round(worst - limit_m, 2)
        rows.append(row)
    rows.sort(key=lambda r: -(math.inf if r.get("max_walking_m") is None else r["max_walking_m"]))
    return {"story": {"index": idx, "name": st.get("name")}, "status": STATUS, "cell_m": cell_m, "limit_m": limit_m,
            "zones": rows, "stair_zones": sorted(zinfo[s]["label"] for s in stairs), "doors": door_report,
            "unreadable": zbad + dbad,
            "note": ("Approximate: grid path at cell_m resolution inside zone polygons, through doors only, from every "
                     "cell of a zone to the nearest exit (a door to a stair zone, an exterior door, a keyword exit "
                     "door, or a stair zone). Furniture, corridor width and code-specific measuring rules are not "
                     "applied; error is about one cell per turn.")}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_walking_distance(port: int, story: str, cell_m: float = 0.25, limit_m: float | None = None,
                               stair_zone_keywords: list[str] | None = None,
                               exit_door_keywords: list[str] | None = None,
                               exclude_zone_keywords: list[str] | None = None) -> dict:
        """Walking distance review data for one story: approximate shortest path on a grid from every part of each
        zone, through doors, to the nearest exit (stair zones, doors into them, exterior doors, keyword exit doors);
        reports the worst distance per zone and the farthest point, flagged against limit_m if given. Read-only;
        status is always pending, never a verdict."""
        return check_walking_distance_impl(gateway_provider(), port, story, cell_m, limit_m, stair_zone_keywords,
                                           exit_door_keywords, exclude_zone_keywords)

    return add_tools(server, [(check_walking_distance, "Check Walking Distance")])
