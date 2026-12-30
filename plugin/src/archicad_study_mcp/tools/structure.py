"""Structure and setting-out (batch 3c). Methods: domain/beam-slab-alignment-archicad.md,
domain/ifc-structural-review-archicad.md, domain/grid-setout-archicad.md."""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.edits import TOL, _results, plan_token
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story
from archicad_study_mcp.tools.undo import outcome, undo_note

STRUCTURAL_IFC = ["IfcBeam", "IfcColumn", "IfcMember", "IfcSlab", "IfcFooting", "IfcPile", "IfcWall"]
BEAM_BATCH = 100


# ---------------------------------------------------------------- beam top to slab underside

def _top_above_ref(anchor: str | None, h: float | None) -> tuple[float | None, str | None]:
    """Distance from the beam reference line up to the beam top, from the cross-section anchor point."""
    a = anchor or "TopCenter"
    warn = None if anchor else "anchorPoint missing; assumed TopCenter"
    if a.startswith("Top"):
        return 0.0, warn
    if not isinstance(h, (int, float)):
        return None, "beam height unreadable"
    return (h / 2 if a in ("Center", "MiddleLeft", "MiddleRight") else h), warn


def build_beam_alignment_plan(gw, port, story, max_gap_m: float = 1.0, beam_guids: list[str] | None = None) -> dict:
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    levels = {int(s["index"]): float(s.get("level") or 0.0) for s in ac.stories(gw, port)}
    beams, brows, bbad = _on_story(gw, port, "Beam", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    if beam_guids:
        beams = [b for b in beams if b in set(beam_guids)]
    slab_ids = ac.elements_by_type(gw, port, "Slab")
    slabs, sbad = [], 0
    for sid, row in zip(slab_ids, ac.details_of(gw, port, slab_ids, ["type", "id", "floorIndex", "details"])):
        d = row.get("details") or {}
        if "error" in row or not d.get("polygonOutline") or not isinstance(d.get("thickness"), (int, float)):
            sbad += 1
            continue
        top = levels.get(int(row.get("floorIndex", 0)), 0.0) + float(d.get("level") or 0.0) + \
            float(d.get("offsetFromTop") or 0.0)
        slabs.append({"guid": sid, "id": row.get("id"), "outline": d["polygonOutline"],
                      "holes": [h.get("polygonOutline") or [] for h in d.get("holes") or []],
                      "bottom": top - float(d["thickness"])})
    editable = set(ac.elements_by_type(gw, port, "Beam", ["IsEditable"]))
    plan, skipped, unchanged = [], [], 0
    base = levels.get(idx, 0.0)
    for b in beams:
        d = brows[b].get("details") or {}
        label = brows[b].get("id") or b
        if brows[b].get("hotlinkId") or b not in editable:
            skipped.append({"beam": label, "guid": b, "reason": "hotlinked" if brows[b].get("hotlinkId") else
                            "not editable (locked layer, Teamwork reservation, ...)"})
            continue
        if d.get("isSlanted") or abs(d.get("slantAngle") or 0.0) > 1e-9 or abs(d.get("verticalCurveHeight") or 0) > 0:
            skipped.append({"beam": label, "guid": b, "reason": "slanted or vertically curved"})
            continue
        up, warn = _top_above_ref(d.get("anchorPoint"), d.get("height"))
        bc, ec = d.get("begCoordinate"), d.get("endCoordinate")
        if up is None or not bc or not ec:
            skipped.append({"beam": label, "guid": b, "reason": warn or "geometry unreadable"})
            continue
        mx, my = (bc["x"] + ec["x"]) / 2, (bc["y"] + ec["y"]) / 2
        top = base + float(d.get("level") or 0.0) + up
        cands = [s for s in slabs if geo.point_in_ring(mx, my, s["outline"])
                 and not any(geo.point_in_ring(mx, my, h) for h in s["holes"])
                 and top - TOL - max_gap_m <= s["bottom"] <= top + max_gap_m]
        if not cands:
            skipped.append({"beam": label, "guid": b,
                            "reason": f"no slab underside within {max_gap_m} m above or below"})
            continue
        target = min(cands, key=lambda s: abs(s["bottom"] - top))
        new_level = target["bottom"] - base - up
        if abs(new_level - float(d.get("level") or 0.0)) <= TOL:
            unchanged += 1
            continue
        item = {"guid": b, "beam": label, "slab": target["id"] or target["guid"], "old_level_m": d.get("level"),
                "new_level_m": round(new_level, 6), "shift_m": round(new_level - float(d.get("level") or 0.0), 6),
                "beam_top_m": round(top, 6), "slab_bottom_m": round(target["bottom"], 6)}
        if warn:
            item["warning"] = warn
        if len(cands) > 1:
            item["warning"] = (item.get("warning", "") + "; several slabs in range, nearest used").lstrip("; ")
        plan.append(item)
    ac.explain_not_editable(gw, port, "Beam", skipped)
    token = plan_token("beams", idx, max_gap_m, [(r["guid"], r["new_level_m"]) for r in plan])
    return {"story": {"index": idx, "name": st.get("name")}, "plan": plan, "skipped": skipped,
            "unchanged": unchanged, "unreadable": bbad + sbad, "plan_token": token}


def preview_beam_slab_alignment_impl(gw, port, story, max_gap_m=1.0, beam_guids=None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, max_gap_m, beam_guids)
    p = build_beam_alignment_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "beam_slab_alignment", inputs, p)
    return p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model; nothing changed (ModifyBeams has no dryRun). The slab is "
                         "found under the beam midpoint. Check one calibration beam in Archicad before the batch.")
                + SINGLE_USE_NOTE}


