"""Layer visibility and table worksheets (batch 3f). Methods: domain/layer-visibility-archicad.md,
domain/table-worksheet-archicad.md."""

from __future__ import annotations

import math
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.edits import TOL, _results, plan_token
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.page_texts import _read_texts as _read_back
from archicad_study_mcp.tools.undo import outcome, refused_note, undo_note, unknown_note
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, apply_preview, issue_preview, project_identity, with_preview_result,
)


def _layers(gw, port) -> list[dict]:
    heads = gw.tapir(port, "GetAttributesByType", {"attributeType": "Layer"}).get("attributes") or []
    if not heads:
        return []
    rows = gw.tapir(port, "GetLayers", {"attributeIds": [{"attributeId": h["attributeId"]} for h in heads]}
                    ).get("layers") or []
    return [r for r in rows if isinstance(r, dict) and "error" not in r]


def _guid(row: dict) -> str:
    """The attribute GUID in lower case, empty when Archicad left it out."""
    ref = row.get("attributeId")
    return str((ref.get("guid") if isinstance(ref, dict) else None) or "").lower()


def _with_official_names(gw, port, rows: list[dict]) -> list[dict]:
    """Archicad gives add-ons, and so Tapir, only a control character as the name of its built-in layer. The official
    JSON API gives the name Archicad shows. Without that answer the rows stay as they are."""
    odd = [r for r in rows if _guid(r) and not any(c.isprintable() and not c.isspace() for c in r.get("name") or "")]
    if not odd:
        return rows
    try:
        found = gw.official(port, "API.GetLayerAttributes", {"attributeIds": [{"attributeId": r["attributeId"]}
                                                                              for r in odd]})["attributes"]
        names = {x["layerAttribute"]["attributeId"]["guid"].lower(): x["layerAttribute"]["name"]
                 for x in found if "layerAttribute" in x}
    except Exception:  # only the name is missing; the layer states were read
        return rows
    return [r | {"name": names.get(_guid(r)) or r.get("name")} for r in rows]


def list_layers_impl(gw: ArchicadGateway, port: int, keyword: str | None = None) -> dict:
    rows = [{"index": r.get("index"), "name": r.get("name"), "hidden": r.get("isHidden"), "locked": r.get("isLocked"),
             "wireframe": r.get("isWireframe"), "intersection_group": r.get("intersectionGroupNr")}
            for r in _with_official_names(gw, port, _layers(gw, port))
            if not keyword or keyword_hit(r.get("name"), [keyword])]
    return {"layers": rows, "count": len(rows), "hidden": sum(1 for r in rows if r["hidden"]),
            "note": "Hidden/locked is the layer state of the window in front; other windows can differ. "
                    "Saved layer combinations are managed in Archicad."}


# Archicad has one window of each of these, so the type alone names the window.
SINGLE_WINDOWS = ("FloorPlan", "3DModel")


def _front_window(gw, port) -> tuple[str, str | None]:
    """The type of the window in front and the GUID of the database it shows, None when Archicad does not give it."""
    answer = gw.tapir(port, "GetCurrentWindowType", {})
    database = answer.get("databaseId")
    guid = database.get("guid") if isinstance(database, dict) else None
    known = isinstance(guid, str) and guid.strip("{}-0 ")  # a GUID of zeros only names nothing
    return answer.get("currentWindowType") or "Unknown", guid.lower() if known else None


def build_layer_plan(gw, port, hide_keywords: list[str] | None, show_keywords: list[str] | None) -> dict:
    if not hide_keywords and not show_keywords:
        raise ac.ArchicadDataError("Give hide_keywords and/or show_keywords.")
    plan, conflicts = [], []
    window, database = _front_window(gw, port)
    for r in _layers(gw, port):
        h = keyword_hit(r.get("name"), hide_keywords or [])
        s = keyword_hit(r.get("name"), show_keywords or [])
        if h and s:
            conflicts.append(r.get("name"))
            continue
        want = True if h else (False if s else None)
        if want is None or bool(r.get("isHidden")) == want:
            continue
        plan.append({"guid": r["attributeId"]["guid"], "name": r.get("name"), "hide": want})
    token = plan_token("layers", window, database, [(p["guid"], p["hide"]) for p in plan])
    return {"window": window, "window_database": database, "plan": plan, "conflicts": conflicts, "plan_token": token}


