"""Guarded batch of Tapir write commands: trial run first, then one undo step.
Method: domain/guarded-batch-write-archicad.md.

For work no dedicated tool covers. Tapir's ExecuteCommands runs a fixed set of commands as one transaction. The
preview runs it with dryRun, so Archicad executes everything and rolls it back; the apply needs the plan_token of a
successful preview and refuses when the elements involved changed in between."""

from __future__ import annotations

import copy
from typing import Any, Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.edits import plan_token

MAX_COMMANDS = 50
SHOWN = 100
FIELDS = ["type", "id", "floorIndex", "layerIndex", "details", "hotlinkId"]
DEFAULT_UNDO_NAME = "ARCHICAD_MCP batch"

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


def _property_writes(commands: list[dict]) -> dict[tuple[str, str], Any]:
    """{(element, property): last requested value}; items that refer to earlier answers (resultOf) are left out."""
    out = {}
    for c in commands:
        if c["command"] != "SetPropertyValuesOfElements":
            continue
        for it in (c.get("parameters") or {}).get("elementPropertyValues") or []:
            e = (it.get("elementId") or {}).get("guid")
            p = (it.get("propertyId") or {}).get("guid")
            if isinstance(e, str) and isinstance(p, str):
                out[(e.lower(), p.lower())] = (it.get("propertyValue") or {}).get("value")
    return out


def _undefined_writes(commands: list[dict]) -> set[tuple[str, str]]:
    """The (element, property) pairs whose last write sets the property to undefined. Tapir ignores propertyValue then."""
    out: dict[tuple[str, str], bool] = {}
    for c in commands:
        if c["command"] != "SetPropertyValuesOfElements":
            continue
        for it in (c.get("parameters") or {}).get("elementPropertyValues") or []:
            for pair in _property_writes([{"command": c["command"], "parameters": {"elementPropertyValues": [it]}}]):
                out[pair] = it.get("valueStatus") == "UserUndefined"
    return {pair for pair, undefined in out.items() if undefined}


