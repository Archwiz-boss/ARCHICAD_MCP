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
from archicad_study_mcp.tools import egress_repeat, egress_routes, egress_space, egress_unseen
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.design import _wall_centre_offset
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.review import STATUS
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _relations, _sides, zone_overlaps

STAIR_KEYWORDS = ["樓梯", "梯間", "安全梯", "特別安全梯", "stair"]
# Lifts and escalators are not stairs, but 「電梯間」 holds the default keyword 「梯間」: these words are left out before
# the default keywords are matched. Keywords the user gives are matched as written. Separators may stand between the
# characters, as keyword_hit ignores them.
_GAP = r"[\s\-_/．.、,，()（）]*"
_LIFT_CJK = ("電梯梯", "升降機梯", "昇降機梯", "電梯", "升降機", "昇降機", "升降梯", "昇降梯", "電動梯", "電扶梯", "手扶梯", "扶梯")
LIFT_WORDS = re.compile("|".join(_GAP.join(w) for w in _LIFT_CJK) + "|(?<![a-z])(?:elevator|lift)s?(?![a-z])",
                        re.IGNORECASE)
# 「樓電梯間」 is short for 樓梯間 and 電梯間, but only at the start of a name: in 「1樓電梯間」 or 「大樓電梯間」 the 樓
# belongs to the storey or the building.
_STAIR_AND_LIFT = re.compile(_GAP + _GAP.join("樓電梯"))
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


def _without_lifts(name: str) -> str:
    """A zone name as the default stair keywords see it."""
    head = _STAIR_AND_LIFT.match(name)
    start = head.end() if head else 0
    return name[:start] + LIFT_WORDS.sub(" ", name[start:])


def _straight_walls(gw, port, idx: int, read: list | None = None) -> tuple[list[tuple[dict, dict, float]], list[dict]]:
    """The straight walls of the story as (begin, end, thickness), and in the same order what names each one. read gets
    the GUIDs and rows of all walls, for egress_unseen.read."""
    guids = ac.elements_by_type(gw, port, "Wall")
    every = ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "details"])
    if read is not None:
        read += [guids, every]
    rows = {w: row for w, row in zip(guids, every)
            if "error" not in row and row.get("floorIndex") is not None and int(row["floorIndex"]) == idx}
    segs, names = [], []
    for w in rows:
        d = rows[w].get("details") or {}
        b, e = d.get("begCoordinate"), d.get("endCoordinate")
        if b and e and d.get("geometryType") in (None, "Straight", "Trapezoid") and \
                abs(d.get("arcAngle") or 0.0) <= 1e-9:
            segs.append((b, e, float(d.get("begThickness") or 0.3)))
            names.append({"guid": w, "id": rows[w].get("id"), "details": d})
    return segs, names


class _Fetched:
    """Stands in for the gateway so that _wall_centre_offset reads 3D boxes that were fetched in one call."""

    def __init__(self, boxes: dict):
        self.boxes = boxes

    def tapir(self, port: int, command: str, params: dict) -> dict:
        return {"boundingBoxes3D": [self.boxes.get(params["elements"][0]["elementId"]["guid"], {})]}


def _body_centres(gw, port, names: list[dict]) -> list[float | None]:
    """Signed distance from each wall's reference line to the middle of its body, positive on the left of start → end,
    or None where it cannot be told. The reference line can be on a face or in the middle of the wall."""
    ask = [n["guid"] for n in names
           if n["details"].get("referenceLineLocation") != "Center" or n["details"].get("offset")]
    boxes: dict = {}
    if ask:
        try:
            found = gw.tapir(port, "Get3DBoundingBoxes", {"elements": [ac.eid(w) for w in ask]})
            rows = found.get("boundingBoxes3D") or []
            # Rows are matched to walls by their order, so with any other count none of them can be trusted.
            boxes = dict(zip(ask, rows)) if len(rows) == len(ask) else {}
        except Exception:  # no boxes: the side of these bodies stays unknown
            boxes = {}
    centres = []
    for n in names:
        try:
            centres.append(_wall_centre_offset(_Fetched(boxes), port, n["guid"], n["details"])[0])
        except Exception:
            centres.append(None)
    return centres


