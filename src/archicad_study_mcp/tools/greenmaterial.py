"""Green material data in Archicad properties (batch 3d). Methods: domain/green-material-properties-archicad.md.

The schema mirrors BIM_MCP_study GM_parameter-schema v5 (64 fields) as custom Archicad properties. Archicad has no
element types, so values live on elements. An expired licence is never written without explicit approval."""

from __future__ import annotations

import datetime as dt
import json
import re
from collections import defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.batch import _typed_values
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.edits import plan_token
from archicad_study_mcp.tools.undo import outcome, undo_note

PREFIX = "GreenMaterial_"
GLOBAL_FIELDS = {"Certified": "Boolean", "RecycledRatio": "Number", "AcousticNRC": "Number"}
BASIC = ["Name", "CertNo", "Category", "SubCategory", "Applicant", "ValidUntil"]
FULL = BASIC + ["TVOC", "Formaldehyde", "CNSSpec", "TestItems", "QualifiedItems"]
NUMERIC = {"TVOC", "Formaldehyde"}
SHOWN_CHANGES = 10
SHOWN_CLEARS = 60
NUMBER_TYPES, OTHER_TYPES = {"Integer", "Real"}, {"String", "Boolean", "Guid"}  # propertyValueType of Tapir
SLOTS = {f"Mat{i}": (BASIC if i == 3 else FULL) for i in range(1, 7)}
SUMMARY_FIELDS = ["Name", "CertNo", "Category", "ValidUntil"]
SHOWN_ELEMENTS = 50


def schema_names() -> list[str]:
    names = [PREFIX + k for k in GLOBAL_FIELDS]
    for slot, fields in SLOTS.items():
        names += [f"{PREFIX}{slot}_{f}" for f in fields]
    return names


DATE_NORMALIZATION = str.maketrans("０１２３４５６７８９～〜／．－", "0123456789~~/.-")
DATE_WITH_SLASH_OR_DOT = r"[0-9]{3,4}[/.][0-9]{1,2}[/.][0-9]{1,2}"


def _parse_date(text: str) -> dt.date | None:
    chinese = re.fullmatch(r"(民國\s*)?([0-9]{3,4})年\s*([0-9]{1,2})月\s*([0-9]{1,2})日", text)
    separated = re.fullmatch(r"([0-9]{3,4})([/.-])([0-9]{1,2})\2([0-9]{1,2})", text)
    compact = re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})", text)
    if chinese:
        roc, year, month, day = chinese.groups()
        if roc and len(year) != 3:
            return None
    elif separated:
        year, _, month, day = separated.groups()
    elif compact:
        year, month, day = compact.groups()
    else:
        return None
    try:
        y = int(year)
        if len(year) == 3 and y > 0:
            y += 1911
        elif len(year) != 4 or y < 1000:
            return None
        return dt.date(y, int(month), int(day))
    except ValueError:
        return None


def _parse_validity_text(text: str | None) -> dt.date | None:
    if not text:
        return None
    normalized = str(text).translate(DATE_NORMALIZATION).strip()
    if normalized.startswith("至"):
        return _parse_date(normalized[1:].strip())
    dash_range = re.fullmatch(rf"({DATE_WITH_SLASH_OR_DOT})\s*-\s*({DATE_WITH_SLASH_OR_DOT})", normalized)
    parts = dash_range.groups() if dash_range else normalized.split("~")
    if len(parts) == 1:
        return _parse_date(parts[0])
    if len(parts) == 2:
        start, end = (_parse_date(part.strip()) for part in parts)
        if start and end and start <= end:
            return end
    return None


def parse_valid_until(text: str | None, as_of: dt.date | None = None) -> dt.date | None:
    """Read the end date, rejecting dates more than 20 calendar years after the judging date."""
    end = _parse_validity_text(text)
    as_of = as_of or dt.date.today()
    if end and (end.year, end.month, end.day) <= (as_of.year + 20, as_of.month, as_of.day):
        return end
    return None


def _flag(value) -> bool | None:
    """Archicad returns booleans as the text True/False; anything else is unknown."""
    return {"true": True, "false": False, "1": True, "0": False}.get(str(value).strip().lower())


def _custom_props(gw, port) -> dict[str, dict]:
    out = {}
    for p in ac.all_properties(gw, port):
        name = p.get("propertyName") or ""
        if name.startswith(PREFIX) and p.get("propertyType") != "StaticBuiltIn":
            out.setdefault(name, p)
    return out


def check_green_material_schema_impl(gw: ArchicadGateway, port: int) -> dict:
    have = _custom_props(gw, port)
    want = schema_names()
    missing = [n for n in want if n not in have]
    groups = sorted({have[n].get("propertyGroupName") for n in want if n in have})
    not_editable = [n for n in want if n in have and have[n].get("propertyIsEditable") is False]
    return {"expected": len(want), "present": len(want) - len(missing), "missing": missing, "groups": groups,
            "not_editable": not_editable, "complete": not missing,
            "note": "Create missing properties in Archicad's Property Manager (or import a property XML), available "
                    "for the classifications of the elements that will carry green material data."}


