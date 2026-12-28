"""Guarded batch of Tapir write commands: trial run first, then one undo step.
Method: domain/guarded-batch-write-archicad.md.

For work no dedicated tool covers. Tapir's ExecuteCommands runs a fixed set of commands as one transaction. The
preview runs it with dryRun, so Archicad executes everything and rolls it back; the apply needs the plan_token of a
successful preview and refuses when the elements involved changed in between."""

from __future__ import annotations

import copy
import math
import re
from decimal import Decimal, InvalidOperation
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.edits import plan_token

MAX_COMMANDS = 50
SHOWN = 100
FIELDS = ["type", "id", "floorIndex", "layerIndex", "details", "hotlinkId"]
DEFAULT_UNDO_NAME = "ARCHICAD_MCP batch"
MAX_PENDING_PREVIEWS = 256
_previews: dict[str, str] = {}
_preview_lock = Lock()
_STALE_PREVIEW = ("The plan_token is used, unknown, or no longer matches the project, port, commands or model. "
                  f"An older preview may have been evicted at the limit of {MAX_PENDING_PREVIEWS} pending previews. "
                  "Check the model for previous changes, then preview again and ask for confirmation.")
_STORY_BOUND = (" This batch creates elements or sets a home story link, so its preview can also stop matching when "
                "the current story changes. Keep the same story current between preview and apply.")
_RESULT_OF_GUIDANCE = ("Use a zero-based commandIndex pointing to an earlier command, with dot-separated keys "
                       "and zero-based array indices in brackets, for example elements[0].elementId.")
_REAL_TYPES = {"number", "angle", "area", "length", "volume"}
_TYPED_SCALARS = _REAL_TYPES | {"integer", "boolean", "string"}
_TYPED_KINDS = _TYPED_SCALARS | {kind + "List" for kind in _TYPED_SCALARS} | {"singleEnum", "multiEnum"}

# The commands Tapir 3.0.0 accepts in ExecuteCommands (enum BatchCommandName in multiconn_archicad 0.11.2).
BATCH_COMMANDS = frozenset("""
CreateArcs CreateBeams CreateCircles CreateClassificationItems CreateClassificationSystems CreateColumns CreateDoors
CreateHatches CreateHotspots CreateLamps CreateLayers CreateLineElements CreateMeshes CreateMorphs CreateObjects
CreatePolylines CreatePropertyDefinitions CreatePropertyGroups CreateShells CreateSlabs CreateSplines CreateTexts
CreateWalls CreateWindows CreateZones DeleteClassificationItems DeleteClassificationSystems DeleteElements
DeletePropertyDefinitions DeletePropertyGroups ElevateElements MirrorElements ModifyHatches ModifyLamps ModifyLayers
ModifyMeshes ModifyMorphs ModifyObjects ModifyPolylines ModifyRoofs ModifyShells ModifySlabs ModifyTexts ModifyWalls
ModifyZones MoveElements RotateElements SetClassificationsOfAttributes SetClassificationsOfElements
SetDetailsOfElements SetPropertyValuesOfAttributes SetPropertyValuesOfElements UpdateClassificationItems
UpdateClassificationSystems UpdatePropertyDefinitions UpdatePropertyGroups
""".split())
_CREATES_ELEMENTS = frozenset(c for c in BATCH_COMMANDS if c.startswith("Create")) - {
    "CreateClassificationItems", "CreateClassificationSystems", "CreateLayers", "CreatePropertyDefinitions",
    "CreatePropertyGroups"}


# With these valueStatus values Tapir 3.0.0 ignores propertyValue (enum ValueStatus in multiconn_archicad 0.11.2).
VALUE_IGNORED = {"Default": "back to its default value", "UserUndefined": "to undefined"}


