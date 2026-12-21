"""Curtain wall panel patterns and facade panels (batch 3e). Methods: domain/curtain-wall-pattern-archicad.md,
domain/facade-panels-archicad.md. Neither ModifyCurtainWallPanels nor CreateMorphs has a dryRun: previews are computed
and bound to a plan_token; apply refuses if the plan changed and reads back."""

from __future__ import annotations

import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.edits import _results, plan_token

NOT_ATOMIC = "Writes are not atomic. Undo in Archicad (Ctrl+Z) if the result is not wanted."
MAX_PANELS = 2000


# ---------------------------------------------------------------- curtain wall panels

def _cluster(values: list[float], tol: float) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _index(v: float, centers: list[float], tol: float) -> int:
    for i, c in enumerate(centers):
        if abs(v - c) <= tol:
            return i
    return min(range(len(centers)), key=lambda i: abs(v - centers[i]))


def read_curtain_wall(gw, port, cw_guid: str, tol_m: float = 0.05) -> dict:
    row = ac.details_of(gw, port, [cw_guid], ["type", "id", "details", "hotlinkId"])[0]
    if "error" in row or row.get("type") != "CurtainWall":
        raise ac.ArchicadDataError(f"{cw_guid} is not a readable curtain wall.")
    d = row.get("details") or {}
    ref = d.get("referenceLine") or []
    if len(ref) < 2:
        raise ac.ArchicadDataError("Curtain wall reference line unreadable.")
    x0, y0 = float(ref[0]["x"]), float(ref[0]["y"])
    dx, dy = float(ref[-1]["x"]) - x0, float(ref[-1]["y"]) - y0
    ln = math.hypot(dx, dy) or 1.0
    ux, uy = dx / ln, dy / ln
    subs = gw.tapir(port, "GetSubelementsOfHierarchicalElements", {"elements": [ac.eid(cw_guid)]}).get("subelements")
    panels = [ac.guid_of(p) for p in ((subs or [{}])[0].get("cWallPanels") or [])]
    if len(panels) > MAX_PANELS:
        raise ac.ArchicadDataError(f"More than {MAX_PANELS} panels; split the work.")
    cells = []
    for pid, pr in zip(panels, ac.details_of(gw, port, panels, ["details"])):
        pd = pr.get("details") or {}
        if "error" in pr or pd.get("isHidden"):
            continue
        c = pd.get("centroid")
        if not c:
            pts = pd.get("polygonCoordinates") or []
            if not pts:
                continue
            c = {k: sum(p[k] for p in pts) / len(pts) for k in ("x", "y", "z")}
        cells.append({"guid": pid, "s": (c["x"] - x0) * ux + (c["y"] - y0) * uy, "z": c["z"],
                      "class_name": pd.get("className"), "class_index": pd.get("classIndex"),
                      "segment": pd.get("segmentIndex")})
    cols = _cluster([c["s"] for c in cells], tol_m)
    rows = list(reversed(_cluster([c["z"] for c in cells], tol_m)))  # top first
    for c in cells:
        c["col"], c["row"] = _index(c["s"], cols, tol_m), _index(c["z"], rows, tol_m)
    classes = [{"index": k.get("classIndex"), "name": k.get("className"), "thickness_m": k.get("thickness")}
               for k in d.get("panelClasses") or []]
    return {"id": row.get("id"), "hotlinked": bool(row.get("hotlinkId")), "classes": classes, "cells": cells,
            "rows": len(rows), "cols": len(cols)}


def get_curtain_wall_panels_impl(gw: ArchicadGateway, port: int, cw_guid: str, tol_m: float = 0.05) -> dict:
    cw = read_curtain_wall(gw, port, cw_guid, tol_m)
    grid = [["" for _ in range(cw["cols"])] for _ in range(cw["rows"])]
    for c in cw["cells"]:
        grid[c["row"]][c["col"]] = c["class_name"] or str(c["class_index"])
    return {"curtain_wall": cw["id"] or cw_guid, "panel_classes": cw["classes"], "rows": cw["rows"],
            "cols": cw["cols"], "panels": len(cw["cells"]), "grid_top_down": grid,
            "note": "Rows are numbered from the top, columns from the start of the reference line. Panels of several "
                    "segments share one grid when they line up."}