def preview_layer_visibility_impl(gw, port, hide_keywords=None, show_keywords=None) -> dict:
    project = project_identity(gw, port)
    inputs = (hide_keywords, show_keywords)
    p = build_layer_plan(gw, port, *inputs)
    if p["window_database"] is None and p["window"] not in SINGLE_WINDOWS:
        return p | {"plan_token": None, "preview_only": True,
                    "note": f"Nothing changed. This preview cannot be applied: the window in front is {p['window']}, and "
                            "Archicad did not say which one of that type it is, so another one could not be told from it. "
                            "Bring the window to the front again, or update Tapir if it stays this way, then preview "
                            "again. The floor plan and the 3D window do not need this."}
    token = issue_preview(gw, port, project, "layer_visibility", inputs, p)
    return p | {"plan_token": token, "preview_only": True,
                "note": "Nothing changed. This changes the layer state of the window in front (see window and window_database); a worksheet "
                        "or layout keeps its own state. Bring the right window forward first, and "
                        "record the current combination first if it must be restored. Archicad's undo (Ctrl+Z) does not "
                        "take this change back; apply lists the state before the change in previous_state."
                        + SINGLE_USE_NOTE}


def apply_layer_visibility_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "layer_visibility") as run:
        p = build_layer_plan(gw, port, *run.inputs)
        if p != run.previewed():
            raise ac.ArchicadDataError("The layers or the window in front changed since the preview. Nothing was "
                                       "changed and the plan_token is used up. Preview again.")
        if p["conflicts"]:
            raise ac.ArchicadDataError(f"Layers match both hide and show: {p['conflicts']}.")
        run.consume(p, writes=len(p["plan"]))
        failed = []
        if p["plan"]:
            run.check_project()
            # The last read before the write: ModifyLayers takes no window and acts on the one in front.
            if _front_window(gw, port) != (p["window"], p["window_database"]):
                raise ac.ArchicadDataError("The window in front changed just before the write. Nothing was changed.")
            run.mark_sent(len(p["plan"]))
            res = gw.tapir(port, "ModifyLayers", {"layers": [{"attributeId": {"guid": r["guid"]}, "isHidden": r["hide"]}
                                                             for r in p["plan"]]})
            for r, x in zip(p["plan"], _results(res, len(p["plan"]), "ModifyLayers")):
                run.answered(r["guid"] if x.get("success") else None)
                if not x.get("success"):
                    failed.append({"layer": r["name"], "error": ac.error_text(x)})
        after = _layers(gw, port)
        now = {r["attributeId"]["guid"]: bool(r.get("isHidden")) for r in after}
        mismatched = [r["name"] for r in p["plan"] if now.get(r["guid"]) != r["hide"]]
        nested = any(keyword_hit(q.get("name"), [r["name"]]) or keyword_hit(r["name"], [q["name"]])
                     for r in p["plan"] for q in after if q.get("name") and q["attributeId"]["guid"] != r["guid"])
        return with_preview_result({
                "window": p["window"], "attempted": len(p["plan"]), "write_failed": failed,
                "read_back_mismatch": mismatched, "success": not failed and not mismatched,
                "previous_state": [{"layer": r["name"], "hidden": not r["hide"]} for r in p["plan"]],
                "note": "Writes are not atomic. Layer visibility is not in Archicad's undo list: Ctrl+Z does not take it back "
                        "and can undo earlier work instead. To go back, bring the same window to the front and set the layers "
                        "in previous_state again with preview_layer_visibility and apply_layer_visibility: hide_keywords for "
                        "those with hidden true, show_keywords for the others. A keyword also matches other layers whose "
                        "names contain it, so check that preview." +
                        (" The name of a layer in previous_state contains the name of another layer, or the other way round. If "
                         "these layers go back to different states, set one name per run, from the shortest to the longest: in "
                         "one run a layer that matches both hide and show is refused." if nested else "")})


# ---------------------------------------------------------------- table worksheet

# Sent with every cell text, so that the Text tool default cannot move it out of its cell: the text's coordinate is its
# lower left corner and it is not rotated. Tapir 3.0.0 and 3.2.0 both take these under textsData[].style.
TABLE_TEXT_STYLE = {"anchor": "LeftBottom", "angle": 0.0}