def _not_undefined(gw: ArchicadGateway, port: int, pairs: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """{pair: why} for the pairs Archicad's own API does not confirm as undefined. The text Tapir reads back is no
    proof: a user can type the same text."""
    out = {}
    by_prop: dict[str, list[str]] = {}
    for e, p in pairs:
        by_prop.setdefault(p, []).append(e)
    for p, elements in by_prop.items():
        for part in ac.chunks(elements):
            try:
                rows = gw.official(port, "API.GetPropertyValuesOfElements", {
                    "elements": [ac.eid(e) for e in part], "properties": [ac.pid(p)]}).get("propertyValuesForElements", [])
                failure = None if len(rows) == len(part) else "the answer is not aligned with the input"
            except Exception as e:  # the batch is already applied: report, never lose its result
                rows, failure = [], f"{type(e).__name__}: {e}"
            for i, e in enumerate(part):
                row = {} if failure else rows[i]
                cell = (row.get("propertyValues") or [{}])[0]
                status = (cell.get("propertyValue") or {}).get("status")
                if status != "userUndefined":
                    why = failure or ac.error_text(row) or ac.error_text(cell)
                    out[(e, p)] = f"Archicad could not confirm that the value is undefined ({why})" if why else \
                        f"Archicad gives the status {status!r}, not userUndefined"
    return out


def _state(gw: ArchicadGateway, port: int, commands: list[dict]) -> dict:
    guids = _element_guids(commands)
    rows = ac.details_of(gw, port, guids, FIELDS) if guids else []
    pairs = _property_writes(commands)
    by_props: dict[tuple[str, ...], list[str]] = {}
    for e in dict.fromkeys(e for e, _ in pairs):
        by_props.setdefault(tuple(sorted(p for x, p in pairs if x == e)), []).append(e)
    values = {}
    for props, elements in by_props.items():
        for e, cells in zip(elements, ac.property_values(gw, port, elements, list(props), raw=True)):
            values.update({(e, p): cell for p, cell in zip(props, cells)})
    # copied, so a later read can be compared even if the gateway hands out live objects
    return copy.deepcopy({"elements": dict(zip(guids, rows)), "properties": values})


def _token(port: int, undo_name: str, commands: list[dict], state: dict) -> str:
    return plan_token("batch", port, undo_name, commands, state["elements"],
                      sorted((e, p, v) for (e, p), v in state["properties"].items()))


def _prepare(gw, port, commands, undo_name) -> tuple[list[dict], str, dict]:
    commands = _validate(commands)
    state = _state(gw, port, commands)
    missing = [g for g, r in state["elements"].items() if "error" in r]
    if missing:
        raise ac.ArchicadDataError(f"Elements not found or not readable: {missing[:10]}. Nothing was run.")
    hotlinked = [g for g, r in state["elements"].items() if r.get("hotlinkId")]
    if hotlinked:
        raise ac.ArchicadDataError(f"Elements belong to a hotlink and must be changed in its source: {hotlinked[:10]}.")
    return commands, (undo_name or "").strip() or DEFAULT_UNDO_NAME, state


def _summary(state: dict) -> list[dict]:
    return [{"guid": g, "type": r.get("type"), "id": r.get("id"), "floorIndex": r.get("floorIndex")}
            for g, r in list(state["elements"].items())[:SHOWN]]


def _exists(gw, port, guids: list[str]) -> list[str]:
    if not guids:
        return []
    return [g for g, r in zip(guids, ac.details_of(gw, port, guids, ["type"])) if "error" not in r]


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
    if left or _state(gw, port, commands) != before:
        raise ac.ArchicadDataError("The model is not the same after the trial run, so the rollback was not complete. "
                                   "Check the model and undo in Archicad (Ctrl+Z). Do not apply this batch.")
    deletes = [c["command"] for c in commands if c["command"].startswith("Delete")]
    out = {"success": bool(res.get("success")), "undo_name": undo_name,
           "commands": [c["command"] for c in commands], "elements_involved": len(before["elements"]),
           "elements": _summary(before),
           "property_changes": [{"guid": e, "property_guid": p, "old": before["properties"][(e, p)], "new": v}
                                for (e, p), v in list(_property_writes(commands).items())[:SHOWN]],
           "trial_answers": answers, "deletes": deletes, "preview_only": True}
    if not res.get("success"):
        return out | {"failure": res.get("failure"), "plan_token": None,
                      "note": "The trial run failed and was rolled back; nothing changed. Fix the command and preview again."}
    return out | {"plan_token": _token(port, undo_name, commands, before),
                  "note": ("Archicad ran the batch and rolled it back; nothing changed. GUIDs in trial_answers no longer "
                           "exist. Show the user what will change and call apply_command_batch with the same commands "
                           "and plan_token only after confirmation."
                           + (" The batch deletes data: apply also needs allow_delete=true, set only when the user "
                              "explicitly approves the deletion." if deletes else ""))}


def _same_value(a, b) -> bool:
    if a == b:
        return True
    x, y = (ac.numeric(v) if isinstance(v, str) else v for v in (a, b))
    return isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) < 1e-6


def _drop_yes_no_case(gw: ArchicadGateway, port: int, mismatched: list[dict]) -> list[dict]:
    """Leave out mismatches of yes/no properties that differ only in letter case: Archicad takes true and reads back
    True. The property's own type decides, so a text property with the same words still counts as a mismatch. When the
    types cannot be read, every mismatch stays and says so."""
    def only_case(m: dict) -> bool:
        sent, got = m["expected"], (m["read_back"] or {}).get("value")
        return isinstance(sent, str) and isinstance(got, str) and sent.lower() in ("true", "false") \
            and sent.lower() == got.lower()

    if not any(only_case(m) for m in mismatched):
        return mismatched
    try:
        yes_no = {p["propertyId"]["guid"].lower() for p in ac.all_properties(gw, port)
                  if p.get("propertyValueType") == "Boolean" and p.get("propertyCollectionType") == "Single"}
    except Exception as e:  # the batch is already applied: report, never lose its result
        why = ("Differs only in letter case, which is no difference for a yes/no property, but the property type could "
               f"not be read ({type(e).__name__}: {e})")
        return [m | {"reason": why} if only_case(m) else m for m in mismatched]
    return [m for m in mismatched if not (only_case(m) and m["property_guid"] in yes_no)]


