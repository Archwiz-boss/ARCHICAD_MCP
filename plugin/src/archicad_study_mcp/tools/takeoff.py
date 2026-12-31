"""Quantity takeoff base records (batch 2b). Methods: domain/zone-takeoff-archicad.md and
domain/partition-takeoff-archicad.md. Every quantity carries its source; nothing is rounded before summing."""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.archicad import heights
from archicad_study_mcp.archicad.heights import ZONE_TOP_PROPERTY, story_levels, wall_bases, zone_tops
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit, same_zone_report
from archicad_study_mcp.tools.stories import resolve_story

RELATION_BATCH = 50
ROUND_KEYWORDS = ["圓", "round", "circle", "circular", "ø"]
MAX_ZONES = 1000
OVERLAP_MIN_M2 = 0.25
REACH_MIN_M = 0.01
ABOVE_TOP_MIN_M = 0.001  # float noise only, not a building tolerance


def _on_story(gw, port, etype: str, idx: int, fields: list[str],
              others: dict[str, dict] | None = None) -> tuple[list[str], dict[str, dict], int]:
    """Elements whose home story is idx. The readable rest goes into others, when given."""
    guids = ac.elements_by_type(gw, port, etype)
    keep, rows, bad = [], {}, 0
    for gid, row in zip(guids, ac.details_of(gw, port, guids, fields)):
        if "error" in row:
            bad += 1
            continue
        if row.get("floorIndex") is None or int(row["floorIndex"]) != idx:
            if others is not None:
                others[gid] = row
            continue
        keep.append(gid)
        rows[gid] = row
    return keep, rows, bad


def _relations(gw, port, guids: list[str], key: str) -> dict[str, dict | None]:
    out: dict[str, dict | None] = {}
    for part in ac.chunks(guids, RELATION_BATCH):
        res = gw.tapir(port, "GetRelationsOfElements", {"elements": [ac.eid(x) for x in part]})
        rels = res.get("relations", [])
        if len(rels) != len(part):
            raise ac.ArchicadDataError("GetRelationsOfElements results not aligned with the input.")
        for gid, rel in zip(part, rels):
            out[gid] = rel.get(key) if isinstance(rel, dict) else None
    return out


def _sides(rel: dict | None) -> list[str]:
    return [s for s in (((rel or {}).get(k) or {}).get("guid") for k in ("fromRoom", "toRoom")) if s]


def _relation_warnings(gw, port, idx: int, zones: list[str], openings: dict[str, dict], orel: dict) -> list[str]:
    """Why zone relations may be incomplete for one story: hidden layers, or no opening related to any zone."""
    try:
        out = ac.zone_layer_warnings(gw, port, idx)
    except Exception as e:  # only a reminder: the results already read stay
        out = [f"Whether zones are on hidden layers was not checked, because a read failed ({type(e).__name__}: {e}). Archicad "
               "does not relate doors and windows to hidden zones, so this result may be incomplete."]
    if zones and openings and not any(_sides(orel.get(g)) for g in openings):
        out.append("None of the doors and windows on this story is related to a zone. Check that the "
                   "zones reach the walls and that their layers are shown before using these results.")
    return out