def apply_beam_slab_alignment_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "beam_slab_alignment") as run:
        p = build_beam_alignment_plan(gw, port, *run.inputs)
        run.consume(p, writes=len(p["plan"]))
        failed, wrote = [], []
        for part in ac.chunks(p["plan"], BEAM_BATCH):
            run.sending(len(part))
            res = gw.tapir(port, "ModifyBeams", {"beamsWithDetails": [
                {"elementId": {"guid": r["guid"]}, "level": r["new_level_m"]} for r in part]})
            for r, x in zip(part, _results(res, len(part), "ModifyBeams")):
                run.answered(r["guid"] if x.get("success") else None)
                wrote.append(outcome(x, x.get("success")))
                if not x.get("success"):
                    failed.append({"beam": r["beam"], "error": ac.error_text(x)})
        ids = [r["guid"] for r in p["plan"]]
        mismatched = []
        for r, row in zip(p["plan"], ac.details_of(gw, port, ids, ["details"])):
            got = (row.get("details") or {}).get("level")
            if not isinstance(got, (int, float)) or abs(got - r["new_level_m"]) > 1e-4:
                mismatched.append({"beam": r["beam"], "expected": r["new_level_m"], "read_back": got})
        return with_preview_result({
            "story": p["story"], "attempted": len(ids), "write_failed": failed, "read_back_mismatch": mismatched,
            "skipped": p["skipped"], "success": not failed and not mismatched,
            "note": undo_note(wrote, BEAM_BATCH, "beams")})


# ---------------------------------------------------------------- IFC structural review

def find_ifc_structural_candidates_impl(gw: ArchicadGateway, port: int, ifc_types: list[str] | None = None,
                                        element_types: list[str] | None = None) -> dict:
    want = set(ifc_types or STRUCTURAL_IFC)
    scan = element_types or ["Object", "Morph", "Beam", "Column", "Slab", "Wall"]
    native = {"Beam": "IfcBeam", "Column": "IfcColumn", "Slab": "IfcSlab", "Wall": "IfcWall"}
    by_pair: Counter = Counter()
    candidates, bad = [], 0
    for etype in scan:
        guids = ac.elements_by_type(gw, port, etype)
        for part in ac.chunks(guids):
            res = gw.tapir(port, "GetIFCTypeOfElements", {"elements": [ac.eid(x) for x in part]})
            rows = res.get("elementIFCTypes") or []
            if len(rows) != len(part):
                raise ac.ArchicadDataError("GetIFCTypeOfElements results not aligned with the input.")
            for gid, row in zip(part, rows):
                if not isinstance(row, dict) or "error" in row:
                    bad += 1
                    continue
                ifc = row.get("ifcType") or ""
                if ifc not in want:
                    continue
                by_pair[(etype, ifc)] += 1
                if native.get(etype) != ifc:
                    candidates.append({"guid": gid, "element_type": etype, "ifc_type": ifc})
    return {"by_element_and_ifc_type": [{"element_type": e, "ifc_type": i, "count": n}
                                        for (e, i), n in sorted(by_pair.items())],
            "non_native_candidates": candidates[:500], "candidate_count": len(candidates), "unreadable": bad,
            "note": "Candidates are elements exported as a structural IFC type that are not the matching native "
                    "Archicad tool (e.g. an Object exported as IfcBeam). Rebuilding them as native elements is a "
                    "separate, user-confirmed step."}


