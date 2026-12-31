"""Layouts, drawings, sections and dimensions (batch 2e).
Methods: domain/layout-book-archicad.md, domain/drawing-placement-archicad.md, domain/wall-section-batch-archicad.md,
domain/wall-thickness-dimension-archicad.md.

None of CreateDrawings, CreateSections or CreateWallThicknessDimensions has a dryRun, so previews are computed from a
read of the model and bound to a plan_token; apply recomputes the plan, refuses if it changed and reads back."""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.write_previews import (
    SHOWN_IDENTIFIERS, SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity,
    with_preview_result,
)
from archicad_study_mcp.tools.edits import plan_token
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _openings_on_story
from archicad_study_mcp.tools.undo import outcome, undo_note, undo_steps

MAPS = {"view": "PublicViewMap", "project": "ProjectMap", "layout": "LayoutBook"}
# GetNavigatorItemTree answers a hidden root. Under it is the item Archicad names after the project, which holds the
# whole map and has one of these types (Tapir 3.2.0, NavigatorCommands.cpp and its Test/checks).
PROJECT_ITEM_TYPES = {"PublicViewMap": "FolderItem", "ProjectMap": "ProjectItem", "LayoutBook": "BookItem"}
VIEW_TYPES = {"StoryItem", "SectionItem", "ElevationItem", "InteriorElevationItem", "DetailDrawingItem",
              "WorksheetDrawingItem", "DocumentFrom3DItem", "PerspectiveItem", "AxonometryItem", "ScheduleItem",
              "ListItem", "TextListItem", "TocItem"}
MAX_ITEMS = 200
WRITE_BATCH = 50
MAX_CELLS = 1000
ROUNDING_M = 1e-6  # paper metres (0.001 mm): rounding of coordinates only, so that touching edges are no overlap
# Spacing between drawings recorded upstream (auto-sheet-layout.md, to be verified by the user): rows 15 mm, columns 10 mm
ROW_GAP_M, COLUMN_GAP_M = 0.015, 0.01
DIMENSION_TOL = 1e-5  # metres (0.01 mm); GetDimensionData gives metres, not rounded to the displayed decimals
NAMED_WALLS = 10  # walls named in the note of an apply; the lists hold more
FEW_WALLS = "which was tried on only a few walls in Archicad and is not used as a check"
TRIED_PROFILES = ("Slanted", "Trapez")
SORT_ORDERS = ("x_then_y", "element_id")
COLUMN_TOLERANCE_M = 0.5  # proposed here, not an upstream value: domain/wall-section-batch-archicad.md


# ---------------------------------------------------------------- navigator

def _tree(gw, port, which: str) -> dict:
    if which not in MAPS:
        raise ac.ArchicadDataError(f"map must be one of {sorted(MAPS)}.")
    res = gw.tapir(port, "GetNavigatorItemTree", {"navigatorMapId": MAPS[which]})
    root = res.get("navigatorItemTree")
    if not isinstance(root, dict):
        raise ac.ArchicadDataError("GetNavigatorItemTree returned no tree.")
    return _without_project_item(root, MAPS[which])


def _without_project_item(root: dict, map_id: str) -> dict:
    """The tree with the project item replaced by what it holds, so that no path or keyword sees the project name.
    The project folder of the View Map has the type of any folder, so there a folder is taken for it only when it is
    alone under the root: a folder of the user is not dropped."""
    items = [child.get("navigatorItem", child) for child in root.get("children") or []]
    children = []
    for item in items:
        if item.get("type") == PROJECT_ITEM_TYPES[map_id] and (map_id != "PublicViewMap" or len(items) == 1):
            children.extend(item.get("children") or [])
        else:
            children.append(item)
    return root | {"children": children}


def _flatten(node: dict, path: tuple[str, ...] = ()) -> list[dict]:
    """Depth-first, in navigator order. Children come wrapped as {"navigatorItem": {...}}."""
    out = []
    for child in node.get("children") or []:
        item = child.get("navigatorItem", child)
        out.append({"guid": (item.get("navigatorItemId") or {}).get("guid"), "type": item.get("type"),
                    "uiId": item.get("uiId") or "", "name": item.get("name") or "", "path": " / ".join(path)})
        out.extend(_flatten(item, path + (item.get("name") or "",)))
    return out


def _label(it: dict) -> str:
    return f"{it['uiId']} {it['name']}".strip()


def _resolve(items: list[dict], ref: str, kinds: set[str], what: str) -> dict:
    """Match by exact 'uiId name', exact uiId, then exact name; must be unique."""
    pool = [i for i in items if i["type"] in kinds]
    for key in (_label, lambda i: i["uiId"], lambda i: i["name"]):
        hits = [i for i in pool if key(i) == ref]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise ac.ArchicadDataError(f"{what} '{ref}' is ambiguous: {[_label(h) for h in hits][:10]}. "
                                       "Use 'ID name' as shown by the listing.")
    raise ac.ArchicadDataError(f"{what} '{ref}' not found.")


def get_layout_book_impl(gw: ArchicadGateway, port: int) -> dict:
    items = _flatten(_tree(gw, port, "layout"))
    layouts = [i for i in items if i["type"] == "LayoutItem"]
    counts = Counter(i["uiId"] for i in layouts if i["uiId"])
    return {"subsets": [{"uiId": i["uiId"], "name": i["name"], "path": i["path"]}
                        for i in items if i["type"] == "SubSetItem"],
            "layouts": [{"guid": i["guid"], "uiId": i["uiId"], "name": i["name"], "subset": i["path"]} for i in layouts],
            "layout_count": len(layouts),
            "duplicate_numbers": sorted(k for k, n in counts.items() if n > 1),
            "unnumbered": [i["name"] for i in layouts if not i["uiId"]],
            "masters": [i["name"] for i in items if i["type"] == "MasterLayoutItem"],
            "note": "uiId is the identifier Archicad shows next to the name in the Layout Book."}


def list_views_impl(gw: ArchicadGateway, port: int, map: str = "view", keyword: str | None = None) -> dict:
    if map == "layout":
        raise ac.ArchicadDataError("Use get_layout_book for layouts.")
    items = [i for i in _flatten(_tree(gw, port, map)) if i["type"] in VIEW_TYPES]
    if keyword:
        items = [i for i in items if keyword_hit(_label(i), [keyword]) or keyword_hit(i["path"], [keyword])]
    return {"map": MAPS[map], "count": len(items),
            "views": [{"guid": i["guid"], "label": _label(i), "type": i["type"], "folder": i["path"]}
                      for i in items[:MAX_ITEMS]],
            "truncated": len(items) > MAX_ITEMS}


# ---------------------------------------------------------------- place views on a layout

def _bounds_of(row: dict) -> dict | None:
    """Extent of a drawing on its layout, in paper metres. (GetDrawingContentBoxes answers in model coordinates.)"""
    b = (row.get("details") or {}).get("bounds")
    if not isinstance(b, dict):
        return None
    box = {k: b.get(k) for k in ("xMin", "yMin", "xMax", "yMax")}
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in box.values()):
        return None
    return box if box["xMin"] <= box["xMax"] and box["yMin"] <= box["yMax"] else None