def _definitions_or_fail(gw, port, names: list[str]) -> dict[str, dict]:
    have = _custom_props(gw, port)
    missing = [n for n in names if n not in have]
    if missing:
        raise ac.ArchicadDataError(f"Green material properties missing: {missing[:8]}{'...' if len(missing) > 8 else ''}."
                                   " Run check_green_material_schema.")
    return {n: have[n] for n in names}


def _props_or_fail(gw, port, names: list[str]) -> dict[str, str]:
    return {n: d["propertyId"]["guid"] for n, d in _definitions_or_fail(gw, port, names).items()}


NO_NUMBER = r"\((?:no|unreadable) number\) .*"
MERGED = {"name": "Name", "category": "Category", "valid_until": "ValidUntil"}


def _merge_certificate(uses: list[dict], as_of: dt.date) -> dict:
    """One certificate from all the slots that carry it. Every field takes the value that could be read; an empty field
    is no contradiction. Different values are listed in conflicts and none is chosen. Dates are compared as dates."""
    out, conflicts, unread = {}, {}, []
    for key, f in MERGED.items():
        found: dict = {}
        for u in uses:
            if u[f]:
                found.setdefault((parse_valid_until(u[f], as_of) if f == "ValidUntil" else None) or u[f], u[f])
        out[key] = next(iter(found.values())) if len(found) == 1 else None
        if len(found) > 1:
            conflicts[key] = list(found.values())
        elif not found and any(f in u["bad"] for u in uses):
            unread.append(key)
    states = {u["licence"] for u in uses if u["ValidUntil"]} or \
        {"unreadable" if "valid_until" in unread else "unparsed"}
    return out | {"licence": states.pop() if len(states) == 1 else "conflicting", "elements": len({u["guid"].lower() for u in uses})} \
        | ({"conflicts": conflicts} if conflicts else {}) | ({"unreadable_fields": unread} if unread else {})


def get_green_material_info_impl(gw: ArchicadGateway, port: int, element_guids: list[str] | None = None,
                                 element_type: str | None = None, as_of: str | None = None) -> dict:
    if not element_guids and not element_type:
        raise ac.ArchicadDataError("Give element_guids or element_type.")
    guids = element_guids or ac.elements_by_type(gw, port, element_type)
    names = [PREFIX + "Certified"] + [f"{PREFIX}{s}_{f}" for s in SLOTS for f in SUMMARY_FIELDS]
    pid = _props_or_fail(gw, port, names)
    today = dt.date.fromisoformat(as_of) if as_of else dt.date.today()
    vals = ac.property_values(gw, port, guids, [pid[n] for n in names], True, availability=True) if guids else []
    uses: dict[str, list[dict]] = defaultdict(list)  # certificate -> the slots that carry it
    rows, without, unknown, partly, unavailable = [], 0, 0, 0, 0
    for gid, cells in zip(guids, vals):
        cell = dict(zip(names, cells))
        if all(c.get("not_available") for c in cells):
            unavailable += 1
            continue
        absent = [n for n, c in cell.items() if c.get("not_available")]
        bad = [n for n, c in cell.items() if "error" in c and n not in absent]
        slots = []
        for s in SLOTS:
            v = {f: cell[f"{PREFIX}{s}_{f}"].get("value") for f in SUMMARY_FIELDS}
            if not v["CertNo"] and not v["Name"]:
                continue
            end = parse_valid_until(v["ValidUntil"], today)
            state = "unreadable" if f"{PREFIX}{s}_ValidUntil" in bad else "unparsed" if end is None else \
                ("expired" if end < today else "valid")
            slots.append({"slot": s, **v, "licence": state})
            no_number = "unreadable number" if f"{PREFIX}{s}_CertNo" in bad else "no number"
            label = ac.typed_label(v["CertNo"], NO_NUMBER) if v["CertNo"] else f"({no_number}) {v['Name']}"
            uses[label].append(v | {"guid": gid, "licence": state, "bad": {f for f in v if f"{PREFIX}{s}_{f}" in bad}})
        if not slots:
            if any(n.endswith(("_CertNo", "_Name")) for n in bad):
                unknown += 1
            else:
                without += 1
        partly += bool(bad)
        rows.append({"guid": gid, "certified": _flag(cell[PREFIX + "Certified"].get("value")), "slots": slots}
                    | ({"unreadable_fields": bad} if bad else {})
                    | ({"not_available_fields": absent} if absent else {}))
    certs = {k: _merge_certificate(u, today) for k, u in uses.items()}
    differ = [f"{k} ({', '.join(c['conflicts'])})" for k, c in sorted(certs.items()) if "conflicts" in c]
    return {"as_of": today.isoformat(), "elements_checked": len(guids), "with_data": len(rows) - without - unknown,
            "without_data": without, "data_unknown": unknown, "partly_unreadable": partly,
            "properties_unavailable": unavailable,
            "warnings": ([f"Some green material properties could not be read on {partly} elements; see unreadable_fields. "
                         "A field listed there is not an empty field. Elements in data_unknown may carry data."]
                        if partly else []) + (
                        [f"{len(differ)} certificates have different values on different elements or slots: "
                         f"{'; '.join(differ[:20])}{'...' if len(differ) > 20 else ''}. None was chosen; see conflicts "
                         "and ask the user which one is right."] if differ else []),
            "certificates": [{"cert_no": k, **v} for k, v in sorted(certs.items())],
            "expired": sorted(k for k, v in certs.items() if v["licence"] == "expired"),
            "unparsed_validity": sorted(k for k, v in certs.items() if v["licence"] == "unparsed"),
            "unreadable_validity": sorted(k for k, v in certs.items() if v["licence"] == "unreadable"),
            "conflicting_validity": sorted(k for k, v in certs.items() if v["licence"] == "conflicting"),
            "elements": rows[:300],
            "note": "Validity is judged on ValidUntil (a period 'a ~ b' uses its end; ROC years accepted). Dates more "
                    "than 20 years after as_of are unparsed to catch typos. An unparsed "
                    "date is reported, not treated as expired. A certificate takes each field from the elements it could "
                    "be read on, and its elements counts each element once. not_available_fields are properties that do not exist for that element."
                    + ac.LABEL_NOTE.replace("(empty)", "(no number)")}