def build_table_plan(rows: list[list[str]], col_widths_m: list[float], row_height_m: float,
                     text_height_mm: float = 2.5, padding_m: float | None = None) -> dict:
    if not rows or not all(isinstance(r, list) for r in rows):
        raise ac.ArchicadDataError("rows must be a list of rows (lists of cell strings).")
    ncol = max(len(r) for r in rows)
    if len(col_widths_m) != ncol or any(w <= 0 for w in col_widths_m) or row_height_m <= 0:
        raise ac.ArchicadDataError(f"Give {ncol} positive column widths and a positive row height.")
    pad = padding_m if padding_m is not None else row_height_m * 0.2
    xs = [0.0]
    for w in col_widths_m:
        xs.append(xs[-1] + w)
    height = row_height_m * len(rows)
    lines = [{"start": {"x": xs[0], "y": -r * row_height_m}, "end": {"x": xs[-1], "y": -r * row_height_m}}
             for r in range(len(rows) + 1)]
    lines += [{"start": {"x": x, "y": 0.0}, "end": {"x": x, "y": -height}} for x in xs]
    texts = []
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if cell is None or str(cell) == "":
                continue
            texts.append({"text": str(cell), "x": round(xs[c] + pad, 6), "y": round(-(r + 1) * row_height_m + pad, 6)})
    return {"lines": lines, "texts": texts, "size_m": [xs[-1], height], "text_height_mm": text_height_mm,
            "text_style": dict(TABLE_TEXT_STYLE)}


def worksheet_target(gw, port, name, reference_id, layer_index=None) -> dict:
    """What drawing into a new worksheet depends on in the model: the layer and the names in use."""
    layer = None
    layer_id = None
    if layer_index is not None:
        hit = next((r for r in _layers(gw, port) if r.get("index") == layer_index), None)
        if hit is None:
            raise ac.ArchicadDataError(f"No layer with index {layer_index}; see list_layers.")
        layer_id = hit.get("attributeId")
        layer = {"index": layer_index, "name": _with_official_names(gw, port, [hit])[0].get("name"),
                 "hidden_in_this_window": hit.get("isHidden")}
    existing = [d for d in gw.tapir(port, "GetDatabases", {}).get("databases") or []
                if d.get("name") == name or d.get("referenceId") == reference_id]
    return {"worksheet": {"name": name, "reference_id": reference_id}, "layer": layer, "layer_id": layer_id,
            "name_conflicts": [{"name": d.get("name"), "reference_id": d.get("referenceId")} for d in existing]}


def _worksheet_plan(gw, port, name, reference_id, rows, col_widths_m, row_height_m, text_height_mm=2.5,
                    layer_index=None) -> dict:
    """The lines and texts to draw, plus what the write depends on in the model: the layer and the names in use."""
    return (build_table_plan(rows, col_widths_m, row_height_m, text_height_mm)
            | worksheet_target(gw, port, name, reference_id, layer_index))


def preview_table_worksheet_impl(gw, port, name, reference_id, rows, col_widths_m, row_height_m,
                                 text_height_mm=2.5, layer_index=None) -> dict:
    project = project_identity(gw, port)
    inputs = (name, reference_id, rows, col_widths_m, row_height_m, text_height_mm, layer_index)
    p = _worksheet_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "table_worksheet", inputs, p)
    return {"worksheet": p["worksheet"], "rows": len(rows),
            "lines": len(p["lines"]), "texts": len(p["texts"]), "size_m": p["size_m"],
            "name_conflicts": p["name_conflicts"], "plan_token": token, "layer": p["layer"],
            "text_anchor": p["text_style"]["anchor"], "preview_only": True,
            "note": "Nothing changed. A new worksheet gets the table as lines and texts, top-left at the origin, sizes "
                    "in model metres. Each text is placed by its lower left corner (anchor LeftBottom) in its cell and is "
                    "not rotated, whatever the Text tool default is; a text longer than its column runs past the right "
                    "edge. Merged cells are not supported. Without layer_index the lines and texts go to the "
                    "default layers of the Line and Text tools, which may be hidden in a worksheet. Archicad's undo "
                    "takes back the lines and texts of an apply but leaves the empty worksheet." + SINGLE_USE_NOTE}