def _refuse_ignored_values(commands: list[dict]) -> None:
    """Refuse property writes that carry a value Archicad would ignore: the preview would show that value, but the
    model would get another one. A present propertyValue counts whatever it holds, an empty text included."""
    found = []
    for i, c in enumerate(commands):
        items = (c.get("parameters") or {}).get("elementPropertyValues")
        if c["command"] != "SetPropertyValuesOfElements" or not isinstance(items, list):
            continue
        for n, it in enumerate(items):
            status = it.get("valueStatus") if isinstance(it, dict) else None
            if isinstance(status, str) and status in VALUE_IGNORED and "propertyValue" in it:
                e, p = ((ref.get("guid") or ref) if isinstance(ref, dict) else ref
                        for ref in (it.get("elementId"), it.get("propertyId")))
                found.append(f"Command {i} ({c['command']}), elementPropertyValues[{n}]: element {e}, property {p} has "
                             f"valueStatus {status!r}, which sets the property {VALUE_IGNORED[status]}, and also a "
                             "propertyValue, which Archicad would ignore.")
    if found:
        more = f" And {len(found) - 10} more." if len(found) > 10 else ""
        raise ac.ArchicadDataError(
            f"{' '.join(found[:10])}{more} Nothing was run. To keep the valueStatus, remove propertyValue (an empty "
            "value counts too). To write the value, remove valueStatus or set it to 'Value'. Then preview again.")


def _validate(commands: list[dict]) -> list[dict]:
    if not commands or len(commands) > MAX_COMMANDS:
        raise ac.ArchicadDataError(f"Give 1 to {MAX_COMMANDS} commands.")
    clean = []
    for i, c in enumerate(commands):
        name, params = (c or {}).get("command"), (c or {}).get("parameters")
        if name not in BATCH_COMMANDS:
            raise ac.ArchicadDataError(
                f"Command {i} ({name!r}) cannot run in a guarded batch. Allowed: {', '.join(sorted(BATCH_COMMANDS))}.")
        if params is not None and not isinstance(params, dict):
            raise ac.ArchicadDataError(f"Command {i} ({name}): 'parameters' must be an object.")
        for key in ("dryRun", "databaseId"):
            if key in (params or {}):
                raise ac.ArchicadDataError(f"Command {i} ({name}): '{key}' is not accepted inside a batch.")
        clean.append({"command": name} | ({"parameters": params} if params else {}))
    _refuse_ignored_values(clean)
    return clean


def _element_guids(node: Any) -> list[str]:
    """Every literal elementId GUID in a parameter or answer tree, in order, without repeats."""
    found: dict[str, None] = {}

    def walk(n):
        if isinstance(n, dict):
            ref = n.get("elementId")
            if isinstance(ref, dict) and isinstance(ref.get("guid"), str):
                found[ref["guid"].lower()] = None
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(node)
    return list(found)


def _property_writes(commands: list[dict]) -> dict[tuple[str, str], tuple[str, Any]]:
    """Last requested status and value for each literal element and property pair."""
    out = {}
    for c in commands:
        if c["command"] != "SetPropertyValuesOfElements":
            continue
        items = (c.get("parameters") or {}).get("elementPropertyValues")
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            element, prop = it.get("elementId"), it.get("propertyId")
            e = element.get("guid") if isinstance(element, dict) else None
            p = prop.get("guid") if isinstance(prop, dict) else None
            if isinstance(e, str) and isinstance(p, str):
                out[(e.lower(), p.lower())] = (
                    it.get("valueStatus", "Value"), (it.get("propertyValue") or {}).get("value"))
    return out


def _typed_values(gw, port, elements, props):
    answer = gw.tapir(port, "GetTypedPropertyValuesOfElements", {
        "elements": [ac.eid(e) for e in elements], "properties": [ac.pid(p) for p in props]})
    rows = answer.get("propertyValuesForElements", [])
    if answer.get("cancelled") or len(rows) != len(elements):
        raise ac.ArchicadDataError("GetTypedPropertyValuesOfElements did not return all requested elements.")
    for row in rows:
        if "error" in row:
            yield [row for _ in props]
            continue
        cells = row.get("propertyValues", [])
        if len(cells) != len(props):
            raise ac.ArchicadDataError("GetTypedPropertyValuesOfElements returned a misaligned property row.")
        yield cells


