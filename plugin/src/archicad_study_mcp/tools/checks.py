"""Review checks (batch 3a). Methods: domain/smoke-detector-check-archicad.md, domain/tall-partition-index-archicad.md,
domain/finish-code-governance-archicad.md, domain/model-qa-archicad.md.
Regulatory checks gather evidence with a pending status; they never output a compliance verdict."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.edits import plan_token
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.review import STATUS
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _relations
from archicad_study_mcp.tools.undo import outcome, undo_note
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, apply_preview, issue_preview, project_identity, with_preview_result,
)

DETECTOR_KEYWORDS = ["偵煙", "探測器", "smoke detector", "detector"]
OUTLET_KEYWORDS = ["出風口", "風口", "diffuser", "air outlet", "supply air"]
CODE_RE = re.compile(r"^([A-Za-z]+)[-_ \u3000]?(\d+)$")
# One code in a property value. "+" joins codes; the other separators are accepted too. The one space between
# the letters and the number belongs to the code ("W 12" is one code, "W01 W02" are two).
CODE_TOKEN_RE = re.compile(r"(?<![^+,;/、，\s])[A-Za-z]+[ \u3000]\d+(?![^+,;/、，\s])|[^+,;/、，\s]+")


def _zone_label(d: dict) -> str:
    return f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip()


def _objects_on_story(gw, port, idx: int, keywords: list[str]) -> list[dict]:
    guids, rows, _ = _on_story(gw, port, "Object", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    out = []
    for gid in guids:
        d = rows[gid].get("details") or {}
        lib = (d.get("libPart") or {}).get("name")
        o = d.get("origin") or {}
        if keyword_hit(lib, keywords) and "x" in o and "y" in o:
            out.append({"guid": gid, "id": rows[gid].get("id"), "libpart": lib, "x": float(o["x"]), "y": float(o["y"])})
    return out


# ---------------------------------------------------------------- smoke detectors

def check_detectors_by_zone_impl(gw: ArchicadGateway, port: int, story: str | int, coverage_area_m2: float,
                                 detector_keywords: list[str] | None = None,
                                 outlet_keywords: list[str] | None = None,
                                 min_wall_distance_m: float | None = 0.6,
                                 min_outlet_distance_m: float | None = 1.5,
                                 exclude_zone_keywords: list[str] | None = None) -> dict:
    if coverage_area_m2 <= 0:
        raise ac.ArchicadDataError("coverage_area_m2 must be > 0 (take it from the code for the detector type and "
                                   "ceiling height).")
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    zones, zrows, zbad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    dets = _objects_on_story(gw, port, idx, detector_keywords or DETECTOR_KEYWORDS)
    outlets = _objects_on_story(gw, port, idx, outlet_keywords or OUTLET_KEYWORDS)
    placed: set[str] = set()
    rows, excluded = [], []
    for z in zones:
        d = zrows[z].get("details") or {}
        label = _zone_label(d)
        if exclude_zone_keywords and keyword_hit(label, exclude_zone_keywords):
            excluded.append(label)
            continue
        outline = d.get("polygonOutline") or []
        if len(outline) < 3:
            rows.append({"zone": label, "guid": z, "warning": "no polygon"})
            continue
        area = geo.polygon(outline, d.get("polygonArcs"), d.get("holes"))["area_m2"]
        inside = [o for o in dets if geo.point_in_ring(o["x"], o["y"], outline)
                  and not any(geo.point_in_ring(o["x"], o["y"], h.get("polygonOutline") or [])
                              for h in d.get("holes") or [])]
        placed.update(o["guid"] for o in inside)
        required = math.ceil(area / coverage_area_m2)
        flags = []
        for o in inside:
            wd = geo.distance_to_ring(o["x"], o["y"], outline)
            od = min((math.hypot(o["x"] - a["x"], o["y"] - a["y"]) for a in outlets), default=None)
            item = {"detector": o["id"] or o["guid"], "wall_distance_m": round(wd, 3),
                    "nearest_outlet_m": None if od is None else round(od, 3)}
            if min_wall_distance_m is not None and wd < min_wall_distance_m:
                flags.append(item | {"flag": f"closer than {min_wall_distance_m} m to the zone boundary"})
            if min_outlet_distance_m is not None and od is not None and od < min_outlet_distance_m:
                flags.append(item | {"flag": f"closer than {min_outlet_distance_m} m to an air outlet"})
        rows.append({"zone": label, "guid": z, "area_m2": area, "detectors": len(inside),
                     "required_by_area": required, "formula": f"ceil({area:.3f} / {coverage_area_m2})",
                     "short_by": max(0, required - len(inside)), "flags": flags})
    return {"story": {"index": idx, "name": st.get("name")}, "status": STATUS, "zones": rows,
            "excluded": excluded, "detectors_found": len(dets), "outlets_found": len(outlets),
            "detectors_outside_zones": [o["id"] or o["guid"] for o in dets if o["guid"] not in placed],
            "unreadable": zbad,
            "not_checked": ["beam distance and compartment division (needs beam and ceiling geometry)",
                            "ceiling mounting height"]}


# ---------------------------------------------------------------- tall partitions

def find_tall_walls_impl(gw: ArchicadGateway, port: int, story: str | int, min_height_m: float = 6.0,
                         wall_keywords: list[str] | None = None, wall_property: str | None = None,
                         exclude_zone_keywords: list[str] | None = None) -> dict:
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    walls, wrows, wbad = _on_story(gw, port, "Wall", idx, ["type", "id", "floorIndex", "details"])
    zones, zrows, _ = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    wall_zones: dict[str, list[str]] = defaultdict(list)
    for z, rel in _relations(gw, port, zones, "zoneRelations").items():
        for wp in (rel or {}).get("wallParts") or []:
            if (w := ac.guid_of(wp)):
                wall_zones[w].append(_zone_label(zrows[z].get("details") or {}))
    prop_vals: dict[str, object] = {}
    if wall_property:
        prop = ac.resolve_property(gw, port, wall_property)
        for w, cells in zip(walls, ac.property_values(gw, port, walls, [prop["guid"]], True, availability=True)):
            prop_vals[w] = ac.value_or_error(cells[0])
    hits, only_excluded, unjudged, filtered_out = [], [], [], 0
    for w in walls:
        d = wrows[w].get("details") or {}
        h = d.get("height")
        if not isinstance(h, (int, float)) or h < min_height_m:
            continue
        text = prop_vals.get(w) if wall_property else (wrows[w].get("id") or "")
        if wall_keywords and ac.is_unreadable(text):
            unjudged.append(w)
            continue
        if wall_keywords and not keyword_hit(text, wall_keywords):
            filtered_out += 1
            continue
        names = wall_zones.get(w, [])
        bad = [n for n in names if exclude_zone_keywords and keyword_hit(n, exclude_zone_keywords)]
        kept = [n for n in names if n not in bad]
        row = {"guid": w, "id": wrows[w].get("id"), "height_m": h, "value": prop_vals.get(w),
               "zones": kept, "excluded_zones": bad, "length_m": geo.wall_length(d)}
        (only_excluded if bad and not kept else hits).append(row)
    zones_hit = sorted({n for h in hits for n in h["zones"]})
    return {"story": {"index": idx, "name": st.get("name")}, "min_height_m": min_height_m, "walls": hits,
            "walls_only_excluded_zones": only_excluded,
            "removed_zones": sorted({n for h in hits + only_excluded for n in h["excluded_zones"]}),
            "warnings": ac.zone_layer_warnings(gw, port, idx) + ac.unreadable_warning(
                [prop_vals[w] for w in unjudged], "walls that are tall enough", wall_property or "",
                "The keywords could not be checked; these walls are in property_unreadable, not in walls."),
            "zones": zones_hit, "filtered_out": filtered_out, "property_unreadable": unjudged, "unreadable": wbad,
            "note": "Zones matching exclude_zone_keywords are only taken out of the zone lists (excluded_zones); the "
                    "wall stays. walls_only_excluded_zones lists the walls whose adjacent zones all matched. "
                    "Height is the wall's own height setting; walls linked to a top story report their computed height. "
                    "Use highlight_elements_by_value or the GUIDs to mark them."}


# ---------------------------------------------------------------- finish codes

def _zone_codes(gw, port, story, code_properties: list[str], availability: bool = False):
    resolved = [ac.resolve_property(gw, port, p) for p in code_properties]
    if story is not None:
        st = resolve_story(gw, port, story)
        zones, zrows, _ = _on_story(gw, port, "Zone", int(st["index"]), ["type", "floorIndex", "details"])
    else:
        zones = ac.elements_by_type(gw, port, "Zone")
        zrows = dict(zip(zones, ac.details_of(gw, port, zones, ["type", "floorIndex", "details"])))
    values = ac.property_values(gw, port, zones, [r["guid"] for r in resolved], False,
                                availability=availability) if zones else []
    return resolved, zones, zrows, values


def split_codes(value: str | None) -> list[str]:
    return CODE_TOKEN_RE.findall(value or "")


def check_finish_codes_impl(gw: ArchicadGateway, port: int, code_properties: list[str],
                            story: str | int | None = None) -> dict:
    if not code_properties:
        raise ac.ArchicadDataError("Give at least one zone property that holds finish codes.")
    resolved, zones, zrows, values = _zone_codes(gw, port, story, code_properties, availability=True)
    used: dict[str, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    malformed, missing, unreadable = [], [], []
    for z, cells in zip(zones, values):
        label = _zone_label((zrows.get(z) or {}).get("details") or {})
        for prop, cell in zip(resolved, cells):
            name = prop.get("name") or prop["ref"]
            if "error" in cell:
                unreadable.append({"zone": label, "property": name}
                                  | ({"not_available": True} if cell.get("not_available") else {}))
                continue
            codes = split_codes(cell.get("value"))
            if not codes:
                missing.append({"zone": label, "property": name})
            for c in codes:
                m = CODE_RE.match(c)
                if not m:
                    malformed.append({"zone": label, "property": name, "code": c})
                    continue
                used[m.group(1).upper()][int(m.group(2))].add(z)  # by GUID: zones can share a label
    summary = {}
    for prefix, nums in sorted(used.items()):
        ks = sorted(nums)
        summary[prefix] = {"codes": [f"{prefix}{n:02d}" for n in ks], "count": len(ks),
                           "gaps": [f"{prefix}{n:02d}" for n in range(ks[0], ks[-1] + 1) if n not in nums],
                           "zones_per_code": {f"{prefix}{n:02d}": len(nums[n]) for n in ks}}
    return {"zones_checked": len(zones), "by_prefix": summary, "malformed": malformed, "missing": missing,
            "unreadable": unreadable,
            "note": "Codes are read as <letters><number>, e.g. F01, W-12 or W 12. Several codes in one value are "
                    "joined with +, e.g. W01+W02; comma, slash, semicolon or space also separate them. In unreadable, "
                    "not_available means the property does not exist for that zone; the others were not evaluated or "
                    "failed to read."}


def build_remap_plan(gw, port, code_properties: list[str], mapping: dict[str, str], story=None) -> dict:
    if not mapping:
        raise ac.ArchicadDataError("mapping is empty, e.g. {\"F03\": \"F02\"}.")
    resolved, zones, zrows, values = _zone_codes(gw, port, story, code_properties)
    editable = set(ac.elements_by_type(gw, port, "Zone", ["IsEditable"]))
    plan, skipped, unreadable = [], [], []
    for z, cells in zip(zones, values):
        label = _zone_label((zrows.get(z) or {}).get("details") or {})
        for prop, cell in zip(resolved, cells):
            if "error" in cell:
                unreadable.append({"guid": z, "zone": label, "property": prop.get("name") or prop["ref"],
                                   "error": cell["error"]})
                continue
            old = cell.get("value") or ""
            if not any(c in mapping for c in split_codes(old)):
                continue
            # One pass over whole codes: each code is renamed once (F04 -> F03 -> F02 cannot chain) and every
            # "+" or other separator stays where it was.
            new = CODE_TOKEN_RE.sub(lambda m: mapping.get(m[0], m[0]), old)
            item = {"guid": z, "zone": label, "property": prop.get("name") or prop["ref"], "property_guid":
                    prop["guid"], "old": old, "new": new}
            (plan if z in editable else skipped).append(item if z in editable else item | {"reason": "not editable"})
    ac.explain_not_editable(gw, port, "Zone", skipped)
    token = plan_token("remap", [(p["guid"], p["property_guid"], p["new"]) for p in plan])
    return {"plan": plan, "skipped": skipped, "unreadable": unreadable, "plan_token": token}


def preview_finish_code_remap_impl(gw, port, code_properties, mapping, story=None) -> dict:
    project = project_identity(gw, port)
    inputs = (code_properties, mapping, story)
    p = build_remap_plan(gw, port, *inputs)
    dry = ac.set_property_values(gw, port, [(r["guid"], r["property_guid"], r["new"]) for r in p["plan"]], True) \
        if p["plan"] else []
    failures = [{"zone": r["zone"], "error": ac.error_text(x)} for r, x in zip(p["plan"], dry)
                if not x.get("success")]
    token = issue_preview(gw, port, project, "finish_code_remap", inputs, p)
    return p | {"plan_token": token, "dry_run_failures": failures, "preview_only": True,
                "note": "Tapir dryRun; nothing changed. Materials boards and schedules that list codes are not "
                        "updated by this tool." + SINGLE_USE_NOTE}


def apply_finish_code_remap_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "finish_code_remap") as run:
        p = build_remap_plan(gw, port, *run.inputs)
        run.consume(p, writes=len(p["plan"]))
        res = []
        for part in ac.chunks(p["plan"]):
            run.sending(len(part))
            rows = ac.set_property_values(gw, port, [(r["guid"], r["property_guid"], r["new"])
                                                     for r in part], False)
            for r, row in zip(part, rows):
                run.answered(f"{r['guid']}/{r['property_guid']}" if row.get("success") else None)
            res.extend(rows)
        failed = [{"zone": r["zone"], "error": ac.error_text(x)} for r, x in zip(p["plan"], res)
                  if not x.get("success")]
        ids = list(dict.fromkeys(r["guid"] for r in p["plan"]))
        props = list(dict.fromkeys(r["property_guid"] for r in p["plan"]))
        back = dict(zip(ids, ac.property_values(gw, port, ids, props, False))) if ids else {}
        mismatched = []
        for r in p["plan"]:
            cell = back[r["guid"]][props.index(r["property_guid"])]
            if cell.get("value") != r["new"]:
                mismatched.append({"zone": r["zone"], "expected": r["new"], "read_back": cell.get("value")}
                                  | ({"error": cell["error"]} if "error" in cell else {}))
        return with_preview_result({
            "attempted": len(p["plan"]), "write_failed": failed, "read_back_mismatch": mismatched,
            "skipped": p["skipped"], "unreadable": p["unreadable"], "success": not failed and not mismatched,
            "note": undo_note((outcome(x, x.get("success")) for x in res), ac.BATCH, "codes")})


# ---------------------------------------------------------------- model QA summary

def get_model_summary_impl(gw: ArchicadGateway, port: int) -> dict:
    ac.require_model_window(gw, port)
    res = gw.tapir(port, "GetModelSummary", {})
    return {"element_count": res.get("elementCount"), "by_type": res.get("byType"), "by_story": res.get("byStory"),
            "by_layer": (res.get("byLayer") or [])[:30],
            "note": "Counts the model from the floor plan or 3D window. Use the check tools for "
                    "findings; this is the overview."}


# ---------------------------------------------------------------- registration

def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_detectors_by_zone(port: int, story: str, coverage_area_m2: float,
                                detector_keywords: list[str] | None = None, outlet_keywords: list[str] | None = None,
                                min_wall_distance_m: float | None = 0.6, min_outlet_distance_m: float | None = 1.5,
                                exclude_zone_keywords: list[str] | None = None) -> dict:
        """Smoke detector review data per zone of one story: detectors inside each zone polygon, count required by
        area (ceil(area / coverage_area_m2)), detectors too close to the zone boundary or to air outlets. Object
        detection is by library-part keywords. Read-only; status is always pending, never a verdict."""
        return check_detectors_by_zone_impl(gateway_provider(), port, story, coverage_area_m2, detector_keywords,
                                            outlet_keywords, min_wall_distance_m, min_outlet_distance_m,
                                            exclude_zone_keywords)

    def find_tall_walls(port: int, story: str, min_height_m: float = 6.0, wall_keywords: list[str] | None = None,
                        wall_property: str | None = None, exclude_zone_keywords: list[str] | None = None) -> dict:
        """Walls of one story at least min_height_m high, optionally only those whose Element ID (or wall_property
        value) matches wall_keywords; lists the zones they bound. Zones matching exclude_zone_keywords are taken out
        of those lists, not the wall; walls bounding only such zones are in walls_only_excluded_zones. Read-only."""
        return find_tall_walls_impl(gateway_provider(), port, story, min_height_m, wall_keywords, wall_property,
                                    exclude_zone_keywords)

    def check_finish_codes(port: int, code_properties: list[str], story: str | None = None) -> dict:
        """Finish codes held in zone properties (e.g. floor/base/wall/ceiling): codes used per prefix, gaps in the
        numbering, zones per code, malformed and missing values. Read-only."""
        return check_finish_codes_impl(gateway_provider(), port, code_properties, story)

    def preview_finish_code_remap(port: int, code_properties: list[str], mapping: dict[str, str],
                                  story: str | None = None) -> dict:
        """Preview renaming finish codes in zone properties, e.g. {"F03": "F02"}; whole codes only, each renamed
        once, "+" and other separators kept. Write mapping keys as they appear in the value ("W 12" is not "W12").
        Tapir dryRun, nothing changes. Returns a plan_token."""
        return preview_finish_code_remap_impl(gateway_provider(), port, code_properties, mapping, story)

    def apply_finish_code_remap(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_finish_code_remap using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Checks every result and reads the values back."""
        return apply_finish_code_remap_impl(gateway_provider(), port, plan_token)

    def get_model_summary(port: int) -> dict:
        """Open-source Archwiz Bridge tool: element counts by type, story and layer for the current database, as the overview step of a model QA
        review. Read-only."""
        return get_model_summary_impl(gateway_provider(), port)

    return add_tools(server, [
        (check_detectors_by_zone, "Check Detectors By Zone"),
        (find_tall_walls, "Find Tall Walls"),
        (check_finish_codes, "Check Finish Codes"),
        (preview_finish_code_remap, "Preview Finish Code Remap"),
        (apply_finish_code_remap, "Apply Finish Code Remap"),
        (get_model_summary, "Get Model Summary"),
    ])