def _passage_wall(p: dict, width: float, segs: list) -> tuple[int | None, bool]:
    """The number of the wall a passage point is in (None when no straight wall is near it), and whether that choice
    rests on a guess about which side of its reference line a wall body lies. Where the point is in more than one wall
    (at the face between two layers, where walls meet) the first of these decides: the wall body nearest to the point;
    a wall that runs on for half the passage width to both sides of the point; the reference line nearest to the point;
    the thinner wall. A body whose side is unknown is taken to have the reference line in its middle."""
    def along_across(number: int) -> tuple[float, float, float]:
        b, e, *_ = segs[number]
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        return ((p["x"] - b["x"]) * ux + (p["y"] - b["y"]) * uy,
                (p["y"] - b["y"]) * ux - (p["x"] - b["x"]) * uy, ln)  # across is positive on the left of start → end

    def outside(number: int, centre: float) -> float:
        along, across, ln = along_across(number)
        return math.hypot(max(-along, along - ln, 0.0), max(abs(across - centre) - segs[number][2] / 2, 0.0))

    def places(number: int) -> list[float]:
        _, _, thickness, centre = segs[number]
        return [-thickness / 2, 0.0, thickness / 2] if centre is None else [centre]

    def key(number: int) -> tuple:
        b, e, thickness, centre = segs[number]
        along, _, ln = along_across(number)
        return (round(outside(number, centre or 0.0), 3), min(along, ln - along) < width / 2 - 0.005,
                round(_distance(p, b, e), 3), thickness)

    near = [n for n, (b, e, thickness, _) in enumerate(segs) if _distance(p, b, e) <= thickness + 0.3]
    host = min(near, key=key, default=None)
    if host is None:
        return None, False
    worst = max(outside(host, c) for c in places(host))
    assumed = any((segs[n][3] is None or segs[host][3] is None) and min(outside(n, c) for c in places(n)) <= worst + 0.0015
                  for n in near if n != host)
    return host, assumed


class _Way:
    """A door or a given passage: a strip of cells through one wall, its host. A path enters and leaves the strip only
    from the zones it connects, so it cannot step out of one door and into the next one along the outside of the
    building. The strip opens its host wall only: any other wall it reaches still blocks."""

    def __init__(self, cells: set, line: set, at: tuple, direction: tuple, width: float, zones: set, host: tuple,
                 number: int | None):
        self.cells, self.line, self.at, self.dir, self.width, self.zones = cells, line, at, direction, width, zones
        self.host = host  # (begin, end, thickness, body centre) of the wall the opening is in
        self.number = number  # its place among the straight walls, None for a wall that is not one of them
        self.exit = False
        self.facing: list = []
        self.blocked: dict = {}  # moves within the strip that would cross another wall
        self.blockers: dict = {}  # the same moves, each with every wall it would cross
        self.near: set = set()  # numbers of the walls near the strip that the opening does not open

    def faces(self, other: "_Way") -> bool:
        """Whether two ways lie behind each other in parallel walls, as in a wall modelled in two layers."""
        (ux, uy), (vx, vy) = self.dir, other.dir
        dx, dy = other.at[0] - self.at[0], other.at[1] - self.at[1]
        shared = (self.width + other.width) / 2 - abs(dx * ux + dy * uy)
        # Two walls can have their reference lines on the face they share, so different walls count as well.
        two = abs(dx * uy - dy * ux) > 0.02 or (None not in (self.number, other.number) and self.number != other.number)
        return abs(ux * vy - uy * vx) < 0.2 and two and shared > 0.3


def _same_wall(way: _Way, segs: list, number: int) -> bool | None:
    """Whether a wall is left open by the opening of a way: the wall the opening is in, or a parallel wall that either
    does not run in front of the opening (the host carried on) or shares the host's body across the thickness. Walls that
    only touch face to face are two walls, also when their reference lines coincide. None: the side of one of the bodies
    is unknown, so they count as two walls but might be one."""
    if number == way.number:
        return True
    (b, e, thick, centre), (b2, e2, thick2, centre2) = way.host, segs[number]
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
    ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
    ln2 = math.hypot(e2["x"] - b2["x"], e2["y"] - b2["y"]) or 1.0
    vx, vy = (e2["x"] - b2["x"]) / ln2, (e2["y"] - b2["y"]) / ln2
    if abs(ux * vy - uy * vx) > 0.02:
        return False
    at = (way.at[0] - b["x"]) * ux + (way.at[1] - b["y"]) * uy
    first, last = sorted((p["x"] - b["x"]) * ux + (p["y"] - b["y"]) * uy for p in (b2, e2))
    if min(last, at + way.width / 2) - max(first, at - way.width / 2) <= 0.02:
        return True
    offs = [ux * (p["y"] - b["y"]) - uy * (p["x"] - b["x"]) for p in (b2, e2)]
    if centre is None or centre2 is None:
        return None if max(map(abs, offs)) < thick + thick2 else False
    turn = 1 if ux * vx + uy * vy > 0 else -1
    return max(abs(off + turn * centre2 - centre) for off in offs) <= max(0.005, (thick + thick2) / 2 - 0.01)


def _wall_crossings(segs: list, cell_m: float, xmin: float, ymin: float, walk: set,
                    passable: Callable | None = None, every: dict | None = None) -> dict:
    """Moves between neighbouring cells that cross the reference line of a wall, each with the number of the wall that
    blocks it. every, if given, gets all of them for each move. passable(wall number, point) says where a wall does not count, for the moves inside the strip of a door
    or passage."""
    def into_neighbour(p: dict, own: int) -> float:
        """A wall that stops at the face of another one is continued through that wall's thickness, so that a path
        cannot slip past its end inside the other wall."""
        return max((t for i, (b, e, t, _) in enumerate(segs) if i != own and _distance(p, b, e) <= t + 0.05), default=0.0)

    blocked: dict = {}
    for number, (b, e, *_) in enumerate(segs):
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
                        blocked.setdefault((c, n), number)
                        blocked.setdefault((n, c), number)
                        if every is not None:
                            every.setdefault((c, n), set()).add(number)
                            every.setdefault((n, c), set()).add(number)
    return blocked