def _read_properties(gw, port, pairs):
    by_element: dict[str, list[str]] = {}
    for e, p in pairs:
        by_element.setdefault(e, []).append(p)
    groups: dict[tuple[str, ...], list[str]] = {}
    for e, props in by_element.items():
        groups.setdefault(tuple(sorted(props)), []).append(e)

    values = {}
    for props, elements in groups.items():
        for part in ac.chunks(elements):
            texts = ac.property_values(gw, port, part, list(props), raw=True)
            for e, row, typed in zip(part, texts, _typed_values(gw, port, part, props)):
                for p, text, cell in zip(props, row, typed):
                    status = (cell.get("propertyValue") or {}).get("status")
                    if status == "userUndefined" and "error" not in text:
                        text = {"value": None, "undefined": True}
                    values[e, p] = {"display": text, "typed": cell}
    return copy.deepcopy(values)


def _whole(value) -> int | None:
    return int(value) if type(value) in (int, float) and math.isfinite(value) and value == int(value) else None


def _current_story(gw, port) -> int | None:
    """The story that is current in Archicad (actStory), also while the 3D window is in front. None if unreadable."""
    try:
        return _whole(ac.story_settings(gw, port).get("actStory"))
    except Exception:  # only batches whose elements have a story link need it; those are refused on None
        return None


def _has_key(node, *keys) -> bool:
    if isinstance(node, dict):
        return any(key in node for key in keys) or any(_has_key(v, *keys) for v in node.values())
    return isinstance(node, list) and any(_has_key(v, *keys) for v in node)


def _depends_on_current_story(commands) -> bool:
    """New elements can land on the current story, and a home story link in the parameters counts from it."""
    return any(c["command"] in _CREATES_ELEMENTS for c in commands) or _has_key(
        commands, "homeStoryDifference", "newCreationMode")


def _with_home_story(row: dict, current: int, convert: bool) -> dict:
    """The row with every homeStoryDifference (home story minus current story) replaced by the home story itself.
    A link that may not be converted, or does not lead to the element's floorIndex, is kept as read together with
    the current story, so it only matches while the same story is current."""
    home = _whole(row.get("floorIndex"))

    def walk(node):
        if isinstance(node, list):
            return [walk(v) for v in node]
        if not isinstance(node, dict):
            return node
        out = {k: walk(v) for k, v in node.items()}
        if "homeStoryDifference" in node:
            difference = _whole(node["homeStoryDifference"])
            if convert and home is not None and difference is not None and current + difference == home:
                del out["homeStoryDifference"]
                out["homeStory"] = home
            else:
                out["currentStory"] = current
        return out

    return walk(row)


def _state(gw, port, commands):
    """What the batch refers to: elements as read, and the same rows without values relative to the current story
    (compared), which are the ones to compare between two reads."""
    guids = _element_guids(commands)
    story = _current_story(gw, port) if guids else None
    elements = copy.deepcopy(dict(zip(guids, ac.details_of(gw, port, guids, FIELDS) if guids else [])))
    compared = elements
    if _has_key(list(elements.values()), "homeStoryDifference"):
        story_after = _current_story(gw, port)
        if story is None or story_after is None:
            raise ac.ArchicadDataError("Could not read the current story, which the home story of the elements is "
                                       "counted from. The batch was not applied. Preview again.")
        if story != story_after:
            raise ac.ArchicadDataError("The current story changed while the elements were being read. The batch was "
                                       "not applied. Preview again.")
        convert = not _depends_on_current_story(commands)
        compared = {g: _with_home_story(row, story, convert) for g, row in elements.items()}
    return {"elements": elements, "compared": compared,
            "properties": _read_properties(gw, port, _property_writes(commands))}


def _same_model(a, b) -> bool:
    return all(a[key] == b[key] for key in ("compared", "properties", "project"))