def _drawing_rows(gw, port, guids: list[str]) -> list[dict]:
    """Details of drawings, whichever window is in front: a layout that is not in front answers only when asked to
    read from other databases."""
    out: list[dict] = []
    for part in ac.chunks(guids):
        res = gw.tapir(port, "GetDetailsOfElements", {"elements": [ac.eid(g) for g in part], "readFromOtherDatabases": True,
                                                      "fields": ["type", "details"]})
        rows = res.get("detailsOfElements") or []
        if res.get("cancelled") or len(rows) != len(part):
            raise ac.ArchicadDataError("GetDetailsOfElements was cancelled or returned a list not aligned with the input.")
        out.extend(rows)
    return out


def _drawings_on(gw, port, database: str) -> list[str]:
    """The GUIDs of all drawings on a layout. Raises when the list is not known to be complete."""
    res = gw.tapir(port, "GetElementsByType", {"elementType": "Drawing", "databases": [{"databaseId": {"guid": database}}]})
    status, listed = res.get("executionResultForDatabases") or [], res.get("elements")
    if res.get("cancelled") or len(status) != 1 or not status[0].get("success"):
        raise ac.ArchicadDataError((ac.error_text(status[0]) if status else None) or "it did not confirm the layout")
    if not isinstance(listed, list):
        raise ac.ArchicadDataError("it gave no list of drawings")
    guids = [ac.guid_of(e) if isinstance(e, dict) else None for e in listed]
    without = sum(not isinstance(g, str) or not g for g in guids)
    if without:
        raise ac.ArchicadDataError(f"{without} of {len(guids)} listed drawings has no GUID")
    first: dict[str, str] = {}
    for guid in guids:
        first.setdefault(guid.lower(), guid)
    return list(first.values())


def _existing_drawings(gw, port, label: str, database: str) -> list[dict]:
    """The drawings on a layout with their extents. An unread drawing is never taken for free space: refuse instead."""
    advice = "Nothing was changed. Open the layout once in Archicad, go back to the floor plan and preview again."
    try:
        guids = _drawings_on(gw, port, database)
    except ac.ArchicadDataError as why:
        raise ac.ArchicadDataError(f"Archicad could not list the drawings on layout '{label}' ({why}), so free cells are "
                                   f"unknown. {advice}") from why
    out, unread = [], []
    for guid, row in zip(guids, _drawing_rows(gw, port, guids)):
        details, box = row.get("details") or {}, _bounds_of(row)
        if box is None:
            unread.append(guid)
            continue
        source = details.get("sourceNavigatorItemId")
        out.append({"guid": guid, "bounds": box, "name": details.get("customName") or None,
                    "source": source.get("guid") if isinstance(source, dict) else None})
    if unread:
        raise ac.ArchicadDataError(f"The extent of {len(unread)} of {len(guids)} drawings on layout '{label}' could not be "
                                   f"read ({', '.join(unread[:SHOWN_IDENTIFIERS])}), so free cells are unknown. {advice}")
    return out


def _conflict(a: dict, b: dict, row_gap_m: float = 0.0, column_gap_m: float = 0.0) -> bool:
    """Whether two extents overlap or are closer than both gaps, as upstream spaces its drawings. Without gaps: whether
    they overlap. The preview uses it for the cells and the apply for the drawings read back."""
    return (min(a["xMax"], b["xMax"]) - max(a["xMin"], b["xMin"]) > ROUNDING_M - column_gap_m
            and min(a["yMax"], b["yMax"]) - max(a["yMin"], b["yMin"]) > ROUNDING_M - row_gap_m)


def build_place_views_plan(gw, port, layout: str, views: list[str], columns: int = 2, cell_width_m: float = 0.3,
                           cell_height_m: float = 0.2, origin_x_m: float = 0.02, origin_y_m: float = 0.02,
                           view_map: str = "view", scale: float | None = None, rows: int | None = None,
                           row_gap_m: float = ROW_GAP_M, column_gap_m: float = COLUMN_GAP_M) -> tuple[dict, list[dict]]:
    """The plan, and the drawings that are on the layout now."""
    if not views:
        raise PreviewInputError("Give at least one view.")
    if len(views) > MAX_ITEMS:
        raise PreviewInputError(f"At most {MAX_ITEMS} views per call.")
    if columns < 1 or cell_width_m <= 0 or cell_height_m <= 0:
        raise PreviewInputError("columns must be >= 1 and cell sizes > 0.")
    if not all(map(math.isfinite, (cell_width_m, cell_height_m, origin_x_m, origin_y_m, row_gap_m, column_gap_m))):
        raise PreviewInputError("Cell sizes, origin and gaps must be finite numbers.")
    if scale is not None and scale <= 0:
        raise PreviewInputError("scale must be > 0, or left out to keep the size of the source view.")
    if rows is not None and rows < 1:
        raise PreviewInputError("rows must be >= 1, or left out for just enough rows for the views.")
    if row_gap_m < 0 or column_gap_m < 0:
        raise PreviewInputError("row_gap_m and column_gap_m must be >= 0.")
    rows = rows or math.ceil(len(views) / columns)
    if rows * columns > MAX_CELLS:
        raise PreviewInputError(f"At most {MAX_CELLS} cells (rows x columns).")
    lay = _resolve(_flatten(_tree(gw, port, "layout")), layout, {"LayoutItem"}, "Layout")
    vitems = _flatten(_tree(gw, port, view_map))
    found = [_resolve(vitems, ref, VIEW_TYPES, "View") for ref in views]
    db = gw.tapir(port, "GetDatabaseIdFromNavigatorItemId",
                  {"navigatorItemIds": [{"navigatorItemId": {"guid": lay["guid"]}}]}).get("databases") or []
    db_guid = ((db[0] if db else {}).get("databaseId") or {}).get("guid")
    if not db_guid:
        raise ac.ArchicadDataError(f"No database found for layout '{_label(lay)}'.")
    existing = _existing_drawings(gw, port, _label(lay), db_guid)
    labels = {v["guid"].lower(): _label(v) for v in vitems if v["guid"]}

    def shown(e: dict) -> dict:
        name = e["name"] or labels.get((e["source"] or "").lower())
        return {"drawing_guid": e["guid"], "name": name, "bounds_m": e["bounds"]}

    plan, skipped, waiting = [], [], list(found)
    for r, c in (divmod(n, columns) for n in range(rows * columns)):
        if not waiting:
            break
        x, y = origin_x_m + c * cell_width_m, origin_y_m + (rows - 1 - r) * cell_height_m
        cell = {"xMin": x, "yMin": y, "xMax": x + cell_width_m, "yMax": y + cell_height_m}
        blocking = [e for e in existing if _conflict(cell, e["bounds"], row_gap_m, column_gap_m)]
        if blocking:
            skipped.append({"cell": [r, c], "position_m": {"x": x, "y": y}, "blocked_by": [shown(e) for e in blocking]})
            continue
        v = waiting.pop(0)
        plan.append({"view": _label(v), "navigator_guid": v["guid"], "cell": [r, c], "position_m": {"x": x, "y": y}})
    again = []
    for v in {v["guid"].lower(): v for v in found}.values():
        same = [e["guid"] for e in existing if (e["source"] or "").lower() == v["guid"].lower()]
        if same:
            again.append({"view": _label(v), "drawing_guids": same})
    token = plan_token("views", lay["guid"], db_guid, [(p["navigator_guid"], p["position_m"]) for p in plan], scale)
    return {"layout": {"label": _label(lay), "guid": lay["guid"], "database_guid": db_guid}, "plan": plan,
            "skipped_cells": skipped,
            "unplaced": [{"view": _label(v), "navigator_guid": v["guid"], "reason": "no free cell left"} for v in waiting],
            "already_on_layout": again,
            "grid": {"columns": columns, "rows": rows, "cell_m": [cell_width_m, cell_height_m],
                     "gaps_m": {"row": row_gap_m, "column": column_gap_m}}, "scale": scale,
            "plan_token": token}, existing