def build_panel_pattern_plan(gw, port, cw_guid, pattern: list[list[str]], tol_m=0.05) -> dict:
    if not pattern or not all(pattern):
        raise ac.ArchicadDataError("pattern must be a non-empty list of rows, e.g. [[\"Glass\", \"Solid\"]].")
    cw = read_curtain_wall(gw, port, cw_guid, tol_m)
    if cw["hotlinked"]:
        raise ac.ArchicadDataError("The curtain wall is in a hotlink.")
    by_name = {k["name"]: k["index"] for k in cw["classes"]}
    by_idx = {str(k["index"]): k["index"] for k in cw["classes"]}
    resolved = []
    for r in pattern:
        row = []
        for v in r:
            key = str(v)
            if key in by_name:
                row.append(by_name[key])
            elif key in by_idx:
                row.append(by_idx[key])
            else:
                raise ac.ArchicadDataError(f"Panel class {v!r} not on this curtain wall; classes: "
                                           f"{[k['name'] for k in cw['classes']]}.")
        resolved.append(row)
    plan, unchanged = [], 0
    for c in sorted(cw["cells"], key=lambda c: (c["row"], c["col"])):
        target = resolved[c["row"] % len(resolved)][c["col"] % len(resolved[c["row"] % len(resolved)])]
        if target == c["class_index"]:
            unchanged += 1
            continue
        plan.append({"guid": c["guid"], "row": c["row"], "col": c["col"], "old_class": c["class_name"],
                     "new_class_index": target})
    names = {k["index"]: k["name"] for k in cw["classes"]}
    for p in plan:
        p["new_class"] = names.get(p["new_class_index"])
    token = plan_token("cw", cw_guid, [(p["guid"], p["new_class_index"]) for p in plan])
    return {"curtain_wall": cw["id"] or cw_guid, "rows": cw["rows"], "cols": cw["cols"], "plan": plan,
            "unchanged": unchanged, "plan_token": token}


def preview_curtain_panel_pattern_impl(gw, port, cw_guid, pattern, tol_m=0.05) -> dict:
    p = build_panel_pattern_plan(gw, port, cw_guid, pattern, tol_m)
    return p | {"preview_only": True, "note": "Nothing changed. The pattern repeats over rows (from the top) and "
                                              "columns (from the reference line start)."}


def apply_curtain_panel_pattern_impl(gw, port, cw_guid, pattern, plan_token_: str, tol_m=0.05) -> dict:
    p = build_panel_pattern_plan(gw, port, cw_guid, pattern, tol_m)
    if p["plan_token"] != plan_token_:
        raise ac.ArchicadDataError("The curtain wall changed since the preview (plan_token differs). Preview again.")
    failed = []
    for part in ac.chunks(p["plan"], 200):
        res = gw.tapir(port, "ModifyCurtainWallPanels", {"panelsWithDetails": [
            {"panelId": {"guid": r["guid"]}, "classIndex": r["new_class_index"]} for r in part]})
        for r, x in zip(part, _results(res, len(part), "ModifyCurtainWallPanels")):
            if not x.get("success"):
                failed.append({"row": r["row"], "col": r["col"], "error": ac.error_text(x)})
    ids = [r["guid"] for r in p["plan"]]
    mismatched = [{"row": r["row"], "col": r["col"], "expected": r["new_class"],
                   "read_back": (row.get("details") or {}).get("className")}
                  for r, row in zip(p["plan"], ac.details_of(gw, port, ids, ["details"]))
                  if (row.get("details") or {}).get("classIndex") != r["new_class_index"]]
    return {"curtain_wall": p["curtain_wall"], "attempted": len(ids), "write_failed": failed,
            "read_back_mismatch": mismatched, "success": not failed and not mismatched, "note": NOT_ATOMIC}


# ---------------------------------------------------------------- facade panels (morph boxes on a wall face)