def _strip_crossings(way: _Way, segs: list, cell_m: float, xmin: float, ymin: float) -> dict:
    """The moves within the strip of a way that another wall blocks: not the host, and not the wall of a way facing it
    (a wall modelled in two layers), where that way has its opening."""
    xs = [c[0] for c in way.cells]
    ys = [c[1] for c in way.cells]
    low = (xmin + (min(xs) - 1) * cell_m, ymin + (min(ys) - 1) * cell_m)
    high = (xmin + (max(xs) + 2) * cell_m, ymin + (max(ys) + 2) * cell_m)
    keep = {n for n, w in enumerate(segs)
            if min(w[0]["x"], w[1]["x"]) - w[2] <= high[0] and max(w[0]["x"], w[1]["x"]) + w[2] >= low[0]
            and min(w[0]["y"], w[1]["y"]) - w[2] <= high[1] and max(w[0]["y"], w[1]["y"]) + w[2] >= low[1]
            and _same_wall(way, segs, n) is not True}
    way.near = keep
    if not keep:
        return {}
    # A wall that stops at another one is continued through it, so every wall is needed to work out the ends.

    def passable(number: int, point: tuple) -> bool:
        if number not in keep:
            return True
        return any(_same_wall(other, segs, number) is True
                   and abs((point[0] - other.at[0]) * other.dir[0] + (point[1] - other.at[1]) * other.dir[1])
                   <= other.width / 2 + cell_m / 2 for other in way.facing)

    return _wall_crossings(segs, cell_m, xmin, ymin, way.cells, passable, way.blockers)


