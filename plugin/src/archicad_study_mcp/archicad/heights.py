"""Shared Zone and opening vertical-elevation calculations (SI metres, relative to a target story).

Used by both get_zone_takeoff and get_exterior_openings_by_zone so Zone tops/bottoms, floor thickness,
opening spans, cross-story level conversions and finite-number validation live in one place.
"""

from __future__ import annotations

import math
from typing import Any

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway

# Zone height is measured from the top of the floor finish, so offset + height falls short by the floor thickness.
ZONE_TOP_PROPERTY = "BuiltIn:General_TopElevationToHomeStory"


def finite_number(value: Any) -> float | None:
    """Return a finite float for valid numbers or plain numeric strings; None for missing, non-numeric, NaN, inf or bool."""
    return ac.plain_number(value)


def story_levels(table: list[dict]) -> dict:
    """Map story index to finite story elevation (m), or None when unreadable."""
    return {s.get("index"): finite_number(s.get("level")) for s in table}


def story_lines_above(levels: dict, story_index: int) -> list[float]:
    """Elevations of all stories with readable levels, shifted so story_index is 0.0; empty if story_index has no level."""
    here = levels.get(story_index)
    return [] if here is None else [x - here for x in levels.values() if x is not None]


def wall_base(row: dict | None, story_index: int, levels: dict) -> tuple[float | None, str | None]:
    """Base elevation of one wall above story_index, or (None, reason). Archicad gives bottomOffset above the wall's
    own home story."""
    if row is None:
        return None, "wall base missing"
    offset, floor = finite_number((row.get("details") or {}).get("bottomOffset")), row.get("floorIndex")
    if offset is None:
        return None, "wall base missing"
    if floor == story_index:
        return offset, None
    if levels.get(floor) is None or levels.get(story_index) is None:
        return None, "the wall has another home story and a story level is missing"
    return levels[floor] + offset - levels[story_index], None


def wall_bases(rows: dict[str, dict], idx: int, levels: dict) -> dict[str, tuple[float | None, str | None]]:
    """Per wall the base above story idx, or None and why. Archicad gives it above the wall's own home story."""
    return {w: wall_base(row, idx, levels) for w, row in rows.items()}


def zone_tops(gw: ArchicadGateway, port: int, zone_ids: list[str]) -> dict[str, tuple[float | None, str | None]]:
    """Per zone the top elevation above its home story as Archicad shows it, or None and why it could not be read.
    Whatever goes wrong with this read, the areas and quantities do not need it, so nothing is raised."""
    if not zone_ids:
        return {}
    try:
        prop = ac.resolve_property(gw, port, ZONE_TOP_PROPERTY)["guid"]
        cells = [row[0] for row in ac.property_values(gw, port, zone_ids, [prop])]
    except Exception as e:
        return {z: (None, f"{type(e).__name__}: {e}") for z in zone_ids}
    out = {}
    for z, cell in zip(zone_ids, cells):
        top = finite_number(cell.get("value"))
        out[z] = (top, None if top is not None else str(cell.get("error") or f"value {cell.get('value')!r}"))
    return out


def zone_bottom(details: dict) -> tuple[float, bool]:
    """Bottom offset of a zone above its home story and whether bottomOffset was missing/invalid (defaulted to 0.0)."""
    offset = finite_number(details.get("bottomOffset"))
    return (0.0, True) if offset is None else (offset, False)


def zone_floor_thickness(details: dict) -> float:
    """Usable non-negative floor thickness of a zone (0.0 when missing, invalid or negative)."""
    return max(0.0, finite_number(details.get("floorThickness")) or 0.0)


def zone_span(details: dict, top: float | None, lines: list[float]) -> tuple[float, float, float]:
    """Bottom of a zone above its story, the top it has for certain and the highest top it may have. Without the top
    Archicad shows, the zone height gives the first. The second is then an assumption: the nearest story line above
    that, out of lines (story levels above this story), or the zone height plus the floor thickness when that is
    higher. Without a line there is no limit."""
    low, _ = zone_bottom(details)
    if top is not None:
        return low, top, top
    height = finite_number(details.get("height"))
    if height is None:
        return low, low, math.inf
    sure = low + height
    line = min((x for x in lines if x > sure + 1e-6), default=math.inf)
    return low, sure, max(line, sure + zone_floor_thickness(details))


def opening_span(base: float | None, sill: Any, height: Any, *,
                 base_error: str | None = None) -> tuple[float | None, float | None, str | None]:
    """Bottom and top elevation of an opening above the target story, or (None, None, reason).
    When sill is missing/invalid, 'sill height missing' takes precedence over a missing wall base."""
    sill_val, height_val = finite_number(sill), finite_number(height)
    lacking = base_error
    if base is None and lacking is None:
        lacking = "wall base missing"
    if sill_val is None:
        lacking = "sill height missing"
    elif height_val is None and lacking is None:
        lacking = "opening height missing"
    if lacking is not None or base is None or sill_val is None or height_val is None:
        return None, None, lacking
    bottom = base + sill_val
    return bottom, bottom + height_val, None


def span_overlap(low_a: float, high_a: float, low_b: float, high_b: float) -> float:
    """Overlap height (m) between vertical intervals [low_a, high_a] and [low_b, high_b], clamped at 0.0."""
    lo, hi = max(low_a, low_b), min(high_a, high_b)
    return max(0.0, hi - lo)