def _items(guids, pid, certified, recycled_ratio, acoustic_nrc, slots) -> tuple[list[tuple], list[dict]]:
    vals: dict[str, object] = {}
    if certified is not None:
        vals[PREFIX + "Certified"] = bool(certified)
    if recycled_ratio is not None:
        vals[PREFIX + "RecycledRatio"] = float(recycled_ratio)
    if acoustic_nrc is not None:
        vals[PREFIX + "AcousticNRC"] = float(acoustic_nrc)
    for slot, data in (slots or {}).items():
        key = slot.capitalize() if slot.lower().startswith("mat") else slot
        if key not in SLOTS:
            raise PreviewInputError(f"Unknown slot {slot!r}; use Mat1..Mat6.")
        for f, v in data.items():
            if f not in SLOTS[key]:
                raise PreviewInputError(f"Field {f!r} is not in slot {key} ({SLOTS[key]}).")
            if v is not None:
                vals[f"{PREFIX}{key}_{f}"] = float(v) if f in NUMERIC else str(v)
    if not vals:
        raise PreviewInputError("Nothing to write.")
    return [(g, pid[n], v) for g in guids for n, v in vals.items()], [{"property": n, "value": v} for n, v in vals.items()]


def _blank(value) -> bool:
    return value is None or not str(value).strip()


def _same_number(a, b) -> bool:
    return (_blank(a) and _blank(b)) or str(a).strip() == str(b).strip()


CERT_WIDTH = {code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)}


def _similar_cert_no(value) -> str:
    return "".join(str(value).translate(CERT_WIDTH).lower().split())


def _licence_slots(slots: dict | None) -> dict[str, dict]:
    """The slots that get licence data, with what is written to them. Emptying number and name writes no licence."""
    merged: dict[str, dict] = {}
    for slot, data in (slots or {}).items():  # "mat1" and "Mat1" are one slot, as in _items
        merged.setdefault(slot.capitalize(), {}).update({f: v for f, v in data.items() if v is not None})
    return {slot: data for slot, data in merged.items()
            if data and not ({"CertNo", "Name"} <= data.keys() and all(map(_blank, data.values())))}


