"""Curtain wall panel patterns and facade panels (batch 3e). Methods: domain/curtain-wall-pattern-archicad.md,
domain/facade-panels-archicad.md. Neither ModifyCurtainWalls nor CreateMorphs has a dryRun: previews are computed
and bound to a plan_token; apply refuses if the plan changed and reads back."""

from __future__ import annotations

import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools import duplicates
from archicad_study_mcp.tools.dxf import plan_listing
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.edits import _results, plan_token
from archicad_study_mcp.tools.undo import outcome, undo_note
from archicad_study_mcp.versions import TapirVersionError, require_facade_tapir

MAX_PANELS = 2000
PANEL_BATCH = 100
FACE_GAP_M = 0.02
SAME_PANEL_M = FACE_GAP_M / 2  # nearer than this is the same place; panels one default gap apart are not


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
            "rows": len(rows), "cols": len(cols), "segments": len(ref) - 1, "columns_at": cols, "rows_at": rows,
            "primary": d.get("primaryPattern"), "secondary": d.get("secondaryPattern"),
            "pattern_cells": d.get("cells")}


def get_curtain_wall_panels_impl(gw: ArchicadGateway, port: int, cw_guid: str, tol_m: float = 0.05) -> dict:
    cw = read_curtain_wall(gw, port, cw_guid, tol_m)
    grid = [["" for _ in range(cw["cols"])] for _ in range(cw["rows"])]
    for c in cw["cells"]:
        grid[c["row"]][c["col"]] = c["class_name"] or str(c["class_index"])
    return {"curtain_wall": cw["id"] or cw_guid, "panel_classes": cw["classes"], "rows": cw["rows"],
            "cols": cw["cols"], "panels": len(cw["cells"]), "grid_top_down": grid,
            "note": "Rows are numbered from the top, columns from the start of the reference line. Panels of several "
                    "segments share one grid when they line up."}


def _pattern_change(cw: dict, target: dict[tuple[int, int], int]) -> dict:
    """The ModifyCurtainWalls fields that give every panel its target class, or {"blocked": reason}.

    Archicad 28 refuses a class for a single panel (ModifyCurtainWallPanels), so the classes are written into the
    cells of the wall's own pattern: into the present pattern unit when the request repeats with it, otherwise into one
    unit that covers the whole wall, made of the same column and row sizes."""
    prim, sec, base = cw["primary"], cw["secondary"], cw["pattern_cells"]
    if not prim or not sec or not base:
        return {"blocked": "Archicad does not return the pattern of this curtain wall (number-of-divisions logic, or no "
                           "pattern). Set the panel classes in Archicad's curtain wall edit mode."}
    if any((c.get("crossingFrameType") or "None") != "None" for c in base):
        return {"blocked": "The pattern has diagonal frames; set the panel classes in Archicad."}
    if len(target) != cw["rows"] * cw["cols"]:
        return {"blocked": "Some grid positions have no visible panel (merged, empty or deleted cells); set the panel "
                           "classes in Archicad."}
    n_col, n_row = len(prim["sizes"]), len(sec["sizes"])
    by_cell = {(c["columnIndex"], c["rowIndex"]): c for c in base}
    unit: dict[tuple[int, int], int] = {}
    starts = all((p.get("origin") or "StartWithPattern") == "StartWithPattern" for p in (prim, sec))
    fits = starts and cw["segments"] == 1
    for (r, c), cls in target.items():
        key = (c % n_col, (cw["rows"] - 1 - r) % n_row)  # Archicad counts rows from the bottom
        fits = fits and unit.setdefault(key, cls) == cls
    if fits:
        return {"method": "pattern unit", "fields": {"cells": [
            {"columnIndex": c, "rowIndex": r, "panelClassIndex": cls} for (c, r), cls in sorted(unit.items())]}}
    if cw["segments"] != 1:
        return {"blocked": "The curtain wall has several segments and shares one pattern between them; set the panel "
                           "classes in Archicad."}

    def whole(pattern: dict, count: int) -> dict:
        n = len(pattern["sizes"])
        out = {k: v for k, v in pattern.items() if k in ("logic", "origin")}
        out["sizes"] = [pattern["sizes"][i % n] for i in range(count)]
        flex = pattern.get("flexibleIndices")
        if flex:
            out["flexibleIndices"] = [i for i in range(count) if i % n in flex]
        return out

    cells = []
    for r in range(cw["rows"]):
        for c in range(cw["cols"]):
            old = by_cell.get((c % n_col, r % n_row), {})
            cells.append({k: v for k, v in old.items() if k != "rightPanelClassIndex"} |
                         {"columnIndex": c, "rowIndex": r, "panelClassIndex": target[(cw["rows"] - 1 - r, c)]})
    return {"method": "whole wall", "fields": {"primaryPattern": whole(prim, cw["cols"]),
                                               "secondaryPattern": whole(sec, cw["rows"]), "cells": cells}}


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
    wanted: dict[tuple[int, int], int] = {}
    for c in sorted(cw["cells"], key=lambda c: (c["row"], c["col"])):
        target = resolved[c["row"] % len(resolved)][c["col"] % len(resolved[c["row"] % len(resolved)])]
        wanted[(c["row"], c["col"])] = target
        if target == c["class_index"]:
            unchanged += 1
            continue
        plan.append({"guid": c["guid"], "row": c["row"], "col": c["col"], "old_class": c["class_name"],
                     "new_class_index": target})
    names = {k["index"]: k["name"] for k in cw["classes"]}
    for p in plan:
        p["new_class"] = names.get(p["new_class_index"])
    change = _pattern_change(cw, wanted) if plan else {}
    token = plan_token("cw", cw_guid, [(p["guid"], p["new_class_index"]) for p in plan], change)
    return {"curtain_wall": cw["id"] or cw_guid, "rows": cw["rows"], "cols": cw["cols"], "plan": plan,
            "unchanged": unchanged, "method": change.get("method"), "blocked": change.get("blocked"),
            "plan_token": token, "_cw": cw, "_wanted": wanted, "_fields": change.get("fields")}