# ---------------------------------------------------------------- grids

def get_grids_impl(gw: ArchicadGateway, port: int) -> dict:
    ac.require_model_window(gw, port)
    rows = gw.tapir(port, "GetGridElements", {"includeParameters": False}).get("gridElements") or []
    out = []
    for r in rows:
        pos, ang, ln = r.get("pos") or {}, float(r.get("angle") or 0.0), float(r.get("length") or 0.0)
        out.append({"guid": ac.guid_of(r), "story_index": r.get("floorIndex"), "start": pos,
                    "end": {"x": round(pos.get("x", 0) + ln * math.cos(ang), 6),
                            "y": round(pos.get("y", 0) + ln * math.sin(ang), 6)},
                    "angle_deg": round(math.degrees(ang), 6), "length_m": ln, "library_part": r.get("libraryPartName")})
    return {"grid_elements": out, "count": len(out),
            "note": "Grid elements placed with the Grid Tool. Labels are GDL parameters and are not read here."}


GRID_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O, which read as 1 and 0


def grid_letter(index: int) -> str:
    """Default letter of the index-th grid line (0 = A): after Z come AA, AB ..., still without I and O."""
    name, n = "", index + 1
    while n:
        n, r = divmod(n - 1, len(GRID_LETTERS))
        name = GRID_LETTERS[r] + name
    return name


def build_grid_plan(x_spacings_m: list[float], y_spacings_m: list[float], origin_x_m: float = 0.0,
                    origin_y_m: float = 0.0, extension_m: float = 2.0, x_labels: list[str] | None = None,
                    y_labels: list[str] | None = None, story_index: int | None = None,
                    label_parameter: str | None = None) -> dict:
    if any(s <= 0 for s in x_spacings_m + y_spacings_m):
        raise PreviewInputError("Spacings must be positive.")
    xs = [origin_x_m]
    for s in x_spacings_m:
        xs.append(xs[-1] + s)
    ys = [origin_y_m]
    for s in y_spacings_m:
        ys.append(ys[-1] + s)
    xl = x_labels or [str(i + 1) for i in range(len(xs))]
    yl = y_labels or [grid_letter(i) for i in range(len(ys))]
    if len(xl) != len(xs) or len(yl) != len(ys):
        raise PreviewInputError(f"Need {len(xs)} x labels and {len(ys)} y labels.")
    y0, y1, x0, x1 = ys[0] - extension_m, ys[-1] + extension_m, xs[0] - extension_m, xs[-1] + extension_m
    plan = [{"label": lab, "start": {"x": x, "y": y0}, "end": {"x": x, "y": y1}} for lab, x in zip(xl, xs)]
    plan += [{"label": lab, "start": {"x": x0, "y": y}, "end": {"x": x1, "y": y}} for lab, y in zip(yl, ys)]
    token = plan_token("grids", story_index, label_parameter, plan)
    return {"story_index": story_index, "label_parameter": label_parameter, "plan": plan, "x_positions_m": xs,
            "y_positions_m": ys, "plan_token": token}


def _grid_preview_plan(gw, port, x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m,
                       x_labels, y_labels, story, label_parameter):
    """The grid lines and the index of the story they go to, which is what the model decides here."""
    index = int(resolve_story(gw, port, story)["index"]) if story is not None else None
    return build_grid_plan(x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m, x_labels,
                           y_labels, index, label_parameter)


def preview_create_grids_impl(gw, port, x_spacings_m, y_spacings_m, origin_x_m=0.0, origin_y_m=0.0,
                              extension_m=2.0, x_labels=None, y_labels=None, story=None,
                              label_parameter=None) -> dict:
    project = project_identity(gw, port)
    inputs = (x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m, x_labels, y_labels, story,
              label_parameter)
    p = _grid_preview_plan(gw, port, *inputs)
    existing = get_grids_impl(gw, port)["count"]
    token = issue_preview(gw, port, project, "create_grids", inputs, p)
    return p | {"plan_token": token, "existing_grid_elements": existing, "preview_only": True,
                "note": ("Nothing changed. Vertical lines run along Y (labelled by x_labels), horizontal ones along X. "
                         "Labels are written only if label_parameter names the marker's GDL text parameter; otherwise "
                         "set them in Archicad.") + SINGLE_USE_NOTE}