def _judge_validity(gw, port, guids: list[str], licences: dict[str, dict], today: dt.date,
                    cleared: dict[tuple[str, str], dict]) -> dict:
    """Validity of the licence each slot carries after the write: by the date that is written, or else by the date the
    element holds. An expired date on the element always counts. Otherwise unknown_validity lists the licences that have
    no date after the write (none on either side, or the write empties it) and those whose date was entered for another
    certificate number. validity_read holds every value that was used."""
    expired, unknown, read = [], [], {}
    unparsed_groups: dict[tuple, list[str]] = defaultdict(list)

    def add_unparsed(guid, slot, number, text, source):
        cert = str(number).strip() if not _blank(number) else None
        unparsed_groups[slot, cert, text, source].append(guid)

    asking = []
    input_unparsed = {}
    for slot, data in licences.items():
        if _blank(data.get("ValidUntil")):
            asking.append(slot)
            continue
        end = parse_valid_until(data["ValidUntil"], today)
        entry = {"slot": slot, "cert_no": data.get("CertNo"), "valid_until": data["ValidUntil"]}
        if end is None:
            input_unparsed[slot] = str(data["ValidUntil"])
        elif end < today:
            expired.append(entry)
    names = [f"{PREFIX}{slot}_{f}" for slot in asking for f in ("ValidUntil", "CertNo")]
    names.extend(f"{PREFIX}{slot}_CertNo" for slot in input_unparsed if "CertNo" not in licences[slot])
    if names and guids:
        have = _custom_props(gw, port)
        there = [n for n in names if n in have]
        rows = ac.property_values(gw, port, guids, [have[n]["propertyId"]["guid"] for n in there], availability=True) \
            if there else [[] for _ in guids]
        for guid, row in zip(guids, rows):
            cells = dict(zip(there, row))
            for n in names:
                cell = cells.get(n) or {"not_available": True}
                if cell.get("not_available"):
                    cell = {"not_available": True}  # no value to miss, unlike a failed read
                elif "error" not in cell and cell.get("value") is None and not cell.get("undefined"):
                    cell = {"error": "Archicad gave neither a value nor an error"}
                read[guid, n] = cell
    for slot, text in input_unparsed.items():
        data = licences[slot]
        for guid in guids:
            held = read.get((guid, f"{PREFIX}{slot}_CertNo"), {})
            number = data.get("CertNo", held.get("value"))
            add_unparsed(guid, slot, number, text, "input")
    groups: dict[tuple, tuple[list, dict, list[str]]] = {}  # one entry for the elements that have the same data
    for slot in asking:
        data = licences[slot]
        for guid in guids:
            cell, held = (read[guid, f"{PREFIX}{slot}_{f}"] for f in ("ValidUntil", "CertNo"))
            if "error" in cell:
                continue  # reported as unreadable; no token is issued
            text, old_number = cell.get("value"), held.get("value")
            end = parse_valid_until(text, today)
            number = (data["CertNo"] or None) if "CertNo" in data else old_number
            why = {"valid_until": text, "source": "element"}
            replaces_number = not _blank(old_number) and not _blank(number) and not _same_number(number, old_number)
            erases_replaced_date = replaces_number and "ValidUntil" in data and not _blank(text)
            if (guid, f"{PREFIX}{slot}_ValidUntil") in cleared or erases_replaced_date:
                found, why = unknown, {"reason": "erased", "element_valid_until": text}
            elif _blank(text):
                found, why = unknown, {"reason": "not_available" if cell.get("not_available") else "empty"}
            elif end and end < today:
                found = expired
            elif "ValidUntil" in data:  # blank, and written over the date
                found, why = unknown, {"reason": "erased", "element_valid_until": text}
            elif end is None:
                add_unparsed(guid, slot, number, text, "element")
                continue
            elif "CertNo" in data and "error" not in held and not _same_number(number, old_number):
                found, why = unknown, {"reason": "other_certificate", "element_valid_until": text,
                                       "element_cert_no": old_number}
            else:
                continue
            entry = {"slot": slot, "cert_no": number} | why
            groups.setdefault((id(found), *entry.items()), (found, entry, []))[2].append(guid)
    for found, entry, on in groups.values():
        found.append(entry | {"elements": len(on), "guids": on[:SHOWN_ELEMENTS]})
    unparsed, unparsed_targets = [], {}
    for key, guids in unparsed_groups.items():
        slot, cert, text, source = key
        approval = plan_token("gm-unparsed", key, sorted(guids), today.isoformat())
        unparsed_targets[approval] = guids
        unparsed.append({"slot": slot, "cert_no": cert, "valid_until": text, "source": source,
                         "approval_id": approval, "elements": len(guids), "guids": guids[:SHOWN_ELEMENTS],
                         "guids_omitted": max(0, len(guids) - SHOWN_ELEMENTS)})
    return {"expired_licences": expired, "unparsed_validity": unparsed, "unparsed_targets": unparsed_targets,
            "unknown_validity": unknown,
            "validity_read": read}


def build_gm_plan(gw, port, element_guids, certified=None, recycled_ratio=None, acoustic_nrc=None, slots=None,
                  as_of=None) -> dict:
    if not element_guids:
        raise PreviewInputError("Give the element GUIDs to write to (find them with find_elements).")
    today = dt.date.today()
    if as_of:
        judged = dt.date.fromisoformat(as_of)
        if judged < today:
            raise PreviewInputError(f"as_of {as_of} is before today ({today.isoformat()}). A write judges licences on the "
                                    "day it is made; leave as_of out, then preview again. Nothing was written.")
        today = judged
    names_needed = set()
    _, fields = _items(element_guids, defaultdict(str), certified, recycled_ratio, acoustic_nrc, slots)
    names_needed.update(f["property"] for f in fields)
    definitions = _definitions_or_fail(gw, port, sorted(names_needed))
    pid = {n: d["propertyId"]["guid"] for n, d in definitions.items()}
    items, fields = _items(element_guids, pid, certified, recycled_ratio, acoustic_nrc, slots)
    editable = set()
    for t in {x for x in ac.element_types(gw, port, element_guids) if x}:
        editable |= set(ac.elements_by_type(gw, port, t, ["IsEditable"]))
    skipped = [g for g in element_guids if g not in editable]
    items = [i for i in items if i[0] in editable]
    guids = list(dict.fromkeys(g for g in element_guids if g in editable))
    licences = _licence_slots(slots)
    clear_items, cleared, replacement_read, replacements, similar = _replacement_clears(
        gw, port, guids, licences, definitions, today)
    items.extend(clear_items)
    validity = _judge_validity(gw, port, guids, licences, today, cleared)
    validity["validity_read"].update(replacement_read)
    token = plan_token("gm", sorted(element_guids), fields, today.isoformat(), sorted(items))
    return {"elements": len(element_guids) - len(skipped), "skipped_not_editable": skipped, "fields": fields,
            **validity, "items": items, "plan_token": token,
            "definitions": definitions, "cleared": cleared, "replacements": replacements,
            "similar_certificate_numbers": similar,
            "as_of": today.isoformat()}