def other_story_openings(gw, port, idx: int, others: dict[str, dict], zones: dict[str, dict],
                         openings: dict[str, dict], orel: dict,
                         tops: dict[str, tuple[float | None, str | None]], levels: dict,
                         zones_unread: int) -> tuple[dict, list[str]]:
    """Doors and windows left out although they may belong to these zones (guid -> details): those with another home story
    that Archicad relates to one of them or that reach their height, and those of this story with no zone on either side
    in a wall of another story. Archicad relates an opening only to zones of the stories it is shown on, so the height is
    checked too, against the tops of zone_tops. An opening that only may reach a zone whose top is missing counts in
    height_unknown. This is only a reminder: when one of its own reads fails, or no zone is left because zones (zones_unread) could
    not be read, the list is null, not empty, with a warning."""
    report_note = ("Not counted here. related_zone: the home story is another one, but Archicad relates the opening to a zone "
                   "of this story. reaches_zone_height: the home story is another one and the opening reaches the height of "
                   "the zones here; the plan position is not checked. no_zone_relation: an opening of this story in a wall "
                   "of another story, with no zone on either side. The list shows at most 300.")

    def not_checked(why: str) -> tuple[dict, list[str]]:
        return ({"count": None, "openings": None, "truncated": None, "height_unknown": None, "wall_story_unknown": None,
                 "not_checked": why},
                [f"Doors and windows left out because of a story were not checked, because {why}. other_story_openings is null, "
                 "which does not mean there are none. The other results do not need this check."])

    if not zones and zones_unread:
        return not_checked(f"{zones_unread} zones could not be read and no other zone is left to compare them with")
    if not zones:
        return same_zone_report([], report_note) | {"height_unknown": 0, "wall_story_unknown": 0}, []
    inside = {z.lower() for z in zones}
    lone = [g for g in openings if not _sides(orel.get(g))]
    owner = {g: ((others[g].get("details") or {}).get("ownerElementId") or {}).get("guid") for g in others} \
        | {g: openings[g]["owner"] for g in lone}
    walls = {w.lower(): w for w in owner.values() if w}
    try:
        rel = _relations(gw, port, list(others), "openingRelations")
        wall_rows = dict(zip(walls, ac.details_of(gw, port, list(walls.values()), ["floorIndex", "details"])))
    except Exception as e:
        return not_checked(f"a read failed ({type(e).__name__}: {e})")
    bases = heights.wall_bases(wall_rows, idx, levels)
    lines = heights.story_lines_above(levels, idx)
    spans = [heights.zone_span(d, tops.get(z, (None, None))[0], lines) for z, d in zones.items()]
    rows, unknown, wall_unknown, compared = [], 0, 0, False

    def add(g, o, floor, reason):
        rows.append({"guid": g, "type": o.get("type"), "id": o.get("id"),
                     "floor_index": None if floor is None else int(floor), "reason": reason})

    for g, o in others.items():
        if any(s.lower() in inside for s in _sides(rel.get(g))):
            add(g, o, o.get("floorIndex"), "related_zone")
            continue
        compared = True
        d = o.get("details") or {}
        base, base_err = bases.get((owner[g] or "").lower(), (None, "wall base missing"))
        op_bottom, op_top, lacking = heights.opening_span(base, d.get("sillHeight"), d.get("height"), base_error=base_err)
        if lacking is not None:
            unknown += 1
            continue
        if any(heights.span_overlap(op_bottom, op_top, low, sure) > REACH_MIN_M for low, sure, _ in spans):
            add(g, o, o.get("floorIndex"), "reaches_zone_height")
        elif any(heights.span_overlap(op_bottom, op_top, low, most) > REACH_MIN_M for low, _, most in spans):
            unknown += 1
    for g in lone:
        floor = wall_rows.get((owner[g] or "").lower(), {}).get("floorIndex")
        if floor is None:
            wall_unknown += 1
        elif int(floor) != idx:
            add(g, openings[g], idx, "no_zone_relation")

    n = {k: sum(r["reason"] == k for r in rows) for k in ("related_zone", "reaches_zone_height", "no_zone_relation")}
    end = "are not counted (other_story_openings). Check them before using these results."
    warnings = []
    if n["related_zone"]:
        warnings.append(f"{n['related_zone']} doors and windows with another home story belong to zones of this story and {end}")
    if n["reaches_zone_height"]:
        warnings.append(f"{n['reaches_zone_height']} doors and windows with another home story reach the height of the zones "
                        f"on this story and {end}")
    if n["no_zone_relation"]:
        warnings.append(f"{n['no_zone_relation']} doors and windows of this story, in walls of another story, have no zone on "
                        f"either side and {end} The wall may be shown on its home story only.")
    if wall_unknown:
        warnings.append(f"{wall_unknown} doors and windows of this story have no zone on either side and the story of their wall "
                        "could not be read (wall_story_unknown), so it is unknown whether they were left out because of it.")
    if unknown:
        warnings.append(f"{unknown} doors and windows with another home story cannot be placed in height (size, sill, wall base, "
                        "story level or zone top missing), so it is unknown whether they reach the zones of this story.")
    no_top = [why for top, why in (tops.get(z, (None, None)) for z in zones) if top is None]
    if compared and no_top:
        warnings.append(f"The top of {len(no_top)} zones could not be read from Archicad ({no_top[0]}), so openings of other "
                        "stories were compared with their zone height instead. height_unknown counts those that start above it but "
                        "below the next story line, or below the zone height plus the floor thickness when that is higher. The "
                        "zones are assumed not to reach past that limit, so openings above it are neither listed nor counted.")
    no_offset = sum(heights.zone_bottom(d)[1] for d in zones.values())
    if compared and no_offset:
        warnings.append(f"The bottom offset of {no_offset} zones is missing; 0 was used to compare them with openings of other "
                        "stories, so other_story_openings may be wrong for them.")
    return same_zone_report(rows, report_note) | {"height_unknown": unknown, "wall_story_unknown": wall_unknown}, warnings


def unread_warnings(zones: int, openings: int) -> list[str]:
    out = []
    if zones:
        out.append(f"{zones} zones could not be read (unreadable.zones). Their story is unknown, so they may belong here: the "
                   "results leave them out, and openings of other stories were not compared with them.")
    if openings:
        out.append(f"{openings} doors and windows could not be read (unreadable.openings). Their story is unknown, so they are "
                   "neither in the results nor in other_story_openings.")
    return out