def _project(gw, port):
    info = gw.tapir(port, "GetProjectInfo", {})
    if not isinstance(info.get("isUntitled"), bool) or not isinstance(info.get("isTeamwork"), bool):
        raise ac.ArchicadDataError("Archicad did not return the current project identity. Preview again.")
    location, path, name = (info.get(key) for key in ("projectLocation", "projectPath", "projectName"))
    if info["isUntitled"] or not (location or (path and not info["isTeamwork"])):
        raise ac.ArchicadDataError("Archicad did not provide a stable project identity. Open a saved project "
                                   "whose location Archicad can read, then preview again.")
    return info["isTeamwork"], location, path, name


def _fingerprint(port, project, undo_name, commands, state):
    return plan_token("batch", port, project, undo_name, commands, state["compared"],
                      sorted((e, p, v) for (e, p), v in state["properties"].items()))


def _issue_token(fingerprint):
    token = uuid4().hex
    with _preview_lock:
        if len(_previews) >= MAX_PENDING_PREVIEWS:
            del _previews[next(iter(_previews))]
        _previews[token] = fingerprint
    return token


def _resolved(value, answers, command_index):
    """Resolve Tapir resultOf paths against the answers from this execution."""
    if isinstance(value, list):
        return [_resolved(item, answers, command_index) for item in value]
    if not isinstance(value, dict):
        return value
    if "resultOf" not in value:
        return {key: _resolved(item, answers, command_index) for key, item in value.items()}
    ref = value["resultOf"]
    index, path = ref["commandIndex"], ref["path"]
    if not 0 <= index < command_index or not re.fullmatch(r"[^.\[\]]+(?:\[\d+\])*(?:\.[^.\[\]]+(?:\[\d+\])*)*", path):
        raise ac.ArchicadDataError(f"Tapir returned success, but a resultOf reference could not be checked. "
                                   f"{_RESULT_OF_GUIDANCE}")
    item = answers[index]["response"]
    for key, subscript in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path):
        item = item[key] if key else item[int(subscript)]
    return item


def _resolve_commands(commands, answers):
    return [{**c, "parameters": _resolved(c.get("parameters", {}), answers, index)}
            for index, c in enumerate(commands)]


def _result_of_failure_note(response: dict) -> str:
    failure = response.get("failure")
    message = failure.get("message") if isinstance(failure, dict) else None
    return " " + _RESULT_OF_GUIDANCE if isinstance(message, str) and "resultOf" in message else ""


def _prepare(gw, port, commands, undo_name) -> tuple[list[dict], str, dict]:
    commands = _validate(commands)
    project = _project(gw, port)
    state = _state(gw, port, commands)
    if _project(gw, port) != project:
        raise ac.ArchicadDataError(_STALE_PREVIEW)
    state["project"] = project
    missing = [g for g, r in state["elements"].items() if "error" in r]
    if missing:
        raise ac.ArchicadDataError(f"Elements not found or not readable: {missing[:10]}. Nothing was run.")
    hotlinked = [g for g, r in state["elements"].items() if r.get("hotlinkId")]
    if hotlinked:
        raise ac.ArchicadDataError(f"Elements belong to a hotlink and must be changed in its source: {hotlinked[:10]}.")
    for cell in state["properties"].values():
        status = (cell["typed"].get("propertyValue") or {}).get("status")
        if cell["display"].get("value") == ac.UNDEFINED_TEXT and status != "normal":
            raise ac.ArchicadDataError("Could not distinguish an undefined property from literal <Undefined>. "
                                       "Nothing was run. Preview again.")
    return commands, (undo_name or "").strip() or DEFAULT_UNDO_NAME, state


def _summary(state: dict) -> list[dict]:
    return [{"guid": g, "type": r.get("type"), "id": r.get("id"), "floorIndex": r.get("floorIndex")}
            for g, r in list(state["elements"].items())[:SHOWN]]


def _exists(gw, port, guids: list[str]) -> list[str]:
    return [g for g, row in _read_elements(gw, port, guids, ["type"]).items() if "error" not in row]