def _table_undo_note(name: str, lines: list[bool | None], texts: list[bool | None],
                     fills: list[bool | None] | None = None) -> str:
    """Lines, texts and fills are one undo step each. Creating the worksheet is none, so undo leaves it. Each list gives
    the outcome of every item sent; fills is None where the tool draws none."""
    kinds = {"the fills": fills or [], "the lines": lines, "the texts": texts}
    done = [what for what, sent in kinds.items() if any(sent)]
    steps = len(done)
    if not steps:
        sent = [x for rows in kinds.values() for x in rows]
        return ((undo_note(sent, len(sent), "lines and texts" if fills is None else "fills, lines and texts") if sent else
                 "Writes are not atomic. No line or text was created, so there is nothing to undo.") +
                f" The empty worksheet {name!r} is in the project: delete it by hand in Archicad if it is not wanted.")
    what = " and ".join([", ".join(done[:-1]), done[-1]] if steps > 1 else done)
    silent = {k: sent for k, sent in kinds.items() if sent and not any(sent)}  # sent, but nothing of it is confirmed
    refused = [f"all of {k}" for k, sent in silent.items() if None not in sent]
    doubt = (unknown_note(sum(sent.count(None) for sent in silent.values())) +
             (refused_note(" and ".join(refused)) if refused else ""))
    return (f"Writes are not atomic. Press Undo (Ctrl+Z) {steps} time{'s' if steps > 1 else ''} in Archicad if the result is "
            f"not wanted: it takes back {what}. The empty worksheet {name!r} stays, because undo does not remove it: delete "
            "it by hand in Archicad." + doubt)


def _table_outcomes(answers: list, sent: int) -> list[bool | None]:
    """The outcome of every line or text sent, for the undo note only. An item without an answer is unknown."""
    done = [outcome(x, isinstance(x, dict) and "error" not in x) for x in answers]
    return done + [None] * (sent - len(done))


def _create_table_elements(run, gw, port, db, command, key, items):
    if not items:
        return []
    run.sending(len(items))
    rows = gw.tapir(port, command, {"databaseId": {"guid": db}, key: items}).get("elements") or []
    for row in rows[:len(items)]:
        if isinstance(row, dict) and "error" in row:
            run.answered(None)
        elif isinstance(row, dict) and (guid := ac.guid_of(row)):
            run.answered(guid)
    return rows


def _made(items: list[dict], answers: list) -> list[tuple[dict, str]]:
    """The planned items Archicad confirmed, each with its GUID."""
    return [(item, guid) for item, row in zip(items, answers)
            if isinstance(row, dict) and "error" not in row and (guid := ac.guid_of(row))]


def misplaced_lines(gw, port, lines: list[dict], answers: list) -> list[dict]:
    """The created lines whose ends, pen or line type do not read back as the plan sent them. An unreadable line
    counts."""
    made = _made(lines, answers)
    out = []
    for (line, guid), row in zip(made, _read_back(gw, port, [guid for _, guid in made])):
        d = row.get("details") or {}
        differs = [key for key, sent in (("begCoordinate", line["start"]), ("endCoordinate", line["end"]))
                   if not all(isinstance((d.get(key) or {}).get(k), (int, float)) and abs(d[key][k] - sent[k]) <= TOL
                              for k in "xy")]
        style = line.get("style") or {}
        if "linePenIndex" in style and d.get("linePenIndex") != style["linePenIndex"]:
            differs.append("linePenIndex")
        if "lineTypeId" in style and _guid({"attributeId": d.get("lineTypeId")}) != style["lineTypeId"]["guid"].lower():
            differs.append("lineTypeId")
        if differs:
            out.append({"guid": guid, "differs": differs, "planned": line,
                        "read_back": {k: d.get(k) for k in ("begCoordinate", "endCoordinate", *style)}})
    return out


def _same_ring(sent: list[dict], got) -> bool:
    """Whether an outline read back is the one sent, wherever it starts and whichever way round it goes."""
    try:
        ring = [(float(c["x"]), float(c["y"])) for c in got or []]
    except (TypeError, KeyError, ValueError):
        return False
    want = [(c["x"], c["y"]) for c in sent]
    if len(ring) == len(want) + 1 and math.dist(ring[0], ring[-1]) <= TOL:   # Tapir repeats the first point at the end
        ring.pop()
    if len(ring) != len(want):
        return False
    return any(math.dist(ring[k], want[0]) <= TOL
               and all(math.dist(ring[(k + way * n) % len(ring)], p) <= TOL for n, p in enumerate(want))
               for k in range(len(ring)) for way in (1, -1))