def zone_overlaps(details: dict[str, dict]) -> tuple[list[dict], list[str]]:
    """Pairs of zones that cover the same place, largest first, with a warning. Neighbours drawn slightly over each other
    are left out: a pair counts from OVERLAP_MIN_M2, or from half of the smaller zone."""
    edges = {z: geo.region_edges(d) for z, d in details.items()}
    area = {z: geo.polygon(d.get("polygonOutline") or [], d.get("polygonArcs"), d.get("holes"))["area_m2"]
            for z, d in details.items()}
    box = {z: (min(min(e[0], e[2]) for e in es), min(min(e[1], e[3]) for e in es),
               max(max(e[0], e[2]) for e in es), max(max(e[1], e[3]) for e in es)) for z, es in edges.items() if es}
    found = []
    for a, b in itertools.combinations(box, 2):
        p, q = box[a], box[b]
        if p[2] <= q[0] or q[2] <= p[0] or p[3] <= q[1] or q[3] <= p[1]:
            continue
        shared = geo.shared_area(edges[a], edges[b])
        if shared > 0.0 and shared >= min(OVERLAP_MIN_M2, area[a] / 2, area[b] / 2):
            found.append((shared, a, b))
    found.sort(key=lambda f: -f[0])

    def info(z):
        d = details[z]
        return {"guid": z, "zone": f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(),
                "height_m": d.get("height"), "area_m2": round(area[z], 2)}

    rows = [{"zones": [info(a), info(b)], "shared_m2": round(s, 2)} for s, a, b in found]
    if not rows:
        return [], []
    return rows, [f"{len(rows)} pairs of zones cover the same place (overlapping_zones), so totals count that area more "
                  "than once. Zones should not overlap: ask the user which one is surplus before using any total."]


def _opening_area(o: dict) -> tuple[float | None, str]:
    w, h = heights.finite_number(o.get("width_m")), heights.finite_number(o.get("height_m"))
    if w is None or h is None:
        return None, "missing size"
    if keyword_hit(o.get("libpart"), ROUND_KEYWORDS):
        return math.pi * w * h / 4, "round: π·w·h/4"
    return w * h, "w·h"


def same_zone_row(o: dict, area: float | None, zone: str, details: dict) -> dict:
    return {k: o[k] for k in ("guid", "type", "id", "libpart", "width_m", "height_m")} | {
        "area_m2": area, "zone": {"guid": zone, "number": details.get("numberStr"), "name": details.get("name")}}


def _openings_on_story(gw, port, idx: int, others: dict[str, dict] | None = None) -> tuple[dict[str, dict], int]:
    out: dict[str, dict] = {}
    bad = 0
    for etype in ("Door", "Window"):
        guids, rows, b = _on_story(gw, port, etype, idx, ["type", "id", "floorIndex", "details"], others)
        bad += b
        for gid in guids:
            d = rows[gid].get("details") or {}
            out[gid] = {"guid": gid, "type": etype, "id": rows[gid].get("id"),
                        "libpart": (d.get("libPart") or {}).get("name"),
                        "owner": ((d.get("ownerElementId") or {}).get("guid")),
                        "width_m": d.get("width"), "height_m": d.get("height"),
                        "center_offset_m": d.get("centerOffset")}
    return out, bad


# ---------------------------------------------------------------- zones

def _clear_heights(given: dict | None, zone_ids: list[str], zone_rows: dict[str, dict], unread: int) -> dict[str, float]:
    """Clear heights (m) by zone GUID, from a mapping keyed by zone GUID or zone number. Anything unclear is refused."""
    by_guid = {z.lower(): z for z in zone_ids}
    out: dict[str, float] = {}
    for key, value in (given or {}).items():
        text = str(key).strip()
        height = heights.finite_number(value)
        if height is None or height <= 0:
            raise ac.ArchicadDataError(f"Clear height of zone '{text}' must be a finite number above 0 (m), not {value!r}.")
        zone = by_guid.get(text.lower())
        if zone is None:
            found = [z for z in zone_ids
                     if str((zone_rows[z].get("details") or {}).get("numberStr") or "").strip() == text]
            if len(found) > 1:
                names = "; ".join(f"{z} ({(zone_rows[z].get('details') or {}).get('name') or ''}, zone height "
                                  f"{(zone_rows[z].get('details') or {}).get('height')})" for z in found)
                raise ac.ArchicadDataError(f"{len(found)} zones on this story have number '{text}'; give the GUID of one "
                                           f"of them: {names}")
            if not found:
                extra = f" ({unread} zones could not be read.)" if unread else ""
                raise ac.ArchicadDataError(f"No zone on this story has GUID or number '{text}'.{extra}")
            zone = found[0]
        if zone in out:
            raise ac.ArchicadDataError(f"Two clear heights were given for one zone ('{text}' is the second).")
        out[zone] = height
    return out


def _round_part(f: float) -> float:
    """Share of a circle or ellipse below the level that is f of its height above its lowest point."""
    c = 1 - 2 * f
    return (math.acos(c) - c * math.sqrt(1 - c * c)) / math.pi