def apply_command_batch_impl(gw: ArchicadGateway, port: int, commands: list[dict], plan_token_: str,
                             undo_name: str | None = None, allow_delete: bool = False) -> dict:
    commands, undo_name, before = _prepare(gw, port, commands, undo_name)
    if _token(port, undo_name, commands, before) != plan_token_:
        raise ac.ArchicadDataError("The commands or the elements changed since the preview (plan_token differs). "
                                   "Preview again.")
    if any(c["command"].startswith("Delete") for c in commands) and not allow_delete:
        raise ac.ArchicadDataError("The batch deletes data. Ask the user to approve the deletion explicitly, then pass "
                                   "allow_delete=true.")
    res = gw.tapir(port, "ExecuteCommands", {"commands": commands, "undoName": undo_name})
    if not res.get("success"):
        return {"success": False, "failure": res.get("failure"), "rolled_back": res.get("rolledBack"),
                "note": "The batch failed. When rolled_back is true or false, Archicad kept no change; otherwise check the model."}
    answers = res.get("results") or []
    deleted = _element_guids([c for c in commands if c["command"] == "DeleteElements"])
    created = [g for g in _element_guids(answers) if g not in before["elements"]]
    present = set(_exists(gw, port, created))
    after = _state(gw, port, commands)
    still_there = [g for g in deleted if "error" not in after["elements"].get(g, {"error": None})]
    lost = [g for g, r in after["elements"].items() if "error" in r and g not in deleted]
    undefined = _undefined_writes(commands)
    mismatched = [{"guid": e, "property_guid": p, "expected": v, "read_back": after["properties"].get((e, p))}
                  for (e, p), v in _property_writes(commands).items()
                  if e not in deleted and (e, p) not in undefined
                  and not _same_value((after["properties"].get((e, p)) or {}).get("value"), v)]
    mismatched = _drop_yes_no_case(gw, port, mismatched)
    mismatched += [{"guid": e, "property_guid": p, "expected": None, "expected_status": "userUndefined",
                    "read_back": after["properties"].get((e, p)), "reason": why}
                   for (e, p), why in _not_undefined(gw, port, sorted(x for x in undefined if x[0] not in deleted)).items()]
    wrote_props = {e for e, _ in _property_writes(commands)}
    unchanged = [g for g, r in after["elements"].items()
                 if g not in deleted and g not in wrote_props and r == before["elements"][g]]
    missing = [g for g in created if g not in present]
    return {"success": not (missing or still_there or lost or mismatched), "undo_name": undo_name,
            "answers": answers, "created": sorted(present), "created_but_missing": missing,
            "deleted_but_present": still_there, "unexpectedly_missing": lost, "property_mismatch": mismatched,
            "no_visible_change": unchanged,
            "not_checked": ("Elements in no_visible_change read the same as before; look at them in Archicad. Other "
                            "requested values than properties, and layer, classification or property definitions, are "
                            "not compared one by one."),
            "note": f"One undo step in Archicad ('{undo_name}'): Ctrl+Z takes the whole batch back."}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_command_batch(port: int, commands: list[dict[str, Any]], undo_name: str | None = None) -> dict[str, Any]:
        """Trial-run a batch of Tapir write commands and roll it back, for work no dedicated tool covers.
        commands: [{"command": "MoveElements", "parameters": {...}}, ...] in Tapir's own format, 1-50 of the
        commands ExecuteCommands supports (create, modify, move, delete elements; layers; properties;
        classifications). A value may be {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}.
        A property write with valueStatus Default or UserUndefined must not carry propertyValue; both tools refuse it.
        Archicad briefly runs the batch, so it is not a pure read. Returns the answers, old property values and a
        plan_token. Prefer the dedicated preview tools when one fits."""
        _validate(commands)  # before the gateway: creating it can already query Archicad
        return preview_command_batch_impl(gateway_provider(), port, commands, undo_name)

    def apply_command_batch(port: int, commands: list[dict[str, Any]], plan_token: str, undo_name: str | None = None,
                            allow_delete: bool = False) -> dict[str, Any]:
        """Run a batch exactly as previewed, as one undo step, then read the elements back. Call only after the user
        confirmed the preview. Refuses if the commands or elements changed since. Set allow_delete only when the user
        explicitly approved deleting."""
        _validate(commands)  # before the gateway: creating it can already query Archicad
        return apply_command_batch_impl(gateway_provider(), port, commands, plan_token, undo_name, allow_delete)

    return add_tools(server, [
        (preview_command_batch, "Preview Command Batch"),
        (apply_command_batch, "Apply Command Batch"),
    ])
