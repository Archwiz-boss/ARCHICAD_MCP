"""Text edits on layouts and worksheets the user names one by one. Used by preview_text_edits and apply_text_edits.
Method: domain/text-batch-edit-archicad.md.

What is known about Tapir 3.2.0 (source code, tag 3.2.0; nothing here was tried on a live Archicad yet):
- ModifyTexts has no databaseId and works in the current database only (ElementCreationCommands.cpp,
  ModifyTextsCommand). It is not used here.
- SetDetailsOfElements changes an element of another database in its own database and leaves the window in front
  (ElementCommands.cpp, SetDetailsOfElementsCommand::Execute). The comment there says that Archicad can answer NoError and
  leave such an element untouched, so only the read-back decides whether a text was changed.
- Given a position alone, SetDetailsOfElements masks only the position and passes no content. Given a text, it rewrites the
  content as one style (SetTextContentAndParagraphs): word wrap, single-word formatting, the width and spacing factors,
  indents, tab stops and the settings of single paragraphs are lost. Those that can be read decide which texts are left out.
- GetElementsByType reports a database it could not switch to in executionResultForDatabases, not as an error.
- GetDetailsOfElements gives the content of an element in another database only with readFromOtherDatabases.

A page database GUID is only ever sent in "databases". Sent as an element id it can end Archicad 28."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections import Counter

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools.sheets import _flatten, _label, _tree
from archicad_study_mcp.tools.undo import ALL_REFUSED, NOTHING_WRITTEN, outcome
from archicad_study_mcp.tools.write_previews import with_preview_result
from archicad_study_mcp.versions import TapirVersionError, require_text_pages_tapir

WRITE_BATCH = 100
POSITION_TOL = 1e-6  # metres
FORMAT_TOL = 1e-4  # Archicad keeps lengths and factors in single precision or rounds them, as Tapir's own check allows
SHOWN_CANDIDATES = 20

KINDS = {"layout": "LayoutItem", "worksheet": "WorksheetDrawingItem"}
KIND_NAMES = {"LayoutItem": "layout", "WorksheetDrawingItem": "worksheet", "MasterLayoutItem": "master layout",
              "SubSetItem": "layout subset", "StoryItem": "story", "SectionItem": "section", "ElevationItem": "elevation",
              "InteriorElevationItem": "interior elevation", "DetailDrawingItem": "detail",
              "DocumentFrom3DItem": "3D document"}
DATABASE_TYPES = {"layout": "Layout", "worksheet": "Worksheet"}
MOVE_UNITS = {"layout": "paper metres: 0.001 is 1 mm on the printed sheet",
              "worksheet": "metres in the coordinates of the worksheet, not millimetres on paper"}
MASTER_REFUSED = ("is a master layout. Texts on a master layout show on every layout that uses it, so one change reaches many "
                  "sheets. This tool does not change them; edit the master layout by hand in Archicad.")

# Why a matching text is left out. The order is the one of the summary.
REASONS = {
    "several_paragraphs": "it has several paragraphs, and Tapir does not report the alignment and spacing of each",
    "word_wrap": "word wrap is on, and replacing the content would turn it off",
    "local_formatting": "part of it is formatted differently from the text as a whole, and replacing would lose that",
    "width_or_spacing": "its character width or spacing is not 100%, and replacing would reset it",
    "unreadable": "something needed for the change could not be read",
    "autotext": "it contains autotext, or the new content could be taken for autotext; content is not rewritten",
    "hotlinked": "it is hotlinked",
    "not_editable": "Archicad does not let it be edited (locked layer, Teamwork reservation, ...)",
    "other_page": "it belongs to another page than the one named",
}
RUN_STYLE = {"penIndex": "penIndex", "fontIndex": "fontIndex", "bold": "bold", "italic": "italic",
             "underline": "underline", "heightOverride": "height", "effectStrikeout": "effectStrikeout",
             "effectSuperscript": "effectSuperscript", "effectSubscript": "effectSubscript",
             "effectProtected": "effectProtected"}  # key of a run -> key of the style of the whole text
AUTOTEXT_LIKE = re.compile(r"<[^<>\n]+>")
FROM_CONTENT = ("lines", "lineStarts")  # follow from the content and the wrap
STYLE_FROM_CONTENT = ("lineCount", "boxWidth", "boxHeight")


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# ---------------------------------------------------------------- which pages

def _require_tapir(gw, port) -> None:
    try:
        version = gw.tapir(port, "GetAddOnVersion", {}).get("version")
    except Exception:  # an unknown version counts as too old
        version = None
    try:
        require_text_pages_tapir(version)
    except TapirVersionError as error:
        raise ac.ArchicadDataError(str(error)) from error


def _named_items(gw, port) -> list[dict]:
    """Every page of the Layout Book and the Project Map, with the database of layouts, master layouts and worksheets."""
    items = [i for which in ("layout", "project") for i in _flatten(_tree(gw, port, which)) if i["type"] in KIND_NAMES]
    paged = [i for i in items if i["type"] in (*KINDS.values(), "MasterLayoutItem") and i["guid"]]
    rows = gw.tapir(port, "GetDatabaseIdFromNavigatorItemId", {
        "navigatorItemIds": [{"navigatorItemId": {"guid": i["guid"]}} for i in paged]}).get("databases") or [] if paged else []
    if len(rows) != len(paged):
        raise ac.ArchicadDataError("GetDatabaseIdFromNavigatorItemId returned a list not aligned with the input.")
    for item, row in zip(paged, rows):
        item["database"] = (row.get("databaseId") or {}).get("guid")
    return items


def _shown(items: list[dict]) -> str:
    rows = [f"'{_label(i)}'" + (f" in '{i['path']}'" if i["path"] else "") + f" [{KIND_NAMES[i['type']]}, GUID {i['guid']}]"
            for i in items[:SHOWN_CANDIDATES]]
    more = f"; {len(items) - SHOWN_CANDIDATES} more" if len(items) > SHOWN_CANDIDATES else ""
    return "; ".join(rows) + more if rows else "none"


def _same_guid(a, b) -> bool:
    return isinstance(a, str) and isinstance(b, str) and a.lower() == b.lower()


def _find(items: list[dict], ref: str, kind: str) -> dict:
    """The one page of this kind with this number, name, 'number name' or GUID. Never a choice between several."""
    want = ref.strip()
    if ac.GUID_RE.match(want):
        hits = [i for i in items if _same_guid(i["guid"], want) or _same_guid(i.get("database"), want)]
    else:
        hits = [i for i in items if want in (i["uiId"].strip(), i["name"].strip(), _label(i))]
    right = [i for i in hits if i["type"] == KINDS[kind]]
    if len(right) == 1:
        return right[0]
    if right:
        raise ac.ArchicadDataError(f"{len(right)} {kind}s match '{want}': {_shown(right)}. Name one by its GUID.")
    masters = [i for i in hits if i["type"] == "MasterLayoutItem"]
    if masters:
        raise ac.ArchicadDataError(f"'{want}' {MASTER_REFUSED}")
    if hits:
        raise ac.ArchicadDataError(f"'{want}' is not a {kind}: {_shown(hits)}. Only layouts and worksheets can be named, "
                                   "each under its own parameter.")
    pool = [i for i in items if i["type"] == KINDS[kind]]
    near = [i for i in pool if want.lower() in _label(i).lower()]
    raise ac.ArchicadDataError(f"No {kind} has the number, name or GUID '{want}'. "
                               f"{'Similar' if near else 'Available'} {kind}s: {_shown(near or pool)}.")


def _resolve_pages(gw, port, layouts, worksheets) -> list[dict]:
    asked = []
    for kind, refs in (("layout", layouts), ("worksheet", worksheets)):
        if refs is None:
            continue
        if not isinstance(refs, (list, tuple)) or not refs or any(not isinstance(r, str) or not r.strip() for r in refs):
            raise ac.ArchicadDataError(f"{kind}s has to be a list that names every {kind} by number, name or GUID. There is no "
                                       "way to ask for all of them.")
        asked += [(kind, ref) for ref in refs]
    items = _named_items(gw, port)
    known = {(d.get("databaseId") or {}).get("guid", "").lower(): d for d in gw.tapir(port, "GetDatabases", {
        "types": ["Layout", "MasterLayout", "Worksheet"]}).get("databases") or []}
    pages, seen = [], {}
    for kind, ref in asked:
        item = _find(items, ref, kind)
        database = item.get("database")
        found = (known.get(database.lower()) if database else None) or {}
        if found.get("type") == "MasterLayout":
            raise ac.ArchicadDataError(f"'{_label(item)}' {MASTER_REFUSED}")
        if found.get("type") != DATABASE_TYPES[kind]:
            raise ac.ArchicadDataError(f"Archicad does not confirm that '{_label(item)}' is a {kind} "
                                       f"(it says {found.get('type') or 'nothing'}), so its texts are not read.")
        if database.lower() in seen:
            raise ac.ArchicadDataError(f"'{ref}' and '{seen[database.lower()]}' are the same {kind}; name it once.")
        seen[database.lower()] = ref
        pages.append({"kind": kind, "number": item["uiId"], "name": item["name"], "label": f"{kind} {_label(item)}",
                      "folder": item["path"], "guid": item["guid"], "database": database})
    labels = Counter(page["label"] for page in pages)
    for page in pages:
        if labels[page["label"]] > 1:  # two pages with one name, each named by its GUID
            page["label"] += f" (GUID {page['guid']})"
    return pages


# ---------------------------------------------------------------- reading one page

def _page_failed(page: dict, why: str) -> ac.ArchicadDataError:
    return ac.ArchicadDataError(f"Archicad could not read the texts of {page['label']} ({why}). Nothing was changed, on this "
                                "or any other page. A worksheet or layout that was never opened can fail this way: open it "
                                "once in Archicad, then preview again.")


def _texts_on(gw, port, page: dict, filters: list[str] | None = None) -> list[str]:
    res = gw.tapir(port, "GetElementsByType", {
        "elementType": "Text", "databases": [{"databaseId": {"guid": page["database"]}}]}
        | ({"filters": filters} if filters else {}))
    if res.get("cancelled"):
        raise ac.ArchicadDataError("GetElementsByType was cancelled in Archicad; the list is incomplete.")
    status = res.get("executionResultForDatabases") or []
    if len(status) != 1 or not status[0].get("success"):
        raise _page_failed(page, (ac.error_text(status[0]) if status else None) or "it did not confirm the page")
    first: dict[str, str] = {}
    for guid in map(ac.guid_of, res.get("elements") or []):
        if guid:
            first.setdefault(guid.lower(), guid)
    return list(first.values())


def _read_texts(gw, port, guids: list[str]) -> list[dict]:
    out: list[dict] = []
    for part in ac.chunks(guids):
        res = gw.tapir(port, "GetDetailsOfElements", {"elements": [ac.eid(g) for g in part], "readFromOtherDatabases": True,
                                                      "fields": ["type", "layerIndex", "details", "hotlinkId"]})
        rows = res.get("detailsOfElements") or []
        if res.get("cancelled") or len(rows) != len(part):
            raise ac.ArchicadDataError("GetDetailsOfElements was cancelled or returned a list not aligned with the input.")
        out.extend(rows)
    return out


def _databases_of(gw, port, guids: list[str]) -> list[str | None]:
    """The database each text is in, as Archicad says it; None when it does not say."""
    out: list[str | None] = []
    for part in ac.chunks(guids):
        rows = gw.tapir(port, "GetContainingDatabases", {"elements": [ac.eid(g) for g in part]}).get("databases") or []
        if len(rows) != len(part):
            raise ac.ArchicadDataError("GetContainingDatabases returned a list not aligned with the input.")
        out.extend((row.get("databaseId") or {}).get("guid") for row in rows)
    return out


def _content_reasons(d: dict, new_text: str) -> list[str]:
    """Why the content of this text is not replaced. A field that is missing counts as a reason, never as 'not set'."""
    style = d["style"] if isinstance(d.get("style"), dict) else {}
    runs = d.get("runs")
    runs = runs if isinstance(runs, list) and all(isinstance(r, dict) for r in runs) else []
    paragraphs, width, factors = d.get("paragraphCount"), d.get("width"), [style.get(k) for k in ("widthFactor", "charSpaceFactor")]
    out = set()
    if (not isinstance(d.get("rawText"), str) or not runs or not _number(paragraphs) or paragraphs < 1 or not _number(width)
            or not isinstance(style.get("nonBreaking"), bool) or not all(map(_number, factors))
            or any(style.get(k) is None for k in RUN_STYLE.values()) or any(r.get(k) is None for r in runs for k in RUN_STYLE)):
        out.add("unreadable")
    if (_number(paragraphs) and paragraphs > 1) or "\n" in d["text"] or "\r" in d["text"]:
        out.add("several_paragraphs")
    if style.get("nonBreaking") is False or (_number(width) and width > 0):
        out.add("word_wrap")
    if any(r.get(k) is not None and style.get(whole) is not None and _differences(style[whole], r[k])
           for r in runs for k, whole in RUN_STYLE.items()):
        out.add("local_formatting")
    if any(_number(f) and abs(f - 1.0) > FORMAT_TOL for f in factors):
        out.add("width_or_spacing")
    protected = style.get("effectProtected") is True or any(r.get("effectProtected") is True for r in runs)
    if protected or (isinstance(d.get("rawText"), str) and d["rawText"] != d["text"]) or AUTOTEXT_LIKE.search(new_text):
        out.add("autotext")
    return [r for r in REASONS if r in out]


def _fingerprint(row: dict) -> str:
    """Everything read from a text: content, position, wrap, runs, style and hotlink. A change of any of it after the preview
    makes the plan another one."""
    return hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()


# ---------------------------------------------------------------- plan

def build_plan(gw, port, search: str, replace: str | None, move_dx_m: float, move_dy_m: float, case_sensitive: bool,
               layouts: list[str] | None, worksheets: list[str] | None) -> tuple[dict, dict[str, dict]]:
    """The plan, and the details of every text to change as they were read for it."""
    if not search:
        raise ac.ArchicadDataError("Give the text to search for.")
    if not (_number(move_dx_m) and _number(move_dy_m)):
        raise ac.ArchicadDataError("move_dx_m and move_dy_m have to be numbers.")
    moving = bool(move_dx_m or move_dy_m)
    if replace is None and not moving:
        raise ac.ArchicadDataError("Nothing to change: give replace and/or a move.")
    if replace is not None and ("\n" in replace or "\r" in replace):
        raise ac.ArchicadDataError("On layouts and worksheets replace cannot contain a line break: it would make a second "
                                   "paragraph, whose settings Tapir does not report.")
    _require_tapir(gw, port)
    pages = _resolve_pages(gw, port, layouts, worksheets)
    needle = search if case_sensitive else search.lower()
    plan, skipped, before, hits = [], [], {}, []
    for page in pages:
        guids = _texts_on(gw, port, page)
        editable = {g.lower() for g in _texts_on(gw, port, page, ["IsEditable"])}
        visible = {g.lower() for g in _texts_on(gw, port, page, ["IsVisibleByLayer"])}
        page |= {"texts_on_page": len(guids), "matched": 0, "to_change": 0, "not_changed": 0, "already_as_wanted": 0,
                 "unreadable_match_unknown": 0}
        for guid, row in zip(guids, _read_texts(gw, port, guids)):
            if row.get("fromOtherDatabase"):
                raise _page_failed(page, "only the headers of its texts can be read")
            d = row.get("details") or {}
            if "error" in row or not isinstance(d.get("text"), str) or ac.text_memo_unreadable(d):
                page["unreadable_match_unknown"] += 1
                skipped.append({"page": page["label"], "guid": guid, "reasons": ["unreadable"], "match_unknown": True, "reason":
                                f"details unreadable: {ac.error_text(row)}" if "error" in row else "text unreadable"})
            elif needle in (d["text"] if case_sensitive else d["text"].lower()):
                page["matched"] += 1
                hits.append((page, guid, row, d, guid.lower() in editable, guid.lower() in visible))
    homes = _databases_of(gw, port, [h[1] for h in hits])
    for (page, guid, row, d, editable, visible), home in zip(hits, homes):
        item = {"page": page["label"], "guid": guid, "old_text": d["text"]}
        reasons, position = [], d.get("position") or {}
        if replace is not None:
            new_text = (d["text"].replace(search, replace) if case_sensitive else
                        re.sub(re.escape(search), lambda _: replace, d["text"], flags=re.IGNORECASE))
            # A replacement request still goes through the existing skip checks.
            reasons += _content_reasons(d, new_text)
            if new_text != d["text"]:
                item["new_text"] = new_text
        if not all(_number(position.get(k)) for k in "xy"):
            reasons.append("unreadable")
        else:
            item["old_position"] = {k: position[k] for k in "xy"}
            if moving:
                item["new_position"] = {"x": position["x"] + move_dx_m, "y": position["y"] + move_dy_m}
        if home is None:
            reasons.append("unreadable")
        elif not _same_guid(home, page["database"]):
            reasons.append("other_page")
        if row.get("hotlinkId"):
            reasons.append("hotlinked")
        elif not editable:
            reasons.append("not_editable")
        reasons = [r for r in REASONS if r in reasons]
        if reasons:
            page["not_changed"] += 1
            texts = {**REASONS, **({} if visible else {"not_editable": "it is on a hidden layer, so Archicad does not let it be "
                                                       "edited; show the layer and preview again"})}
            skipped.append({"page": page["label"], "guid": guid, "old_text": d["text"], "reasons": reasons,
                            "reason": "; ".join(texts[r] for r in reasons)})
        elif not moving and "new_text" not in item:
            page["already_as_wanted"] += 1
        else:
            page["to_change"] += 1
            plan.append(item | {"format_checked": _fingerprint(row)})
            before[guid] = d
    counts = Counter(r for s in skipped if not s.get("match_unknown") for r in s["reasons"])
    summary = {"matched": len(hits), "to_change": len(plan), "not_changed": sum(p["not_changed"] for p in pages),
               "already_as_wanted": sum(p["already_as_wanted"] for p in pages),
               "not_changed_by_reason": {r: counts[r] for r in REASONS if counts[r]},
               "unreadable_match_unknown": sum(p["unreadable_match_unknown"] for p in pages)}
    return {"summary": summary, "pages": pages, "plan": plan, "skipped": skipped}, before


# ---------------------------------------------------------------- preview

def _unknown_match_note(count: int) -> str:
    return (f"{count} more texts on these pages could not be read, so it is not known whether they contain the search text. "
            "The user has to look at them in Archicad.")


def _read_first(p: dict, replacing: bool, moving: bool) -> list[str]:
    s = p["summary"]
    out = ["Scope: " + "; ".join(page["label"] for page in p["pages"]) + ". No model texts, no other pages, no master layouts "
           "and no labels.",
           f"{s['to_change']} of {s['matched']} matching texts will be changed, {s['not_changed']} will NOT be changed" +
           (f", {s['already_as_wanted']} already read as wanted" if s["already_as_wanted"] else "") + "."]
    if s["not_changed"]:
        why = "; ".join(f"{n}: {REASONS[r]}" for r, n in s["not_changed_by_reason"].items())
        out.append(f"The {s['not_changed']} texts left out, by reason (one text can have several): {why}. These pages are not "
                   "finished after the apply: the user has to change those texts by hand in Archicad. They are in skipped.")
    if s["unreadable_match_unknown"]:
        out.append(_unknown_match_note(s["unreadable_match_unknown"]))
    replacements = sum("new_text" in item for item in p["plan"])
    if replacing and (position_only := s["to_change"] - replacements):
        out.append(f"{position_only} matching texts already have the requested content and will only be moved.")
    if s["already_as_wanted"]:
        out.append(f"{s['already_as_wanted']} matching texts already have the requested content and will not be written.")
    if replacements:
        out.append("Paragraph indents and tab stops cannot be read, so it is not known whether any of the "
                   f"{replacements} texts to change has them. This does not mean that they have none. Replacing the content "
                   "clears them and gives each paragraph the alignment and line spacing of the whole text.")
    if moving:
        out.append("Units of the move: " + "; ".join(f"{kind}s in {MOVE_UNITS[kind]}" for kind in KINDS
                                                      if any(page["kind"] == kind for page in p["pages"])) + ".")
    return out


def public(p: dict) -> dict:
    """The plan without the database GUIDs, which must never be used as element ids."""
    return p | {"pages": [{k: v for k, v in page.items() if k != "database"} for page in p["pages"]]}


def preview_answer(p: dict, replacing: bool, moving: bool) -> dict:
    return {"read_first": _read_first(p, replacing, moving)} | public(p) | {
        "preview_only": True,
        "note": "Computed from a read of the named pages (SetDetailsOfElements has no dryRun); nothing changed and no window "
                "was switched. Pass every line of read_first on to the user before asking them to confirm. Writing texts on "
                "layouts and worksheets this way follows the source code of Tapir 3.2.0 and was not yet checked on a live "
                "Archicad; every text is read back after the apply."}


# ---------------------------------------------------------------- apply

def _differences(want, got, path: str = "") -> list[str]:
    """The fields in which two read-backs differ, with the tolerance of the format fields."""
    if isinstance(want, dict) and isinstance(got, dict):
        return [d for k in sorted(want.keys() | got.keys())
                for d in (_differences(want[k], got[k], f"{path}.{k}" if path else k) if k in want and k in got
                          else [f"{path}.{k}" if path else k])]
    if isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        return [d for n, (a, b) in enumerate(zip(want, got)) for d in _differences(a, b, f"{path}[{n}]")]
    if _number(want) and _number(got):
        tolerance = POSITION_TOL if path.startswith("position") else FORMAT_TOL
        return [] if abs(want - got) <= tolerance else [path or "value"]
    return [] if want == got else [path or "value"]


def _comparable(d: dict, content: bool, autotext: bool) -> dict:
    """The details without what follows from a new content (content) or can change by itself (autotext)."""
    out = copy.deepcopy(d)
    if content or autotext:
        for key in FROM_CONTENT:
            out.pop(key, None)
        for key in STYLE_FROM_CONTENT:
            (out.get("style") or {}).pop(key, None)
    if autotext:
        out.pop("text", None)
        for run in out.get("runs") or []:
            run.pop("text", None)
    return out


def _read_back_differences(old: dict, item: dict, got: dict) -> list[str]:
    """What is not as planned: the new content and position, and every format field, which has to be as before."""
    want, content = copy.deepcopy(old), "new_text" in item
    if content:
        want["text"] = want["rawText"] = item["new_text"]
        want["runs"] = [want["runs"][0] | {"text": item["new_text"]}]
    if "new_position" in item:
        want["position"] = item["new_position"]
    autotext = not content and old.get("rawText") != old.get("text")
    return _differences(_comparable(want, content, autotext), _comparable(got, content, autotext))


def _undo_note(wrote: list[bool | None]) -> str:
    if not wrote:
        return NOTHING_WRITTEN
    if not any(wrote) and None not in wrote:
        return ALL_REFUSED
    return ("Writes are not atomic. How many undo steps Archicad keeps for texts on layouts and worksheets is not known: it was "
            "not yet checked on a live Archicad. Do not assume that one Undo takes everything back. Look at the name of the "
            "step in Edit > Undo before each Undo (Ctrl+Z), and check the pages afterwards.")


def _still_there(gw, port, pages: list[dict]) -> dict[str, set[str] | None]:
    """The texts of each page after the write; None for a page that cannot be read any more."""
    out: dict[str, set[str] | None] = {}
    for page in pages:
        try:
            out[page["label"]] = {g.lower() for g in _texts_on(gw, port, page)}
        except Exception:  # reported for every text of the page; the write itself is over
            out[page["label"]] = None
    return out


def apply(run, gw, port) -> dict:
    """Write the preview claimed by run. Every text is answered for on its own; nothing is sent twice."""
    p, before = build_plan(gw, port, *run.inputs)
    run.consume(p, writes=len(p["plan"]))
    failed, wrote = [], []
    for part in ac.chunks(p["plan"], WRITE_BATCH):
        items = [ac.eid(r["guid"]) | {"details": {"typeSpecificDetails":
                 ({"text": r["new_text"]} if "new_text" in r else {}) |
                 ({"position": r["new_position"]} if "new_position" in r else {})}} for r in part]
        run.sending(len(part))
        answers = gw.tapir(port, "SetDetailsOfElements", {"elementsWithDetails": items}).get("executionResults") or []
        if len(answers) != len(part):
            raise ac.ArchicadDataError("SetDetailsOfElements results not aligned with the input; check the pages.")
        for r, answer in zip(part, answers):
            done = isinstance(answer, dict) and answer.get("success") is True
            run.answered(r["guid"] if done else None)
            wrote.append(outcome(answer, done))
            if not done:
                failed.append({"page": r["page"], "guid": r["guid"], "old_text": r["old_text"],
                               "error": ac.error_text(answer) or "Archicad did not confirm the change"})
    touched = {r["page"] for r in p["plan"]}
    there = _still_there(gw, port, [page for page in p["pages"] if page["label"] in touched])
    mismatched = []
    for r, row in zip(p["plan"], _read_texts(gw, port, [r["guid"] for r in p["plan"]])):
        got = row.get("details") if "error" not in row and not row.get("fromOtherDatabase") else None
        on_page = there[r["page"]]
        if got is None or on_page is None:
            fields, why = ["unreadable"], "the text or its page could not be read after the write"
        elif r["guid"].lower() not in on_page:
            fields, why = ["page"], "the text is no longer on its page"
        elif not (fields := _read_back_differences(before[r["guid"]], r, got)):
            continue
        elif not _differences(before[r["guid"]], got):
            why = "the text is unchanged, whatever Archicad answered"
        else:
            why = "the text does not read back as planned"
        got = got or {}
        mismatched.append({"page": r["page"], "guid": r["guid"], "fields": fields, "reason": why,
                           "read_back": {"text": got.get("text"), "position": got.get("position")}})
    bad = {x["guid"] for x in failed + mismatched}
    planned, wrong = Counter(r["page"] for r in p["plan"]), Counter(r["page"] for r in p["plan"] if r["guid"] in bad)
    unknown = p["summary"]["unreadable_match_unknown"]
    return with_preview_result({
        "attempted": len(p["plan"]), "changed_as_planned": len(p["plan"]) - len(bad), "write_failed": failed,
        "read_back_ok": len(p["plan"]) - len(mismatched), "read_back_mismatch": mismatched,
        "pages": [{k: page[k] for k in ("kind", "number", "name", "label", "not_changed", "unreadable_match_unknown")} |
                  {"attempted": planned[page["label"]], "failed": wrong[page["label"]]} for page in p["pages"]],
        "not_changed": p["summary"]["not_changed"], "unreadable_match_unknown": unknown,
        "skipped": p["skipped"], "success": not failed and not mismatched,
        "note": _undo_note(wrote) + (" The texts in skipped were not changed: the user has to change them by hand in Archicad."
                                     if any(not item.get("match_unknown") for item in p["skipped"]) else "") +
        (" " + _unknown_match_note(unknown) if unknown else "")})