def misplaced_fills(gw, port, fills: list[dict], answers: list) -> list[dict]:
    """The created fills whose outline, holes or sent settings do not read back as the plan sent them. An unreadable fill
    counts."""
    made = _made(fills, answers)
    out = []
    for (fill, guid), row in zip(made, _read_back(gw, port, [guid for _, guid in made])):
        d = row.get("details") or {}
        differs = []
        if not _same_ring(fill["coordinates"], d.get("coordinates")):
            differs.append("coordinates")
        left = [hole.get("polygonOutline") for hole in d.get("holes") or []]
        for ring in fill["holes"]:
            hit = next((n for n, got in enumerate(left) if _same_ring(ring, got)), None)
            if hit is None:
                left.append(None)
                break
            left.pop(hit)
        if left:
            differs.append("holes")
        for key, sent in fill["style"].items():
            same = (_guid({"attributeId": d.get(key)}) == sent["guid"].lower() if isinstance(sent, dict)
                    else d.get(key) == sent)
            if not same:
                differs.append(key)
        if differs:
            out.append({"guid": guid, "differs": differs, "road": fill.get("road"),
                        "read_back": {k: d.get(k) for k in fill["style"]}})
    return out


def _misplaced_texts(gw, port, cells: list[dict], answers: list, style: dict) -> list[dict]:
    """The created texts whose content, anchor, position or angle does not read back as the plan sent it. An unreadable
    text counts: it cannot be said to be in its cell."""
    made = _made(cells, answers)
    out = []
    rows = _read_back(gw, port, [guid for _, guid in made])
    for (cell, guid), row in zip(made, rows):
        d = row.get("details") or {}
        anchor, position, angle = (d.get("style") or {}).get("anchor"), d.get("position") or {}, d.get("angle")
        differs = []
        if d and d.get("text") != cell["text"]:
            differs.append("text")
        if anchor != cell.get("anchor", style["anchor"]):
            differs.append("anchor")
        if not all(isinstance(position.get(k), (int, float)) and abs(position[k] - cell[k]) <= TOL for k in "xy"):
            differs.append("position")
        if not isinstance(angle, (int, float)) or abs(math.remainder(angle - style["angle"], math.tau)) > TOL:
            differs.append("angle")
        if differs:
            out.append({"guid": guid, "text": cell["text"], "differs": differs,
                        "read_back": {"anchor": anchor, "position": d.get("position"), "angle": angle}})
    return out


def _new_worksheet(run, gw, port, name: str, reference_id: str) -> tuple[str, dict]:
    """Create the worksheet. Archicad's answer is only taken when it names a database that was not there before and that is
    listed afterwards with this very name and ID. The list before is not enough: when Archicad cannot list one kind of
    database, GetDatabases leaves that kind out without a word, and an old worksheet then looks new."""
    before = {str((d.get("databaseId") or {}).get("guid")).lower(): d.get("name")
              for d in gw.tapir(port, "GetDatabases", {}).get("databases") or []}
    run.sending(1)
    made = (gw.tapir(port, "CreateWorksheets", {"worksheetsData": [{"name": name, "referenceId": reference_id}]})
            .get("databases") or [{}])[0]
    db = (made.get("databaseId") or {}).get("guid")
    known = bool(db) and db.lower() in before
    if known:
        run.answered(None)
        raise ac.ArchicadDataError(
            f"Archicad answered with {before[db.lower()]!r}, which was in the project before, instead of a new worksheet. "
            f"Nothing was drawn. Look whether an empty worksheet {name!r} was created, and delete it by hand if so.")
    if not db:
        run.answered(None)
        raise ac.ArchicadDataError(f"Worksheet not created: {ac.error_text(made)}.")
    try:
        found = next((d for d in gw.tapir(port, "GetDatabases", {}).get("databases") or []
                      if str((d.get("databaseId") or {}).get("guid")).lower() == db.lower()), None)
        why = ("it is not in the list of databases" if found is None else
               f"that database is {found.get('name')!r} with ID {found.get('referenceId')!r}")
    except Exception as error:
        found, why = None, f"the list of databases could not be read ({type(error).__name__}: {error})"
    if found is None or (found.get("name"), found.get("referenceId")) != (name, reference_id):
        run.answered(None)
        raise ac.ArchicadDataError(
            f"The new worksheet {name!r} (ID {reference_id!r}) could not be confirmed: {why}. The worksheet may exist. "
            "Nothing was drawn. Ask the user to look for it in Archicad, and to delete it by hand if it is empty and not "
            "wanted.")
    run.answered(db)
    return db, made