def _old_values(gw, port, plan) -> dict[tuple[str, str], dict]:
    """The value each field to write holds now, by element and property name. Archicad rounds the displayed number, so
    fields of a number property carry the exact value too, whatever is going to be written. A field that cannot be read,
    or whose property type is unknown, is {"error": ...}, never a missing value."""
    guids = list(dict.fromkeys(i[0] for i in plan["items"]))
    if not guids:
        return {}
    ids = {p for _, p, _ in plan["items"]}
    definitions = {n: d for n, d in plan["definitions"].items() if d["propertyId"]["guid"] in ids}
    read = _read_old_values(gw, port, guids, definitions, {p for _, p, v in plan["items"] if type(v) is float})
    touched = {(g, p) for g, p, _ in plan["items"]}
    return {(g, n): cell for (g, n), cell in read.items() if (g, definitions[n]["propertyId"]["guid"]) in touched}


def _read_old_values(gw, port, guids, definitions, numeric_ids=()) -> dict:
    if not definitions or not guids:
        return {}
    names = {d["propertyId"]["guid"]: n for n, d in definitions.items()}
    types = {n: d.get("propertyValueType") for n, d in definitions.items()}
    try:
        rows = ac.property_values(gw, port, guids, list(names), availability=True)
        old = {(g, name): cell for g, row in zip(guids, rows) for name, cell in zip(names.values(), row)}
        for (g, name), cell in old.items():
            if "error" in cell:
                continue
            if cell.get("value") is None and not cell.get("undefined"):
                old[g, name] = {"error": "Archicad gave neither a value nor an error"}
            elif types.get(name) not in NUMBER_TYPES | OTHER_TYPES:
                old[g, name] = {"error": f"the type of the property is unknown: {types.get(name)!r}"}
        numbers = {p: n for p, n in names.items() if types[n] in NUMBER_TYPES or p in numeric_ids}
        for part in ac.chunks(guids) if numbers else ():
            for g, row in zip(part, _typed_values(gw, port, part, list(numbers))):
                for name, typed in zip(numbers.values(), row):
                    cell = old[g, name]
                    if "error" in cell or cell.get("undefined"):
                        continue
                    exact = typed.get("propertyValue") or {}
                    if exact.get("status") == "normal" and exact.get("value") is not None:
                        cell["exact"] = exact["value"]
                    else:
                        old[g, name] = {"error": "Archicad did not give the exact number "
                                                 f"({ac.error_text(typed) or exact.get('status')})"}
        return old
    except Exception as error:  # nothing was read, so nothing may count as unchanged
        return {(g, name): {"error": f"{type(error).__name__}: {error}"} for g in guids for name in names.values()}


def _replacement_clears(gw, port, guids, licences, definitions, today):
    """Find omitted fields only for elements replacing a nonblank certificate."""
    writes, cleared, read = [], {}, {}
    replacements: dict[str, set[str]] = defaultdict(set)
    similar: dict[tuple[str, str, str], list] = defaultdict(list)
    replacing = {s: data for s, data in licences.items() if not _blank(data.get("CertNo"))}
    if not guids or not replacing:
        return writes, cleared, read, replacements, []
    have = _custom_props(gw, port)
    numbers = {f"{PREFIX}{s}_CertNo": definitions[f"{PREFIX}{s}_CertNo"] for s in replacing}
    read.update(_read_old_values(gw, port, guids, numbers))
    for slot, data in replacing.items():
        number = f"{PREFIX}{slot}_CertNo"
        changed = [g for g in guids if not _blank(read[g, number].get("value"))
                   and not _same_number(read[g, number]["value"], data["CertNo"])]
        for g in changed:
            replacements[str(read[g, number]["value"]).strip()].add(g)
        omitted = {f"{PREFIX}{slot}_{f}": have[f"{PREFIX}{slot}_{f}"] for f in SLOTS[slot]
                   if f not in data and f"{PREFIX}{slot}_{f}" in have}
        for (g, name), cell in _read_old_values(gw, port, changed, omitted).items():
            if cell.get("not_available"):
                read[g, name] = {"not_available": True}
                continue
            read[g, name] = cell
            if not _blank(cell.get("value")):
                definitions[name] = omitted[name]
                writes.append((g, omitted[name]["propertyId"]["guid"], None))
                cleared[g, name] = cell
        new = str(data["CertNo"])
        near = [g for g in changed if _similar_cert_no(read[g, number]["value"]) == _similar_cert_no(new)]
        date_name = f"{PREFIX}{slot}_ValidUntil"
        dates = read
        if date_name in have and date_name not in omitted:
            dates = _read_old_values(gw, port, near, {date_name: have[date_name]})
        for g in near:
            cell = dates.get((g, date_name), {})
            old_end = parse_valid_until(cell.get("value"), today)
            similar[slot, read[g, number]["value"], new].append(bool(old_end and old_end < today))
    warnings = [{"slot": slot, "old_cert_no": old, "new_cert_no": new, "elements": len(expiries),
                 "expired_old_validity_elements": sum(expiries)}
                for (slot, old, new), expiries in similar.items()]
    return writes, cleared, read, replacements, warnings


def _unreadable(old: dict) -> list[dict]:
    return [{"guid": g, "property": name, "reason": "not_available" if cell.get("not_available") else "read_failed",
             "error": cell["error"]} for (g, name), cell in old.items() if "error" in cell]