def preview_curtain_panel_pattern_impl(gw, port, cw_guid, pattern, tol_m=0.05) -> dict:
    project = project_identity(gw, port)
    inputs = (cw_guid, pattern, tol_m)
    p = build_panel_pattern_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "curtain_panel_pattern", inputs, p)
    return {k: v for k, v in p.items() if not k.startswith("_")} | {
        "plan_token": token, "preview_only": True,
        "note": "Nothing changed. The pattern repeats over rows (from the top) and columns (from the reference "
                "line start). Classes are written into the curtain wall's own pattern: Archicad rebuilds its "
                "frames and panels, so hand-made changes to single frames or panels can be lost. Method 'whole "
                "wall' also makes the pattern unit as large as the wall. If blocked is set, apply is refused."
                + SINGLE_USE_NOTE}


def apply_curtain_panel_pattern_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "curtain_panel_pattern") as run:
        p = build_panel_pattern_plan(gw, port, *run.inputs)
        if p != run.previewed():
            raise ac.ArchicadDataError("The curtain wall changed since the preview. Nothing was changed and the "
                                       "plan_token is used up. Preview again.")
        if p["blocked"]:
            raise ac.ArchicadDataError(p["blocked"] + " Nothing was changed.")
        name = p["curtain_wall"]
        run.consume(p, writes=int(bool(p["plan"])))
        if not p["plan"]:
            return {"curtain_wall": name, "attempted": 0, "success": True, "note": undo_note([], 1, "panels")}
        cw_guid, _, tol_m = run.inputs
        run.sending(1)
        res = _results(gw.tapir(port, "ModifyCurtainWalls", {"curtainWallsWithDetails": [
            {"elementId": {"guid": cw_guid}} | p["_fields"]]}), 1, "ModifyCurtainWalls")[0]
        run.answered(cw_guid if res.get("success") else None)
        failed = [] if res.get("success") else [ac.error_text(res) or "ModifyCurtainWalls failed"]
        # Archicad rebuilds the panels, so read them back by position, not by GUID.
        before, now = p["_cw"], read_curtain_wall(gw, port, cw_guid, tol_m)
        names = {k["index"]: k["name"] for k in now["classes"]}
        moved = [(now["rows"], now["cols"]) != (before["rows"], before["cols"])]
        if not moved[0]:
            moved += [abs(a - b) > tol_m for k in ("columns_at", "rows_at") for a, b in zip(before[k], now[k])]
        got = {(c["row"], c["col"]): c["class_index"] for c in now["cells"]}
        mismatched = [{"row": r, "col": c, "expected": names.get(cls), "read_back": names.get(got.get((r, c)))}
                      for (r, c), cls in p["_wanted"].items() if got.get((r, c)) != cls]
        wrote = outcome(res, res.get("success"))
        if not wrote and (any(moved) or got != {(c["row"], c["col"]): c["class_index"] for c in before["cells"]}):
            wrote = None  # the wall did change, so a refusal does not prove that nothing was written
        return with_preview_result({
            "curtain_wall": name, "attempted": len(p["plan"]), "method": p["method"], "write_failed": failed,
            "read_back_mismatch": mismatched, "grid_changed": any(moved),
            "success": not failed and not mismatched and not any(moved),
            "note": (("The panel grid moved; undo in Archicad (Ctrl+Z). " if wrote else "The panel grid moved. ")
                     if any(moved) else "") + undo_note([wrote], 1, "panels") +
                    (" If the step shown there is this change of the curtain wall, press Undo once."
                     if any(moved) and not wrote else "")})