def draw_worksheet(run, gw, port, p: dict, what: str, outside: str) -> tuple[dict, list, list]:
    """Claim the preview, create the worksheet of plan p and draw its fills (if it has any), lines and texts; then read
    back. A line may carry its own "style", a text its own "anchor"; a fill has an outline, holes and a "style". Only
    what Archicad confirmed with a GUID counts as created. Returns the result and Archicad's answers for the lines and
    for the fills."""
    if p["name_conflicts"]:
        raise ac.ArchicadDataError(f"A view or worksheet already uses this name or ID: {p['name_conflicts']}.")
    name, reference_id = p["worksheet"]["name"], p["worksheet"]["reference_id"]
    layer_index = p["layer"]["index"] if p["layer"] else None
    fills = p.get("fills") or []
    run.consume(p, writes=1 + len(fills) + len(p["lines"]) + len(p["texts"]))
    db, made = _new_worksheet(run, gw, port, name, reference_id)
    on_layer = {} if layer_index is None else {"layerIndex": layer_index}
    line_data = [{"begCoordinate": line["start"], "endCoordinate": line["end"]} | line.get("style", {}) | on_layer
                 for line in p["lines"]]
    text_data = [{"coordinate": {"x": cell["x"], "y": cell["y"], "z": 0.0}, "text": cell["text"],
                  "height": p["text_height_mm"],
                  "style": p["text_style"] | ({"anchor": cell["anchor"]} if "anchor" in cell else {})} | on_layer
                 for cell in p["texts"]]
    fill_data = [{"coordinates": fill["coordinates"], "holes": [{"polygonOutline": ring} for ring in fill["holes"]]}
                 | fill["style"] | on_layer for fill in fills]
    batches = (("Hatch", "fills", "CreateHatches", "hatchesData", fill_data),
               ("Line", "lines", "CreateLineElements", "linesData", line_data),
               ("Text", "texts", "CreateTexts", "textsData", text_data))
    answers: dict[str, list] = {}
    try:
        for etype, _, command, key, items in batches:
            answers[etype] = _create_table_elements(run, gw, port, db, command, key, items)
    except Exception as error:
        drawn = any(ac.guid_of(x) for rows in answers.values() for x in rows if isinstance(x, dict))
        raise ac.ArchicadDataError(
            f"The {'unfinished' if drawn else 'empty'} worksheet {name!r} was created, perhaps in another project if the "
            f"project was switched at that moment: look for it and delete it by hand if it is not wanted. "
            f"{type(error).__name__}: {error}") from error
    hidden, unconfirmed, missing = {}, {}, {}
    created, errors, warnings = {}, [], []
    for etype, plural, _, _, items in batches:
        rows = answers[etype]
        errors += [ac.error_text(x) for x in rows if isinstance(x, dict) and "error" in x]
        made_ = {guid.lower() for _, guid in _made(items, rows)}
        created[plural] = len(made_)
        if silent := len(items) - len(made_) - sum(isinstance(x, dict) and "error" in x for x in rows[:len(items)]):
            unconfirmed[etype] = silent
        there = made_ & {g.lower() for g in ac.elements_by_type(gw, port, etype, database=db)} if made_ else set()
        if len(there) < len(made_):
            missing[etype] = len(made_ - there)
        n = len(there - {g.lower() for g in ac.elements_by_type(gw, port, etype, ["IsVisibleByLayer"], database=db)}) if there else 0
        if n:
            hidden[etype] = n
    warnings += [f"{n} {t} elements were not confirmed: Archicad gave neither an identifier nor an error. They are not "
                 "counted as created; look at the worksheet before using it." for t, n in unconfirmed.items()]
    warnings += [f"{n} {t} elements were created but are not in the new worksheet. Look where they are: another worksheet "
                 "or view may have been changed." for t, n in missing.items()]
    warnings += [f"{n} {t} elements were created on a layer that is hidden in the worksheet, so they cannot be seen. Show "
                 f"the layer there, or take the {what} back as note says and use layer_index." for t, n in hidden.items()]
    misplaced = _misplaced_texts(gw, port, p["texts"], answers["Text"], p["text_style"])
    if misplaced:
        warnings.append(f"{len(misplaced)} texts did not read back where the preview put them (see misplaced_texts), "
                        f"so they may be {outside}. Look at the worksheet before using it.")
    complete = all(created[plural] == len(items) for _, plural, _, _, items in batches)
    return {"worksheet_database": db, "navigator_guid": (made.get("navigatorItemId") or {}).get("guid"),
            "lines_created": created["lines"], "texts_created": created["texts"],
            **({"fills_created": created["fills"]} if "fills" in p else {}),
            "errors": errors[:20], "success": complete and not missing and not hidden and not misplaced,
            "unconfirmed": unconfirmed, "not_in_worksheet": missing,
            "on_hidden_layer": hidden, "misplaced_texts": misplaced[:20], "warnings": warnings,
            "note": _table_undo_note(name, _table_outcomes(answers["Line"], len(p["lines"])),
                                     _table_outcomes(answers["Text"], len(p["texts"])),
                                     _table_outcomes(answers["Hatch"], len(fills)) if "fills" in p else None) +
                    " Place the worksheet on a layout with preview_place_views (map=project)."}, answers["Line"], answers["Hatch"]