def _preview_property_changes(writes, before):
    changes = []
    for (e, p), (status, value) in list(writes.items())[:SHOWN]:
        old = before["properties"].get((e, p))
        target = {"guid": e} if e in before["elements"] else {"trial_guid": e}
        changes.append(target | {"property_guid": p, "old": old["display"] if old else None, "new": value}
                       | ({"new_status": status} if status != "Value" else {}))
    return changes


def preview_command_batch_impl(gw: ArchicadGateway, port: int, commands: list[dict],
                               undo_name: str | None = None) -> dict:
    commands, undo_name, before = _prepare(gw, port, commands, undo_name)
    res = gw.tapir(port, "ExecuteCommands", {"commands": commands, "undoName": undo_name, "dryRun": True})
    refused = not res.get("success") and res.get("rolledBack") is False
    if not res.get("dryRun") and not refused:
        raise ac.ArchicadDataError("Tapir did not confirm the trial run (no dryRun in its answer). The batch may have "
                                   "been applied: check the model and undo in Archicad (Ctrl+Z) if needed.")
    answers = res.get("results") or []
    known = set(before["elements"])
    left = _exists(gw, port, [g for g in _element_guids(answers) if g not in known])
    snapshot = _state(gw, port, commands) | {"project": _project(gw, port)}
    if left or not _same_model(snapshot, before):
        raise ac.ArchicadDataError("The model is not the same after the trial run, so the rollback was not complete. "
                                   "Check the model and undo in Archicad (Ctrl+Z). Do not apply this batch.")
    deletes = [c["command"] for c in commands if c["command"].startswith("Delete")]
    previewed = _resolve_commands(commands, answers) if res.get("success") is True else commands
    writes = _property_writes(previewed)
    changes = _preview_property_changes(writes, before)
    elements = _summary(before)
    elements_total = len(before["elements"])
    elements_omitted = elements_total - len(elements)
    changes_omitted = len(writes) - len(changes)
    omitted_note = ""
    if elements_omitted or changes_omitted:
        if elements_omitted:
            omitted_note += f" {elements_omitted} elements are omitted from the preview list."
        if changes_omitted:
            omitted_note += f" {changes_omitted} property changes are omitted from the preview list."
        omitted_note += (
            " The returned commands list contains only command names. Review the full list in the original "
            "commands input parameter. Tell the user how many were omitted and list the omitted items before "
            f"confirming, or split into batches of at most {SHOWN} entries per list and preview each batch again."
        )
    delete_note = (" For deletion, show the full list of deletion targets before asking for explicit deletion "
                   "approval. Set allow_delete=true only after that approval." if deletes else "")
    out = {"success": bool(res.get("success")), "undo_name": undo_name,
           "commands": [c["command"] for c in commands], "elements_involved": elements_total,
           "elements": elements, "elements_omitted": elements_omitted,
           "property_changes": changes, "property_changes_total": len(writes),
           "property_changes_omitted": changes_omitted,
           "trial_answers": answers, "deletes": deletes, "preview_only": True}
    if not res.get("success"):
        return out | {"failure": res.get("failure"), "plan_token": None,
                      "note": ("The trial run failed and was rolled back; nothing changed. Fix the command and "
                               "preview again." + _result_of_failure_note(res) + omitted_note)}
    return out | {"plan_token": _issue_token(_fingerprint(port, before["project"], undo_name, commands, before)),
                  "note": ("Archicad ran the batch and rolled it back; nothing changed. GUIDs in trial_answers no longer "
                           "exist. Show the user what will change and call apply_command_batch with the same commands "
                           "and plan_token only after confirmation."
                           + omitted_note + delete_note)}