def _guarded_values(validity: dict, old: dict) -> dict:
    return validity | old | {key: cell for key, cell in validity.items() if "error" in cell}


def _shown_value(cell: dict) -> str:
    """Quotation marks tell text such as <Undefined> or an empty text from a value that is not there."""
    if cell.get("not_available"):
        return "(not available)"
    if cell.get("undefined"):
        return "(undefined)"
    text, exact = cell.get("value"), cell.get("exact")
    if exact is not None and (str(exact) == text or _has_more_digits(text, exact)):
        exact = None
    return json.dumps(text, ensure_ascii=False) + (f" (exactly {exact})" if exact is not None else "")


def _has_more_digits(text, exact) -> bool:
    """Whether the typed number is only the text rounded: Archicad 28 gives typed numbers with 9 decimals."""
    try:
        return float(text) != float(exact) and round(float(text), 9) == float(exact)
    except (TypeError, ValueError, OverflowError):
        return False


def _check_old_values(old: dict, now: dict) -> None:
    """Refuse when a field to write, or one the validity was judged by, cannot be read or no longer holds the value
    it had at preview."""
    def refuse(what: str, rows: list[str]):
        more = f"; first {SHOWN_CHANGES} of {len(rows)}" if len(rows) > SHOWN_CHANGES else ""
        raise ac.ArchicadDataError(f"{what}: {'; '.join(rows[:SHOWN_CHANGES])}{more}. Nothing was written and the "
                                   "plan_token is used up. Check the model, then preview again and ask for confirmation.")

    unread = [f"element {u['guid']}, {u['property']}: "
              + ("not available for this element" if u["reason"] == "not_available" else f"read failed ({u['error']})")
              for u in _unreadable(now)]
    if unread:
        refuse(f"The current value of {len(unread)} field(s) to write or to judge validity by could not be read, so it is "
               "not known whether they changed since the preview", unread)
    changed = [f"element {g}, {name}: was {_shown_value(old[g, name])} at preview, is now {_shown_value(cell)}"
               for (g, name), cell in now.items() if old[g, name] != cell]
    if changed:
        refuse(f"{len(changed)} field(s) to write or to judge validity by changed since the preview", changed)


def _property_batch(items):
    # Tapir 3.2.0 sets UserUndefined without a propertyValue, including for Real properties.
    return {"elementPropertyValues": [
        ac.eid(g) | ac.pid(p) |
        ({"valueStatus": "UserUndefined"} if v is None else {"propertyValue": {"value": ac.property_text(v)}})
        for g, p, v in items
    ]}


def _preview_values(gw, port, items):
    if all(v is not None for _, _, v in items):
        return ac.set_property_values(gw, port, items, True)
    rows = []
    for part in ac.chunks(items):
        res = gw.tapir(port, "SetPropertyValuesOfElements", _property_batch(part) | {"dryRun": True})
        if not res.get("dryRun"):
            raise ac.ArchicadDataError("Tapir ignored dryRun. Nothing is safe to assume; stop.")
        answers = res.get("executionResults", [])
        if len(answers) != len(part):
            raise ac.ArchicadDataError("SetPropertyValuesOfElements results not aligned with the input.")
        rows.extend(answers)
    return rows


REPLACEMENT_UNDO = "Replace green material certificates"


def _apply_replacement(gw, port, plan, run):
    items = plan["items"]
    parts = list(ac.chunks(items))
    commands = [{"command": "SetPropertyValuesOfElements", "parameters": _property_batch(part)} for part in parts]
    run.sending(len(items))
    result = gw.tapir(port, "ExecuteCommands", {"commands": commands, "undoName": REPLACEMENT_UNDO})
    if result.get("success") is False and type(result.get("rolledBack")) is bool:
        error = (result.get("failure") or {}).get("message") or "Tapir refused the replacement."
        for _ in items:
            run.answered(None)
        raise ac.ArchicadDataError(f"Tapir did not keep the replacement changes: {error}")
    answers = result.get("results") or []
    if (result.get("success") is not True or len(answers) != len(parts)
            or any(a.get("command") != c["command"] for a, c in zip(answers, commands))):
        raise ac.ArchicadDataError("Tapir did not confirm the replacement transaction.")
    rows = []
    for part, answer in zip(parts, answers):
        batch = (answer.get("response") or {}).get("executionResults", [])
        if len(batch) != len(part) or any(x.get("success") is not True for x in batch):
            raise ac.ArchicadDataError("Tapir did not confirm every replacement write.")
        rows.extend(batch)
    for g, p, _ in items:
        run.answered(f"{g}/{p}")
    return rows


