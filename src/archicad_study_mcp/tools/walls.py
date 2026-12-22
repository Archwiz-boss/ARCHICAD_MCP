"""wall-orientation-check via Zone wallParts relations. Method: domain/wall-interior-exterior-candidates.md."""

from __future__ import annotations

import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story

RELATION_BATCH = 50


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


def check_wall_orientation_impl(gw: ArchicadGateway, port: int, story: str | int) -> dict:
    st = resolve_story(gw, port, story)
    idx = st["index"]

    details: dict[str, dict] = {}

    def on_story(guids: list[str]) -> tuple[list[str], int]:
        rows = ac.details_of(gw, port, guids, ["floorIndex", "details"])
        details.update({g: r.get("details") or {} for g, r in zip(guids, rows) if "error" not in r})
        keep = [g for g, r in zip(guids, rows) if "error" not in r and r.get("floorIndex") is not None and int(r["floorIndex"]) == idx]
        return keep, sum(1 for r in rows if "error" in r)

    zones, zone_err = on_story(ac.elements_by_type(gw, port, "Zone"))
    walls, wall_err = on_story(ac.elements_by_type(gw, port, "Wall"))
    wall_set = set(walls)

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
                    continue
                if w not in wall_set:
                    off_story_refs += 1
                bordering.setdefault(w, set()).add(z)
                sides.setdefault(w, set()).add(_side(details.get(w, {}), details.get(z, {}),
                                                     float(wp.get("begDistance") or 0.0),
                                                     float(wp.get("endDistance") or 0.0)))

    interior, exterior, none_, by_count = [], [], [], []
    for w in walls:
        n, known = len(bordering.get(w, ())), sides.get(w, set()) - {None}
        if n == 0:
            none_.append(w)
        elif len(known) == 2:
            interior.append(w)
        elif n == 1 or None not in sides[w]:
            exterior.append(w)  # every zone it borders is on the same side
        else:
            interior.append(w)
            by_count.append(w)
    classified = len(interior) + len(exterior)
    return {
        "story": {"index": idx, "name": st.get("name")},
        "zones": len(zones),
        "walls": len(walls),
        "interior_candidates": interior,
        "exterior_candidates": exterior,
        "no_zone_boundary": none_,
        "side_not_determined": by_count,
        "warnings": ac.layer_warnings(gw, port, {"Zone": zones, "Wall": walls}),
        "coverage": round(classified / len(walls), 3) if walls else None,
        "zones_without_relations": zones_without_relations,
        "zones_without_wallparts": zones_without_wallparts,
        "wall_refs_off_story": off_story_refs,
        "unreadable": {"zones": zone_err, "walls": wall_err},
        "note": ("Candidates only. A wall with zones on both sides is an interior candidate; with zones on one side "
                 "only, however many, an exterior candidate. Walls in side_not_determined (curved, polygonal) are "
                 "judged by the number of zones alone. A long wall that is interior only along part of its length is "
                 "listed as interior. 'no_zone_boundary' means no zone uses it, not that it is exterior. Nothing is flipped."),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_wall_orientation(port: int, story: str) -> dict:
        """Classify the walls of one story as interior or exterior candidates from Zone boundary relations
        (wallParts). Read-only; reports walls no zone borders separately and never flips walls."""
        return check_wall_orientation_impl(gateway_provider(), port, story)

    return add_tools(server, [(check_wall_orientation, "Check Wall Interior/Exterior Candidates")])