def apply_create_grids_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "create_grids") as run:
        p = _grid_preview_plan(gw, port, *run.inputs)
        idx, label_parameter = p["story_index"], p["label_parameter"]
        data = []
        for r in p["plan"]:
            it = {"begCoordinate": r["start"], "endCoordinate": r["end"]}
            if idx is not None:
                it["floorIndex"] = idx
            if label_parameter:
                it["parameters"] = [{"name": label_parameter, "value": r["label"]}]
            data.append(it)
        run.consume(p, writes=len(data))
        if idx is not None:
            ac.show_story(gw, port, idx)
        run.sending(len(data))
        out = gw.tapir(port, "CreateGridElements", {"gridElements": data}).get("elements") or []
        if len(out) != len(data):
            raise ac.ArchicadDataError("CreateGridElements results not aligned with the input; check the model.")
        created, failed, wrote = [], [], []
        for r, x in zip(p["plan"], out):
            gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
            run.answered(gid)
            wrote.append(outcome(x, gid))
            (created.append((r, gid)) if gid else failed.append({"label": r["label"], "error": ac.error_text(x)}))
        now = {g["guid"]: g for g in get_grids_impl(gw, port)["grid_elements"]}
        mismatched = []
        for r, gid in created:
            got = now.get(gid)
            if not got or abs(got["start"].get("x", 1e9) - r["start"]["x"]) > 1e-4 or \
                    abs(got["start"].get("y", 1e9) - r["start"]["y"]) > 1e-4:
                mismatched.append({"label": r["label"], "guid": gid, "read_back": got and got["start"]})
        return with_preview_result({
            "attempted": len(data), "created": [{"label": r["label"], "guid": gid} for r, gid in created],
            "write_failed": failed, "read_back_mismatch": mismatched,
            "success": not failed and not mismatched,
            "note": undo_note(wrote, max(len(data), 1), "grid lines")})


# ---------------------------------------------------------------- registration

def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_beam_slab_alignment(port: int, story: str, max_gap_m: float = 1.0,
                                    beam_guids: list[str] | None = None) -> dict:
        """Preview moving straight, horizontal beams of one story so their top meets the underside of the slab above
        or below their midpoint (within max_gap_m). Nothing changes; returns per-beam old/new level and a
        plan_token."""
        return preview_beam_slab_alignment_impl(gateway_provider(), port, story, max_gap_m, beam_guids)

    def apply_beam_slab_alignment(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_beam_slab_alignment using its single-use plan_token and the same port.
        Call only after the user confirmed that preview (ideally after a one-beam trial). Checks every result and
        reads the levels back."""
        return apply_beam_slab_alignment_impl(gateway_provider(), port, plan_token)

    def find_ifc_structural_candidates(port: int, ifc_types: list[str] | None = None,
                                       element_types: list[str] | None = None) -> dict:
        """Counts elements by Archicad tool and IFC type for structural IFC types, and lists elements exported as a
        structural type that are not the matching native tool (e.g. Objects as IfcBeam). Read-only."""
        return find_ifc_structural_candidates_impl(gateway_provider(), port, ifc_types, element_types)

    def get_grids(port: int) -> dict:
        """Grid elements placed with the Grid Tool: start, end, angle, length, story. Read-only."""
        return get_grids_impl(gateway_provider(), port)

    def preview_create_grids(port: int, x_spacings_m: list[float], y_spacings_m: list[float], origin_x_m: float = 0.0,
                             origin_y_m: float = 0.0, extension_m: float = 2.0, x_labels: list[str] | None = None,
                             y_labels: list[str] | None = None, story: str | None = None,
                             label_parameter: str | None = None) -> dict:
        """Preview an orthogonal grid from bay spacings (metres) and an origin: one vertical line per x position and
        one horizontal line per y position, extended by extension_m. Default labels: 1, 2, 3 ... for vertical lines
        from left to right; A, B, C ... for horizontal lines from bottom to top, without I and O (after Z: AA, AB).
        x_labels / y_labels are used exactly as given. Each plan line shows its label. Nothing changes."""
        return preview_create_grids_impl(gateway_provider(), port, x_spacings_m, y_spacings_m, origin_x_m,
                                         origin_y_m, extension_m, x_labels, y_labels, story, label_parameter)

    def apply_create_grids(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_create_grids using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Reads the grid elements back."""
        return apply_create_grids_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (preview_beam_slab_alignment, "Preview Beam Slab Alignment"),
        (apply_beam_slab_alignment, "Apply Beam Slab Alignment"),
        (find_ifc_structural_candidates, "Find IFC Structural Candidates"),
        (get_grids, "Get Grids"),
        (preview_create_grids, "Preview Create Grids"),
        (apply_create_grids, "Apply Create Grids"),
    ])