def _binding(plan: dict) -> dict:
    """What an apply has to find again: the whole plan, but of the drawings that block a cell only which ones they are.
    Where exactly they lie in it, and their names, do not change what is written."""
    return plan | {"skipped_cells": [{"cell": s["cell"], "drawings": sorted(b["drawing_guid"].lower() for b in s["blocked_by"])}
                                     for s in plan["skipped_cells"]]}


def _pair_conflicts(boxes: list[dict | None], new: int, row_gap_m: float,
                    column_gap_m: float) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Overlapping pairs and pairs that are only too close, each with at least one of the first `new` drawings. The gaps
    count between a new drawing and an older one; the cells alone space the new ones from each other."""
    overlaps, close = [], []
    for i in range(min(new, len(boxes))):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            if not a or not b:
                continue
            if _conflict(a, b):
                overlaps.append((i, j))
            elif j >= new and _conflict(a, b, row_gap_m, column_gap_m):
                close.append((i, j))
    return overlaps, close


def preview_place_views_impl(gw, port, layout, views, columns=2, cell_width_m=0.3, cell_height_m=0.2,
                             origin_x_m=0.02, origin_y_m=0.02, view_map="view", scale: float | None = None,
                             rows: int | None = None, row_gap_m=ROW_GAP_M, column_gap_m=COLUMN_GAP_M) -> dict:
    project = project_identity(gw, port)
    inputs = (layout, views, columns, cell_width_m, cell_height_m, origin_x_m, origin_y_m, view_map, scale, rows,
              row_gap_m, column_gap_m)
    p, existing = build_place_views_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "place_views", inputs, _binding(p))
    no_source = sum(e["source"] is None for e in existing)
    warnings = []
    if p["unplaced"]:
        warnings.append(f"{len(p['unplaced'])} views have no free cell and will not be placed. They are not stacked and no "
                        "layout is added: ask the user for more rows, another grid or another layout.")
    if p["already_on_layout"]:
        warnings.append(f"{len(p['already_on_layout'])} of the views are already on this layout; placing them adds a second "
                        "drawing. Ask the user whether that is wanted.")
    if no_source:
        warnings.append(f"Archicad does not say which view {no_source} of the drawings on the layout show, so whether they "
                        "repeat a view is unknown.")
    return p | {"plan_token": token, "preview_only": True, "drawings_already_on_layout": len(existing),
                "warnings": warnings,
                "note": ("Computed from the navigator and the drawings on the layout; nothing changed (CreateDrawings has no dryRun). Positions are "
                         "the lower-left corners of the drawings on the layout, in paper metres. Drawing sizes are "
                         "only known after placing: overlaps are checked after apply. A cell that a drawing on the "
                         "layout overlaps, or is closer to than the gaps, is skipped (skipped_cells). Only drawings "
                         "are checked, not the title block or the edge of the sheet.") + SINGLE_USE_NOTE}


def apply_place_views_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "place_views") as run:
        p, existing = build_place_views_plan(gw, port, *run.inputs)
        if _binding(p)["skipped_cells"] != run.previewed()["skipped_cells"]:
            raise ac.ArchicadDataError("The drawings on the layout changed after the preview, and the cells they block with "
                                       "them. The plan_token is no longer valid and nothing was written. Check the model "
                                       "for previous changes, then preview again and ask for confirmation.")
        if not p["plan"]:
            raise ac.ArchicadDataError("The plan is empty: drawings on the layout block every cell. Nothing was created.")
        window = ac.current_window(gw, port)
        story = gw.tapir(port, "GetStories", {}).get("actStory") if window == "FloorPlan" else None
        before = [e["guid"] for e in existing]
        run.consume(_binding(p), writes=len(p["plan"]))
        created, failed, wrote = [], [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            data = []
            for r in part:
                d = {"navigatorItemId": {"guid": r["navigator_guid"]}, "layoutDatabaseId": {"guid":
                     p["layout"]["database_guid"]}, "position": r["position_m"]}
                if p["scale"]:
                    d["scale"] = p["scale"]
                data.append(d)
            run.sending(len(part))
            res = gw.tapir(port, "CreateDrawings", {"drawingsData": data})
            out = res.get("elements") or []
            if len(out) != len(part):
                raise ac.ArchicadDataError("CreateDrawings results not aligned with the input; check the layout.")
            for r, x in zip(part, out):
                gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
                run.answered(gid)
                wrote.append(outcome(x, gid))
                (created.append((r, gid)) if gid else failed.append({"view": r["view"], "error": ac.error_text(x)}))
        # the whole layout again: others may have placed drawings since the plan was computed
        new = {gid.lower() for _, gid in created}
        known, not_reread = {gid.lower() for gid in before}, None
        try:
            listed = _drawings_on(gw, port, p["layout"]["database_guid"])
            on_layout = {gid.lower() for gid in listed}
            others = [gid for gid in listed if gid.lower() not in new]
        except ac.ArchicadDataError as error:
            not_reread, on_layout, others = str(error), new, before
        added = [gid for gid in others if gid.lower() not in known]
        read = _drawing_rows(gw, port, [gid for _, gid in created] + others)
        boxes = [_bounds_of(row) for row in read]
        mismatched, no_source, lost, other_view = [], [], 0, 0
        for (r, gid), row in zip(created, read):
            source = (row.get("details") or {}).get("sourceNavigatorItemId")
            source = source.get("guid") if isinstance(source, dict) else None
            wrong = None
            if "error" in row or row.get("type") != "Drawing":
                wrong = row.get("type") or "missing"
            elif gid.lower() not in on_layout:
                wrong = "not on the layout"
            lost += wrong is not None
            if wrong is None and not source:
                no_source.append(r["view"])
            elif wrong is None and source.lower() != r["navigator_guid"].lower():
                wrong = "shows another view"
                other_view += 1
            if wrong:
                mismatched.append({"view": r["view"], "guid": gid, "read_back": wrong})
        now = ac.restore_window(gw, port, window, story)  # placing drawings leaves the layout in front
        names = [r["view"] for r, _ in created] + [
            f"{'already on the layout' if g.lower() in known else 'added during the apply'}: {g}" for g in others]
        unread = [n for n, b in zip(names, boxes) if b is None]
        gaps = p["grid"]["gaps_m"]
        ids = [gid for _, gid in created] + others
        pairs = _pair_conflicts(boxes, len(created), gaps["row"], gaps["column"])
        overlaps, close = ([[names[i], names[j]] for i, j in found] for found in pairs)
        # every drawing somebody has to look at, with the reasons; the older one of a pair is named in the reason
        reasons: dict[int, list[str]] = {}
        for n, (r, gid) in enumerate(created):
            reasons.setdefault(n, []).extend(m["read_back"] for m in mismatched if m["guid"] == gid)
        for n, box in enumerate(boxes):
            if box is None:
                reasons.setdefault(n, []).append("its extent could not be read, so overlaps with it are unknown")
        for found, what in zip(pairs, ("overlaps", "is closer than the gaps to")):
            for i, j in found:
                reasons.setdefault(i, []).append(f"{what} {names[j]}")
        review = [{"view": created[n][0]["view"] if n < len(created) else None, "drawing_guid": ids[n], "reasons": why}
                  for n, why in sorted(reasons.items()) if why]
        asked = len(p["plan"]) + len(p["unplaced"])
        start = (f"Archicad reported {len(created)} of {asked} views as created, but the layout could not be read again to "
                 "check them, so drawings added meanwhile are unknown too" if not_reread else
                 f"Placed {len(created) - lost - other_view} of {asked} views")
        summary = "; ".join([start] + [text for count, text in (
            (len(p["unplaced"]), f"{len(p['unplaced'])} not placed: no free cell, as the preview showed"),
            (len(failed), f"{len(failed)} not placed: refused by Archicad"),
            (lost, f"{lost} answered as placed but not found on the layout"),
            (other_view, f"{other_view} shows another view"),
            (len(review), f"{len(review)} drawings need a look, see needs_review")) if count]) + "."
        return with_preview_result({"summary": summary, "layout": p["layout"]["label"], "attempted": len(p["plan"]),
                "created": [{"view": r["view"], "drawing_guid": gid} for r, gid in created],
                "write_failed": failed, "read_back_mismatch": mismatched, "unplaced": p["unplaced"],
                "overlaps": overlaps, "too_close": close,
                "window_in_front": now, "drawings_already_on_layout": len(before), "added_during_apply": added,
                "size_unreadable": unread, "layout_not_reread": not_reread,
                "source_not_reported": no_source, "needs_review": review,
                "success": not failed and not review and not not_reread,
                "note": undo_note(wrote, WRITE_BATCH, "drawings") +
                " success is true when every drawing of the plan was placed and read back without a finding; unplaced views "
                "are in summary and do not count against it. Overlaps are judged from the bounds of the drawings on the layout, including those that were there "
                "before and those added meanwhile. If window_in_front is a layout, ask the user to bring the floor plan forward before the next "
                "model query."})


# ---------------------------------------------------------------- wall sections

def _unit(b: dict, e: dict) -> tuple[float, float, float] | None:
    dx, dy = float(e["x"]) - float(b["x"]), float(e["y"]) - float(b["y"])
    ln = math.hypot(dx, dy)
    return (dx / ln, dy / ln, ln) if ln > 1e-9 else None


def _pt(x: float, y: float) -> dict:
    return {"x": round(x, 6), "y": round(y, 6)}


def _by_position(walls: list[dict], tolerance: float) -> list[dict]:
    """Columns from left to right, each from top to bottom, by the midpoint of the reference line. A column holds the
    walls up to the tolerance to the right of its first wall, so a row of close walls does not chain into one column.
    Equal positions go by element ID, then by GUID. Sets "column", counted from 1. Without a tolerance the raw
    coordinates are compared, as upstream does; with one, Y counts to the millimetre."""
    slack = 1e-9 if tolerance else 0.0  # keeps a wall exactly at the tolerance in the column
    y = (lambda w: round(w["mid"][1], 3)) if tolerance else (lambda w: w["mid"][1])
    columns: list[list[dict]] = []
    for w in sorted(walls, key=lambda w: w["mid"][0]):
        if columns and w["mid"][0] - columns[-1][0]["mid"][0] <= tolerance + slack:
            columns[-1].append(w)
        else:
            columns.append([w])
    return [w | {"column": n} for n, column in enumerate(columns, 1)
            for w in sorted(column, key=lambda w: (-y(w), w["mid"][0], w["id"], w["guid"].lower()))]


def _runs_backwards(u: tuple[float, float, float], tolerance: float) -> bool:
    """Whether a wall runs from right to left, or, when its ends are in one column, from bottom to top."""
    dx, dy = u[0] * u[2], u[1] * u[2]
    if abs(dy) > abs(dx) and abs(dx) <= max(tolerance, 1e-9):
        return dy > 0
    return dx < 0


def build_wall_section_plan(gw, port, story, mode: str = "parallel", name_prefix: str = "WS-",
                            offset_m: float = 0.5, margin_m: float = 0.3, opening_keywords: list[str] | None = None,
                            wall_guids: list[str] | None = None, start_number: int = 1,
                            height_margin_m: float | None = 0.5, sort_order: str = "x_then_y",
                            column_tolerance_m: float = COLUMN_TOLERANCE_M) -> dict:
    if mode not in ("parallel", "perpendicular"):
        raise ac.ArchicadDataError("mode must be 'parallel' or 'perpendicular'.")
    if offset_m <= 0 or margin_m < 0:
        raise ac.ArchicadDataError("offset_m must be > 0 and margin_m >= 0.")
    if height_margin_m is not None and height_margin_m < 0:
        raise ac.ArchicadDataError("height_margin_m must be >= 0, or null for an unlimited height.")
    if sort_order not in SORT_ORDERS:
        raise ac.ArchicadDataError(f"sort_order must be one of {list(SORT_ORDERS)}.")
    if not 0 <= column_tolerance_m < math.inf:
        raise ac.ArchicadDataError("column_tolerance_m must be a number >= 0.")
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    walls, rows, bad = _on_story(gw, port, "Wall", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    if wall_guids:
        want = set(wall_guids)
        walls = [w for w in walls if w in want]
    openings, obad = _openings_on_story(gw, port, idx)
    by_wall: dict[str, list[dict]] = {}
    for o in openings.values():
        if opening_keywords and not keyword_hit(o.get("libpart"), opening_keywords):
            continue
        by_wall.setdefault(o.get("owner"), []).append(o)
    existing = {i["name"] for i in _flatten(_tree(gw, port, "project")) if i["type"] == "SectionItem"}
    plan, skipped, usable = [], [], []
    for w in sorted(walls, key=lambda w: (rows[w].get("id") or "", w)):
        d = rows[w].get("details") or {}
        ops = by_wall.get(w, [])
        label = rows[w].get("id") or w
        if not ops:
            continue
        if rows[w].get("hotlinkId"):
            skipped.append({"wall": label, "reason": "hotlinked"})
            continue
        if d.get("geometryType", "Straight") != "Straight" or abs(d.get("arcAngle") or 0.0) > 1e-9:
            skipped.append({"wall": label, "reason": "not a straight wall"})
            continue
        b, e = d.get("begCoordinate"), d.get("endCoordinate")
        u = _unit(b, e) if b and e else None
        t = d.get("begThickness")
        if not u or not isinstance(t, (int, float)):
            skipped.append({"wall": label, "reason": "geometry unreadable"})
            continue
        if mode == "perpendicular":
            skipped += [{"wall": label, "opening": o["guid"], "reason": "opening position unreadable"}
                        for o in ops if not isinstance(o.get("center_offset_m"), (int, float))]
            ops = [o for o in ops if isinstance(o.get("center_offset_m"), (int, float))]
            if not ops:
                continue
        if sort_order == "element_id":  # the numbering from before: equal offsets keep the order Archicad gives
            ops = sorted(ops, key=lambda o: o.get("center_offset_m") or 0.0)
        else:
            sign = -1 if _runs_backwards(u, column_tolerance_m) else 1
            ops = sorted(ops, key=lambda o: (sign * (o.get("center_offset_m") or 0.0), o.get("id") or "", o["guid"].lower()))
        mid = tuple((float(b[k]) + float(e[k])) / 2 for k in "xy")
        usable.append({"guid": w, "id": rows[w].get("id") or "", "label": label, "details": d, "u": u, "t": t,
                       "openings": ops, "mid": mid})
    if sort_order == "x_then_y":
        usable = _by_position(usable, column_tolerance_m)
    n = start_number
    for item in usable:
        w, label, d, t, ops = (item[k] for k in ("guid", "label", "details", "t", "openings"))
        ux, uy, ln = item["u"]
        nx, ny = -uy, ux  # left of the reference line
        bx, by = float(d["begCoordinate"]["x"]), float(d["begCoordinate"]["y"])
        if mode == "parallel":
            dist = offset_m + t  # beyond either face whichever side the reference line sits on
            sx, sy = bx - ux * margin_m - nx * dist, by - uy * margin_m - ny * dist
            ex, ey = bx + ux * (ln + margin_m) - nx * dist, by + uy * (ln + margin_m) - ny * dist
            sections = [{"wall": label, "wall_guid": w, "openings": [o["guid"] for o in ops],
                         "start": _pt(sx, sy), "end": _pt(ex, ey), "depth_m": round(dist + t + margin_m, 6)}]
        else:
            sections = []
            for o in ops:
                c = o["center_offset_m"]
                cx, cy = bx + ux * c, by + uy * c
                half = t + margin_m
                sections.append({"wall": label, "wall_guid": w, "openings": [o["guid"]],
                                 "start": _pt(cx - nx * half, cy - ny * half),
                                 "end": _pt(cx + nx * half, cy + ny * half),
                                 "depth_m": round((o.get("width_m") or 0.0) / 2 + margin_m, 6)})
        h, z0 = d.get("height"), float(st.get("level") or 0.0) + float(d.get("bottomOffset") or 0.0)
        for s in sections:
            if height_margin_m is not None and isinstance(h, (int, float)):
                s["bottom_m"], s["top_m"] = round(z0 - height_margin_m, 6), round(z0 + h + height_margin_m, 6)
            s["name"] = f"{name_prefix}{n:02d}"
            s["wall_midpoint"] = _pt(*item["mid"])
            if "column" in item:
                s["column"] = item["column"]
            n += 1
            plan.append(s)
    conflicts = [s["name"] for s in plan if s["name"] in existing]
    token = plan_token("sections", idx, mode, [(s["name"], s["start"], s["end"], s["depth_m"], s.get("bottom_m"),
                                                 s.get("top_m")) for s in plan])
    return {"story": {"index": idx, "name": st.get("name")}, "mode": mode, "sort_order": sort_order,
            "column_tolerance_m": column_tolerance_m, "plan": plan, "skipped": skipped,
            "name_conflicts": conflicts, "unreadable": bad + obad, "plan_token": token}


def preview_wall_sections_impl(gw, port, story, mode="parallel", name_prefix="WS-", offset_m=0.5, margin_m=0.3,
                               opening_keywords=None, wall_guids=None, start_number=1, height_margin_m=0.5,
                               sort_order="x_then_y", column_tolerance_m=COLUMN_TOLERANCE_M) -> dict:
    project = project_identity(gw, port)
    inputs = (story, mode, name_prefix, offset_m, margin_m, opening_keywords, wall_guids, start_number,
              height_margin_m, sort_order, column_tolerance_m)
    p = build_wall_section_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "wall_sections", inputs, p)
    return p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model; nothing changed (CreateSections has no dryRun). Each "
                         "section looks to the left of start→end. Parallel lines sit offset_m plus one wall "
                         "thickness from the reference line so they clear the wall whichever side it is on. "
                         "bottom_m and top_m limit the height, measured from project zero. Each row of plan gives "
                         "the number (name) and the wall it belongs to. ") +
                ("Numbers run from left to right, then from top to bottom, by wall_midpoint: the midpoint of the "
                 "reference line in project coordinates, not in a rotated view. Walls whose midpoints are within "
                 "column_tolerance_m in X are one column." if sort_order == "x_then_y" else
                 "Numbers follow the element ID of the wall, then the opening position from the start of the wall.") +
                SINGLE_USE_NOTE}


def apply_wall_sections_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "wall_sections") as run:
        p = build_wall_section_plan(gw, port, *run.inputs)
        if p["name_conflicts"]:
            raise ac.ArchicadDataError(f"Section names already exist: {p['name_conflicts'][:10]}. Change name_prefix "
                                       "or start_number.")
        if not p["plan"]:
            raise ac.ArchicadDataError("The plan is empty: no straight wall on this story hosts a matching opening. "
                                       "Nothing was created.")
        run.consume(p, writes=len(p["plan"]))
        ac.show_story(gw, port, p["story"]["index"])
        created, failed, wrote = [], [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            data = [{"startCoordinate": s["start"], "endCoordinate": s["end"], "depth": s["depth_m"], "name": s["name"],
                     "floorIndex": p["story"]["index"]} |
                    ({"details": {"verticalRange": "Limited", "relativeToStory": False, "verticalRangeMin": s["bottom_m"],
                                  "verticalRangeMax": s["top_m"]}} if "bottom_m" in s else {}) for s in part]
            run.sending(len(part))
            out = gw.tapir(port, "CreateSections", {"sectionsData": data}).get("elements") or []
            if len(out) != len(part):
                raise ac.ArchicadDataError("CreateSections results not aligned with the input; check the model.")
            for s, x in zip(part, out):
                gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
                run.answered(gid)
                wrote.append(outcome(x, gid))
                (created.append((s, gid)) if gid else failed.append({"name": s["name"], "error": ac.error_text(x)}))
        names = {i["name"] for i in _flatten(_tree(gw, port, "project")) if i["type"] == "SectionItem"}
        missing = [s["name"] for s, _ in created if s["name"] not in names]
        steps = undo_steps(wrote, WRITE_BATCH)
        return with_preview_result({"story": p["story"], "attempted": len(p["plan"]),
                "created": [{"name": s["name"], "wall": s["wall"], "guid": gid} for s, gid in created],
                "write_failed": failed, "read_back_missing": missing, "skipped": p["skipped"],
                "success": not failed and not missing,
                "note": undo_note(wrote, WRITE_BATCH, "sections") + (
                    " Another installed add-on can add undo steps of its own after new sections" +
                    ("; the count leaves those out, so look" if steps > 1 else ", so one Undo may not be enough: look") +
                    " at the name of the step in Edit > Undo." if steps else "")})


# ---------------------------------------------------------------- wall thickness dimensions

def _guid_text(item) -> str | None:
    guid = item.get("guid") if isinstance(item, dict) else None
    return guid.lower() if isinstance(guid, str) and guid else None


def _composite_skins(gw, port, details: list[dict]) -> dict[str, list | None]:
    """Skins of each composite the walls use, as [type, thickness, building material] by lower-case GUID, or None where
    they cannot be read."""
    used = {c: d["compositeId"]["guid"] for d in details if d.get("structureType") == "Composite"
            and (c := _guid_text(d.get("compositeId")))}
    guids = sorted(used)
    out: dict[str, list | None] = dict.fromkeys(guids)
    if not guids:
        return out
    try:
        rows = gw.tapir(port, "GetComposites", {
            "attributeIds": [{"attributeId": {"guid": used[g]}} for g in guids]})["composites"]
        if len(rows) != len(guids):
            return out
    except Exception:  # the walls are then shown with an unknown expected value; nothing is guessed
        return out
    for guid, row in zip(guids, rows):
        try:
            if _guid_text(row["attributeId"]) != guid:
                continue
            skins = [[k["type"], ac.plain_number(k["thickness"]), k.get("buildingMaterialId")] for k in row["skins"]]
        except Exception:  # an item that is not as documented: only its walls are unknown
            continue
        if skins and all(kind and thickness is not None for kind, thickness, _ in skins):
            out[guid] = skins
    return out


def _core_thickness(skins: list | None, total: float) -> tuple[float | None, str | None]:
    """The core thickness of a composite wall, or None and the reason why it is not known. Composites with several core
    skins or none were tried on only a few walls in Archicad, too few to expect a value from."""
    if skins is None:
        return None, "the skins of the composite could not be read"
    core = [i for i, k in enumerate(skins) if k[0] == "Core"]
    if not core:
        return None, f"no skin is marked as core, {FEW_WALLS}"
    if core[-1] - core[0] + 1 != len(core):
        return None, f"the composite has several core skins not next to each other, {FEW_WALLS}"
    if len(core) > 1:
        return None, f"the composite has several core skins, {FEW_WALLS}"
    if abs(sum(k[1] for k in skins) - total) > DIMENSION_TOL:
        return None, "the skins do not add up to the wall thickness"
    return skins[core[0]][1], None


def _expected_dimension(d: dict, skins: dict[str, list | None]) -> dict:
    """What the dimension of a wall is expected to show. Seen on Archicad 28: the thickness of a basic wall, the core
    thickness of a composite one. Anything else was tried on a few walls or not at all, so its value is unknown, not
    guessed."""
    kind, total = d.get("structureType"), ac.plain_number(d.get("begThickness"))
    out = {"structure": kind}
    core = None
    if d.get("profileType") != "Normal":
        reason = (f"the wall is not a plain vertical one (cross-section {d.get('profileType')!r})"
                  + (f", {FEW_WALLS}" if d.get("profileType") in TRIED_PROFILES else ""))
    elif total is None or total <= 0:
        reason = "the wall thickness could not be read"
    elif kind == "Basic":
        return out | {"expected_value_m": total, "expected_basis": "wall_thickness"}
    elif kind == "Composite":
        core, reason = _core_thickness(skins.get(_guid_text(d.get("compositeId"))), total)
        reason = reason and f"no core thickness to expect, because {reason}"
    else:
        reason = (f"the wall has a complex profile (structure {kind!r}), {FEW_WALLS}" if kind == "Profile" else
                  f"dimensions of walls with the structure {kind!r} were not tried in Archicad")
    if kind == "Composite":
        out["core_thickness_m"] = core
    if core is None:
        return out | {"expected_value_m": None, "expected_basis": "unknown", "expected_unknown_reason": reason,
                      "expected_note": f"Expected value unknown: {reason}. After the write the value read back is listed "
                                       "for the user to check."}
    return out | {"expected_value_m": core, "expected_basis": "core_thickness",
                  "expected_note": "Composite wall: the dimension will show the core thickness, not the total thickness."}


def _dimension_value(row, dimension: str, wall: str) -> tuple[float | None, str | None]:
    """The value one new dimension shows, from its GetDimensionData item, or None and why it cannot be compared."""
    if not isinstance(row, dict):
        return None, "no data returned for the dimension"
    if "error" in row:
        return None, f"the dimension could not be read ({ac.error_text(row)})"
    if _guid_text(row.get("elementId")) != dimension.lower():
        return None, "the data returned is not for this dimension"
    points = row.get("witnessPoints")
    if not isinstance(points, list) or len(points) != 2 or not all(isinstance(x, dict) for x in points):
        return None, "the dimension does not have exactly two readable witness points"
    if any(_guid_text(x.get("baseElementId")) != wall.lower() for x in points):
        return None, "a witness point is not attached to the wall"
    if any(x.get("content") != "MeasuredValue" for x in points):
        return None, "the dimension shows a typed text, not the measured value"
    first, value = (x["dimensionValue"] if type(x.get("dimensionValue")) in (int, float) else None for x in points)
    if ac.plain_number(first) is None or ac.plain_number(value) is None:
        return None, "the measured value is missing"
    if abs(first) > DIMENSION_TOL:
        return None, "the dimension gives more than one value"
    return float(value), None


def _dimension_values(gw, port, created: list[tuple[dict, str]]) -> list[tuple[float | None, str | None]]:
    """(value, why not) per new dimension, in the order given. Never raises: the dimensions exist, so whatever cannot be
    read means not checked, and the other results are kept."""
    def value_of(row, gid, wall):
        try:
            return _dimension_value(row, gid, wall)
        except Exception as e:
            return None, f"the data returned for the dimension could not be used ({type(e).__name__}: {e})"

    out: list[tuple[float | None, str | None]] = []
    failure = None
    for part in ac.chunks(created, WRITE_BATCH):
        if failure:  # after one failed call the rest is not asked, so a hanging Archicad is not called again
            out.extend([(None, "not read, because reading an earlier batch did not work")] * len(part))
            continue
        try:
            rows = gw.tapir(port, "GetDimensionData", {"elements": [ac.eid(gid) for _, gid in part]})["dimensionsData"]
            if len(rows) != len(part):
                raise ac.ArchicadDataError("the answer is not aligned with the input")
            out.extend([value_of(row, gid, r["wall_guid"]) for (r, gid), row in zip(part, rows)])
        except Exception as e:
            failure = f"GetDimensionData failed ({type(e).__name__}: {e})"
            out.extend([(None, failure)] * len(part))
    return out


def _shown(name: str, rows: list[dict]) -> dict:
    return {name: rows[:SHOWN_IDENTIFIERS], f"{name}_total": len(rows),
            f"{name}_omitted": max(0, len(rows) - SHOWN_IDENTIFIERS)}


def build_wall_dimension_plan(gw, port, story, wall_guids: list[str] | None = None,
                              position_ratio: float = 0.5, favorite_name: str | None = None) -> dict:
    if not 0.0 <= position_ratio <= 1.0:
        raise PreviewInputError("position_ratio must be between 0 and 1.")
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    walls, rows, bad = _on_story(gw, port, "Wall", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    if wall_guids:
        want = set(wall_guids)
        walls = [w for w in walls if w in want]
    plan, skipped, details = [], [], []
    for w in sorted(walls, key=lambda w: (rows[w].get("id") or "", w)):
        d = rows[w].get("details") or {}
        label = rows[w].get("id") or w
        if rows[w].get("hotlinkId"):
            skipped.append({"wall": label, "reason": "hotlinked"})
            continue
        b, e = d.get("begCoordinate"), d.get("endCoordinate")
        u = _unit(b, e) if b and e else None
        if not u or d.get("geometryType", "Straight") != "Straight" or abs(d.get("arcAngle") or 0.0) > 1e-9:
            skipped.append({"wall": label, "reason": "not a straight wall or geometry unreadable"})
            continue
        ux, uy, ln = u
        plan.append({"wall": label, "wall_guid": w,
                     "reference_point": _pt(float(b["x"]) + ux * ln * position_ratio,
                                            float(b["y"]) + uy * ln * position_ratio),
                     "direction": _pt(-uy, ux), "thickness_m": d.get("begThickness")})
        details.append(d)
    skins = _composite_skins(gw, port, details)
    for r, d in zip(plan, details):
        r |= _expected_dimension(d, skins)
    structure = [[d.get(k) for k in ("structureType", "profileType", "compositeId", "profileId")] for d in details]
    token = plan_token("dims", idx, plan, favorite_name, structure, skins)
    return {"story": {"index": idx, "name": st.get("name")}, "favorite_name": favorite_name, "plan": plan,
            "summary": {"walls": len(plan), "composite_walls": sum(r["structure"] == "Composite" for r in plan),
                        "expected_value_unknown": sum(r["expected_basis"] == "unknown" for r in plan)},
            "skipped": skipped, "unreadable": bad, "plan_token": token}


def preview_wall_thickness_dimensions_impl(gw, port, story, wall_guids=None, position_ratio=0.5,
                                           favorite_name: str | None = None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, wall_guids, position_ratio, favorite_name)
    p = build_wall_dimension_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "wall_thickness_dimensions", inputs, p)
    n, warn = p["summary"], ""
    known_core = sum(r["expected_basis"] == "core_thickness" for r in p["plan"])
    if known_core:
        warn += (f" {known_core} composite wall(s) with a known core: their dimensions will show the core thickness, not "
                 "the total. Tell the user before asking for confirmation.")
    if n["expected_value_unknown"]:
        warn += (f" The expected value is unknown for {n['expected_value_unknown']} wall(s), see expected_note. Their "
                 "dimensions cannot be checked by apply, which then gives success false and lists the values read back "
                 "for the user to check by hand. Tell the user before asking for confirmation.")
    return p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model; nothing changed. One associative thickness dimension per "
                         "straight wall, at position_ratio along its reference line, measured across the wall. "
                         "expected_value_m is what the dimension is expected to show.") + warn + SINGLE_USE_NOTE}


def apply_wall_thickness_dimensions_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "wall_thickness_dimensions") as run:
        p = build_wall_dimension_plan(gw, port, *run.inputs)
        if not p["plan"]:
            raise ac.ArchicadDataError("The plan is empty: no straight wall to dimension. Nothing was created.")
        run.consume(p, writes=len(p["plan"]))
        ac.show_story(gw, port, p["story"]["index"])
        created, failed, wrote = [], [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            data = []
            for r in part:
                item = {"wallId": {"guid": r["wall_guid"]}, "referencePoint": r["reference_point"],
                        "direction": r["direction"]}
                if p["favorite_name"]:
                    item["favoriteName"] = p["favorite_name"]
                data.append(item)
            run.sending(len(part))
            out = gw.tapir(port, "CreateWallThicknessDimensions", {"dimensionsData": data}).get("elements") or []
            if len(out) != len(part):
                raise ac.ArchicadDataError("CreateWallThicknessDimensions results not aligned with the input.")
            for r, x in zip(part, out):
                gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
                run.answered(gid)
                wrote.append(outcome(x, gid))
                (created.append((r, gid)) if gid else failed.append({"wall": r["wall"], "error": ac.error_text(x)}))
        mismatched = []
        for (r, gid), row in zip(created, ac.details_of(gw, port, [gid for _, gid in created], ["type"])):
            if "error" in row or row.get("type") != "Dimension":
                mismatched.append({"wall": r["wall"], "guid": gid, "read_back": row.get("type") or "missing"})
        missing = {m["guid"] for m in mismatched}
        present = [(r, gid) for r, gid in created if gid not in missing]
        read = iter(_dimension_values(gw, port, present))
        values = [(None, None) if gid in missing else next(read) for _, gid in created]
        uses = Counter(gid.lower() for _, gid in created)
        differ, unchecked, matched = [], [], 0
        for (r, gid), (value, reason) in zip(created, values):
            if gid in missing:
                continue
            expected = r["expected_value_m"]
            row = {"wall": r["wall"], "wall_guid": r["wall_guid"], "dimension_guid": gid, "expected_value_m": expected,
                   "read_value_m": value}
            if uses[gid.lower()] > 1:
                unchecked.append(row | {"reason": "Archicad gave the same GUID for the dimensions of several walls"})
            elif value is None:
                unchecked.append(row | {"reason": reason})
            elif expected is None:
                unchecked.append(row | {"reason": f"expected value unknown: {r['expected_unknown_reason']}"})
            elif abs(value - expected) > DIMENSION_TOL:
                differ.append(row)
            else:
                matched += 1
        values_text = "all values match" if matched == len(created) else "values: " + ", ".join(
            f"{n} {text}" for n, text in ((matched, "match"), (len(differ), "DIFFER"), (len(unchecked), "NOT CHECKED"),
                                          (len(mismatched), "missing or no Dimension after the write")) if n)
        status = f"{len(created)} of {len(p['plan'])} dimensions created" + (f"; {values_text}" if created else "")
        steps = undo_steps(wrote, WRITE_BATCH)
        many = steps > 1
        note = f"{status}. {undo_note(wrote, WRITE_BATCH, 'dimensions')}"
        if differ:
            note += (f" {len(differ)} dimension(s) show another value than previewed, see value_mismatch. They are already "
                     "in the model and nothing was deleted or changed: show them to the user, who can take the "
                     + (f"whole write back with Undo, pressed {steps} times." if many else "write back with Undo."))
        if unchecked:
            named = "; ".join(f"{r['wall']}: {r['reason']}" for r in unchecked[:NAMED_WALLS])
            more = len(unchecked) - NAMED_WALLS
            note += (f" NOT all values were checked. {len(unchecked)} dimension(s) are already in the model, but their value "
                     f"was not checked: {named}{f'; {more} more in value_not_checked' if more > 0 else ''}. Tell the user "
                     "which walls these are and why, give the values read back, and ask the user to check them by hand in "
                     "Archicad. " + (f"Undo, pressed {steps} times, takes the whole write back" if many else
                                     "Undo takes the write back") + " if it is not wanted.")
        verification = ("mismatch" if differ or mismatched else
                        "checked" if matched == len(p["plan"]) else "unverified")
        if created and verification != "checked":
            note += (" Applying to all of these walls again would add a second dimension to the walls that already have one: "
                     "preview again only the walls without a dimension.")
        return with_preview_result({"status": status, "story": p["story"], "attempted": len(p["plan"]),
                "created": [{"wall": r["wall"], "dimension_guid": gid, "expected_value_m": r["expected_value_m"],
                             "read_value_m": value} for (r, gid), (value, _) in zip(created, values)],
                "write_failed": failed, "read_back_mismatch": mismatched, "values_matched": matched,
                **_shown("value_mismatch", differ), **_shown("value_not_checked", unchecked),
                "value_tolerance_m": DIMENSION_TOL, "skipped": p["skipped"],
                "verification": verification, "success": verification == "checked", "note": note})


# ---------------------------------------------------------------- registration

def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_layout_book(port: int) -> dict:
        """Open-source Archwiz Bridge tool that lists the Layout Book: subsets, layouts with their shown ID (sheet number) and name, master layouts,
        duplicate sheet numbers and unnumbered layouts. subset is the path of the subsets above a layout, empty for a
        layout in no subset; it does not include the item named after the project. Read-only."""
        return get_layout_book_impl(gateway_provider(), port)

    def list_views(port: int, map: str = "view", keyword: str | None = None) -> dict:
        """List views from the View Map (map="view") or Project Map (map="project"), optionally filtered by a
        keyword in the ID, name or folder. folder does not include the item named after the project. Labels returned
        here are what the placement tools accept. Read-only."""
        return list_views_impl(gateway_provider(), port, map, keyword)

    def preview_place_views(port: int, layout: str, views: list[str], columns: int = 2, cell_width_m: float = 0.3,
                            cell_height_m: float = 0.2, origin_x_m: float = 0.02, origin_y_m: float = 0.02,
                            view_map: str = "view", scale: float | None = None, rows: int | None = None,
                            row_gap_m: float = ROW_GAP_M, column_gap_m: float = COLUMN_GAP_M) -> dict:
        """Preview placing views on one layout in a grid (row by row from the top-left), with cell sizes and origin
        in paper metres. layout and views are labels from get_layout_book / list_views. scale is relative
        to the source view. Cells that a drawing already on the layout blocks (overlapping, or closer than row_gap_m
        and column_gap_m) are skipped. rows fixes the number of rows; left out, there are just enough for the views, so a
        skipped cell leaves a view in unplaced. Nothing changes."""
        return preview_place_views_impl(gateway_provider(), port, layout, views, columns, cell_width_m,
                                        cell_height_m, origin_x_m, origin_y_m, view_map, scale, rows, row_gap_m,
                                        column_gap_m)

    def apply_place_views(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_place_views using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Refuses if the navigator changed or if drawings on the
        layout now block other cells; reads the whole layout back.
        success is true only when every drawing of the plan was placed, shows its view, and neither overlaps another
        drawing nor is too close to one. When Archicad does not report which view a drawing shows, the view is listed in
        source_not_reported and this does not count as a failure. Views without a free cell do not make it false: start the answer with summary,
        which says how many were placed and not placed. created lists what was written, needs_review what a person has to
        look at. Nothing is taken back by itself."""
        return apply_place_views_impl(gateway_provider(), port, plan_token)

    def preview_wall_sections(port: int, story: str, mode: str = "parallel", name_prefix: str = "WS-",
                              offset_m: float = 0.5, margin_m: float = 0.3, opening_keywords: list[str] | None = None,
                              wall_guids: list[str] | None = None, start_number: int = 1,
                              height_margin_m: float | None = 0.5, sort_order: str = "x_then_y",
                              column_tolerance_m: float = COLUMN_TOLERANCE_M) -> dict:
        """Preview sections for the straight walls of one story that host openings (optionally only openings whose
        library part matches opening_keywords, or only wall_guids). mode="parallel": one section per wall looking
        at it; "perpendicular": one section across the wall through each opening. The height is
        limited to the wall plus height_margin_m above and below (null: unlimited). sort_order="x_then_y" numbers by
        the midpoint of the walls in plan, left to right, then top to bottom within column_tolerance_m in X;
        "element_id" numbers by the element ID of the wall. Nothing changes."""
        return preview_wall_sections_impl(gateway_provider(), port, story, mode, name_prefix, offset_m, margin_m,
                                          opening_keywords, wall_guids, start_number, height_margin_m, sort_order,
                                          column_tolerance_m)

    def apply_wall_sections(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_wall_sections using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Refuses on a changed model or existing section names;
        checks the Project Map afterwards."""
        return apply_wall_sections_impl(gateway_provider(), port, plan_token)

    def preview_wall_thickness_dimensions(port: int, story: str, wall_guids: list[str] | None = None,
                                          position_ratio: float = 0.5, favorite_name: str | None = None) -> dict:
        """Preview one associative wall-thickness dimension per straight wall of a story (or only wall_guids), placed
        at position_ratio along the wall, optionally from a Dimension favorite. Each wall has expected_value_m, what
        its dimension should show: the wall thickness, or the core thickness (not the total) on composite walls with one
        core skin. It is null, with the reason, where it is unknown: apply cannot check those walls. summary counts the
        composite walls and the unknown values; tell the user both before asking for confirmation. Nothing changes."""
        return preview_wall_thickness_dimensions_impl(gateway_provider(), port, story, wall_guids, position_ratio,
                                                      favorite_name)

    def apply_wall_thickness_dimensions(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_wall_thickness_dimensions using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Reads the value of every new dimension back and compares it
        with the preview. success is true only when every dimension was created and every value matches
        (verification "checked"). Otherwise status says what happened: value_mismatch lists values that differ,
        value_not_checked dimensions that were created but could not be checked. Both are in the model and are not
        deleted: tell the user the walls and reasons and ask for a check by hand in Archicad."""
        return apply_wall_thickness_dimensions_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (get_layout_book, "Get Layout Book"),
        (list_views, "List Views"),
        (preview_place_views, "Preview Place Views"),
        (apply_place_views, "Apply Place Views"),
        (preview_wall_sections, "Preview Wall Sections"),
        (apply_wall_sections, "Apply Wall Sections"),
        (preview_wall_thickness_dimensions, "Preview Wall Thickness Dimensions"),
        (apply_wall_thickness_dimensions, "Apply Wall Thickness Dimensions"),
    ])