def _below_clear_height(gw, port, idx: int, openings: dict[str, dict], wanted: list[str]) -> dict[str, tuple]:
    """Per opening (bottom above the story, or None and why). Only read for zones with a given clear height."""
    if not wanted:
        return {}
    try:
        rows = dict(zip(wanted, ac.details_of(gw, port, wanted, ["details"])))
        owners = list(dict.fromkeys(openings[o]["owner"] for o in wanted if openings[o]["owner"]))
        walls = dict(zip(owners, ac.details_of(gw, port, owners, ["floorIndex", "details"])))
    except Exception as e:  # the position only limits a deduction; the zone's finish is then left empty
        return {o: (None, f"a read failed ({type(e).__name__}: {e})") for o in wanted}
    out = {}
    for o in wanted:
        wall = walls.get(openings[o]["owner"])
        base, err = heights.wall_base(wall, idx, {idx: 0.0} if wall and wall.get("floorIndex") == idx else
                                      heights.story_levels(ac.stories(gw, port)))
        sill = (rows[o].get("details") or {}).get("sillHeight")
        bottom, _, lacking = heights.opening_span(base, sill, openings[o]["height_m"], base_error=err)
        out[o] = (bottom, lacking)
    return out


def get_zone_takeoff_impl(gw: ArchicadGateway, port: int, story: str | int,
                          exclude_zone_keywords: list[str] | None = None,
                          area_property: str | None = None,
                          clear_heights_m: dict[str, float] | None = None) -> dict:
    table = ac.stories(gw, port)
    st = resolve_story(gw, port, story, table)
    idx = st["index"]
    zone_ids, zone_rows, zone_bad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    if len(zone_ids) > MAX_ZONES:
        raise ac.ArchicadDataError(f"{len(zone_ids)} zones on one story (limit {MAX_ZONES}).")
    clear = _clear_heights(clear_heights_m, zone_ids, zone_rows, zone_bad)
    kw = list(exclude_zone_keywords or [])
    excluded = []
    zones = []
    for z in zone_ids:
        d = zone_rows[z].get("details") or {}
        label = f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip()
        hit = keyword_hit(label, kw)
        if hit:
            excluded.append({"guid": z, "zone": label, "reason": f"matches '{hit}'"})
        else:
            zones.append(z)

    zrel = _relations(gw, port, zones, "zoneRelations")
    same = ac.guid_spelling(zone_ids)
    others: dict[str, dict] = {}
    openings, opening_bad = _openings_on_story(gw, port, idx, others)
    for o in openings.values():  # here, not in the reader: the section preview uses it too
        o |= {k: heights.finite_number(o[k]) for k in ("width_m", "height_m", "center_offset_m")}
    orel = _relations(gw, port, list(openings), "openingRelations")
    warnings_all = _relation_warnings(gw, port, idx, zones, openings, orel)
    other_story, other_warnings = other_story_openings(
        gw, port, idx, others, {z: zone_rows[z].get("details") or {} for z in zones}, openings, orel,
        heights.zone_tops(gw, port, zones if others else []), heights.story_levels(table), zone_bad)
    warnings_all += unread_warnings(zone_bad, opening_bad) + other_warnings
    unused = [z for z in clear if z not in zones]
    if unused:
        warnings_all.append(f"{len(unused)} zones with a given clear height are excluded by the keywords, so it was not used.")
    over = []
    for z in zones:
        d = zone_rows[z].get("details") or {}
        zone_height = heights.finite_number(d.get("height"))
        if z in clear and zone_height is not None and clear[z] > zone_height:
            label = f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip() or z
            over.append(f"{label}: clear height {clear[z]:g} m, zone height {zone_height:g} m")
    if over:
        warnings_all.append(f"The given clear height is above the zone height for {len(over)} zones ({'; '.join(over)}). "
                            "Ask the user to confirm the values are in metres. They were used as given.")
    overlaps, overlap_warnings = zone_overlaps({z: zone_rows[z].get("details") or {} for z in zones})
    warnings_all += overlap_warnings
    unrelated: dict[str, list[dict]] = defaultdict(list)  # owner wall -> openings with no zone on either side
    for oid, o in openings.items():
        if o["owner"] and not _sides(orel.get(oid)):
            unrelated[same(o["owner"])].append(o)
    zone_openings: dict[str, list[str]] = defaultdict(list)
    for oid, rel in orel.items():
        for zg in dict.fromkeys(map(same, _sides(rel))):  # once per zone, also when the zone is on both sides
            zone_openings[zg].append(oid)

    prop_vals: dict[str, object] = {}
    prop = None
    if area_property:
        prop = ac.resolve_property(gw, port, area_property, {})
        for z, cells in zip(zones, ac.property_values(gw, port, zones, [prop["guid"]], True, availability=True)):
            prop_vals[z] = ac.value_or_error(cells[0])
        warnings_all += ac.unreadable_warning(
            prop_vals.values(), "zones", prop["ref"], "Their area_property holds the error instead of an area; do not "
            "count it as zero or empty. polygon_area_m2 and the totals come from the zone polygon and do not use it.")

    placed = _below_clear_height(gw, port, idx, openings, list(dict.fromkeys(
        o for z in zones if z in clear for o in zone_openings.get(z, []))))
    rows, totals, same_zone = [], defaultdict(float), []
    for z in zones:
        d = zone_rows[z].get("details") or {}
        warnings: list[str] = []
        poly = geo.polygon(d.get("polygonOutline") or [], d.get("polygonArcs"), d.get("holes"))
        height = heights.finite_number(d.get("height"))
        if height is None:
            warnings.append("zone height missing")
        rel = zrel.get(z)
        if rel is None:
            warnings.append("no zone relations")
        wall_parts = (rel or {}).get("wallParts") or []
        boundary_walls: dict[str, float] = defaultdict(float)
        lost: dict[str, dict] = {}
        for wp in wall_parts:
            w = same(ac.guid_of(wp))
            if w:
                lo, hi = sorted((float(wp.get("begDistance", 0)), float(wp.get("endDistance", 0))))
                boundary_walls[w] += hi - lo
                for o in unrelated.get(w, []):
                    c = o["center_offset_m"]
                    if c is None or lo <= c <= hi:
                        lost[o["guid"]] = o
        if lost:
            warnings.append(f"{len(lost)} openings on the bounding walls have no zone relation (hidden zone layer?); "
                            "baseboard_m and wall_finish_m2 are left empty because they would be too large")
        if rel is not None and not wall_parts:
            warnings.append("no bounding walls (wallParts empty)")
        on_boundary, off_boundary = [], []
        for oid in zone_openings.get(z, []):
            o = openings[oid]
            bounds = same(o["owner"]) in boundary_walls
            (on_boundary if bounds else off_boundary).append(o)
            ends = list(map(same, _sides(orel[oid])))
            if len(ends) == 2 and ends[0] == ends[1]:
                same_zone.append(same_zone_row(o, _opening_area(o)[0], z, d) | {"on_boundary": bounds})
        door_width = 0.0
        opening_area = 0.0
        opening_rows = []
        finish_height = clear.get(z, height)
        unplaced = 0
        if z in clear:
            floor = heights.zone_bottom(d)[0] + heights.zone_floor_thickness(d)
            ceiling = floor + clear[z]
        for o in on_boundary:
            area, how = _opening_area(o)
            deducted = area
            if area is None:
                warnings.append(f"opening {o['id'] or o['guid']}: width or height missing; not deducted from "
                                "wall_finish_m2 (a door with a width still shortens baseboard_m)")
            elif z in clear:
                bottom, lacking = placed[o["guid"]]
                full = o["height_m"]
                if bottom is None:
                    deducted = None
                    unplaced += 1
                    warnings.append(f"opening {o['id'] or o['guid']}: how much of it is below the clear height cannot be "
                                    f"worked out ({lacking}); wall_finish_m2 is left empty")
                else:
                    part = max(0.0, min(full, clear[z], ceiling - bottom))
                    if part < full - 1e-9:
                        share = part / full
                        deducted = area * (_round_part(share) if how.startswith("round") else share)
                        warnings.append(f"opening {o['id'] or o['guid']}: only the {part:.3f} m of its height below the "
                                        "clear height is deducted")
            if deducted is not None:
                opening_area += deducted
            if o["type"] == "Door" and o["width_m"] is not None:
                door_width += o["width_m"]
            opening_rows.append({"guid": o["guid"], "id": o["id"], "type": o["type"], "libpart": o["libpart"],
                                 "width_m": o["width_m"], "height_m": o["height_m"], "area_m2": area,
                                 "area_formula": how} | ({"deducted_area_m2": deducted} if z in clear else {}))
        if z in clear and (d.get("bottomOffset") is None or d.get("floorThickness") is None) and on_boundary:
            warnings.append("zone bottom offset or floor thickness missing; 0 was used to place the clear height against "
                            "the openings")
        perim = poly["perimeter_m"]
        xs = [float(p["x"]) for p in d.get("polygonOutline") or []]
        ys = [float(p["y"]) for p in d.get("polygonOutline") or []]
        extent = {"x_m": max(xs) - min(xs), "y_m": max(ys) - min(ys)} if xs else None
        if d.get("polygonArcs"):
            warnings.append("outline has arcs; extent uses vertices only")
        row = {
            "guid": z, "number": d.get("numberStr"), "name": d.get("name"),
            "polygon_area_m2": poly["area_m2"], "perimeter_m": perim,
            "hole_perimeter_m": poly["hole_perimeter_m"],
            "extent_m": extent,
            "height_m": height, "height_source": "zone height (Zone settings), not ceiling height",
            "finish_height_m": finish_height,
            "finish_height_source": "clear height given by the user" if z in clear else "zone height (Zone settings)",
            "boundary_wall_length_m": sum(boundary_walls.values()),
            "boundary_walls": [{"guid": w, "length_m": L} for w, L in boundary_walls.items()],
            "openings_on_boundary": opening_rows,
            "openings_not_on_boundary": [{"guid": o["guid"], "id": o["id"], "owner": o["owner"]} for o in off_boundary],
            "openings_without_relation": [{"guid": o["guid"], "id": o["id"]} for o in lost.values()],
            "baseboard_m": None if lost else perim - door_width,
            "baseboard_formula": "perimeter_m − door widths on boundary",
            "wall_finish_m2": (perim * finish_height - opening_area)
            if finish_height is not None and not lost and not unplaced else None,
            "wall_finish_formula": "perimeter_m × finish_height_m − deducted_area_m2 of openings on boundary"
            if z in clear else "perimeter_m × height_m − opening areas on boundary",
            "volume_m3": (poly["area_m2"] * height) if height is not None else None,
            "warnings": warnings,
        }
        if prop:
            row["area_property"] = {"ref": prop["ref"], "value": prop_vals.get(z)}
            if ac.is_unreadable(prop_vals.get(z)):
                warnings.append("the area property could not be read")
        rows.append(row)
        for k in ("polygon_area_m2", "perimeter_m", "baseboard_m", "wall_finish_m2", "volume_m3"):
            if isinstance(row[k], (int, float)):
                totals[k] += row[k]

    rows.sort(key=lambda r: (str(r["number"] or ""), str(r["name"] or "")))
    return {
        "story": {"index": idx, "name": st.get("name")},
        "units": "SI: m, m², m³; full precision, round only for display",
        "warnings": warnings_all,
        "overlapping_zones": overlaps,
        "zones": rows,
        "zones_without_clear_height": {
            "count": sum(z not in clear for z in zones),
            "zones": [{"guid": z, "number": (zone_rows[z].get("details") or {}).get("numberStr"),
                       "name": (zone_rows[z].get("details") or {}).get("name"),
                       "zone_height_m": heights.finite_number((zone_rows[z].get("details") or {}).get("height"))}
                      for z in zones if z not in clear],
            "reminder": "Wall finish of these zones uses the zone height. Before using it for wall finish or indoor "
                        "scaffolding, ask the user once for the clear heights of all of them (clear_heights_m)."},
        "totals": dict(totals),
        "zones_missing_from_totals": sum(1 for r in rows if r["baseboard_m"] is None or r["wall_finish_m2"] is None),
        "same_zone_both_sides": same_zone_report(
            same_zone, "Archicad gives the same zone on both sides of these openings. The list is for the user to check: it "
                       "shows at most 300 and does not say what was deducted. on_boundary only says whether the owner wall "
                       "bounds the zone. An opening off the boundary is not deducted; one on it is deducted at most once, a door's "
                       "width from baseboard_m and an area from wall_finish_m2, each only when that size is known and "
                       "the quantity is not null."),
        "other_story_openings": other_story,
        "excluded": excluded,
        "unreadable": {"zones": zone_bad, "openings": opening_bad,
                       "area_property": sum(map(ac.is_unreadable, prop_vals.values())),
                       "area_property_not_available": ac.not_available_count(prop_vals.values())},
        "note": ("Perimeter and area come from the zone polygon (arcs included, holes subtracted); compare with "
                 "area_property before summing. An opening is deducted from a zone only when its owner wall bounds "
                 "that zone. height_m is the zone height, not a measured ceiling, and volume_m3 uses it. Wall finish and "
                 "indoor scaffolding use finish_height_m; say in the report where it comes from."),
    }


