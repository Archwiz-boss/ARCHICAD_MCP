"""wall-orientation-check via Zone wallParts relations. Method: domain/wall-interior-exterior-candidates.md."""

from __future__ import annotations

import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.stories import resolve_story

RELATION_BATCH = 50
# The owner's choice: the wall between a balcony or terrace zone and a room is an exterior wall.
OUTDOOR_ZONE_KEYWORDS = ["陽台", "陽臺", "露台", "露臺"]
# A stretch with rooms on one side only counts from this length, so that the gap a partition leaves between two rooms
# does not make a wall partly exterior. This project's own value, not from upstream.
MIN_EXTERIOR_PART_M = 0.5


def _side(wall: dict, zone: dict, beg: float, end: float) -> str | None:
    """On which side of a straight wall (looking from its start to its end) the zone lies along this part of it."""
    b, e = wall.get("begCoordinate"), wall.get("endCoordinate")
    outline = zone.get("polygonOutline") or []
    if not b or not e or len(outline) < 3 or abs(wall.get("arcAngle") or 0.0) > 1e-9 or \
            wall.get("geometryType") not in (None, "Straight", "Trapezoid"):
        return None
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
    if ln < 1e-9:
        return None
    ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
    t = max(float(wall.get("begThickness") or 0.0), float(wall.get("endThickness") or 0.0))
    # The reference line can be on either face, so probe from close to it to just beyond a full thickness. The probe
    # nearest to the line that falls in the zone decides.
    for dist in (0.02, t / 2 + 0.02, t + 0.02, t + 0.1):
        for share in (0.5, 0.25, 0.75):
            s = beg + (end - beg) * share
            x, y = b["x"] + ux * s, b["y"] + uy * s
            left = geo.point_in_ring(x - uy * dist, y + ux * dist, outline)
            right = geo.point_in_ring(x + uy * dist, y - ux * dist, outline)
            if left != right:
                return "left" if left else "right"
    return None


def _union(spans: list[tuple[float, float]]) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _one_sided(left: list[tuple[float, float]], right: list[tuple[float, float]]) -> list[list[float]]:
    """The stretches that have a zone on exactly one side."""
    left, right = _union(left), _union(right)
    cuts = sorted({x for span in left + right for x in span})
    inside = lambda spans, x: any(a <= x <= b for a, b in spans)
    return _union([(a, b) for a, b in zip(cuts, cuts[1:])
                   if inside(left, (a + b) / 2) != inside(right, (a + b) / 2)])


