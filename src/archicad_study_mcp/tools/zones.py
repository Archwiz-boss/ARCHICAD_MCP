"""room-numbering adapted to Archicad Zones.

Method: domain/zone-numbering.md. Two mandatory gates on every write:
1. Only elements passing the IsEditable filter are written; the rest are 'skipped'.
2. Every executionResult is checked per element, then the values are read back.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.undo import undo_note, undo_steps

DEFAULT_NUMBER_PROPERTY = "BuiltIn:Zone_ZoneNumber"
NUMBER_RE = re.compile(r"^(.*?)(\d+)$")


def polygon_centroid(points: list[dict]) -> tuple[float, float] | None:
    pts = [(p.get("x"), p.get("y")) for p in points if p.get("x") is not None and p.get("y") is not None]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        return None
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a) < 1e-12:
        return None
    a *= 0.5
    return cx / (6 * a), cy / (6 * a)


def number_sequence(start: str, count: int) -> list[str]:
    m = NUMBER_RE.match(start.strip())
    if not m:
        raise ac.ArchicadDataError(f"start_number {start!r} must end with digits, e.g. B134 or 101.")
    prefix, digits = m.group(1), m.group(2)
    width, n0 = len(digits), int(digits)
    return [f"{prefix}{str(n0 + i).zfill(width)}" for i in range(count)]


def order_rows(rows: list[dict], y_tolerance_m: float) -> list[dict]:
    """Top-to-bottom (Y descending) with rows grouped by tolerance, then left-to-right (X ascending)."""
    ordered = sorted(rows, key=lambda r: -r["y"])
    bands: list[list[dict]] = []
    for r in ordered:
        if bands and abs(bands[-1][0]["y"] - r["y"]) <= y_tolerance_m:
            bands[-1].append(r)
        else:
            bands.append([r])
    out: list[dict] = []
    for band in bands:
        out.extend(sorted(band, key=lambda r: r["x"]))
    return out


def _plan_token(port: int, story_index: int, prop_guid: str, plan: list[dict]) -> str:
    payload = json.dumps({"port": port, "story": story_index, "prop": prop_guid,
                          "plan": [(p["guid"], p["old_number"], p["new_number"]) for p in plan]}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def build_plan(gw: ArchicadGateway, port: int, story: str | int, start_number: str, y_tolerance_m: float = 3.0,
               number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
    st = resolve_story(gw, port, story)
    story_index = st["index"]
    prop = ac.resolve_property(gw, port, number_property)

    zones = ac.elements_by_type(gw, port, "Zone")
    editable = set(ac.elements_by_type(gw, port, "Zone", ["IsEditable"]))
    details = ac.details_of(gw, port, zones, ["floorIndex", "details"])

    rows, skipped, others_numbers = [], [], {}
    for g, d in zip(zones, details):
        if "error" in d:
            skipped.append({"guid": g, "reason": f"unreadable: {ac.error_text(d)}"})
            continue
        if d.get("floorIndex") is None or int(d["floorIndex"]) != story_index:
            num = (d.get("details") or {}).get("numberStr")
            if num:
                others_numbers.setdefault(num, []).append(g)
            continue
        det = d.get("details") or {}
        c = polygon_centroid(det.get("polygonOutline") or [])
        if c is None:
            ref = det.get("referencePosition") or det.get("stampPosition")
            c = (ref["x"], ref["y"]) if ref else None
        if c is None:
            skipped.append({"guid": g, "name": det.get("name"), "reason": "no position"})
            continue
        if g not in editable:
            skipped.append({"guid": g, "name": det.get("name"), "number": det.get("numberStr"),
                            "reason": "not editable (locked story, Teamwork reservation or hotlink)"})
            continue
        rows.append({"guid": g, "name": det.get("name"), "old_number": det.get("numberStr"), "x": c[0], "y": c[1]})

    ac.explain_not_editable(gw, port, "Zone", skipped)
    ordered = order_rows(rows, y_tolerance_m)
    for r, n in zip(ordered, number_sequence(start_number, len(ordered))):
        r["new_number"] = n
        r["x"], r["y"] = round(r["x"], 3), round(r["y"], 3)

    # Conflicts: new numbers already used by zones outside this plan (other stories or skipped zones).
    planned = {r["guid"] for r in ordered}
    skipped_numbers = {s.get("number"): s["guid"] for s in skipped if s.get("number")}
    conflicts = []
    for r in ordered:
        clash = others_numbers.get(r["new_number"], []) + ([skipped_numbers[r["new_number"]]] if r["new_number"] in skipped_numbers else [])
        clash = [c for c in clash if c not in planned]
        if clash:
            conflicts.append({"new_number": r["new_number"], "guid": r["guid"], "already_used_by": clash})

    return {"story": {"index": story_index, "name": st.get("name")}, "property": prop, "plan": ordered,
            "skipped": skipped, "conflicts": conflicts}


def preview_zone_numbering_impl(gw: ArchicadGateway, port: int, story: str | int, start_number: str,
                                y_tolerance_m: float = 3.0, number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
    p = build_plan(gw, port, story, start_number, y_tolerance_m, number_property)
    changes = [r for r in p["plan"] if r["new_number"] != r["old_number"]]
    dry = ac.set_property_values(gw, port, [(r["guid"], p["property"]["guid"], r["new_number"]) for r in changes], True)
    would_fail = [{"guid": r["guid"], "new_number": r["new_number"], "error": ac.error_text(x)}
                  for r, x in zip(changes, dry) if not x.get("success")]
    token = _plan_token(port, p["story"]["index"], p["property"]["guid"], p["plan"])
    return {
        "story": p["story"],
        "number_property": p["property"]["ref"],
        "count": len(p["plan"]),
        "will_change": len(changes),
        "unchanged": len(p["plan"]) - len(changes),
        "range": [p["plan"][0]["new_number"], p["plan"][-1]["new_number"]] if p["plan"] else None,
        "plan": p["plan"],
        "skipped": p["skipped"],
        "conflicts": p["conflicts"],
        "dry_run_failures": would_fail,
        "plan_token": token,
        "next": ("Show this plan to the user. Only after they confirm, call apply_zone_numbering with the same "
                 "arguments and this plan_token." if not (p["conflicts"] or would_fail)
                 else "Resolve conflicts / dry-run failures before applying; apply will refuse."),
    }


def apply_zone_numbering_impl(gw: ArchicadGateway, port: int, story: str | int, start_number: str, plan_token: str,
                              y_tolerance_m: float = 3.0, number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
    p = build_plan(gw, port, story, start_number, y_tolerance_m, number_property)
    token = _plan_token(port, p["story"]["index"], p["property"]["guid"], p["plan"])
    if token != plan_token:
        raise ac.ArchicadDataError("The model changed since the preview (plan_token differs). Run preview_zone_numbering again.")
    if p["conflicts"]:
        raise ac.ArchicadDataError("Plan has numbering conflicts; resolve them first.")
    changes = [r for r in p["plan"] if r["new_number"] != r["old_number"]]
    prop_guid = p["property"]["guid"]
    results = ac.set_property_values(gw, port, [(r["guid"], prop_guid, r["new_number"]) for r in changes], False)
    failed = [{"guid": r["guid"], "new_number": r["new_number"], "error": ac.error_text(x)}
              for r, x in zip(changes, results) if not x.get("success")]

    readback = ac.property_values(gw, port, [r["guid"] for r in changes], [prop_guid], si_units=False)
    mismatched = []
    for r, cells in zip(changes, readback):
        got = cells[0].get("value")
        if got != r["new_number"]:
            mismatched.append({"guid": r["guid"], "expected": r["new_number"], "read_back": got, "error": cells[0].get("error")})
    return {
        "story": p["story"],
        "attempted": len(changes),
        "write_failed": failed,
        "read_back_ok": len(changes) - len(mismatched),
        "read_back_mismatch": mismatched,
        "skipped": p["skipped"],
        "success": not failed and not mismatched,
        "note": undo_note(undo_steps((x.get("success") for x in results), ac.BATCH), "zone numbers"),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_zone_numbering(port: int, story: str, start_number: str, y_tolerance_m: float = 3.0,
                               number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
        """Preview renumbering the Zones of one story: top-to-bottom, then left-to-right, starting at start_number
        (e.g. 'B134'). Uses Tapir's dryRun, so nothing changes. Lists skipped (non-editable) zones and conflicts with
        numbers used elsewhere. Returns a plan_token that apply_zone_numbering requires."""
        return preview_zone_numbering_impl(gateway_provider(), port, story, start_number, y_tolerance_m, number_property)

    def apply_zone_numbering(port: int, story: str, start_number: str, plan_token: str, y_tolerance_m: float = 3.0,
                             number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
        """Write the zone numbers previewed by preview_zone_numbering. Call only after the user confirmed that preview.
        Refuses if the model changed since the preview. Checks every per-element result and reads the values back."""
        return apply_zone_numbering_impl(gateway_provider(), port, story, start_number, plan_token, y_tolerance_m, number_property)

    return add_tools(server, [
        (preview_zone_numbering, "Preview Zone Numbering"),
        (apply_zone_numbering, "Apply Zone Numbering"),
    ])
