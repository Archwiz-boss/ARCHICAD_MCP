"""room-numbering adapted to Archicad Zones.

Method: domain/zone-numbering.md. Two mandatory gates on every write:
1. Only elements passing the IsEditable filter are written; the rest are 'skipped'.
2. Every executionResult is checked per element, then the values are read back.
"""

from __future__ import annotations

import re
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.undo import outcome, undo_note
from archicad_study_mcp.tools.write_previews import apply_preview, issue_preview, project_identity, with_preview_result

DEFAULT_NUMBER_PROPERTY = "BuiltIn:Zone_ZoneNumber"
SHOWN_UNREADABLE = 50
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


def number_state(cell: dict) -> str | None:
    """Why a property_values cell holds no number: undefined, not_available or read_failed. None if it holds one."""
    if "error" in cell:
        return "not_available" if cell.get("not_available") else "read_failed"
    if cell.get("undefined"):
        return "undefined"
    return "read_failed" if cell.get("value") is None else None


def build_plan(gw: ArchicadGateway, port: int, story: str | int, start_number: str, y_tolerance_m: float = 3.0,
               number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
    st = resolve_story(gw, port, story)
    story_index = st["index"]
    prop = ac.resolve_property(gw, port, number_property)

    zones = ac.elements_by_type(gw, port, "Zone")
    editable = set(ac.elements_by_type(gw, port, "Zone", ["IsEditable"]))
    details = ac.details_of(gw, port, zones, ["floorIndex", "details"])

    # Old numbers and conflicts come from the property that is written; numberStr is always the built-in number.
    cells = ac.property_values(gw, port, zones, [prop["guid"]], si_units=False, availability=True)

    rows, skipped, used_by = [], [], {}  # used_by: number -> the zones this plan does not number
    read = dict.fromkeys(("undefined", "not_available", "read_failed"), 0)
    unreadable = []  # zones whose number has to be known before anything may be written

    def left_out(guid, number):
        if number:
            used_by.setdefault(number, []).append(guid)

    for g, d, (cell,) in zip(zones, details, cells):
        number, state = cell.get("value"), number_state(cell)
        shown = {"number": number} | ({"number_state": state} if state else {})
        det = d.get("details") or {}
        if state:
            read[state] += 1
        if state == "read_failed":
            unreadable.append({"guid": g, "name": det.get("name"), "reason": state,
                               "error": cell.get("error") or "Archicad gave neither a value nor an error"})
        if "error" in d:
            skipped.append({"guid": g} | shown | {"reason": f"unreadable: {ac.error_text(d)}"})
            left_out(g, number)
            continue
        if d.get("floorIndex") is None or int(d["floorIndex"]) != story_index:
            left_out(g, number)
            continue
        c = polygon_centroid(det.get("polygonOutline") or [])
        if c is None:
            ref = det.get("referencePosition") or det.get("stampPosition")
            c = (ref["x"], ref["y"]) if ref else None
        if c is None:
            skipped.append({"guid": g, "name": det.get("name")} | shown | {"reason": "no position"})
            left_out(g, number)
            continue
        if g not in editable:
            skipped.append({"guid": g, "name": det.get("name")} | shown | {
                "reason": "not editable (locked story, Teamwork reservation or hotlink)"})
            left_out(g, number)
            continue
        if state == "not_available":  # elsewhere such a zone cannot hold a number; here it could not be written
            unreadable.append({"guid": g, "name": det.get("name"), "reason": state, "error": cell["error"]})
        rows.append({"guid": g, "name": det.get("name"), "old_number": number, "x": c[0], "y": c[1]}
                    | ({"old_number_state": state} if state else {}))

    ac.explain_not_editable(gw, port, "Zone", skipped)
    ordered = order_rows(rows, y_tolerance_m)
    for r, n in zip(ordered, number_sequence(start_number, len(ordered))):
        r["new_number"] = n
        r["x"], r["y"] = round(r["x"], 3), round(r["y"], 3)

    # Conflicts: new numbers already used by zones outside this plan (other stories or skipped zones).
    conflicts = [{"new_number": r["new_number"], "guid": r["guid"], "already_used_by": used_by[r["new_number"]]}
                 for r in ordered if r["new_number"] in used_by]

    return {"story": {"index": story_index, "name": st.get("name")}, "property": prop, "plan": ordered,
            "skipped": skipped, "conflicts": conflicts, "number_read": read, "number_unreadable": unreadable}


def preview_zone_numbering_impl(gw: ArchicadGateway, port: int, story: str | int, start_number: str,
                                y_tolerance_m: float = 3.0, number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
    project = project_identity(gw, port)
    inputs = (story, start_number, y_tolerance_m, number_property)
    p = build_plan(gw, port, *inputs)
    changes = [r for r in p["plan"] if r["new_number"] != r["old_number"]]
    dry = ac.set_property_values(gw, port, [(r["guid"], p["property"]["guid"], r["new_number"]) for r in changes], True)
    would_fail = [{"guid": r["guid"], "new_number": r["new_number"], "error": ac.error_text(x)}
                  for r, x in zip(changes, dry) if not x.get("success")]
    unread = p["number_unreadable"]
    token = None if would_fail or unread else issue_preview(gw, port, project, "zone_numbering", inputs, p)
    if unread:
        next_step = (f"This preview cannot be applied: the number of {len(unread)} zone(s) in the property to write "
                     "could not be read, so neither the old numbers nor the conflicts are certain. number_unreadable "
                     f"lists the first {SHOWN_UNREADABLE} at most. not_available: the property does not exist for that "
                     "zone; make it available in Archicad or choose another property. read_failed: Archicad did not "
                     "give the value; check the zone. Then preview again.")
    elif p["conflicts"] or would_fail:
        next_step = "Resolve conflicts / dry-run failures before applying; apply will refuse."
    else:
        next_step = ("Show this plan to the user. Only after they confirm, call apply_zone_numbering with the same "
                     "port and this single-use plan_token.")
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
        "number_read": p["number_read"],
        "number_unreadable": unread[:SHOWN_UNREADABLE],
        "number_unreadable_total": len(unread),
        "dry_run_failures": would_fail,
        "plan_token": token,
        "next": next_step,
    }


def apply_zone_numbering_impl(gw: ArchicadGateway, port: int, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "zone_numbering") as run:
        p = build_plan(gw, port, *run.inputs)
        if p["conflicts"]:
            raise ac.ArchicadDataError("Plan has numbering conflicts; resolve them first.")
        if p["number_unreadable"]:
            raise ac.ArchicadDataError(f"The number of {len(p['number_unreadable'])} zone(s) in the property to write "
                                       "could not be read, so conflicts cannot be ruled out. Nothing was written.")
        changes = [r for r in p["plan"] if r["new_number"] != r["old_number"]]
        prop_guid = p["property"]["guid"]
        run.consume(p, writes=len(changes))
        results = []
        for part in ac.chunks(changes):
            run.sending(len(part))
            rows = ac.set_property_values(gw, port, [(r["guid"], prop_guid, r["new_number"]) for r in part], False)
            for r, row in zip(part, rows):
                run.answered(r["guid"] if row.get("success") else None)
            results.extend(rows)
        failed = [{"guid": r["guid"], "new_number": r["new_number"], "error": ac.error_text(x)}
                  for r, x in zip(changes, results) if not x.get("success")]

        readback = ac.property_values(gw, port, [r["guid"] for r in changes], [prop_guid], si_units=False)
        mismatched = []
        for r, cells in zip(changes, readback):
            got = cells[0].get("value")
            if got != r["new_number"]:
                mismatched.append({"guid": r["guid"], "expected": r["new_number"], "read_back": got,
                                   "error": cells[0].get("error")})
        return with_preview_result({
            "story": p["story"],
            "attempted": len(changes),
            "write_failed": failed,
            "read_back_ok": len(changes) - len(mismatched),
            "read_back_mismatch": mismatched,
            "skipped": p["skipped"],
            "success": not failed and not mismatched,
            "note": undo_note((outcome(x, x.get("success")) for x in results), ac.BATCH, "zone numbers"),
        })


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_zone_numbering(port: int, story: str, start_number: str, y_tolerance_m: float = 3.0,
                               number_property: str = DEFAULT_NUMBER_PROPERTY) -> dict:
        """Preview renumbering the Zones of one story: top-to-bottom, then left-to-right, starting at start_number
        (e.g. 'B134'). Uses Tapir's dryRun, so nothing changes. Lists skipped (non-editable) zones and conflicts with
        numbers used elsewhere. Old numbers and conflicts are read from number_property, the property that is written.
        plan_token is null when that number cannot be read (number_unreadable). Returns a plan_token that
        apply_zone_numbering requires."""
        return preview_zone_numbering_impl(gateway_provider(), port, story, start_number, y_tolerance_m, number_property)

    def apply_zone_numbering(port: int, plan_token: str) -> dict:
        """Write the zone numbers from preview_zone_numbering using its single-use plan_token and the same port.
        Call only after the user confirmed that preview.
        Refuses if the model changed since the preview. Checks every per-element result and reads the values back."""
        return apply_zone_numbering_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (preview_zone_numbering, "Preview Zone Numbering"),
        (apply_zone_numbering, "Apply Zone Numbering"),
    ])