# ---------------------------------------------------------------- facade panels (morph boxes on a wall face)

def _require_tapir(gw, port) -> None:
    """Refuse before anything else is read, so no preview is issued that could not be applied."""
    try:
        version = gw.tapir(port, "GetAddOnVersion", {}).get("version")
    except Exception:  # an unknown version counts as too old
        version = None
    try:
        require_facade_tapir(version)
    except TapirVersionError as error:
        raise ac.ArchicadDataError(str(error)) from error


def _wall_centre_offset(gw, port, wall_guid: str, d: dict) -> tuple[float | None, str | None]:
    """Signed distance from the reference line to the middle of the wall body, positive on the left of start → end.
    The reference line can be on either face or inside the wall; the centre of the wall's 3D box shows which."""
    t = float(d.get("begThickness") or 0.0)
    if d.get("referenceLineLocation") == "Center" and not d.get("offset"):
        return 0.0, None
    rows = gw.tapir(port, "Get3DBoundingBoxes", {"elements": [ac.eid(wall_guid)]}).get("boundingBoxes3D") or [{}]
    box = rows[0].get("boundingBox3D") if isinstance(rows[0], dict) else None
    if not box:
        return None, "The wall has no 3D box (hidden layer?), so the side of its body is unknown"
    b, e = d["begCoordinate"], d["endCoordinate"]
    ln = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
    cx, cy = (box["xMin"] + box["xMax"]) / 2 - b["x"], (box["yMin"] + box["yMax"]) / 2 - b["y"]
    off = (cy * (e["x"] - b["x"]) - cx * (e["y"] - b["y"])) / ln
    # Trimmed corners shift the box a little; the plain cases are the two faces and the middle.
    near = min((-t / 2, 0.0, t / 2), key=lambda v: abs(v - off))
    off = near if abs(near - off) < 0.1 * t else off
    return (off, None) if abs(off) <= t else (None, "The 3D box of the wall does not match its reference line")


def _panel_samples(panel: duplicates.Shape):
    """Points on the wall face of a panel, corners included, no more than one cell apart."""
    (s, z, _), (w, h, _) = panel.points[0], panel.size
    across, up = (math.ceil(v / duplicates.CELL_M) or 1 for v in (w, h))
    return ((s - w / 2 + w * i / across, z + h * j / up) for i in range(across + 1) for j in range(up + 1))


def _panels_overlap(a: duplicates.Shape, b: duplicates.Shape, tolerance: float) -> bool:
    """Whether two boxes share some volume. Panels that touch do not, but an outline that touches is told."""
    least = 0.0 if a.outline or b.outline else duplicates.SAME_SIZE_M

    def ranges(panel):
        (s, z, out), (w, h, depth) = panel.points[0], panel.size
        return (s - w / 2, s + w / 2), (z, z + h), (out, out + depth)

    return all(min(p[1], q[1]) - max(p[0], q[0]) >= least - 1e-6 for p, q in zip(ranges(a), ranges(b)))