def _property_checks(writes, values):
    mismatches, failures = [], []
    for (e, p), (expected_status, expected) in writes.items():
        state = values[e, p]
        display, typed = state["display"], state["typed"]
        read_value = typed.get("propertyValue") or {}
        status, kind = read_value.get("status"), read_value.get("type")
        reason = display.get("error")
        if not reason and (typed_error := ac.error_text(typed)):
            reason = f"Archicad could not confirm the property type or value status ({typed_error})."
        if not reason and (kind not in _TYPED_KINDS or status not in ("normal", "userUndefined")
                           or (status == "normal" and "value" not in read_value)):
            reason = "Archicad could not confirm the property type or value status."
        if not reason and expected_status in VALUE_IGNORED and type(typed.get("isDefault")) is not bool:
            reason = "Archicad could not confirm whether the property uses its default value (isDefault missing)."
        if reason:
            failures.append(f"Element {e}, property {p}: {reason}")
        elif expected_status == "Default" and typed["isDefault"]:
            continue
        elif expected_status == "UserUndefined" and status == "userUndefined" and not typed["isDefault"]:
            continue
        elif (expected_status == "Value" and status == "normal" and typed.get("isDefault") is not True
              and _same_value(expected, display, read_value)):
            continue
        mismatch = {"guid": e, "property_guid": p, "expected": expected, "read_back": display}
        if expected_status != "Value":
            mismatch["expected_status"] = "userUndefined" if expected_status == "UserUndefined" else "Default"
        if reason or expected_status != "Value":
            mismatch["reason"] = reason or f"Archicad did not confirm the requested {expected_status} status."
        elif typed.get("isDefault") is True:
            mismatch["reason"] = "The property still uses its default value."
        mismatches.append(mismatch)
    return mismatches, failures


def _same_value(expected, display, typed):
    if not isinstance(expected, str):
        return False
    kind, value = typed["type"], typed.get("value")
    if kind == "string":
        return expected == value
    if kind == "boolean":
        return type(value) is bool and expected.strip().lower() in (str(value).lower(), str(int(value)))
    if kind in ("integerList", "numberList"):
        parts = expected.split(";") if expected.strip() else []
        return isinstance(value, list) and len(parts) == len(value) and all(
            _same_value(part, {}, {"type": kind.removesuffix("List"), "value": v}) for part, v in zip(parts, value))
    if kind == "integer":
        return type(value) is int and _decimal_number(expected.strip()) == value
    if kind in _REAL_TYPES:
        decimal = _real_number(expected)
        if type(value) not in (int, float) or not math.isfinite(value):
            return False
        if decimal is None:
            return expected == display.get("value")
        wanted = float(decimal)
        if not math.isfinite(wanted) or (wanted == 0 and decimal != 0):
            return False
        if kind == "angle":
            # Typed angles are radians. Accept nine-place rounding only when the SI text agrees in degrees.
            shown = display.get("value")
            displayed_number = _real_number(shown) if isinstance(shown, str) else None
            if wanted == 0 or value == 0:
                return wanted == value and (displayed_number is None or displayed_number == 0)
            radians = math.radians(wanted)
            if radians == 0 or displayed_number == 0:
                return False
            tolerance = 2 * math.ulp(radians)
            if displayed_number is not None:
                degrees = float(displayed_number)
                if math.nextafter(wanted, degrees, steps=4) == degrees:
                    tolerance = max(tolerance, 5e-10)
            return math.isclose(radians, value, rel_tol=0, abs_tol=tolerance)
        return math.isclose(wanted, value, rel_tol=0, abs_tol=math.ulp(wanted))
    return expected == display.get("value")


def _decimal_number(text: str) -> Decimal | None:
    if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        try:
            return Decimal(text)
        except InvalidOperation:
            pass
    return None


def _real_number(text: str) -> Decimal | None:
    """Recognize numeric text with Tapir's decimal and grouping separators."""
    number, *exponent = re.split(r"[eE]", text.strip(), maxsplit=1)
    number = re.sub(r"(?<=[0-9])[ '  ](?=[0-9])", "", number)
    if not re.fullmatch(r"[+-]?(?:[0-9][0-9.,]*|[.,][0-9]+)", number):
        return None
    last = max(number.rfind("."), number.rfind(","))
    if last >= 0 and number.count(number[last]) == 1:
        grouping = "," if number[last] == "." else "."
        number = number.replace(grouping, "").replace(",", ".")
    elif "." in number and "," in number:
        return None
    else:
        number = number.replace(".", "").replace(",", "")
    return _decimal_number("e".join([number, *exponent]))


