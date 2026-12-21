"""wall-orientation-check via Zone wallParts relations. Method: domain/wall-interior-exterior-candidates.md."""

from __future__ import annotations

from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story

RELATION_BATCH = 50


def check_wall_orientation_impl(gw: ArchicadGateway, port: int, story: str | int) -> dict:
    st = resolve_story(gw, port, story)
    idx = st["index"]

    def on_story(guids: list[str]) -> tuple[list[str], int]:
        rows = ac.details_of(gw, port, guids, ["floorIndex"])
        keep = [g for g, r in zip(guids, rows) if "error" not in r and r.get("floorIndex") is not None and int(r["floorIndex"]) == idx]
        return keep, sum(1 for r in rows if "error" in r)

    zones, zone_err = on_story(ac.elements_by_type(gw, port, "Zone"))
    walls, wall_err = on_story(ac.elements_by_type(gw, port, "Wall"))
    wall_set = set(walls)

    bordering: dict[str, set[str]] = {}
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

    interior, exterior, none_ = [], [], []
    for w in walls:
        n = len(bordering.get(w, ()))
        (interior if n >= 2 else exterior if n == 1 else none_).append(w)
    classified = len(interior) + len(exterior)
    return {
        "story": {"index": idx, "name": st.get("name")},
        "zones": len(zones),
        "walls": len(walls),
        "interior_candidates": interior,
        "exterior_candidates": exterior,
        "no_zone_boundary": none_,
        "coverage": round(classified / len(walls), 3) if walls else None,
        "zones_without_relations": zones_without_relations,
        "zones_without_wallparts": zones_without_wallparts,
        "wall_refs_off_story": off_story_refs,
        "unreadable": {"zones": zone_err, "walls": wall_err},
        "note": ("Candidates only. A wall bordered by one zone is an exterior candidate; by two or more an interior "
                 "candidate. 'no_zone_boundary' means no zone uses it, not that it is exterior. Nothing is flipped."),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_wall_orientation(port: int, story: str) -> dict:
        """Classify the walls of one story as interior or exterior candidates from Zone boundary relations
        (wallParts). Read-only; reports walls no zone borders separately and never flips walls."""
        return check_wall_orientation_impl(gateway_provider(), port, story)

    return add_tools(server, [(check_wall_orientation, "Check Wall Interior/Exterior Candidates")])
