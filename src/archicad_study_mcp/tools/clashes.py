"""detect-clashes via Tapir GetCollisions. Method: domain/clash-detection-archicad.md."""

from __future__ import annotations

from collections import Counter
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story

MAX_GROUP = 3000
COLLISION_BATCH = 200
MAX_PAIRS = 500
DEFAULT_TOLERANCE = 0.001
# Review order from the upstream method: a hit on a column is worse than one on a wall.
SEVERITY = {"Column": 1, "ColumnSegment": 1, "Beam": 2, "BeamSegment": 2, "Slab": 3, "Roof": 4, "Shell": 4, "Wall": 5}


def _group(gw: ArchicadGateway, port: int, types: list[str], story_index: int | None,
           include_hotlinked: bool) -> tuple[dict[str, dict], dict]:
    guids: list[str] = []
    for t in dict.fromkeys(types):
        guids.extend(ac.elements_by_type(gw, port, t))
    guids = list(dict.fromkeys(guids))
    info: dict[str, dict] = {}
    skipped = {"other_story": 0, "hotlinked": 0, "unreadable": 0}
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "hotlinkId"])):
        if "error" in row:
            skipped["unreadable"] += 1
            continue
        if story_index is not None and (row.get("floorIndex") is None or int(row["floorIndex"]) != story_index):
            skipped["other_story"] += 1
            continue
        if row.get("hotlinkId") and not include_hotlinked:
            skipped["hotlinked"] += 1
            continue
        info[gid] = {"guid": gid, "type": row.get("type"), "id": row.get("id"),
                     "hotlinked": bool(row.get("hotlinkId"))}
    if len(info) > MAX_GROUP:
        raise ac.ArchicadDataError(
            f"{len(info)} elements in one group (limit {MAX_GROUP}). Narrow it with a story or fewer element types.")
    return info, skipped


def check_collisions_impl(gw: ArchicadGateway, port: int, group1_types: list[str], group2_types: list[str],
                          story: str | int | None = None, include_hotlinked: bool = False,
                          volume_tolerance: float | None = None, surface_check: bool = False,
                          surface_tolerance: float | None = None, limit: int = 200) -> dict:
    if not group1_types or not group2_types:
        raise ac.ArchicadDataError("Give at least one element type for each group, e.g. ['Beam'] vs ['Wall'].")
    st = resolve_story(gw, port, story) if story is not None else None
    idx = st["index"] if st else None
    g1, skip1 = _group(gw, port, group1_types, idx, include_hotlinked)
    g2, skip2 = _group(gw, port, group2_types, idx, include_hotlinked)
    base = {
        "story": {"index": idx, "name": st.get("name")} if st else None,
        "group1": {"types": group1_types, "count": len(g1), "skipped": skip1},
        "group2": {"types": group2_types, "count": len(g2), "skipped": skip2},
    }
    if not g1 or not g2:
        return base | {"total": 0, "pairs": [], "note": "One group is empty after filtering; nothing was checked."}

    params_settings = None
    if volume_tolerance is not None or surface_check or surface_tolerance is not None:
        # Tapir requires all three fields once settings is given.
        params_settings = {
            "volumeTolerance": DEFAULT_TOLERANCE if volume_tolerance is None else volume_tolerance,
            "performSurfaceCheck": bool(surface_check),
            "surfaceTolerance": DEFAULT_TOLERANCE if surface_tolerance is None else surface_tolerance,
        }

    seen: set[frozenset] = set()
    pairs: list[dict] = []
    g2_ids = [ac.eid(x) for x in g2]
    for part in ac.chunks(list(g1), COLLISION_BATCH):
        params = {"elementsGroup1": [ac.eid(x) for x in part], "elementsGroup2": g2_ids}
        if params_settings:
            params["settings"] = params_settings
        res = gw.tapir(port, "GetCollisions", params)
        for c in res.get("collisions", []):
            a, b = ac.guid_of({"elementId": c.get("elementId1")}), ac.guid_of({"elementId": c.get("elementId2")})
            if not a or not b or a == b:
                continue
            key = frozenset((a, b))
            if key in seen:
                continue
            seen.add(key)
            ea, eb = (g1.get(a) or g2.get(a)), (g2.get(b) or g1.get(b))
            if ea is None or eb is None:
                continue
            pairs.append({"a": ea, "b": eb, "body": bool(c.get("hasBodyCollision")),
                          "clearance": bool(c.get("hasClearenceCollision"))})

    def rank(p: dict) -> tuple:
        return (min(SEVERITY.get(p["a"]["type"], 9), SEVERITY.get(p["b"]["type"], 9)), not p["body"],
                p["a"]["type"] or "", p["b"]["type"] or "")

    pairs.sort(key=rank)
    by_pair = Counter(" × ".join(sorted((p["a"]["type"] or "?", p["b"]["type"] or "?"))) for p in pairs)
    hits = Counter()
    for p in pairs:
        hits[p["a"]["guid"]] += 1
        hits[p["b"]["guid"]] += 1
    lookup = g1 | g2
    limit = max(1, min(limit, MAX_PAIRS))
    return base | {
        "total": len(pairs),
        "body_collisions": sum(1 for p in pairs if p["body"]),
        "clearance_only": sum(1 for p in pairs if p["clearance"] and not p["body"]),
        "by_type_pair": dict(by_pair.most_common()),
        "most_hit": [lookup[gid] | {"collisions": n} for gid, n in hits.most_common(10)],
        "pairs": pairs[:limit],
        "truncated": len(pairs) > limit,
        "settings": params_settings or "Tapir defaults",
        "note": ("GUID pairs only: Archicad does not report penetration depth, volume or entry points, so none are "
                 "estimated. Pairs are ordered column > beam > slab > roof/shell > wall, body before clearance. "
                 "Hotlinked elements are excluded unless include_hotlinked is true."),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_collisions(port: int, group1_types: list[str], group2_types: list[str], story: str | None = None,
                         include_hotlinked: bool = False, volume_tolerance: float | None = None,
                         surface_check: bool = False, surface_tolerance: float | None = None,
                         limit: int = 200) -> dict:
        """Find collisions between two groups of elements chosen by Archicad element type (e.g. Beam/Column vs
        Wall/Slab), optionally on one story. Read-only. Returns GUID pairs with body/clearance flags, counts by
        type pair and the most-hit elements; never estimates penetration depth. Archicad checks the model with its
        joins applied: crossing walls it joined (same layer intersection group) are not listed, so 0 pairs does not
        mean that no walls cross."""
        return check_collisions_impl(gateway_provider(), port, group1_types, group2_types, story, include_hotlinked,
                                     volume_tolerance, surface_check, surface_tolerance, limit)

    return add_tools(server, [(check_collisions, "Check Collisions")])