def _read_elements(gw, port, guids, fields):
    rows = dict(zip(guids, ac.details_of(gw, port, guids, fields)))
    for guid, row in rows.items():
        error = row.get("error")
        if isinstance(error, dict) and error.get("code") in (-2130313115, -2130312914):  # BADID / DELETED
            continue
        if error or not row.get("type"):
            raise ac.ArchicadDataError(f"Could not read element {guid}: {ac.error_text(row) or 'missing type'}.")
    return rows


def _verify(gw, port, commands, before, answers):
    resolved = _resolve_commands(commands, answers)
    deleted = set(_element_guids([c for c in resolved if c["command"] == "DeleteElements"]))
    created = [g for g in _element_guids(answers) if g not in before["elements"] and g not in deleted]
    affected = list(dict.fromkeys([*before["elements"], *created, *sorted(deleted)]))
    rows = _read_elements(gw, port, affected, FIELDS)
    still_there = sorted(g for g in deleted if "error" not in rows[g])
    lost = [g for g in before["elements"] if g not in deleted and "error" in rows[g]]
    missing = [g for g in created if "error" in rows[g]]
    writes = {pair: value for pair, value in _property_writes(resolved).items() if pair[0] not in deleted}
    readable = {pair: value for pair, value in writes.items() if pair[0] not in lost and pair[0] not in missing}
    mismatches, failures = _property_checks(readable, _read_properties(gw, port, readable))
    wrote_props = {e for e, _ in writes}
    unchanged = [g for g, row in before["elements"].items()
                 if g not in deleted and g not in wrote_props and rows[g] == row]
    return {"created": sorted(set(created) - set(missing)), "created_but_missing": missing,
            "deleted_but_present": still_there, "unexpectedly_missing": lost, "property_mismatch": mismatches,
            "no_visible_change": unchanged, "read_back_errors": failures,
            "verification": ("unverified" if failures else
                             "mismatch" if missing or still_there or lost or mismatches else "checked"),
            "not_checked": ("Elements in no_visible_change read the same as before; look at them in Archicad. Other "
                            "requested values than properties, and layer, classification or property definitions, are "
                            "not compared one by one.")}