def apply_table_worksheet_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "table_worksheet") as run:
        result, _, _ = draw_worksheet(run, gw, port, _worksheet_plan(gw, port, *run.inputs), "table", "outside their cells")
        return with_preview_result(result)


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def list_layers(port: int, keyword: str | None = None) -> dict:
        """Layers with hidden, locked, wireframe state and intersection group, optionally filtered by name keyword.
        Read-only."""
        return list_layers_impl(gateway_provider(), port, keyword)

    def preview_layer_visibility(port: int, hide_keywords: list[str] | None = None,
                                 show_keywords: list[str] | None = None) -> dict:
        """Preview hiding layers whose names match hide_keywords and showing those matching show_keywords (e.g. hide
        landscape and furniture), in the window in front only. Nothing changes; returns a plan_token, which is good for
        that window only: null with the reason in note when a layout, worksheet or other window cannot be identified."""
        return preview_layer_visibility_impl(gateway_provider(), port, hide_keywords, show_keywords)

    def apply_layer_visibility(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_layer_visibility using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Acts on the window in front only. Reads the layer states
        back."""
        return apply_layer_visibility_impl(gateway_provider(), port, plan_token)

    def preview_table_worksheet(port: int, name: str, reference_id: str, rows: list[list[str]],
                                col_widths_m: list[float], row_height_m: float, text_height_mm: float = 2.5,
                                layer_index: int | None = None) -> dict:
        """Preview drawing a table (rows of cell strings, e.g. read from Excel by the client) into a new worksheet as
        lines and texts, on layer_index if given (see list_layers). Nothing changes; flags name/ID
        conflicts; returns a plan_token."""
        return preview_table_worksheet_impl(gateway_provider(), port, name, reference_id, rows, col_widths_m,
                                            row_height_m, text_height_mm, layer_index)

    def apply_table_worksheet(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_table_worksheet using its single-use plan_token and the same port. Reads
        each text's anchor, position and angle back; success is false and misplaced_texts lists those that differ.
        Call only after the user confirmed that preview. Reports the created lines and texts, and any that were not
        confirmed, are not in the new worksheet or landed on a hidden layer. Do not switch the project meanwhile: an
        empty worksheet could be made in the other one, which the user has to delete by hand."""
        return apply_table_worksheet_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (list_layers, "List Layers"),
        (preview_layer_visibility, "Preview Layer Visibility"),
        (apply_layer_visibility, "Apply Layer Visibility"),
        (preview_table_worksheet, "Preview Table Worksheet"),
        (apply_table_worksheet, "Apply Table Worksheet"),
    ])