def preview_green_material_write_impl(gw, port, element_guids, certified=None, recycled_ratio=None,
                                      acoustic_nrc=None, slots=None, as_of=None) -> dict:
    project = project_identity(gw, port)
    inputs = (element_guids, certified, recycled_ratio, acoustic_nrc, slots, as_of)
    p = build_gm_plan(gw, port, *inputs)
    dry = _preview_values(gw, port, p["items"])
    fails = [{"guid": i[0], "error": ac.error_text(x)} for i, x in zip(p["items"], dry) if not x.get("success")]
    replacement_failed = p["replacements"] and fails
    old = _old_values(gw, port, p)
    unread = _unreadable(_guarded_values(p["validity_read"], old))
    token = None if unread or replacement_failed else issue_preview(gw, port, project, "green_material_write", inputs, (p, old))
    items = p.pop("items")
    cleared = p.pop("cleared")
    replacements = p.pop("replacements")
    del p["definitions"], p["validity_read"], p["unparsed_targets"]
    by_field: dict[tuple[str, str], int] = defaultdict(int)
    for _, name in cleared:
        slot, field = name.removeprefix(PREFIX).split("_", 1)
        by_field[slot, field] += 1
    p.update(cleared_fields=[{"guid": g, "property": n, "old_value": _shown_value(cell)}
                             for (g, n), cell in list(cleared.items())[:SHOWN_CLEARS]],
             cleared_total=len(cleared), cleared_omitted=max(0, len(cleared) - SHOWN_CLEARS),
             cleared_by_field=[{"slot": slot, "field": field, "elements": count}
                               for (slot, field), count in sorted(by_field.items())],
             replacements_by_old_cert_no=[{"old_cert_no": cert, "elements": len(guids)}
                                          for cert, guids in sorted(replacements.items())])
    if unread:
        absent = sum(u["reason"] == "not_available" for u in unread)
        return p | {"plan_token": None, "writes": len(items), "dry_run_failures": fails[:50], "preview_only": True,
                    "unreadable_fields": unread[:50], "unreadable_total": len(unread),
                    "note": f"Nothing changed. This preview cannot be applied: the current value of {len(unread)} field(s) to "
                            f"write or to judge validity by could not be read ({absent} not available for the element, {len(unread) - absent} "
                            "failed to read), so a later change could not be noticed. unreadable_fields lists the first "
                            "50 at most. Leave out fields that are not available for an element or make the property "
                            "available for it; after a failed read, check Archicad. Then preview again."}
    if replacement_failed:
        return p | {"plan_token": None, "writes": len(items), "dry_run_failures": fails[:50], "preview_only": True,
                    "note": "Tapir dryRun failed in a certificate replacement. Nothing changed. "
                            "Resolve the dry-run errors and preview again."}
    return p | {"plan_token": token, "writes": len(items), "dry_run_failures": fails[:50], "preview_only": True,
                "note": (("Tapir dryRun; nothing changed. Expired licences block apply unless the user explicitly "
                         "approves them (allow_expired=true).") if p["expired_licences"] else "Tapir dryRun; nothing changed.")
                + (" Show the user the old values in cleared_fields, the cleared_omitted count, and both clearance "
                   "and replacement summaries before asking them to confirm." if cleared else "")
                + (" Ask whether the similar certificate numbers refer to the same certificate. Report any expired "
                   "old dates in similar_certificate_numbers." if p["similar_certificate_numbers"] else "")
                + (" The validity of some licences is unknown after this write (unknown_validity): there is no date, "
                   "this write empties it, or the date on the element was entered for another certificate number. Tell "
                   "the user before asking them to confirm." if p["unknown_validity"] else "")
                + (" Show the user each unparsed_validity group and its element count. Ask them to explicitly approve "
                   "each group before applying. Never approve "
                   "on their behalf. Pass each approved approval_id in approved_unparsed_validity." if p["unparsed_validity"] else "")
                + SINGLE_USE_NOTE}