def _closing_walls(way: _Way, cell: tuple, segs: list, cell_m: float, xmin: float, ymin: float) -> list[int]:
    """The walls that stand between a cell by the line of a way and the middle of the wall the way is in. A path that
    started in such a cell would already be past them."""
    x, y = xmin + (cell[0] + 0.5) * cell_m, ymin + (cell[1] + 0.5) * cell_m
    ux, uy = way.dir
    s = (x - way.at[0]) * ux + (y - way.at[1]) * uy
    middle = way.host[3] or 0.0
    px, py = way.at[0] + ux * s - uy * middle, way.at[1] + uy * s + ux * middle
    found = []
    for number in sorted(way.near):
        b, e, *_ = segs[number]
        wx, wy = e["x"] - b["x"], e["y"] - b["y"]
        ln = math.hypot(wx, wy) or 1.0
        here = (wx * (py - b["y"]) - wy * (px - b["x"])) / ln
        there = (wx * (y - b["y"]) - wy * (x - b["x"])) / ln
        if here * there > 0 and min(abs(here), abs(there)) > 1e-6:
            continue  # both on one side of its reference line
        k = here / (here - there) if here != there else 0.0
        hx, hy = px + (x - px) * k, py + (y - py) * k
        if not 0.0 <= ((hx - b["x"]) * wx + (hy - b["y"]) * wy) / (ln * ln) <= 1.0:
            continue
        if not any(_same_wall(other, segs, number) is True
                   and abs((x - other.at[0]) * other.dir[0] + (y - other.at[1]) * other.dir[1])
                   <= other.width / 2 + cell_m / 2 for other in way.facing):
            found.append(number)
    return found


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
                                repeat_separation_m: float | None = None,
                                repeat_min_clear_m: float | None = None) -> dict:
    if cell_m < 0.1:
        raise ac.ArchicadDataError("cell_m must be at least 0.1 m.")
    if not repeated_distance and (stair_groups, repeat_limit_m, repeat_separation_m, repeat_min_clear_m) != (None,) * 4:
        raise ac.ArchicadDataError("stair_groups, repeat_limit_m, repeat_separation_m and repeat_min_clear_m belong to "
                                   "the repeated distance: set repeated_distance to true.")
    if repeat_limit_m is not None and not repeat_limit_m > 0:
        raise ac.ArchicadDataError("repeat_limit_m must be greater than 0.")
    if repeat_separation_m is not None and not repeat_separation_m >= cell_m:
        raise ac.ArchicadDataError("repeat_separation_m must be at least cell_m.")
    if repeat_min_clear_m is not None and not repeat_min_clear_m >= 0:
        raise ac.ArchicadDataError("repeat_min_clear_m must be 0 (close nothing) or more.")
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
                        "stair_label": f"{d.get('numberStr') or ''} {_without_lifts(d.get('name') or '')}".strip(),
                        "outline": d["polygonOutline"], "holes": [h.get("polygonOutline") or [] for h in d.get("holes") or []]}
    default_stairs = stair_zone_keywords is None
    stair_kw = STAIR_KEYWORDS if default_stairs else list(stair_zone_keywords)
    same_zone = ac.guid_spelling(zinfo)
    stair_hits: dict[str, str] = {}
    lifts: list[str] = []  # zones that match the default keywords only through a word for a lift
    for z, i in zinfo.items():
        hit = keyword_hit(i["stair_label"] if default_stairs else i["label"], stair_kw)
        if hit:
            stair_hits[z] = hit
        elif default_stairs and keyword_hit(i["label"], stair_kw):
            lifts.append(z)
    # The user may still say that one of them is a stair, in stair_groups.
    by_group: set[str] = set()
    named = [ref for group in stair_groups or [] if isinstance(group, dict) for ref in group.get("zones") or []]
    for z in [z for z in lifts if any(same_zone(ref) == z or zinfo[z]["label"] == ref for ref in named)]:
        by_group.add(z)
        lifts.remove(z)
    stairs = set(stair_hits)
    stairs |= by_group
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
    designated_doors =_resolve_exit_doors(gw, port, exit_doors, doors, door_rows, other_doors, walls, rels,
                                           zinfo, same_zone, idx, story_names)

    def cell(x: float, y: float) -> tuple[int, int]:
        return int((x - xmin) / cell_m), int((y - ymin) / cell_m)

    all_walls: list = []
    segs, wall_names = _straight_walls(gw, port, idx, all_walls)
    centres = _body_centres(gw, port, wall_names) if doors or passages else [None] * len(segs)
    segs = [(*seg, centre) for seg, centre in zip(segs, centres)]
    number_of = {n["guid"].lower(): number for number, n in enumerate(wall_names)}

    def span(b: dict, e: dict, offset: float, width: float, thickness: float,
             zones: list[str], number: int | None) -> _Way:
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
                    set(zones) | {z for _, c0 in front.values() for z in cell_zones[c0]},
                    (b, e, thickness, None if number is None else segs[number][3]), number)

    ways: list[_Way] = []
    unwalked: list[tuple[_Way, dict]] = []  # doors that are not walked through, as listed for the user
    exit_ways: list[egress_repeat.Exit] = []
    way_names: dict[int, tuple[str, bool]] = {}  # what to call a way, and whether it is known to join two zones
    host_of: dict[int, str] = {}  # the wall each walkable door is in
    door_report = []
    undesignated_exterior_doors = []
    doors_without_zone_relation = []
    exits_report = [
        {
            "kind": "stair_zone",
            "guid": z,
            "zone": zinfo[z]["label"],
            "basis": "stair_groups" if z in by_group else
                     "default_stair_zone_keywords" if default_stairs else "stair_zone_keywords",
            "matched_keyword": stair_hits.get(z),
            "auto_detected": default_stairs and z not in by_group,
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
        way = span(b, e, c, float(dd.get("width") or 0.8), float(w.get("begThickness") or 0.3), sides,
                   number_of.get(((dd.get("ownerElementId") or {}).get("guid") or "").lower()))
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
            unwalked.append((way, listed))
        elif blocked_ext:
            # Undesignated one-sided (exterior) doors are not exits and are blocked during pathfinding so paths cannot
            # step outside through them or use them as shortcuts.
            touched_by_blocked_door.update(z for z in way.zones if z in zinfo)
            undesignated_exterior_doors.append(listed)
            unwalked.append((way, listed))
        else:
            ways.append(way)
            way_names[id(way)] = (f"door {door_id or dgid}", len(set(sides)) > 1)
            host_of[id(way)] = dd["ownerElementId"]["guid"]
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
    passage_report = []
    for n, p in enumerate(passages or []):
        x, y, width = (p.get(k) for k in ("x", "y", "width_m"))
        if not all(isinstance(v, (int, float)) for v in (x, y, width)) or width <= 0:
            raise ac.ArchicadDataError("Each passage needs x, y and a positive width_m in metres.")
        host, wall_assumed = _passage_wall(p, width, segs)
        if host is None:
            raise ac.ArchicadDataError(f"No straight wall at passage ({x}, {y}). Give a point on the wall that people "
                                       "walk through, in project metres.")
        b, e, thickness, _ = segs[host]
        ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
        ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
        way = span(b, e, (x - b["x"]) * ux + (y - b["y"]) * uy, width, thickness, [], host)
        way.exit = bool(p.get("exit"))
        ways.append(way)
        way_names[id(way)] = (f"passage {n}", False)
        pzones = sorted(zinfo[z]["label"] for z in way.zones if z in zinfo)
        passage_report.append({"x": x, "y": y, "width_m": width, "exit": way.exit, "assumed": True,
                               "wall": wall_names[host]["guid"], "wall_id": wall_names[host]["id"],
                               "wall_assumed": wall_assumed, "zones": pzones})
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
    in_stairs = [(c, None) for z in stairs for c in zone_cells[z]]
    on_lines = in_stairs + [(c, way) for way in ways if way.exit for c in way.line]
    closed: dict[tuple, list[int]] = {}  # places on the line of an exit that another wall closes off
    start = list(in_stairs)
    for way in ways:
        if not way.exit:
            continue
        line = {c: _closing_walls(way, c, segs, cell_m, xmin, ymin) for c in way.line}
        closed.update({(c, way): walls_there for c, walls_there in line.items() if walls_there})
        clear = [c for c, walls_there in line.items() if not walls_there]
        if not clear:  # a wall runs within half a cell of the line: start beside it, on this side of that wall
            clear = [c for c in way.cells
                     if abs((ymin + (c[1] + 0.5) * cell_m - way.at[1]) * way.dir[0]
                            - (xmin + (c[0] + 0.5) * cell_m - way.at[0]) * way.dir[1]) <= cell_m
                     and not _closing_walls(way, c, segs, cell_m, xmin, ymin)]
        start += [(c, way) for c in clear]
    def door_list(items: list[dict]) -> str:
        return "; ".join(f"id={d['id'] or '(no id)'} guid={d['door']} at ({d['x']}, {d['y']}) zones={d['zones']}"
                         for d in items)

    if not on_lines:
        msg = ("No designated exits found on this story. Specify exit doors with exit_doors (door GUID or Element ID) "
               "or exit_door_keywords, mark a passage with exit: true, or match stair zones with stair_zone_keywords.")
        if lifts:
            msg += (" Zones not taken as stairs, because their names match the default stair keywords only through a "
                    f"word for a lift: {sorted(zinfo[z]['label'] for z in lifts)}. If one of them is a stair, name it "
                    "with stair_zone_keywords.")
        if undesignated_exterior_doors:
            msg += f" Candidate exterior doors (one-sided, not designated): {door_list(undesignated_exterior_doors)}."
        if doors_without_zone_relation:
            msg += (" Doors with no zone relation, blocked: Archicad did not report which zone they belong to (a zone "
                    "may not reach the wall, its layer may be hidden, or no zone is placed there). Ask the user to "
                    "check them, and pass one in exit_doors if it is a way out: "
                    f"{door_list(doors_without_zone_relation)}.")
        raise ac.ArchicadDataError(msg)
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0)] + [(a, b, math.sqrt(2)) for a in (1, -1) for b in (1, -1)]

    def search(walls_in_strips: bool) -> tuple[dict, dict]:
        """Distance from the exits to every place, and the place each one is reached from."""
        sources = start if walls_in_strips else on_lines
        best: dict[tuple, float] = {n: 0.0 for n in sources}
        parent: dict[tuple, tuple] = {}
        heap = [(0.0, i, n) for i, n in enumerate(sources)]  # i keeps the heap from comparing ways
        count = len(heap)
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
                if way is None:
                    if ((x, y), nb) in blocked:
                        continue  # zones that touch along a wall are still connected only through its doors
                elif walls_in_strips and ((x, y), nb) in way.blocked:
                    continue
                steps.append((w * cell_m, (nb, way)))
            for length, nxt in steps:
                if dcur + length < best.get(nxt, math.inf):
                    best[nxt] = dcur + length
                    parent[nxt] = node
                    count += 1
                    heapq.heappush(heap, (dcur + length, count, nxt))
        return best, parent

    best, parent = search(walls_in_strips=True)
    dist = {c: v for (c, way), v in best.items() if way is None}
    relaxed: tuple[dict, dict] | None = None

    def walls_in_front(cells: list) -> str:
        """For cells with no path: a warning on the walls, other than its own, that a door or passage on the way would
        have to go through, each with a point on it to give as a passage. A wall with a door there that is not walked
        through is reported by that door. Empty when that is not what cuts the path."""
        nonlocal relaxed
        if not closed and not any(way.blocked for way in ways):
            return ""
        relaxed = relaxed or search(walls_in_strips=False)
        loose, parent = relaxed
        cut = next((c for c in cells if c not in dist and (c, None) in loose), None)
        if cut is None:
            return ""
        node, found = (cut, None), {}
        while node in parent:
            previous = parent[node]
            (a, way), (c, way_before) = node, previous
            if way is not None and way is way_before:
                for number in way.blockers.get((c, a), ()):
                    found.setdefault(number, way)
            node = previous
        for number in closed.get(node, ()):
            found.setdefault(number, node[1])
        def passage_at(number: int, at: tuple, width: float) -> str:
            b, e, _, centre = segs[number]
            ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"]) or 1.0
            ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
            s = max(0.0, min(ln, (at[0] - b["x"]) * ux + (at[1] - b["y"]) * uy))
            # The point in the middle of the wall body, so that no neighbouring wall is picked for it.
            x, y = b["x"] + ux * s - uy * (centre or 0.0), b["y"] + uy * s + ux * (centre or 0.0)
            return f"passage x={round(x, 3)}, y={round(y, 3)}, width_m={round(width, 3)}"

        texts, shut = [], []
        for number, way in sorted(found.items()):
            there = [(other, door) for other, door in unwalked if other.number == number and abs(
                (other.at[0] - way.at[0]) * way.dir[0] + (other.at[1] - way.at[1]) * way.dir[1])
                < (other.width + way.width) / 2 - 0.02]
            if there:
                shut += [f"door id={door['id'] or '(no id)'} guid={door['door']} "
                         f"({passage_at(number, other.at, other.width)})" for other, door in there]
                continue
            guess = ("; the side of its body or of the door's wall could not be read, so it may be part of the door's "
                     "own wall") if _same_wall(way, segs, number) is None else ""
            texts.append(f"wall id={wall_names[number]['id'] or '(no id)'} guid={wall_names[number]['guid']} "
                         f"({passage_at(number, way.at, way.width)}{guess})")
        out = ""
        if shut:
            out += (". A door that is not designated as an exit stands in front of a door or passage on the way: "
                    f"{'; '.join(dict.fromkeys(shut))}. If people walk through it, give that point in passages; if it is itself "
                    "the way out, pass it in exit_doors")
        if texts:
            out += (f". A wall with no opening stands in front of a door or passage on the way: {'; '.join(texts)}. If "
                    "the space between that wall and the door is narrow, first run again with a smaller cell_m. If "
                    "people can walk through the wall there, ask the user and add that passage")
        return out
    def outline_past_wall(cells: list) -> str:
        """For a zone with cells both with and without a path: a warning when all those without lie just across a wall
        line from the rest, as where the zone outline runs a little past a wall. Empty otherwise."""
        inside = set(cells)
        stuck = [c for c in cells if c not in dist]
        across = {blocked[(c, n)] for c in stuck for i, j, _ in moves
                  if (n := (c[0] + i, c[1] + j)) in inside and n in dist and (c, n) in blocked}
        if not across or not all(any(
                _distance({"x": xmin + (c[0] + 0.5) * cell_m, "y": ymin + (c[1] + 0.5) * cell_m}, segs[n][0], segs[n][1])
                <= segs[n][2] / 2 + cell_m for n in across) for c in stuck):
            return ""
        named = "; ".join(f"id={wall_names[n]['id'] or '(no id)'} guid={wall_names[n]['guid']}" for n in sorted(across))
        return (f"no path to an exit from {len(stuck)} of the {len(cells)} cells of this zone: they are cut off between "
                f"the line of wall {named} and the zone outline, which runs past it. Move the outline back to the wall "
                "face, update the zone and run again")

    # Distances run between cell centres; add the two half cells at the ends so that rounding never under-reports.
    allowance = cell_m * math.sqrt(2)
    overlaps, overlap_warnings = zone_overlaps({z: zrows[z]["details"] for z in zinfo})
    rows = []
    farthest: dict[str, tuple[int, int]] = {}  # the cell each max_walking_m is measured from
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
        if worst is not None:
            farthest[z] = far
        row = {"zone": i["label"], "guid": z, "max_walking_m": None if worst is None else round(worst, 2),
               "farthest_point": {"x": round(xmin + (far[0] + 0.5) * cell_m, 2), "y": round(ymin + (far[1] + 0.5) * cell_m, 2)}}
        if worst is None:
            near = {z} | {owner[c] for c in cells}
            if past := outline_past_wall(cells):
                row["warning"] = past
            elif near & connected:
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
            if not past:
                row["warning"] += walls_in_front(cells)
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
            f"(電梯, 升降機, 昇降機, 升降梯, 昇降梯, 扶梯, 電動梯, elevator, lift): "
            f"{sorted(zinfo[z]['label'] for z in lifts)}. If one of them is a stair, name it with stair_zone_keywords"
            + (", or with stair_groups for the repeated distance." if repeated_distance else "."))
    stopped = [(way, set(way.blocked.values())) for way in ways]
    stopped += [(way, set(walls_there)) for (_, way), walls_there in closed.items()]
    guessed = sorted({n for way, numbers in stopped for n in numbers if _same_wall(way, segs, n) is None})
    if guessed:
        door_warnings.append(
            "Assumption: the side of the wall body could not be read (no 3D box, or a hidden layer) for a wall below or "
            "for the wall of a door or passage next to it, so each is taken as a wall of its own that blocks the way "
            "there. Distances may be too long, or a path missing. Check: "
            + "; ".join(f"id={wall_names[n]['id'] or '(no id)'} guid={wall_names[n]['guid']}" for n in guessed) + ".")
    if any(p["wall_assumed"] for p in passage_report):
        door_warnings.append(
            "Assumption: for passage(s) marked wall_assumed the side of a wall body could not be read, so which wall was "
            "opened is a guess (the reference line was taken as its middle). Check wall / wall_id with the user.")
    if doors_without_zone_relation:
        door_warnings.append(
            f"{len(doors_without_zone_relation)} door(s) are blocked during pathfinding because Archicad did not report "
            "which zone they belong to (doors_without_zone_relation). A zone may not reach the wall, its layer may be "
            "hidden, or no zone is placed there: ask the user to check. Their zones only name the zones found next to "
            "the door in plan. Distances may be too long, or a path missing. Pass a door that is a way out in "
            "exit_doors. For one that people walk through inside the building, fix the zones and run again, or give its "
            "x, y and width_m in passages.")
    def local(p: dict) -> tuple:
        return (p["x"] - xmin, p["y"] - ymin)

    def grid_path(cell: tuple) -> list:
        """The cells from one to the nearest exit on the grid."""
        node, out = (cell, None), []
        while node in parent:
            node = parent[node]
            out.append(node[0])
        return out

    # Curved, polygonal and curtain walls block nothing on the grid: say where a reported distance runs through one.
    def walls_not_blocking(failed: list | None) -> egress_unseen.Unseen:
        unseen = egress_unseen.Unseen(egress_unseen.read(gw, port, idx, all_walls, failed), cell_m, (xmin, ymin))
        for way in ways:
            if id(way) in host_of:
                unseen.add_door(host_of[id(way)], local({"x": way.at[0], "y": way.at[1]}), way.dir, way.width)
        return unseen

    walking_warnings: list[str] = []

    def check_walking_paths(unseen: egress_unseen.Unseen) -> None:
        if unread := [w for w in unseen.walls if not w.placed]:
            walking_warnings.append(
                f"Walking distance: the position of {len(unread)} wall(s) could not be read, so no path was checked "
                "against them and a distance may be too short: "
                + "; ".join(f"id={w.name or '(no id)'} guid={w.guid}" for w in unread[:egress_unseen.LISTED])
                + (" and more." if len(unread) > egress_unseen.LISTED else "."))
        for row in rows:  # longest first
            if not unseen.placed or (far := farthest.get(row["guid"])) is None:
                continue
            route = egress_routes.Line([((x + 0.5) * cell_m, (y + 0.5) * cell_m) for x, y in [far, *grid_path(far)]])
            numbers = unseen.not_clear_of(route)
            if met := sorted((unseen.listed(n) for n in numbers), key=lambda w: w["guid"]):
                row["max_walking_through_walls"] = [w["guid"] for w in met]
                names = "; ".join(f"id={w['id'] or '(no id)'} guid={w['guid']} ({w['kind']})" for w in met)
                walking_warnings.append(
                    f"Zone {row['zone']}: the path of max_walking_m ({row['max_walking_m']} m) goes through {names}. "
                    "Curved, polygonal and curtain walls do not block, so the distance can be too short: measure it by "
                    "hand.")

    # The check is an addition: whatever goes wrong in it, the distances and the repeated distance stand. Only the walls
    # that the repeated distance needs itself are read as before, outside of this.
    failed: list = []  # why the curtain walls could not be listed or read
    unseen = walls_not_blocking(failed) if repeated_distance else None
    checked = unseen
    try:
        if checked is None:
            checked = walls_not_blocking(failed)
        if failed:
            walking_warnings.append(
                f"Walking distance: curtain walls were not checked because they could not be read ({failed[0]}), so "
                "a distance may be too short.")
        check_walking_paths(checked)
    except Exception as error:
        walking_warnings.append(
            "Walking distance: the paths could not be checked against curved, polygonal or curtain walls "
            f"({type(error).__name__}: {error}), so a distance may be too short.")
    repeated, unseen_warnings = None, []
    if repeated_distance:
        def make_space() -> egress_space.Space:
            """The walkable floor: walls and what each door or passage opens are judged as for the walking distance."""
            openings = [egress_space.Opening(
                (way.at[0] - xmin, way.at[1] - ymin), way.dir, way.width, way.host[2], way.host[3],
                frozenset(n for n in range(len(segs)) if _same_wall(way, segs, n) is True), *way_names[id(way)])
                for way in ways]
            return egress_space.Space(
                {z: [[local(p) for p in ring] for ring in [i["outline"], *i["holes"]] if len(ring) >= 3]
                 for z, i in zinfo.items()},
                [egress_space.Wall(local(b), local(e), thickness, centre) for b, e, thickness, centre in segs],
                openings, 2 * cell_m,
                egress_repeat.MIN_CLEAR_M if repeat_min_clear_m is None else repeat_min_clear_m)

        floor = egress_repeat.Floor(
            cell_m, (xmin, ymin), zone_cells, make_space, [{"guid": n["guid"], "id": n["id"]} for n in wall_names],
            grid_path, lambda c: zinfo[owner[c]]["label"] if c in owner else None, unseen)
        repeated, per_zone = egress_repeat.repeated_distances(
            floor, ways, {z: zinfo[z]["label"] for z in stairs}, exit_ways, [r["guid"] for r in rows], same_zone,
            stair_groups, limit_m, repeat_limit_m, repeat_separation_m, repeat_min_clear_m,
            "The curtain walls could not be read, so they cannot be ruled out and no repeated length is given; this is "
            "not a pass. Check the connection to Archicad and Tapir and run again, or measure by hand."
            if failed else None)
        repeated["zones_joined_without_door"] = [
            [zinfo[z]["label"] for z in pair] for pair in repeated.get("zones_joined_without_door", [])]
        unseen_warnings = unseen.warnings()
        for row in rows:
            row["repeated"] = per_zone[row["guid"]]
        repeated["zones_lacking_a_second_stair"] = [
            row["zone"] for row in rows  # a zone too small to have a sample point has not been checked either
            if row["repeated"]["points_with_one_stair"] + row["repeated"]["points_with_no_stair"]
            or not row["repeated"]["sample_points"]]
        repeated["zones_with_points_not_determined"] = [
            row["zone"] for row in rows if row["repeated"].get("points_not_determined")]
    if checked and (spoiled := [w for w in checked.walls if w.doors_unread]):  # asked for by either distance
        walking_warnings.append(
            "Walking distance: the door data of curtain wall(s) "
            + "; ".join(f"id={w.name or '(no id)'} guid={w.guid}" for w in spoiled)
            + " could not be read, so their doorways could not be confirmed.")
    out = {"story": {"index": idx, "name": st.get("name")}, "status": STATUS, "cell_m": cell_m, "limit_m": limit_m,
            "grid_allowance_m": round(allowance, 3),
            "warnings": ac.zone_layer_warnings(gw, port, idx) + overlap_warnings + door_warnings + walking_warnings + unseen_warnings,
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
                     "doors and at the given passages, each of which opens only the wall it is in; elements of the Opening "
                     "tool are only counted "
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
                               repeat_separation_m: float | None = None,
                               repeat_min_clear_m: float | None = None) -> dict:
        """Walking distance review data for one story: approximate shortest path on a grid from every part of each
        zone, through interior doors, to the nearest designated exit only (stair zones matched by stair_zone_keywords
        or default stair keywords, doors into them, doors designated via exit_doors by GUID or Element ID, doors whose
        library part matches exit_door_keywords, and passages with exit true). One-sided exterior doors that are not
        designated are blocked and listed in undesignated_exterior_doors. Doors that are not designated and have no
        zone relation in Archicad (a zone may not reach the wall, be hidden or be missing) are blocked too and listed
        in doors_without_zone_relation; ask the user about them and do not call them exterior. exits lists every
        recognized exit and its basis. The default stair keywords ignore words for a lift or escalator (電梯, 升降機,
        昇降機, 升降梯, 昇降梯, 扶梯, 電動梯, elevator, lift), so 「電梯間」 and 「1樓電梯間」 are not stairs, while
        「樓梯電梯間」 and a name starting with 「樓電梯」 are; zones left out are named in warnings. Reports the worst distance per zone and the farthest point, flagged against limit_m if
        given. passages ([{"x", "y", "width_m", "exit"}], project metres) adds ways through a wall that are not doors;
        exit true when it leads outside. Each opens the wall the point is in, returned as wall and wall_id
        (wall_assumed: the choice rests on a guess because a wall body could not be read), and no other: where a wall with no opening stands in front of a door, the zone's warning names it, and it needs a
        passage of its own if people walk through it. Walls are told apart by where their bodies lie; where that
        cannot be read they block and warnings say it is an assumption. Not caught, with no warning: a way through the
        joint of a wall in front of a door drawn in two pieces on different reference lines, and a wall behind an exit
        or stair door, so have the user confirm that exit doors are not sealed off. Passages are the user's assumption and are not checked against
        the model. Read-only;
        status is always pending, never a verdict. repeated_distance true adds the repeated walking distance to two
        stairs (建築技術規則建築設計施工編第 95 條第 2 項): repeated per zone, repeated_distance for the story. It is
        worked out on the drawn geometry, not on the grid: the zones and doorways less the bodies of the walls. Two
        routes count as separate where they are more than repeat_separation_m apart (default 2); gaps narrower than
        repeat_min_clear_m (default 0.6; 0 closes none) count as closed, doorways never. Both are project defaults, not
        figures from the code, so say which were used. limit_m also decides which stairs may be paired; repeat_limit_m
        is the limit for the repeated length (default half of limit_m). stair_groups ([{"name", "zones", "doors",
        "passages"}]) says which exits are one stair. A zone may list places where max_walking_m goes through and the
        repeated distance does not (closed_gaps_in_the_way, only_on_walking_grid): tell the user that the two figures
        do not agree there. Points without a figure are counted, never given as 0. Curved, polygonal and
        curtain walls do not block: where a path meets one, no repeated length is given (unseen_walls_in_the_way), but
        max_walking_m goes through it. Whether or not repeated_distance is on, a zone whose max_walking_m path goes
        through such a wall lists it in max_walking_through_walls and in warnings."""
        return check_walking_distance_impl(gateway_provider(), port, story, cell_m, limit_m, stair_zone_keywords,
                                           exit_door_keywords, exit_doors, exclude_zone_keywords, passages,
                                           repeated_distance, stair_groups, repeat_limit_m, repeat_separation_m,
                                           repeat_min_clear_m)

    return add_tools(server, [(check_walking_distance, "Check Walking Distance")])