def _is_box(points: list[tuple], sides: list[tuple[float, float]]) -> bool:
    """Whether a body is a box in line with the wall: its vertices are the eight corners of its outline and no others."""
    corners = set()
    for point in points:
        ends = [[i for i, end in enumerate(side) if abs(v - end) <= duplicates.SAME_SIZE_M] for v, side in zip(point, sides)]
        if any(len(e) != 1 for e in ends):  # away from both ends, or no thickness to tell them apart
            return False
        corners.add(tuple(e[0] for e in ends))
    return len(corners) == 8


def _existing_panels(gw, port, wall: dict, axes: dict, planned: list[duplicates.Shape],
                     ) -> tuple[list[duplicates.Shape], int]:
    """The morphs near the planned panels as boxes along the wall, and how many could not be read. Heights are absolute,
    so the story does not matter; Archicad gives a high panel the story it stands on, not that of the wall."""
    u, n = axes["xAxis"], axes["yAxis"]

    def on_wall(p: dict) -> tuple[float, float, float]:
        dx, dy = p["x"] - wall["x"], p["y"] - wall["y"]
        return dx * u["x"] + dy * u["y"], p["z"], dx * n["x"] + dy * n["y"]

    corners = [(s + side * w / 2, z + up, out + deep) for (s, z, out), (w, h, d) in
               ((p.points[0], p.size) for p in planned) for side in (-1, 1) for up in (0, h) for deep in (0, d)]
    world = [(wall["x"] + s * u["x"] + out * n["x"], wall["y"] + s * u["y"] + out * n["y"], z) for s, z, out in corners]
    region = [(min(c) - SAME_PANEL_M, max(c) + SAME_PANEL_M) for c in zip(*world)]

    def far(row: dict) -> bool:
        """Only a box that is whole and in order can say so; for any other the body is read."""
        box = row.get("boundingBox3D")
        if "error" in row or not isinstance(box, dict):
            return False
        sides = [(box.get(f"{k}Min"), box.get(f"{k}Max")) for k in "xyz"]
        return all(duplicates.finite(*side) and side[0] <= side[1] for side in sides) and any(
            hi < lo_r or lo > hi_r for (lo, hi), (lo_r, hi_r) in zip(sides, region))

    # The boxes are short answers; the bodies of all the morphs of a project may not be.
    morphs, unreadable = duplicates.elements_of_type(gw, port, "Morph")
    boxes = duplicates.rows_of(gw, port, "Get3DBoundingBoxes", morphs, "boundingBoxes3D")
    near = [x for x, row in zip(morphs, boxes) if not far(row)]
    found = []
    for guid, row in zip(near, duplicates.rows_of(gw, port, "GetDetailsOfElements", near, "detailsOfElements",
                                                  fields=["details"])):
        try:
            if "error" in row:
                raise ValueError
            d = row["details"]
            at, axis = d["origin"], [d[k] for k in ("xAxis", "yAxis", "zAxis")]
            if not duplicates.finite(*(v[k] for v in (at, *axis, *d["body"]["vertices"]) for k in "xyz")):
                raise ValueError
            world = [{k: at[k] + sum(v[c] * a[k] for c, a in zip("xyz", axis)) for k in "xyz"}
                     for v in d["body"]["vertices"]]
            points = [on_wall(p) for p in world]
            (s0, s1), (z0, z1), (o0, o1) = sides = [(min(c), max(c)) for c in zip(*points)]
        except (KeyError, TypeError, ValueError):
            unreadable += 1
            continue
        found.append(duplicates.Shape((((s0 + s1) / 2, z0, o0),), (s1 - s0, z1 - z0, o1 - o0), guid,
                                       plan_token("body", sorted([round(p[k], 6) + 0.0 for k in "xyz"] for p in world)),
                                       not _is_box(points, sides)))
    return found, unreadable