# ---------------------------------------------------------------- walls

def _walls_above_zone_tops(gw, port, idx: int, walls: list[str], rows: dict[str, dict]) -> tuple[dict, list[str]]:
    """Walls whose top is above the top of a zone of this story that they bound. A wall that cannot be judged is listed in
    unjudged, never counted as not above. When the reads fail (Archicad 25 has no zone relations), the lists are null."""
    try:
        zone_ids, zone_rows, zone_bad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
        rel = _relations(gw, port, zone_ids, "zoneRelations")
        tops = zone_tops(gw, port, zone_ids)
        same = ac.guid_spelling(walls)
        bounds: dict[str, list[str]] = defaultdict(list)
        for z in zone_ids:
            for wp in (rel.get(z) or {}).get("wallParts") or []:
                if (w := same(ac.guid_of(wp))) and z not in bounds[w]:
                    bounds[w].append(z)
        hidden = ac.zone_layer_warnings(gw, port, idx)
    except Exception as e:
        why = f"a read failed ({type(e).__name__}: {e})"
        return ({"count": None, "walls": None, "unjudged": None, "not_checked": why},
                [f"Walls above the adjacent zone tops were not checked, because {why}. walls_above_zone_top is null, which "
                 "does not mean there are none."])
    above, unjudged = [], []
    for w in walls:
        d = rows[w].get("details") or {}
        base, height = heights.finite_number(d.get("bottomOffset")), heights.finite_number(d.get("height"))
        head = {"guid": w, "id": rows[w].get("id")}
        if base is None or height is None:
            unjudged.append(head | {"reason": "wall base or height missing"})
            continue
        if not bounds.get(w):
            unjudged.append(head | {"reason": "no adjacent zone on this story"})
            continue
        higher, unknown = [], []
        for z in bounds[w]:
            zd = zone_rows[z].get("details") or {}
            label = {"guid": z, "zone": f"{zd.get('numberStr') or ''} {zd.get('name') or ''}".strip()}
            top, why = tops.get(z, (None, "not read"))
            if top is None:
                unknown.append(label | {"reason": why})
            elif base + height - top > ABOVE_TOP_MIN_M:
                higher.append(label | {"zone_top_m": top, "above_m": base + height - top})
        if higher:
            above.append(head | {"wall_top_m": base + height, "zones": higher, "zones_top_unknown": unknown})
        elif unknown:
            unjudged.append(head | {"reason": "zone top could not be read", "zones_top_unknown": unknown})
    warnings = list(hidden)
    if above:
        warnings.append(f"{len(above)} walls reach above an adjacent zone top (walls_above_zone_top). Their areas are still "
                        "the whole wall, with all hosted openings deducted.")
    if unjudged:
        warnings.append(f"{len(unjudged)} walls could not be judged against an adjacent zone top "
                        "(walls_above_zone_top.unjudged); do not treat them as not above.")
    no_rel = sum(rel.get(z) is None for z in zone_ids)
    if zone_bad or no_rel:
        warnings.append(f"{zone_bad} zones could not be read and {no_rel} have no zone relations, so walls above their tops "
                        "may be missing from walls_above_zone_top.")
    return ({"count": len(above), "walls": above, "unjudged": unjudged, "not_checked": None,
             "note": "Wall top = bottom offset + height, compared with the zone top Archicad shows, for the zones of this "
                     "story that the wall bounds."}, warnings)


