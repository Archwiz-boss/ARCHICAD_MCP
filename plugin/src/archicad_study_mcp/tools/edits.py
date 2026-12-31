"""Batch edits with preview (batch 2d): zone heights and texts.
Methods: domain/zone-height-batch-archicad.md and domain/text-batch-edit-archicad.md.

ModifyZones and ModifyTexts have no dryRun, so the preview is computed from a read of the model and bound to a
plan_token; apply recomputes the plan, refuses if it changed, checks every per-element result and reads back."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.undo import outcome, undo_note
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, apply_preview, issue_preview, project_identity, with_preview_result,
)

WRITE_BATCH = 100
TOL = 1e-6


def plan_token(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _editable(gw, port, etype: str, any_window: bool = False) -> set[str]:
    return set(ac.elements_by_type(gw, port, etype, ["IsEditable"], any_window))


def _results(res: dict, n: int, command: str) -> list[dict]:
    out = res.get("executionResults", [])
    if len(out) != n:
        raise ac.ArchicadDataError(f"{command} results not aligned with the input; check the model before retrying.")
    return out


# ---------------------------------------------------------------- zone heights

def _validate_rules(rules: list[dict]) -> list[dict]:
    clean = []
    for r in rules or []:
        kws = [k for k in (r.get("keywords") or []) if str(k).strip()]
        h = r.get("height_m")
        if not kws or not isinstance(h, (int, float)) or h <= 0:
            raise ac.ArchicadDataError("Each rule needs non-empty 'keywords' and a positive 'height_m'.")
        clean.append({"keywords": kws, "height_m": float(h)})
    return clean


def build_zone_height_plan(gw: ArchicadGateway, port: int, story: str | int, rules: list[dict],
                           default_height_m: float | None = None) -> dict:
    rules = _validate_rules(rules)
    if not rules and default_height_m is None:
        raise ac.ArchicadDataError("Give at least one rule or a default_height_m.")
    if default_height_m is not None and default_height_m <= 0:
        raise ac.ArchicadDataError("default_height_m must be positive.")
    st = resolve_story(gw, port, story)
    idx = st["index"]
    editable = _editable(gw, port, "Zone")
    guids = ac.elements_by_type(gw, port, "Zone")
    plan, skipped, unchanged = [], [], 0
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["floorIndex", "details", "hotlinkId"])):
        if "error" in row or row.get("floorIndex") is None or int(row["floorIndex"]) != idx:
            continue
        d = row.get("details") or {}
        label = f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip()
        rule = next((r for r in rules if keyword_hit(label, r["keywords"])), None)
        new = rule["height_m"] if rule else default_height_m
        if new is None:
            continue
        item = {"guid": gid, "zone": label, "old_height_m": d.get("height"), "new_height_m": new,
                "rule": ", ".join(rule["keywords"]) if rule else "default"}
        if row.get("hotlinkId"):
            skipped.append(item | {"reason": "hotlinked"})
        elif gid not in editable:
            skipped.append(item | {"reason": "not editable (locked layer, Teamwork reservation, ...)"})
        elif isinstance(d.get("height"), (int, float)) and abs(d["height"] - new) < TOL and not d.get("relativeTopStory"):
            unchanged += 1
        else:
            if d.get("relativeTopStory"):
                item["warning"] = "top is linked to a story above; it becomes an explicit height"
            plan.append(item)
    ac.explain_not_editable(gw, port, "Zone", skipped)
    token = plan_token(port, idx, [(p["guid"], p["old_height_m"], p["new_height_m"]) for p in plan])
    return {"story": {"index": idx, "name": st.get("name")}, "plan": plan, "skipped": skipped,
            "unchanged": unchanged, "plan_token": token}


def preview_zone_heights_impl(gw, port, story, rules, default_height_m=None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, rules, default_height_m)
    p = build_zone_height_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "zone_heights", inputs, p)
    return p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model (ModifyZones has no dryRun); nothing changed. Show the "
                         "plan to the user and ask them to confirm it.") + SINGLE_USE_NOTE}


def apply_zone_heights_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "zone_heights") as run:
        p = build_zone_height_plan(gw, port, *run.inputs)
        run.consume(p, writes=len(p["plan"]))
        failed, wrote = [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            run.sending(len(part))
            res = gw.tapir(port, "ModifyZones", {"zonesWithDetails": [
                {"elementId": {"guid": r["guid"]}, "height": r["new_height_m"]} for r in part]})
            for r, x in zip(part, _results(res, len(part), "ModifyZones")):
                run.answered(r["guid"] if x.get("success") else None)
                wrote.append(outcome(x, x.get("success")))
                if not x.get("success"):
                    failed.append({"guid": r["guid"], "zone": r["zone"], "error": ac.error_text(x)})
        ids = [r["guid"] for r in p["plan"]]
        mismatched = []
        for r, row in zip(p["plan"], ac.details_of(gw, port, ids, ["details"])):
            got = (row.get("details") or {}).get("height") if "error" not in row else None
            if not isinstance(got, (int, float)) or abs(got - r["new_height_m"]) > TOL:
                mismatched.append({"guid": r["guid"], "zone": r["zone"], "expected": r["new_height_m"], "read_back": got})
        return with_preview_result({
            "story": p["story"], "attempted": len(ids), "write_failed": failed,
            "read_back_ok": len(ids) - len(mismatched), "read_back_mismatch": mismatched,
            "skipped": p["skipped"], "success": not failed and not mismatched,
            "note": undo_note(wrote, WRITE_BATCH, "zones")})


# ---------------------------------------------------------------- texts

def build_text_plan(gw: ArchicadGateway, port: int, search: str, replace: str | None = None,
                    move_dx_m: float = 0.0, move_dy_m: float = 0.0, story: str | int | None = None,
                    case_sensitive: bool = False, paragraphs: list | None = None,
                    unreadable_memos: list | None = None) -> dict:
    """Collect paragraph counts and unreadable memo GUIDs for reporting outside the write plan."""
    if not search:
        raise ac.ArchicadDataError("Give the text to search for.")
    if replace is None and not move_dx_m and not move_dy_m:
        raise ac.ArchicadDataError("Nothing to change: give replace and/or a move.")
    st = resolve_story(gw, port, story) if story is not None else None
    idx = st["index"] if st else None
    # Archicad lists the texts of the window in front. Only the floor plan and the 3D window stand for the model;
    # both calls below refuse any other window, so texts of a layout or worksheet are never in the plan.
    window = ac.current_window(gw, port)
    scope = f"model texts on story {st.get('name')} (index {idx})" if st else "model texts on every story of the project"
    editable = _editable(gw, port, "Text")
    guids = ac.elements_by_type(gw, port, "Text")
    needle = search if case_sensitive else search.lower()
    plan, skipped = [], []
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["floorIndex", "details", "hotlinkId"])):
        if "error" in row:
            skipped.append({"guid": gid, "reason": f"details unreadable: {ac.error_text(row)}"})
            continue
        if idx is not None and row.get("floorIndex") is None:
            skipped.append({"guid": gid, "reason": "story unreadable"})
            continue
        if idx is not None and int(row["floorIndex"]) != idx:
            continue
        d = row.get("details") or {}
        text = d.get("text")
        if text is None:
            skipped.append({"guid": gid, "reason": "text unreadable"})
            continue
        # Report Tapir's explicit memo-failure shape. Model reads may also omit paragraph metadata.
        count = d.get("paragraphCount")
        if (unreadable_memos is not None and text == "" and type(count) in (int, float) and count == 0
                and "rawText" not in d and "runs" not in d):
            unreadable_memos.append(gid)
        if needle not in (text if case_sensitive else text.lower()):
            continue
        item = {"guid": gid, "old_text": text, "old_position": d.get("position")}
        if replace is not None:
            if d.get("rawText") is not None and d["rawText"] != text:
                skipped.append(item | {"reason": "contains autotext; content is not rewritten"})
                continue
            if case_sensitive:
                item["new_text"] = text.replace(search, replace)
            else:
                item["new_text"] = re.sub(re.escape(search), lambda _: replace, text, flags=re.IGNORECASE)
        if move_dx_m or move_dy_m:
            pos = d.get("position") or {}
            if not isinstance(pos.get("x"), (int, float)):
                skipped.append(item | {"reason": "position unreadable"})
                continue
            item["new_position"] = {"x": pos["x"] + move_dx_m, "y": pos["y"] + move_dy_m}
        if row.get("hotlinkId"):
            skipped.append(item | {"reason": "hotlinked"})
        elif gid not in editable:
            skipped.append(item | {"reason": "not editable (locked layer, Teamwork reservation, ...)"})
        else:
            plan.append(item)
            if paragraphs is not None and replace is not None:
                paragraphs.append(d.get("paragraphCount"))
    ac.explain_not_editable(gw, port, "Text", skipped)
    token = plan_token(port, search, replace, move_dx_m, move_dy_m, idx, case_sensitive,
                       [(p["guid"], p["old_text"], p.get("old_position")) for p in plan])
    return {"story": {"index": idx, "name": st.get("name")} if st else None, "window": window, "scope": scope, "plan": plan,
            "skipped": skipped,
            "plan_token": token}


def _format_loss_note(paragraphs: list) -> str:
    """What ModifyTexts does to the formatting when it is given a new content. Source: Tapir 3.2.0,
    ElementCreationCommands.cpp, ModifyTextsCommand::Execute, ApplyTextContent and BuildTextParagraphs. With a position
    alone it passes no content, so it changes the position only."""
    several = sum(type(n) in (int, float) and n > 1 for n in paragraphs)
    unknown = sum(type(n) not in (int, float) for n in paragraphs)
    return (" Replacing the content also changes formatting: paragraph indents and tab stops are cleared, every paragraph "
            "gets the alignment and line spacing of the whole text, and formatting of single words (pen, font, bold, "
            "size and so on) becomes that of the whole text. Tapir does not report indents and tab stops, so it is not "
            f"known which texts have them. {several} of the {len(paragraphs)} texts to change have several paragraphs" +
            (f"; the number of paragraphs of {unknown} could not be read" if unknown else "") + ". A text that is only "
            "moved keeps its formatting. This is judged from the source code of Tapir 3.2.0 and not yet checked on a "
            "live Archicad. Tell the user before they confirm.")


def _report_unreadable_model_memos(result: dict, guids: list[str]) -> dict:
    if not guids:
        return result
    return result | {
        "unreadable_match_unknown": len(guids),
        "skipped": result["skipped"] + [{"guid": guid, "reason": "text unreadable", "match_unknown": True} for guid in guids],
        "note": result["note"] + (f" The content of {len(guids)} model texts could not be read, so it is not known whether "
                                  "they contain the search text. The user has to look at them in Archicad."),
    }


def _preview_page_texts(gw, port, search, replace, move_dx_m, move_dy_m, story, case_sensitive, layouts,
                        worksheets) -> dict:
    from archicad_study_mcp.tools import page_texts  # it needs sheets, which imports this module

    if story is not None:
        raise ac.ArchicadDataError("Give either story, for texts in the model, or layouts and worksheets, not both: they are "
                                   "different texts.")
    project = project_identity(gw, port)
    inputs = (search, replace, move_dx_m, move_dy_m, case_sensitive, layouts, worksheets)
    p, _ = page_texts.build_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "text_edits", inputs, p)
    out = page_texts.preview_answer(p, replace is not None, bool(move_dx_m or move_dy_m))
    return out | {"plan_token": token, "note": out["note"] + SINGLE_USE_NOTE}


def preview_text_edits_impl(gw, port, search, replace=None, move_dx_m=0.0, move_dy_m=0.0, story=None,
                            case_sensitive=False, layouts=None, worksheets=None) -> dict:
    if layouts is not None or worksheets is not None:
        return _preview_page_texts(gw, port, search, replace, move_dx_m, move_dy_m, story, case_sensitive, layouts,
                                   worksheets)
    project = project_identity(gw, port)
    inputs = (search, replace, move_dx_m, move_dy_m, story, case_sensitive)
    paragraphs, unreadable_memos = [], []
    p = build_text_plan(gw, port, *inputs, paragraphs=paragraphs, unreadable_memos=unreadable_memos)
    token = issue_preview(gw, port, project, "text_edits", inputs, p)
    return _report_unreadable_model_memos(p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model (ModifyTexts has no dryRun); nothing changed. Covers "
                         f"{p['scope']}, read with the {p['window']} window in front; not layouts, worksheets, other "
                         "windows or labels. Tell the user this scope and confirm with them before applying.")
                + (_format_loss_note(paragraphs) if replace is not None else "") + SINGLE_USE_NOTE}, unreadable_memos)


def apply_text_edits_impl(gw, port, plan_token_: str) -> dict:
    from archicad_study_mcp.tools import page_texts  # it needs sheets, which imports this module

    with apply_preview(gw, port, plan_token_, "text_edits") as run:
        if "pages" in run.previewed():
            return page_texts.apply(run, gw, port)
        unreadable_memos = []
        p = build_text_plan(gw, port, *run.inputs, unreadable_memos=unreadable_memos)
        run.consume(p, writes=len(p["plan"]))
        failed, wrote = [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            items = []
            for r in part:
                it = {"elementId": {"guid": r["guid"]}}
                if "new_text" in r:
                    it["text"] = r["new_text"]
                if "new_position" in r:
                    it["position"] = r["new_position"]
                items.append(it)
            run.sending(len(part))
            res = gw.tapir(port, "ModifyTexts", {"textsWithDetails": items})
            for r, x in zip(part, _results(res, len(part), "ModifyTexts")):
                run.answered(r["guid"] if x.get("success") else None)
                wrote.append(outcome(x, x.get("success")))
                if not x.get("success"):
                    failed.append({"guid": r["guid"], "error": ac.error_text(x)})
        ids = [r["guid"] for r in p["plan"]]
        mismatched = []
        for r, row in zip(p["plan"], ac.details_of(gw, port, ids, ["details"])):
            d = (row.get("details") or {}) if "error" not in row else {}
            bad = []
            if "new_text" in r and d.get("text") != r["new_text"]:
                bad.append("text")
            if "new_position" in r:
                pos = d.get("position") or {}
                if not all(isinstance(pos.get(k), (int, float)) and abs(pos[k] - r["new_position"][k]) <= TOL for k in "xy"):
                    bad.append("position")
            if bad:
                mismatched.append({"guid": r["guid"], "fields": bad, "read_back": {"text": d.get("text"),
                                                                                  "position": d.get("position")}})
        return with_preview_result(_report_unreadable_model_memos({
            "attempted": len(ids), "write_failed": failed, "read_back_ok": len(ids) - len(mismatched),
            "read_back_mismatch": mismatched, "skipped": p["skipped"], "success": not failed and not mismatched,
            "note": undo_note(wrote, WRITE_BATCH, "texts")}, unreadable_memos))


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_zone_heights(port: int, story: str, rules: list[dict], default_height_m: float | None = None) -> dict:
        """Preview setting zone heights on one story. rules: [{"keywords": ["樓梯"], "height_m": 3.2}, ...]; the
        first rule whose keyword matches the zone number/name wins; default_height_m applies to the rest if given.
        Nothing changes. Lists skipped (hotlinked, not editable) zones and returns a plan_token."""
        return preview_zone_heights_impl(gateway_provider(), port, story, rules, default_height_m)

    def apply_zone_heights(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_zone_heights using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Refuses if the model changed; checks every per-element
        result and reads the heights back."""
        return apply_zone_heights_impl(gateway_provider(), port, plan_token)

    def preview_text_edits(port: int, search: str, replace: str | None = None, move_dx_m: float = 0.0,
                           move_dy_m: float = 0.0, story: str | None = None, case_sensitive: bool = False,
                           layouts: list[str] | None = None, worksheets: list[str] | None = None) -> dict:
        """Preview replacing text and/or moving Text elements whose content contains search, on one story or, without
        story, on every story of the project. Texts on layouts, worksheets and other windows are not covered; the
        floor plan or the 3D window has to be in front. Nothing changes. Texts with autotext are not rewritten; texts
        that cannot be read are listed in skipped. Replacing content clears paragraph indents and tab stops and gives
        every paragraph and word the formatting of the whole text; note says so and has to be passed on to the user. A
        move alone keeps the formatting. Returns the scope and a plan_token.

        To edit texts on layouts or worksheets instead, name every page in layouts and/or worksheets, by number, name,
        'number name' or GUID. Only when the user asked for those pages; never guess or add pages. Then no model text is
        covered, story cannot be given, any window can be in front and none is switched, and Tapir 3.2.0 or later is
        needed. Moves on layouts are in paper metres (0.001 = 1 mm on the sheet). Master layouts are refused. A text whose
        formatting would be lost by replacing (several paragraphs, word wrap, mixed formatting, changed character width
        or spacing) is left out. Pass every line of read_first on to the user before asking them to confirm."""
        return preview_text_edits_impl(gateway_provider(), port, search, replace, move_dx_m, move_dy_m, story,
                                       case_sensitive, layouts, worksheets)

    def apply_text_edits(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_text_edits using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Refuses if the model changed; checks every per-element
        result and reads text and position back. On layouts and worksheets it also refuses if the formatting or the
        page changed, and reads the formatting back. Never apply again to finish texts that failed."""
        return apply_text_edits_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (preview_zone_heights, "Preview Zone Heights"),
        (apply_zone_heights, "Apply Zone Heights"),
        (preview_text_edits, "Preview Text Edits"),
        (apply_text_edits, "Apply Text Edits"),
    ])