def build_facade_plan(gw, port, wall_guid: str, panel_width_m: float, panel_height_m: float, gap_m: float = 0.0,
                      depths_m: list[float] | None = None, side: str = "right", face_offset_m: float | None = None,
                      bottom_m: float = 0.0, top_m: float | None = None, favorite_name: str | None = None,
                      layer_index: int | None = None, approved_duplicates: list[str] | None = None) -> dict:
    if panel_width_m <= 0 or panel_height_m <= 0 or gap_m < 0:
        raise PreviewInputError("Panel sizes must be > 0 and gap >= 0.")
    if side not in ("left", "right"):
        raise PreviewInputError("side must be 'left' or 'right' of the wall reference line (start → end).")
    depths = depths_m or [0.05]
    if any(x <= 0 for x in depths):
        raise PreviewInputError("Depths must be > 0.")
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
    warning = None
    if face_offset_m is not None:
        off = face_offset_m
    else:
        centre, warning = _wall_centre_offset(gw, port, wall_guid, d)
        off = round((t if centre is None else t / 2 + centre * sgn) + FACE_GAP_M, 6)
        if warning:
            warning += f"; panels start {off} m from the reference line. Check the preview or give face_offset_m."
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
    plan, shapes = [], []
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
            # the place of a panel is the middle of its lower edge on the wall side, whatever its size
            shapes.append(duplicates.Shape(((s + panel_width_m / 2, plan[-1]["base"]["z"], off),),
                                           (panel_width_m, panel_height_m, dep),
                                           place=(*plan[-1]["base"].values(), ux, uy, nx, ny)))
    axes = {"xAxis": {"x": ux, "y": uy, "z": 0.0}, "yAxis": {"x": nx, "y": ny, "z": 0.0}, "zAxis": {"x": 0, "y": 0, "z": 1}}
    existing, unreadable = _existing_panels(gw, port, b, axes, shapes)
    found = duplicates.compare(shapes, existing, SAME_PANEL_M, approved_duplicates,
                               ("facade_panels", wall_guid, row.get("floorIndex")), _panel_samples, _panels_overlap)
    rows, plan = plan, [plan[i] for i in found["build"]]
    token = plan_token("facade", wall_guid, row.get("floorIndex"), axes, [(p["base"], p["size"]) for p in plan],
                       favorite_name, layer_index)
    return {"wall": row.get("id") or wall_guid, "grid": {"rows": nrow, "cols": ncol}, "side": side,
            "face_offset_m": off, "warning": warning, "story_index": int(row.get("floorIndex", 0)),
            "favorite_name": favorite_name, "layer_index": layer_index, "axes": axes, "plan": plan, "plan_token": token,
            "_rows": rows, "_found": found, "_unreadable": unreadable}


def preview_facade_panels_impl(gw, port, wall_guid, panel_width_m, panel_height_m, gap_m=0.0, depths_m=None,
                               side="right", face_offset_m=None, bottom_m=0.0, top_m=None,
                               favorite_name: str | None = None, layer_index: int | None = None,
                               approved_duplicates: list[str] | None = None) -> dict:
    _require_tapir(gw, port)
    project = project_identity(gw, port)
    inputs = (wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m, bottom_m, top_m,
              favorite_name, layer_index, approved_duplicates)
    p = build_facade_plan(gw, port, *inputs)
    checked, first, note = duplicates.listing(gw, port, p["_found"], p["_rows"], "Morph", p["_unreadable"])
    token = issue_preview(gw, port, project, "facade_panels", inputs, p) if p["plan"] else None
    listing, omitted_note = plan_listing(p["plan"], lambda r: (
        ("width_m", r["size"]["x"]), ("height_m", r["size"]["z"]), ("depth_m", r["size"]["y"])))
    return {k: v for k, v in p.items() if not k.startswith("_")} | listing | checked | {
                "plan_token": token, "panel_count": len(p["plan"]), "preview_only": True,
                "note": first + ("Nothing changed. Panels are box morphs centred along the wall, offset from the reference "
                         "line by face_offset_m on the chosen side (default: the wall face on that side plus 0.02 m); depths repeat in order. Openings are not cut.") + omitted_note + note + (SINGLE_USE_NOTE if token else "")}