def get_wall_takeoff_impl(gw: ArchicadGateway, port: int, story: str | int,
                          filter_property: str | None = None, include_keywords: list[str] | None = None,
                          exclude_keywords: list[str] | None = None, group_property: str | None = None) -> dict:
    st = resolve_story(gw, port, story)
    idx = st["index"]
    walls, rows, wall_bad = _on_story(gw, port, "Wall", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    cache: dict = {}
    refs = [r for r in (filter_property, group_property) if r]
    resolved = {r: ac.resolve_property(gw, port, r, cache) for r in dict.fromkeys(refs)}
    vals: dict[str, dict[str, object]] = {r: {} for r in resolved}
    if resolved and walls:
        cols = list(resolved)
        for w, cells in zip(walls, ac.property_values(gw, port, walls, [resolved[c]["guid"] for c in cols], True,
                                                      availability=True)):
            for c, cell in zip(cols, cells):
                vals[c][w] = ac.value_or_error(cell)

    inc, exc = list(include_keywords or []), list(exclude_keywords or [])
    if (inc or exc) and not filter_property:
        raise ac.ArchicadDataError("include/exclude keywords need filter_property (e.g. a composite or type property).")

    others: dict[str, dict] = {}
    openings, opening_bad = _openings_on_story(gw, port, idx, others)
    same = ac.guid_spelling(walls)
    hosted: dict[str, list[dict]] = defaultdict(list)
    for o in openings.values():
        if o["owner"]:
            hosted[same(o["owner"])].append(o)
    no_story = 0
    for gid, row in others.items():  # hosted here with another home story: the whole wall counts, so they do too
        floor, d = row.get("floorIndex"), row.get("details") or {}
        if floor is None:
            no_story += 1
            continue
        owner = (d.get("ownerElementId") or {}).get("guid")
        if owner:
            hosted[same(owner)].append({"guid": gid, "type": row.get("type"), "id": row.get("id"),
                                        "libpart": (d.get("libPart") or {}).get("name"), "width_m": d.get("width"),
                                        "height_m": d.get("height"), "home_floor_index": int(floor)})

    kept, skipped = [], []
    for w in walls:
        if rows[w].get("hotlinkId"):
            skipped.append({"guid": w, "reason": "hotlinked"})
            continue
        if filter_property:
            text = vals[filter_property].get(w)
            if inc and ac.is_unreadable(text):
                skipped.append({"guid": w, "reason": f"filter property could not be read ({text['error']})"})
                continue
            text = "" if text is None or ac.is_unreadable(text) else str(text)
            if inc and not keyword_hit(text, inc):
                skipped.append({"guid": w, "reason": f"'{text}' matches no include keyword"})
                continue
            hit = keyword_hit(text, exc)
            if hit:
                skipped.append({"guid": w, "reason": f"'{text}' matches exclude '{hit}'"})
                continue
        kept.append(w)

    out_rows, groups, elsewhere, story_names = [], {}, 0, None
    for w in kept:
        d = rows[w].get("details") or {}
        warnings = []
        if exc and ac.is_unreadable(vals[filter_property].get(w)):
            warnings.append("filter property could not be read, so the exclude keywords were not checked")
        length = geo.wall_length(d) if d.get("geometryType") in (None, "Straight", "Trapezoid") else None
        if length is None:
            warnings.append(f"length not computed for geometryType {d.get('geometryType')}")
        height = d.get("height") if isinstance(d.get("height"), (int, float)) else None
        if height is None:
            warnings.append("wall height missing")
        gross = length * height if length is not None and height is not None else None
        op_rows, op_area = [], 0.0
        for o in hosted.get(w, []):
            a, how = _opening_area(o)
            if a is None:
                warnings.append(f"opening {o['id'] or o['guid']} has no size; not deducted")
            else:
                op_area += a
            op_rows.append({"guid": o["guid"], "id": o["id"], "type": o["type"], "libpart": o["libpart"],
                            "width_m": o["width_m"], "height_m": o["height_m"], "area_m2": a, "area_formula": how})
            if "home_floor_index" in o:
                elsewhere += 1
                if story_names is None:
                    story_names = {s.get("index"): s.get("name") for s in ac.stories(gw, port)}
                op_rows[-1] |= {"home_floor_index": o["home_floor_index"],
                                "home_story": story_names.get(o["home_floor_index"])}
        net = gross - op_area if gross is not None else None
        group = ac.group_label(vals[group_property].get(w)) if group_property else "(all)"
        row = {"guid": w, "id": rows[w].get("id"), "group": group, "length_m": length, "height_m": height,
               "gross_area_m2": gross, "openings": op_rows, "opening_area_m2": op_area, "net_area_m2": net,
               "thickness_m": d.get("begThickness"), "warnings": warnings}
        if filter_property:
            row["filter_value"] = vals[filter_property].get(w)
        out_rows.append(row)
        gtot = groups.setdefault(group, {"walls": 0, "length_m": 0.0, "gross_area_m2": 0.0,
                                         "opening_area_m2": 0.0, "net_area_m2": 0.0, "incomplete": 0})
        gtot["walls"] += 1
        if net is None:
            gtot["incomplete"] += 1
        else:
            gtot["length_m"] += length
            gtot["gross_area_m2"] += gross
            gtot["opening_area_m2"] += op_area
            gtot["net_area_m2"] += net

    read = {r: [vals[r].get(w) for w in walls if not rows[w].get("hotlinkId")] for r in resolved}
    above, above_warnings = _walls_above_zone_tops(gw, port, idx, kept, rows)
    effect = ("Walls without a readable filter property are in 'skipped' with an include filter, and kept with a warning "
              "otherwise; without a readable group property they are in the group '(unreadable)', apart from '(empty)'.")
    opening_warnings = []
    if elsewhere:
        opening_warnings.append(f"{elsewhere} doors and windows with another home story are in walls of this story and are "
                                "deducted from them (home_story in the wall's openings).")
    if opening_bad or no_story:
        opening_warnings.append(f"{opening_bad + no_story} doors and windows could not be read or have no readable home "
                                "story (unreadable.openings). Any of them in these walls is not deducted, so net areas may "
                                "be too large.")
    return {
        "story": {"index": idx, "name": st.get("name")},
        "warnings": [w for r, v in read.items() for w in ac.unreadable_warning(v, "walls", r, effect)] + above_warnings
        + opening_warnings,
        "units": "SI: m, m²; full precision, round only for display",
        "rules": {"filter_property": filter_property, "include_keywords": inc, "exclude_keywords": exc,
                  "group_property": group_property},
        "walls": out_rows,
        "groups": groups,
        "walls_above_zone_top": above,
        "skipped": skipped,
        "unreadable": {"walls": wall_bad, "openings": opening_bad + no_story,
                       "property_values": {r: sum(map(ac.is_unreadable, v)) for r, v in read.items()},
                       "property_not_available": {r: ac.not_available_count(v) for r, v in read.items()}},
        "note": ("Length is the wall reference line, not either face; net area = length × height − areas of doors "
                 "and windows whose owner is this wall. Openings are never assigned by proximity. Round openings "
                 "(library part name contains 圓/round/Ø) use π·w·h/4." + ac.LABEL_NOTE),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_zone_takeoff(port: int, story: str, exclude_zone_keywords: list[str] | None = None,
                         area_property: str | None = None, clear_heights_m: dict[str, float] | None = None) -> dict:
        """Per-zone takeoff base records for one story: polygon area and perimeter, zone height, bounding walls,
        doors/windows on the zone boundary, and derived baseboard length, wall-finish area and volume, each with
        its formula. clear_heights_m maps a zone GUID or zone number to the clear height the user gave (m); wall finish
        then uses it and deducts openings only below it, volume still uses the zone height, and zones without one are
        listed in zones_without_clear_height. Warns when zones overlap, because totals then count the same area more than once.
        same_zone_both_sides lists openings to check, not what was deducted. Read-only. Use for finishes, baseboards, room tables and indoor scaffolding."""
        return get_zone_takeoff_impl(gateway_provider(), port, story, exclude_zone_keywords, area_property,
                                     clear_heights_m)

    def get_wall_takeoff(port: int, story: str, filter_property: str | None = None,
                         include_keywords: list[str] | None = None, exclude_keywords: list[str] | None = None,
                         group_property: str | None = None) -> dict:
        """Per-wall takeoff for one story: reference-line length, height, gross area, hosted door/window areas
        and net area (openings of other home stories in the same wall are deducted too), filtered and grouped by property values (e.g. partition wall composites). Areas are always the
        whole wall; walls_above_zone_top lists walls higher than an adjacent zone top, and those that cannot be judged.
        Read-only."""
        return get_wall_takeoff_impl(gateway_provider(), port, story, filter_property, include_keywords,
                                     exclude_keywords, group_property)

    return add_tools(server, [(get_zone_takeoff, "Get Zone Takeoff"), (get_wall_takeoff, "Get Wall Takeoff")])