def apply_green_material_write_impl(gw, port, plan_token_: str, *, allow_expired: bool = False,
                                    approved_unparsed_validity: list[str] | None = None) -> dict:
    with apply_preview(gw, port, plan_token_, "green_material_write") as run:
        p = build_gm_plan(gw, port, *run.inputs)
        confirmation_errors = []
        if p["expired_licences"] and not allow_expired:
            confirmation_errors.append(f"Expired licences: {p['expired_licences']}. Ask the user; apply again with "
                                       "allow_expired=true only on their explicit approval.")
        required = sorted(e["approval_id"] for e in p["unparsed_validity"])
        if sorted(approved_unparsed_validity or []) != required:
            confirmation_errors.append("Unparsed validity approval does not match the preview. Ask the user to "
                                       "explicitly approve each row of unparsed_validity and pass its approval_id "
                                       "in approved_unparsed_validity. Never approve on their behalf.")
        now = _old_values(gw, port, p)
        previous_plan, previous_values = run.previewed()
        before = _guarded_values(previous_plan["validity_read"], previous_values)
        current = _guarded_values(p["validity_read"], now)
        _check_old_values(before, {key: cell for key, cell in current.items() if key in before})
        run.consume((p, now), writes=len(p["items"]), confirmation_error=" ".join(confirmation_errors) or None)
        res = _apply_replacement(gw, port, p, run) if p["replacements"] else []
        if not p["replacements"]:
            for part in ac.chunks(p["items"]):
                run.sending(len(part))
                rows = ac.set_property_values(gw, port, part, False)
                for (guid, prop, _), x in zip(part, rows):
                    run.answered(f"{guid}/{prop}" if x.get("success") else None)
                res += rows
        failed_fields = [(i[:2], ac.error_text(x)) for i, x in zip(p["items"], res) if not x.get("success")]
        failed = [{"guid": guid, "error": error} for (guid, _), error in failed_fields]
        ids = list(dict.fromkeys(i[0] for i in p["items"]))
        props = list(dict.fromkeys(i[1] for i in p["items"]))
        back = dict(zip(ids, ac.property_values(gw, port, ids, props, True))) if ids else {}
        mismatched = []
        for g, pg, v in p["items"]:
            cell = back[g][props.index(pg)]
            got = cell.get("value")
            matches = cell.get("undefined") is True if v is None else ac.same_property_value(v, got)
            if not matches:
                mismatched.append({"guid": g, "property_guid": pg, "expected": v, "read_back": got}
                                  | ({"error": cell["error"]} if "error" in cell else {}))
        unconfirmed_fields = {key for key, _ in failed_fields} | {
            (row["guid"], row["property_guid"]) for row in mismatched}
        slot_by_property = {definition["propertyId"]["guid"]: name.removeprefix(PREFIX).partition("_")[0]
                            for name, definition in p["definitions"].items()}
        unconfirmed_slots = defaultdict(set)
        for guid, property_guid in unconfirmed_fields:
            unconfirmed_slots[slot_by_property[property_guid]].add(guid)
        written_unparsed = []
        for entry in p["unparsed_validity"]:
            confirmed = len(set(p["unparsed_targets"][entry["approval_id"]]) - unconfirmed_slots[entry["slot"]])
            if confirmed:
                written_unparsed.append({k: entry[k] for k in ("slot", "cert_no", "valid_until")} | {"elements": confirmed})
        return with_preview_result({"attempted": len(p["items"]), "written": len(p["items"]) - len(failed), "write_failed": failed[:50], "read_back_mismatch": mismatched[:50],
                "skipped_not_editable": p["skipped_not_editable"],
                "written_with_expired_licence": p["expired_licences"] if allow_expired else [],
                "written_with_unparsed_validity": written_unparsed,
                "success": not failed and not mismatched,
                "note": (f"To revert, check Archicad's Undo menu for '{REPLACEMENT_UNDO}'."
                         if p["replacements"] else undo_note((outcome(x, x.get("success")) for x in res), ac.BATCH, "values"))})


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_green_material_schema(port: int) -> dict:
        """Check which of the 64 GreenMaterial_* custom properties (BIM_MCP_study GM schema v5) exist in the project,
        their groups and editability. Read-only."""
        return check_green_material_schema_impl(gateway_provider(), port)

    def get_green_material_info(port: int, element_guids: list[str] | None = None, element_type: str | None = None,
                                as_of: str | None = None) -> dict:
        """Green material data on elements (given GUIDs or all of one element type): certified flag, slot names,
        certificate numbers, categories, validity, grouped by certificate with expired and unparsed dates. Read-only."""
        return get_green_material_info_impl(gateway_provider(), port, element_guids, element_type, as_of)

    def preview_green_material_write(port: int, element_guids: list[str], certified: bool | None = None,
                                     recycled_ratio: float | None = None, acoustic_nrc: float | None = None,
                                     slots: dict[str, dict] | None = None, as_of: str | None = None) -> dict:
        """Preview writing green material data to elements. slots: {"Mat1": {"Name": ..., "CertNo": ..., "Category":
        ..., "ValidUntil": ...}, ...}; fields per GM schema v5. Tapir dryRun; flags expired licences. A slot written
        without ValidUntil is judged by the date the element holds, unless replacement clears it. Replacing an
        existing certificate clears that slot's omitted fields. cleared_fields shows the first 60 old values,
        with total and omitted counts. cleared_by_field counts elements per slot and field;
        replacements_by_old_cert_no counts distinct elements per old certificate. Show the user before confirmation.
        Ask if similar_certificate_numbers are the same certificate and report expired old dates.
        Dates more than 20 years after as_of are listed as unparsed.
        Report unknown_validity and obtain explicit approval for each unparsed_validity group (same slot, certificate,
        original date text and source). Each approval_id binds all affected elements and the judging date.
        as_of may not be before today. plan_token is null when the current value of a field to write
        or to judge validity by cannot be read (unreadable_fields)."""
        return preview_green_material_write_impl(gateway_provider(), port, element_guids, certified, recycled_ratio,
                                                 acoustic_nrc, slots, as_of)

    def apply_green_material_write(port: int, plan_token: str, allow_expired: bool = False,
                                   approved_unparsed_validity: list[str] | None = None) -> dict:
        """Apply the preview from preview_green_material_write using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Refuses expired licences unless allow_expired is set on the
        user's explicit approval. Independently requires each unparsed_validity row's approval_id in
        approved_unparsed_validity after the user explicitly approves that row. Never approve on their behalf.
        Refuses when a field to write changed since the preview or cannot be read; preview
        again then. Reads every value back."""
        return apply_green_material_write_impl(gateway_provider(), port, plan_token, allow_expired=allow_expired,
                                               approved_unparsed_validity=approved_unparsed_validity)

    return add_tools(server, [
        (check_green_material_schema, "Check Green Material Schema"),
        (get_green_material_info, "Get Green Material Info"),
        (preview_green_material_write, "Preview Green Material Write"),
        (apply_green_material_write, "Apply Green Material Write"),
    ])