def apply_command_batch_impl(gw: ArchicadGateway, port: int, commands: list[dict], plan_token_: str,
                             undo_name: str | None = None, allow_delete: bool = False) -> dict:
    commands = _validate(commands)
    with _preview_lock:
        if plan_token_ not in _previews:
            raise ac.ArchicadDataError(_STALE_PREVIEW)
    try:
        commands, undo_name, before = _prepare(gw, port, commands, undo_name)
    except ac.ArchicadDataError:
        with _preview_lock:
            _previews.pop(plan_token_, None)
        raise
    fingerprint = _fingerprint(port, before["project"], undo_name, commands, before)
    with _preview_lock:
        if _previews.get(plan_token_) != fingerprint:
            _previews.pop(plan_token_, None)
            raise ac.ArchicadDataError(_STALE_PREVIEW + (_STORY_BOUND if _depends_on_current_story(commands) else ""))
        if any(c["command"].startswith("Delete") for c in commands) and not allow_delete:
            raise ac.ArchicadDataError("The batch deletes data. Ask the user to approve the deletion explicitly, then "
                                       "pass allow_delete=true.")
        del _previews[plan_token_]

    params = {"commands": commands, "undoName": undo_name}
    check_model = ("The preview has been used. Check the model for changes before running a new preview and asking "
                   "for confirmation again.")
    try:
        res = gw.tapir(port, "ExecuteCommands", params)
    except Exception as error:  # the write may have reached Archicad
        return {"success": False, "written": None, "verification": "unverified", "undo_name": undo_name,
                "failure": f"{type(error).__name__}: {error}", "note": f"The write result is unknown. {check_model}"}
    if not isinstance(res, dict):
        return {"success": False, "written": None, "verification": "unverified", "undo_name": undo_name,
                "batch_response": res, "note": f"Archicad did not return a write result. {check_model}"}
    if res.get("success") is not True:
        rolled_back = res.get("rolledBack")
        known_failure = res.get("success") is False and type(rolled_back) is bool
        note = "Archicad reported that no changes were kept. Preview again." if known_failure else check_model
        return {"success": False, "written": False if known_failure else None, "batch_response": res,
                "failure": res.get("failure"), "rolled_back": rolled_back,
                "note": note + _result_of_failure_note(res)} | (
                    {} if known_failure else {"verification": "unverified"})

    answers = res.get("results")
    undo = f"If you need to revert the batch, check Archicad's Undo menu for '{undo_name}' before pressing Ctrl+Z."
    result = {"written": True, "undo_name": undo_name, "answers": answers, "batch_response": res}
    try:
        if not isinstance(answers, list) or [a.get("command") for a in answers] != [c["command"] for c in commands]:
            raise ac.ArchicadDataError("ExecuteCommands did not return one answer per command in order.")
        if _project(gw, port) != before["project"]:
            raise ac.ArchicadDataError("The project changed before read-back.")
        checks = _verify(gw, port, commands, before, answers)
        if _project(gw, port) != before["project"]:
            raise ac.ArchicadDataError("The project changed during read-back.")
        result.update(checks)
    except Exception as error:  # keep the upstream write receipt when verification fails
        result.update(verification="unverified", read_back_errors=[f"{type(error).__name__}: {error}"])
    if result["verification"] == "unverified":
        return result | {"success": False, "note": f"Archicad applied the batch, but read-back was incomplete. "
                                                   f"{undo} {check_model}"}
    return result | {"success": result["verification"] == "checked", "note": undo}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_command_batch(port: int, commands: list[dict[str, Any]], undo_name: str | None = None) -> dict[str, Any]:
        """Trial-run a batch of Tapir write commands and roll it back, for work no dedicated tool covers.
        commands: [{"command": "MoveElements", "parameters": {...}}, ...] in Tapir's own format, 1-50 of the
        commands ExecuteCommands supports (create, modify, move, delete elements; layers; properties;
        classifications). A value may be {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}.
        A property write with valueStatus Default or UserUndefined must not carry propertyValue; both tools refuse it.
        Archicad briefly runs the batch and rolls it back. The preview distinguishes literal text, undefined values
        and requests to restore defaults. It lists up to 100 elements and 100 property changes, with totals and
        omitted counts. The returned commands are names. Review the original commands input for full details.
        Its single-use plan_token binds this project, port and server process.
        Prefer the dedicated preview tools when one fits."""
        _validate(commands)  # before the gateway: creating it can already query Archicad
        return preview_command_batch_impl(gateway_provider(), port, commands, undo_name)

    def apply_command_batch(port: int, commands: list[dict[str, Any]], plan_token: str, undo_name: str | None = None,
                            allow_delete: bool = False) -> dict[str, Any]:
        """Run a batch exactly as previewed, as one undo step, then read the elements back. Call only after the user
        confirmed the preview. The plan_token is consumed before dispatch. If the write result is unknown, check
        the model before previewing again. Check verification first. Incomplete read-back keeps the batch response
        and reports unverified. Detailed read-back fields may be absent.
        Set allow_delete only when the user explicitly approved deleting."""
        _validate(commands)  # before the gateway: creating it can already query Archicad
        return apply_command_batch_impl(gateway_provider(), port, commands, plan_token, undo_name, allow_delete)

    return add_tools(server, [
        (preview_command_batch, "Preview Command Batch"),
        (apply_command_batch, "Apply Command Batch"),
    ])