def apply_facade_panels_impl(gw, port, plan_token_: str) -> dict:
    _require_tapir(gw, port)
    with apply_preview(gw, port, plan_token_, "facade_panels") as run:
        p, before = build_facade_plan(gw, port, *run.inputs), run.previewed()
        if p["_rows"] == before["_rows"]:  # else the wall changed, which consume refuses
            duplicates.changed([before[k] for k in ("_found", "_unreadable")], [p[k] for k in ("_found", "_unreadable")])
        favorite_name, layer_index = p["favorite_name"], p["layer_index"]
        run.consume(p, writes=len(p["plan"]))
        ac.show_story(gw, port, p["story_index"])
        created, failed, wrote = [], [], []
        for part in ac.chunks(p["plan"], PANEL_BATCH):
            data = []
            for r in part:
                m = {"basePoint": r["base"], "size": r["size"], **p["axes"]}
                if favorite_name:
                    m["favoriteName"] = favorite_name
                if layer_index is not None:
                    m["layerIndex"] = layer_index
                data.append(m)
            run.sending(len(part))
            out = gw.tapir(port, "CreateMorphs", {"morphsData": data}).get("elements") or []
            if len(out) != len(part):
                raise ac.ArchicadDataError("CreateMorphs results not aligned with the input; check the model.")
            for r, x in zip(part, out):
                gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
                run.answered(gid)
                wrote.append(outcome(x, gid))
                (created.append(gid) if gid else failed.append({"row": r["row"], "col": r["col"],
                                                                "error": ac.error_text(x)}))
        missing = [g for g, row in zip(created, ac.details_of(gw, port, created, ["type"]))
                   if "error" in row or row.get("type") != "Morph"]
        return with_preview_result({"wall": p["wall"], "attempted": len(p["plan"]), "created": len(created), "morph_guids": created[:200],
                "write_failed": failed[:50], "read_back_missing": missing, "success": not failed and not missing,
                "note": undo_note(wrote, PANEL_BATCH, "panels")})


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_curtain_wall_panels(port: int, cw_guid: str, tol_m: float = 0.05) -> dict:
        """Panel classes of a curtain wall and its visible panels as a grid (rows from the top, columns from the
        reference-line start) with the class name in each cell. Read-only."""
        return get_curtain_wall_panels_impl(gateway_provider(), port, cw_guid, tol_m)

    def preview_curtain_panel_pattern(port: int, cw_guid: str, pattern: list[list[str]], tol_m: float = 0.05) -> dict:
        """Preview assigning panel classes by a repeating pattern of rows (top first) of class names or indexes,
        e.g. [["Glass", "Glass", "Solid"]]. Nothing changes; returns a plan_token."""
        return preview_curtain_panel_pattern_impl(gateway_provider(), port, cw_guid, pattern, tol_m)

    def apply_curtain_panel_pattern(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_curtain_panel_pattern using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Archicad rebuilds the wall's panels; the grid and the
        classes are read back."""
        return apply_curtain_panel_pattern_impl(gateway_provider(), port, plan_token)

    def preview_facade_panels(port: int, wall_guid: str, panel_width_m: float, panel_height_m: float,
                              gap_m: float = 0.0, depths_m: list[float] | None = None, side: str = "right",
                              face_offset_m: float | None = None, bottom_m: float = 0.0,
                              top_m: float | None = None, favorite_name: str | None = None,
                              layer_index: int | None = None, approved_duplicates: list[str] | None = None) -> dict:
        """Preview a grid of box panels (morphs) on one side of a straight wall: panel size, gap, a repeating list of
        depths for relief, offset from the reference line, optionally from a Morph favorite or on a layer (index from
        list_layers; needed when the Morph tool default points to a layer the project does not have). Needs Tapir 3.2.0
        or later and refuses otherwise. Nothing changes; returns a plan_token. Panels where a morph already stands are
        listed in duplicates and not created. approved_duplicates: approval_id of each duplicate the user, after seeing
        that list, asked to create anyway; never fill it in for the user."""
        return preview_facade_panels_impl(gateway_provider(), port, wall_guid, panel_width_m, panel_height_m, gap_m,
                                          depths_m, side, face_offset_m, bottom_m, top_m, favorite_name,
                                          layer_index, approved_duplicates)

    def apply_facade_panels(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_facade_panels using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Switches Archicad to the wall's story. Checks the new
        morphs exist. Refuses if other morphs are at the planned places by then. Needs Tapir 3.2.0 or later and refuses otherwise."""
        return apply_facade_panels_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (get_curtain_wall_panels, "Get Curtain Wall Panels"),
        (preview_curtain_panel_pattern, "Preview Curtain Panel Pattern"),
        (apply_curtain_panel_pattern, "Apply Curtain Panel Pattern"),
        (preview_facade_panels, "Preview Facade Panels"),
        (apply_facade_panels, "Apply Facade Panels"),
    ])
