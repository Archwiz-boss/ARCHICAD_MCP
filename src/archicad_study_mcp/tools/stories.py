"""floor-level-ordering for Archicad stories. Method: domain/floor-level-ordering.md."""

from __future__ import annotations

from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.floors import parse_floor
from archicad_study_mcp.tools.base import add_tools


def get_stories_impl(gw: ArchicadGateway, port: int, use_preprocess: bool = True) -> dict:
    res = ac.story_settings(gw, port)
    raw, skips_zero = list(res.get("stories", [])), res.get("skipNullFloor")
    if not isinstance(skips_zero, bool):
        skips_zero = None  # not reported: the numbers from the ground floor up are then unknown
    rows = []
    for s in raw:
        p = parse_floor(s.get("name", ""), use_preprocess)
        rows.append({
            "index": s.get("index"),
            "shown_number": s["index"] if s["index"] < 0 else None if skips_zero is None else s["index"] + skips_zero,
            "name": s.get("name"),
            "level_m": s.get("level"),
            "height_m": s.get("height"),
            "building": p.building,
            "normalized": p.normalized,
            "category": p.category,
            "category_label": p.label,
            "sort_value": p.value,
            "_key": p.sort_key,
        })
    by_index = sorted(rows, key=lambda r: r["index"])
    by_name = sorted(rows, key=lambda r: r["_key"])
    resolved = [r for r in by_index if r["category"] != "unresolved"]
    resolved_by_name = [r for r in by_name if r["category"] != "unresolved"]
    order_mismatch = [r["name"] for r in resolved] != [r["name"] for r in resolved_by_name]
    for r in rows:
        r.pop("_key")
    return {
        "stories": by_index,
        "archicad_skips_zero": skips_zero,
        "report_order": [r["name"] for r in by_name],
        "unresolved": [r["name"] for r in rows if r["category"] == "unresolved"],
        "name_order_matches_story_index": not order_mismatch,
        "note": ("Story index order (Archicad) and name-based order disagree; check story names."
                 if order_mismatch else "Story index order and name-based order agree."),
    }


def resolve_story(gw: ArchicadGateway, port: int, story: str | int, table: list[dict] | None = None) -> dict:
    """Find one story by index or by name (exact, or unique normalised alias). table: the stories, when already read."""
    raw = ac.stories(gw, port) if table is None else table
    if isinstance(story, int) or (isinstance(story, str) and story.lstrip("-").isdigit()):
        idx = int(story)
        for s in raw:
            if s.get("index") == idx:
                return s
        raise ac.ArchicadDataError(f"No story with index {idx}.")
    exact = [s for s in raw if s.get("name") == story]
    if len(exact) == 1:
        return exact[0]
    target = parse_floor(story)
    if target.normalized is None:
        raise ac.ArchicadDataError(f"Story {story!r} not found and its name cannot be parsed.")
    hits = [s for s in raw if (p := parse_floor(s.get("name", ""))).normalized == target.normalized
            and (target.building is None or p.building == target.building)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ac.ArchicadDataError(f"Story {story!r} not found.")
    raise ac.ArchicadDataError(f"Story {story!r} is ambiguous: {[h.get('name') for h in hits]}. Ask the user.")


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_stories(port: int, use_preprocess: bool = True) -> dict:
        """List Archicad stories with index, level and height, plus the floor-level-ordering parse of each name
        (building prefix, basement/above/roof, sort value) and the report order. level_m and height_m are
        in metres, passed on from Tapir without unit conversion (checked on Archicad 28 with working units of mm, cm
        and m; imperial units are untested). Archicad's Story Settings shows them in the project's working units. Flags names that cannot be
        parsed and whether name order agrees with Archicad's story order. 'index' is what other tools take as story_index;
        'shown_number' is the number Archicad shows, one higher from the ground floor up when the project skips 0
        (null when Archicad does not say whether it does)."""
        return get_stories_impl(gateway_provider(), port, use_preprocess)

    return add_tools(server, [(get_stories, "Get Stories (Ordered)")])