def check_wall_orientation_impl(gw: ArchicadGateway, port: int, story: str | int,
                                outdoor_zone_keywords: list[str] | None = None,
                                min_exterior_part_m: float = MIN_EXTERIOR_PART_M) -> dict:
    if not min_exterior_part_m > 0:
        raise ac.ArchicadDataError("min_exterior_part_m must be > 0.")
    keywords = [k for k in (OUTDOOR_ZONE_KEYWORDS if outdoor_zone_keywords is None else outdoor_zone_keywords)
                if k.strip()]
    st = resolve_story(gw, port, story)
    idx = st["index"]

    details: dict[str, dict] = {}

    def on_story(guids: list[str]) -> tuple[list[str], int]:
        rows = ac.details_of(gw, port, guids, ["floorIndex", "details"])
        details.update({g: r.get("details") or {} for g, r in zip(guids, rows) if "error" not in r})
        keep = [g for g, r in zip(guids, rows) if "error" not in r and r.get("floorIndex") is not None and int(r["floorIndex"]) == idx]
        return keep, sum(1 for r in rows if "error" in r or r.get("floorIndex") is None)

    zones, zone_err = on_story(ac.elements_by_type(gw, port, "Zone"))
    walls, wall_err = on_story(ac.elements_by_type(gw, port, "Wall"))
    wall_set = set(walls)
    outdoor = {z: f"{details[z].get('numberStr') or ''} {details[z].get('name') or ''}".strip() for z in zones
               if keywords and keyword_hit(details.get(z, {}).get("name"), keywords)}
    spans: dict[str, dict[str, list[tuple[float, float]]]] = {}
    unmeasured: set[str] = set()
    outdoor_bordered: set[str] = set()
    no_distance: set[str] = set()  # walls with a part whose start or end Archicad did not give
    parts_without_wall = 0
    unnamed = [z for z in zones if "name" not in details[z]] if keywords else []

    bordering: dict[str, set[str]] = {}
    sides: dict[str, set[str | None]] = {}
    zones_without_relations, zones_without_wallparts, off_story_refs = [], [], 0
    for part in ac.chunks(zones, RELATION_BATCH):
        res = gw.tapir(port, "GetRelationsOfElements", {"elements": [ac.eid(z) for z in part]})
        rels = res.get("relations", [])
        if len(rels) != len(part):
            raise ac.ArchicadDataError("GetRelationsOfElements results not aligned with the input.")
        for z, rel in zip(part, rels):
            zr = rel.get("zoneRelations") if isinstance(rel, dict) else None
            if zr is None:
                zones_without_relations.append({"guid": z, "error": ac.error_text(rel)})
                continue
            parts = zr.get("wallParts") or []
            if not parts:
                zones_without_wallparts.append(z)
            for wp in parts:
                w = ac.guid_of(wp)
                if not w:
                    parts_without_wall += 1
                    continue
                if w not in wall_set:
                    off_story_refs += 1
                if z in outdoor:  # outdoors: the zone makes no side of this wall an inside one
                    outdoor_bordered.add(w)
                    continue
                bordering.setdefault(w, set()).add(z)
                given = [wp.get(k) for k in ("begDistance", "endDistance")]
                measured = all(isinstance(v, (int, float)) for v in given)
                if not measured:
                    no_distance.add(w)
                beg, end = (float(v) if isinstance(v, (int, float)) else 0.0 for v in given)  # for the side probe only
                side = _side(details.get(w, {}), details.get(z, {}), beg, end)
                sides.setdefault(w, set()).add(side)
                if measured and side and abs(end - beg) > 1e-6:
                    spans.setdefault(w, {"left": [], "right": []})[side].append((min(beg, end), max(beg, end)))
                else:
                    unmeasured.add(w)

    interior, exterior, none_, by_count, outdoor_only, partial, part_unknown = [], [], [], [], [], [], []
    for w in walls:
        n, known = len(bordering.get(w, ())), sides.get(w, set()) - {None}
        if n == 0:
            (outdoor_only if w in outdoor_bordered else none_).append(w)
        elif len(known) == 2:
            d = details.get(w, {})
            b, e = d["begCoordinate"], d["endCoordinate"]  # _side read them for both sides
            length = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
            clip = lambda rows: [(max(0.0, x), min(length, y)) for x, y in rows if min(length, y) > max(0.0, x)]
            found = [(x, y) for x, y in _one_sided(clip(spans.get(w, {}).get("left", [])),
                                                   clip(spans.get(w, {}).get("right", [])))
                     if y - x >= min_exterior_part_m - 1e-6]
            if w in unmeasured:
                interior.append(w)
                part_unknown.append({"guid": w, "exterior_part": "無法判斷"})
            elif found:
                outside = sum(y - x for x, y in found)
                partial.append({"guid": w, "exterior_length_m": round(outside, 3), "wall_length_m": round(length, 3),
                                "exterior_ratio": round(outside / length, 3),
                                "exterior_spans_m": [[round(x, 3), round(y, 3)] for x, y in found]})
            else:
                interior.append(w)
        elif n == 1 or None not in sides[w]:
            exterior.append(w)  # every zone it borders is on the same side
        else:
            interior.append(w)
            by_count.append(w)
            if w in no_distance:
                part_unknown.append({"guid": w, "exterior_part": "無法判斷"})
    classified = len(interior) + len(exterior) + len(partial)
    return {
        "story": {"index": idx, "name": st.get("name")},
        "zones": len(zones),
        "walls": len(walls),
        "interior_candidates": interior,
        "exterior_candidates": exterior,
        "partly_exterior_candidates": partial,
        "exterior_part_not_determined": part_unknown,
        "outdoor_zones": [{"guid": z, "zone": label} for z, label in outdoor.items()],
        "outdoor_zone_keywords": keywords,
        "only_outdoor_zones": outdoor_only,
        "min_exterior_part_m": min_exterior_part_m,
        "no_zone_boundary": none_,
        "side_not_determined": by_count,
        "warnings": ac.zone_layer_warnings(gw, port, idx),
        "coverage": round(classified / len(walls), 3) if walls else None,
        "zones_without_relations": zones_without_relations,
        "zones_without_wallparts": zones_without_wallparts,
        "wall_parts_without_element": parts_without_wall,
        "zones_name_unreadable": unnamed,
        "wall_refs_off_story": off_story_refs,
        "unreadable": {"zones": zone_err, "walls": wall_err},
        "note": ("Candidates only. A wall with zones on both sides is an interior candidate; with zones on one side "
                 "only, however many, an exterior candidate. Walls in side_not_determined (curved, polygonal) are "
                 "judged by the number of zones alone. partly_exterior_candidates have zones on both sides along part "
                 "of the wall and on one side only along a stretch of at least min_exterior_part_m; lengths are along "
                 "the reference line, and a stretch with no zone on either side is not counted. "
                 "exterior_part_not_determined walls are listed as interior but the exterior part could not be measured "
                 "(無法判斷). A zone in zones_name_unreadable was counted as indoors without knowing its name; "
                 "wall_parts_without_element counts boundary parts that named no wall. Zones whose name holds an outdoor_zone_keywords word (outdoor_zones) count as outdoors; walls "
                 "bordering only such zones are in only_outdoor_zones. 'no_zone_boundary' means no zone uses it, not "
                 "that it is exterior. Nothing is flipped."),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_wall_orientation(port: int, story: str, outdoor_zone_keywords: list[str] | None = None,
                               min_exterior_part_m: float = MIN_EXTERIOR_PART_M) -> dict:
        """Classify the walls of one story as interior, exterior or partly exterior candidates from Zone boundary
        relations (wallParts). Zones named like a balcony or terrace (default 陽台, 陽臺, 露台, 露臺; change with
        outdoor_zone_keywords, [] for none) count as outdoors and are listed. A straight wall with rooms on both sides
        for part of its length and on one side only for a stretch of at least min_exterior_part_m is partly exterior.
        Read-only; reports walls no zone borders separately and never flips walls."""
        return check_wall_orientation_impl(gateway_provider(), port, story, outdoor_zone_keywords, min_exterior_part_m)

    return add_tools(server, [(check_wall_orientation, "Check Wall Interior/Exterior Candidates")])