def build_facade_plan(gw, port, wall_guid: str, panel_width_m: float, panel_height_m: float, gap_m: float = 0.0,
                      depths_m: list[float] | None = None, side: str = "right", face_offset_m: float | None = None,
                      bottom_m: float = 0.0, top_m: float | None = None) -> dict:
    if panel_width_m <= 0 or panel_height_m <= 0 or gap_m < 0:
        raise ac.ArchicadDataError("Panel sizes must be > 0 and gap >= 0.")
    if side not in ("left", "right"):
        raise ac.ArchicadDataError("side must be 'left' or 'right' of the wall reference line (start → end).")
    depths = depths_m or [0.05]
    if any(x <= 0 for x in depths):
        raise ac.ArchicadDataError("Depths must be > 0.")
    row = ac.details_of(gw, port, [wall_guid], ["type", "id", "floorIndex", "details", "hotlinkId"])[0]
    d = row.get("details") or {}
    if "error" in row or row.get("type") != "Wall":
        raise ac.ArchicadDataError(f"{wall_guid} is not a readable wall.")
    if row.get("hotlinkId") or d.get("geometryType", "Straight") != "Straight" or abs(d.get("arcAngle") or 0) > 1e-9:
        raise ac.ArchicadDataError("Only straight walls outside hotlinks are supported.")
    b, e, t = d["begCoordinate"], d["endCoordinate"], float(d.get("begThickness") or 0.0)
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
    ux, uy = (e["x"] - b["x"]) / ln, (e["y"] - b["y"]) / ln
    sgn = -1.0 if side == "right" else 1.0
    nx, ny = -uy * sgn, ux * sgn  # outward normal on the chosen side
    off = face_offset_m if face_offset_m is not None else t + 0.02
    levels = {int(s["index"]): float(s.get("level") or 0.0) for s in ac.stories(gw, port)}
    z0 = levels.get(int(row.get("floorIndex", 0)), 0.0) + float(d.get("bottomOffset") or 0.0)
    height = (top_m if top_m is not None else float(d.get("height") or 0.0)) - bottom_m
    ncol = int((ln + gap_m) // (panel_width_m + gap_m))
    nrow = int((height + gap_m) // (panel_height_m + gap_m))
    if ncol * nrow == 0:
        raise ac.ArchicadDataError("No panel fits on this wall face with these sizes.")
    if ncol * nrow > MAX_PANELS:
        raise ac.ArchicadDataError(f"{ncol * nrow} panels exceed {MAX_PANELS}.")
    margin = (ln - (ncol * panel_width_m + (ncol - 1) * gap_m)) / 2
    plan = []
    for r in range(nrow):
        for c in range(ncol):
            dep = depths[(r * ncol + c) % len(depths)]
            s = margin + c * (panel_width_m + gap_m)
            # box spans x along the wall, y outward, z up; basePoint is its corner on the wall side
            bx = b["x"] + ux * s + nx * off
            by_ = b["y"] + uy * s + ny * off
            plan.append({"row": r, "col": c, "depth_m": dep,
                         "base": {"x": round(bx, 6), "y": round(by_, 6),
                                  "z": round(z0 + bottom_m + r * (panel_height_m + gap_m), 6)},
                         "size": {"x": panel_width_m, "y": dep, "z": panel_height_m}})
    axes = {"xAxis": {"x": ux, "y": uy, "z": 0.0}, "yAxis": {"x": nx, "y": ny, "z": 0.0}, "zAxis": {"x": 0, "y": 0, "z": 1}}
    token = plan_token("facade", wall_guid, axes, [(p["base"], p["size"]) for p in plan])
    return {"wall": row.get("id") or wall_guid, "grid": {"rows": nrow, "cols": ncol}, "side": side,
            "face_offset_m": off, "axes": axes, "plan": plan, "plan_token": token}


def preview_facade_panels_impl(gw, port, wall_guid, panel_width_m, panel_height_m, gap_m=0.0, depths_m=None,
                               side="right", face_offset_m=None, bottom_m=0.0, top_m=None) -> dict:
    p = build_facade_plan(gw, port, wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m,
                          bottom_m, top_m)
    shown = p["plan"][:60]
    return p | {"plan": shown, "panel_count": len(p["plan"]), "preview_only": True,
                "note": ("Nothing changed. Panels are box morphs centred along the wall, offset from the reference "
                         "line by face_offset_m on the chosen side; depths repeat in order. Openings are not cut.")}


def apply_facade_panels_impl(gw, port, wall_guid, panel_width_m, panel_height_m, plan_token_: str, gap_m=0.0,
                             depths_m=None, side="right", face_offset_m=None, bottom_m=0.0, top_m=None,
                             favorite_name: str | None = None) -> dict:
    p = build_facade_plan(gw, port, wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m,
                          bottom_m, top_m)
    if p["plan_token"] != plan_token_:
        raise ac.ArchicadDataError("The wall changed since the preview (plan_token differs). Preview again.")
    created, failed = [], []
    for part in ac.chunks(p["plan"], 100):
        data = []
        for r in part:
            m = {"basePoint": r["base"], "size": r["size"], **p["axes"]}
            if favorite_name:
                m["favoriteName"] = favorite_name
            data.append(m)
        out = gw.tapir(port, "CreateMorphs", {"morphsData": data}).get("elements") or []
        if len(out) != len(part):
            raise ac.ArchicadDataError("CreateMorphs results not aligned with the input; check the model.")
        for r, x in zip(part, out):
            gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
            (created.append(gid) if gid else failed.append({"row": r["row"], "col": r["col"],
                                                            "error": ac.error_text(x)}))
    missing = [g for g, row in zip(created, ac.details_of(gw, port, created, ["type"]))
               if "error" in row or row.get("type") != "Morph"]
    return {"wall": p["wall"], "attempted": len(p["plan"]), "created": len(created), "morph_guids": created[:200],
            "write_failed": failed[:50], "read_back_missing": missing, "success": not failed and not missing,
            "note": NOT_ATOMIC}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_curtain_wall_panels(port: int, cw_guid: str, tol_m: float = 0.05) -> dict:
        """Panel classes of a curtain wall and its visible panels as a grid (rows from the top, columns from the
        reference-line start) with the class name in each cell. Read-only."""
        return get_curtain_wall_panels_impl(gateway_provider(), port, cw_guid, tol_m)

    def preview_curtain_panel_pattern(port: int, cw_guid: str, pattern: list[list[str]], tol_m: float = 0.05) -> dict:
        """Preview assigning panel classes by a repeating pattern of rows (top first) of class names or indexes,
        e.g. [["Glass", "Glass", "Solid"]]. Nothing changes; returns a plan_token."""
        return preview_curtain_panel_pattern_impl(gateway_provider(), port, cw_guid, pattern, tol_m)

    def apply_curtain_panel_pattern(port: int, cw_guid: str, pattern: list[list[str]], plan_token: str,
                                    tol_m: float = 0.05) -> dict:
        """Apply the panel pattern previewed by preview_curtain_panel_pattern. Call only after the user confirmed that
        preview. Reads the panel classes back."""
        return apply_curtain_panel_pattern_impl(gateway_provider(), port, cw_guid, pattern, plan_token, tol_m)

    def preview_facade_panels(port: int, wall_guid: str, panel_width_m: float, panel_height_m: float,
                              gap_m: float = 0.0, depths_m: list[float] | None = None, side: str = "right",
                              face_offset_m: float | None = None, bottom_m: float = 0.0,
                              top_m: float | None = None) -> dict:
        """Preview a grid of box panels (morphs) on one side of a straight wall: panel size, gap, a repeating list of
        depths for relief, offset from the reference line. Nothing changes; returns a plan_token."""
        return preview_facade_panels_impl(gateway_provider(), port, wall_guid, panel_width_m, panel_height_m, gap_m,
                                          depths_m, side, face_offset_m, bottom_m, top_m)

    def apply_facade_panels(port: int, wall_guid: str, panel_width_m: float, panel_height_m: float, plan_token: str,
                            gap_m: float = 0.0, depths_m: list[float] | None = None, side: str = "right",
                            face_offset_m: float | None = None, bottom_m: float = 0.0, top_m: float | None = None,
                            favorite_name: str | None = None) -> dict:
        """Create the facade panels previewed by preview_facade_panels, optionally from a Morph favorite. Call only
        after the user confirmed that preview. Checks the new morphs exist."""
        return apply_facade_panels_impl(gateway_provider(), port, wall_guid, panel_width_m, panel_height_m,
                                        plan_token, gap_m, depths_m, side, face_offset_m, bottom_m, top_m,
                                        favorite_name)

    return add_tools(server, [
        (get_curtain_wall_panels, "Get Curtain Wall Panels"),
        (preview_curtain_panel_pattern, "Preview Curtain Panel Pattern"),
        (apply_curtain_panel_pattern, "Apply Curtain Panel Pattern"),
        (preview_facade_panels, "Preview Facade Panels"),
        (apply_facade_panels, "Apply Facade Panels"),
    ])
