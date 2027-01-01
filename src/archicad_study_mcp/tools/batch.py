"""Guarded batch of Tapir write commands: trial run first, then one undo step.
Method: domain/guarded-batch-write-archicad.md.

For work no dedicated tool covers. Tapir's ExecuteCommands runs a fixed set of commands as one transaction. The
preview runs it with dryRun, so Archicad executes everything and rolls it back; the apply needs the plan_token of a
successful preview and refuses when the elements involved changed in between."""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.write_previews import (
    CHECK_MODEL, SINGLE_USE_NOTE, STALE_PREVIEW, PreviewTokens, apply_preview, issue_preview,
    project_identity as _project,
)

MAX_COMMANDS = 50
SHOWN = 100
FIELDS = ["type", "id", "floorIndex", "layerIndex", "details", "hotlinkId"]
DEFAULT_UNDO_NAME = "Archwiz Bridge batch"
_previews = PreviewTokens()
_STORY_UNREADABLE = ("Could not read the current story, which this batch depends on. The batch was not applied. Check "
                     "that Archicad has the project open and answers, then preview again.")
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
# Where Tapir reads the home story of a new element (the create code of each command, Tapir 3.0.0 and 3.2.0): the
# list of items and the field that names the story. The batch must write that field in every item; where the
# element would go without it is not predicted. None: no story field, a door or window goes into its host wall.
_NEW_ELEMENTS = {
    "CreateArcs": ("arcsData", "floorInd"),
    "CreateBeams": ("beamsData", "floorIndex"),
    "CreateCircles": ("circlesData", "floorInd"),
    "CreateColumns": ("columnsData", "floorIndex"),
    "CreateDoors": ("doorsData", None),
    "CreateHatches": ("hatchesData", "floorInd"),
    "CreateHotspots": ("hotspotsData", "floorInd"),
    "CreateLamps": ("lampsData", "floorIndex"),
    "CreateLineElements": ("linesData", "floorInd"),
    "CreateMeshes": ("meshesData", "floorIndex"),
    "CreateMorphs": ("morphsData", "floorIndex"),
    "CreateObjects": ("objectsData", "floorIndex"),
    "CreatePolylines": ("polylinesData", "floorInd"),
    "CreateShells": ("shellsData", "floorIndex"),
    "CreateSlabs": ("slabsData", "floorIndex"),
    "CreateSplines": ("splinesData", "floorInd"),
    "CreateTexts": ("textsData", "floorIndex"),
    "CreateWalls": ("wallsData", "floorIndex"),
    "CreateWindows": ("windowsData", None),
    "CreateZones": ("zonesData", "floorIndex"),
}
# These make a new element only with copy: true, and have no field for its story.
_COPIES = {"ElevateElements": "elementsWithElevations", "MirrorElements": "elementsWithMirrorAxes",
           "MoveElements": "elementsWithMoveVectors", "RotateElements": "elementsWithRotations"}
_OPENINGS = {"CreateDoors", "CreateWindows"}
_ABSOLUTE_LINK_COMMANDS = {"CreateWalls", "CreateZones"}
_LINK_KEYS = ("homeStoryDifference", "newCreationMode", "linkToSettings")
# Tapir reads a new wall's zCoordinate as absolute only without floorIndex; the batch always has one.
_WALL_Z = (" For CreateWalls, zCoordinate is the height above the written story, not above project zero: "
           "subtract the story level from an absolute elevation.")
# A wall read back within 1 mm of the elevation shown in the preview is where it was asked for. Archicad and the JSON
# answers carry doubles, so rounding is far smaller, and a mix-up of relative and absolute is a whole story level.
WALL_BOTTOM_TOLERANCE_M = 0.001
_STORIES_UNREADABLE = ("Could not read the stories of the project, so the stories written for the new elements could not "
                       "be checked. Nothing was written. Check that Archicad has the project open and answers, then "
                       "preview again.")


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
    _refuse_unwritten_stories(clean)
    _opening_hosts(clean)  # refuses a door or window whose host wall cannot be told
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


def _story_settings(gw, port) -> tuple[int | None, list[dict]]:
    """The story that is current in Archicad (actStory), also while the 3D window is in front, and the stories of the
    project. None if the current story is unreadable; only batches that depend on it are refused then."""
    try:
        settings = ac.story_settings(gw, port)
        rows = settings.get("stories")
        rows = [dict(s) for s in rows if isinstance(s, dict)] if isinstance(rows, list) else []
        return _whole(settings.get("actStory")), rows
    except Exception:
        return None, []


def _current_story(gw, port) -> int | None:
    return _story_settings(gw, port)[0]


def _has_key(node, *keys) -> bool:
    if isinstance(node, dict):
        return any(key in node for key in keys) or any(_has_key(v, *keys) for v in node.values())
    return isinstance(node, list) and any(_has_key(v, *keys) for v in node)


def _items(command, key) -> list:
    """The items of a command. What is no readable list counts as one item nothing is known about."""
    params = command.get("parameters")
    items = params.get(key) if isinstance(params, dict) and "resultOf" not in params else None
    return items if isinstance(items, list) else [None]


def _written_story(name, item) -> int | None:
    """The story index written in the item, in the field Tapir reads for this command. Only a whole number written
    in the batch itself counts: a resultOf reference, a text or a field under another name is no written story."""
    field = _NEW_ELEMENTS[name][1]
    floor = item.get(field) if field and isinstance(item, dict) else None
    return _whole(floor) if name == "CreateZones" else (floor if type(floor) is int else None)


def _refuse_unwritten_stories(commands: list[dict]) -> None:
    """Refuse the batch, before anything is sent, when a new element does not name its story. Where Archicad would
    put it then (current story, elevation, tool defaults) is not predicted. An item with a home story link relative
    to the current story must also be written out in full: a value taken from resultOf could decide its story."""
    found = []
    for i, c in enumerate(commands):
        name = c["command"]
        key, field = _NEW_ELEMENTS.get(name, (None, None))
        if not field:
            continue
        params = c.get("parameters")
        items = params.get(key) if isinstance(params, dict) and "resultOf" not in params else None
        if not isinstance(items, list):
            found.append(f"Command {i} ({name}): {key} is not a list written in the batch itself, so the story of "
                         f"its new elements cannot be read. Write the items out, each with {field}.")
            continue
        for n, item in enumerate(items):
            where = f"Command {i} ({name}), {key}[{n}]"
            if not isinstance(item, dict) or "resultOf" in item:
                found.append(f"{where}: the new element is not written out in the batch itself, so its story cannot "
                             f"be read. Write the item out, with {field}.")
                continue
            where += _item_label(item)
            if item.get(field) is None:
                found.append(f"{where}: no story is written. Add {field} with the story index.")
            elif _written_story(name, item) is None:
                found.append(f"{where}: {field} is {_short(item[field])}. It must be the story index as a whole number "
                             "written in the batch itself, not a reference or a text.")
            elif _relative_link(name, item) and _has_key(item, "resultOf"):
                found.append(f"{where}: the item sets a home story link that counts from the current story and takes "
                             "a value from a resultOf reference, so what decides its story cannot be read. With such "
                             "a link, write every value of the item in the batch itself.")
    if found:
        more = f" And {len(found) - 10} more." if len(found) > 10 else ""
        wall_z = _WALL_Z if any(c["command"] == "CreateWalls" for c in commands) else ""
        raise ac.ArchicadDataError(
            f"{' '.join(found[:10])}{more} Nothing was run. Every new element must name its story; the batch does not "
            "guess it from the current story or an elevation. Take the story index from get_stories, write it in the "
            f"field named above, then preview again.{wall_z}")


def _written_items(commands):
    """(command index, command name, item position, item, written story) of every new element that names its story."""
    for i, c in enumerate(commands):
        name = c["command"]
        key, field = _NEW_ELEMENTS.get(name, (None, None))
        if field:
            for n, item in enumerate(_items(c, key)):
                if (story := _written_story(name, item)) is not None:  # None: _validate refused the batch
                    yield i, name, n, item, story


def _story_row(index, stories) -> dict | None:
    return next((s for s in stories if _whole(s.get("index")) == index), None)


def _metres(value) -> float | None:
    """A finite number as Archicad gives it. A text or a yes/no value is no height."""
    return float(value) if type(value) in (int, float) and math.isfinite(value) else None


def _level(index, stories) -> float | None:
    return _metres((_story_row(index, stories) or {}).get("level"))


def _refuse_unknown_stories(commands, stories) -> None:
    """Refuse, before the trial run, when a new element names a story the project does not have, or when the stories
    cannot be read. A batch without new elements that name a story is not concerned."""
    items = list(_written_items(commands))
    if not items:
        return
    if not stories:
        raise ac.ArchicadDataError(_STORIES_UNREADABLE)
    found = [f"Command {i} ({name}), {_NEW_ELEMENTS[name][0]}[{n}]{_item_label(item)}: {_NEW_ELEMENTS[name][1]} is "
             f"{story}, which is no story of this project." for i, name, n, item, story in items
             if _story_row(story, stories) is None]
    if found:
        more = f" And {len(found) - 10} more." if len(found) > 10 else ""
        listed = [_story_text(_whole(s.get("index")), stories) for s in stories]
        rest = f", and {len(listed) - 30} more" if len(listed) > 30 else ""
        raise ac.ArchicadDataError(
            f"{' '.join(found[:10])}{more} Nothing was run. Stories of the project: {', '.join(listed[:30])}{rest}. Ask "
            "the user which story is meant, write its index, then preview again.")


def _check_written_stories(commands, was, now) -> None:
    """Refuse the apply when a story written for a new element is not the story of the preview any more. Tapir's
    floorId stays with a story while its index can go to another one. The level counts only for new walls: it decides
    their absolute elevation. Names and the levels of other stories do not matter."""
    items = list(_written_items(commands))
    if not items:
        return
    if not now:
        raise ac.ArchicadDataError(_STORIES_UNREADABLE)
    walls = {story for _, name, _, _, story in items if name == "CreateWalls"}
    found = []
    for story in sorted({story for *_, story in items}):
        before, after = _story_row(story, was) or {}, _story_row(story, now)
        named = _story_text(story, was)
        if after is None:
            found.append(f"{named} is not in the project any more.")
        elif before.get("floorId") != after.get("floorId"):
            found.append(f"{named} is another story now: {_story_text(story, now)}.")
        elif story in walls:
            old, new = _level(story, was), _level(story, now)
            if old is None or old != new:
                found.append(f"The level of {named} was {_level_text(old)} at preview and is {_level_text(new)} now, "
                             "which decides the elevation of the new walls.")
    if found:
        raise ac.ArchicadDataError(
            f"Stories written for new elements are not as they were at preview. {' '.join(found)} Nothing was written "
            "and the plan_token is used up. Check the stories, then preview again and ask for confirmation.")


def _level_text(level) -> str:
    return "unreadable" if level is None else f"{level!r} m"


def _item_label(item) -> str:
    """The id or name of an item, for a message that points to it."""
    label = item.get("id") if isinstance(item.get("id"), str) and item.get("id") else item.get("name")
    return f" ({label[:40]!r})" if isinstance(label, str) and label else ""


def _short(value) -> str:
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def _relative_link(name, item) -> bool:
    """True when the item sets a home story link that counts from the current story, or can inherit one from the tool
    or a favorite. Only a new wall or Zone with newCreationMode false written out is known to keep its written story."""
    link = item.get("linkToSettings")
    mode = link.get("newCreationMode") if isinstance(link, dict) and "resultOf" not in link else None
    if name in _ABSOLUTE_LINK_COMMANDS and mode is False:
        return False
    return _has_key(item, *_LINK_KEYS) or name == "CreateZones" and bool(item.get("favoriteName"))


def _new_elements(commands):
    """(command index, story written in the item or None, basis, item) of each new element. basis is written;
    home_story_link when a link relative to the current story stands beside the written story; owner_wall for a door
    or window, which has no story field; copy; unknown for an item that cannot be read, which _validate refuses."""
    for i, c in enumerate(commands):
        name = c["command"]
        if name in _COPIES:
            for item in _items(c, _COPIES[name]):
                if not isinstance(item, dict) or item.get("copy", False) is not False:
                    yield i, None, "copy", item
        elif name in _NEW_ELEMENTS:
            key, field = _NEW_ELEMENTS[name]
            for item in _items(c, key):
                if field is None:
                    yield i, None, "owner_wall", item
                elif not isinstance(item, dict) or "resultOf" in item:
                    yield i, None, "unknown", item
                elif _relative_link(name, item):
                    yield i, None, "home_story_link", item
                else:
                    story = _written_story(name, item)
                    yield i, story, "written" if story is not None else "unknown", item


def _copy_report(commands, answers) -> dict:
    """Tapir answers a copy with success only, without the GUID of the copy, so nothing can be read back for it."""
    items = []
    for index, command in enumerate(commands):
        if command["command"] not in _COPIES:
            continue
        try:
            command = command | {"parameters": _resolved(command.get("parameters", {}), answers, index)}
        except (ac.ArchicadDataError, KeyError, TypeError, IndexError, ValueError):
            pass  # Keep literal source IDs even if part of the response could not be resolved.
        for _, _, basis, item in _new_elements([command]):
            if basis != "copy":
                continue
            try:
                source = _resolved(item.get("elementId"), answers, index) if isinstance(item, dict) else None
            except (ac.ArchicadDataError, KeyError, TypeError, IndexError, ValueError):
                source = None
            items.append(_literal_guid(source))
    if not items:
        return {}
    note = (f"Copies were requested ({len(items)}), but they could not be listed or checked: Tapir does not return "
            "their GUIDs. They are missing from created and their story could not be read back, so the batch is reported "
            "as unverified, not as success. The source elements can be in no_visible_change; that does not mean that no "
            "copy was made. Ask the user to look at them in Archicad.")
    unknown = items.count(None)
    if unknown:
        note += f" For {unknown} requested copy item(s), the source is unknown."
    sources = _shown("sources", list(dict.fromkeys(g for g in items if g)))
    if sources["sources_omitted"]:
        note += f" {sources['sources_omitted']} sources are omitted from the list; tell the user how many."
    return {"copies_not_checked": {"requested": len(items), **sources, "sources_unknown": unknown, "note": note}}


def _outside_items(command):
    """The command without the item list of a new element command: _new_elements judges the links inside it."""
    params = command.get("parameters")
    if command["command"] not in _NEW_ELEMENTS or not isinstance(params, dict):
        return command
    return {key: value for key, value in params.items() if key != _NEW_ELEMENTS[command["command"]][0]}


def _bound_to_current_story(commands) -> bool:
    """True when the batch makes a door, a window or a copy, which have no story field, or sets a home story link
    (relative to the current story). Every other new element names its story, or _validate refused the batch."""
    return any(story is None for _, story, _, _ in _new_elements(commands)) or _has_key(
        [_outside_items(c) for c in commands], *_LINK_KEYS)


def _literal_guid(value):
    guid = value.get("guid") if isinstance(value, dict) and "resultOf" not in value else None
    return guid.lower() if isinstance(guid, str) else None


def _opening_hosts(commands):
    """Find literal walls and direct resultOf references to a wall created earlier in the batch."""
    hosts = {}
    for i, command in enumerate(commands):
        name = command["command"]
        if name not in _OPENINGS:
            continue
        hosts[i] = []
        for item in _items(command, _NEW_ELEMENTS[name][0]):
            owner = item.get("ownerWallId") if isinstance(item, dict) and "resultOf" not in item else None
            if guid := _literal_guid(owner):
                hosts[i].append((guid, None))
                continue
            direct = isinstance(owner, dict) and "resultOf" in owner
            reference = owner if direct else (owner.get("guid") if isinstance(owner, dict) else None)
            ref = reference.get("resultOf") if isinstance(reference, dict) else None
            index, path = (ref.get("commandIndex"), ref.get("path")) if isinstance(ref, dict) else (None, None)
            target = r"elements\[[0-9]+\]\.elementId" + ("" if direct else r"\.guid")
            if (type(index) is int and 0 <= index < i and commands[index]["command"] == "CreateWalls"
                    and isinstance(path, str) and re.fullmatch(target, path)):
                hosts[i].append((None, index))
                continue
            raise ac.ArchicadDataError("Could not determine the opening's host wall before the batch. Give an "
                                       "ownerWallId GUID or reference elements[0].elementId from an earlier "
                                       "CreateWalls command, then preview again.")
    return hosts


def _story_label(index, stories) -> dict | None:
    return None if index is None else {
        "index": index, "name": next((s.get("name") for s in stories if s.get("index") == index), None)}


def _story_text(index, stories) -> str:
    name = (_story_label(index, stories) or {}).get("name")
    return f"{name} (index {index})" if name else f"index {index}"


def _host_walls_changed(walls, now, was_stories, now_stories) -> str:
    """The refusal when host walls of new doors and windows are not as they were at preview."""
    changes = []
    for guid, row in list(walls.items())[:10]:
        before, after = _whole(row.get("floorIndex")), _whole(now[guid].get("floorIndex"))
        changes.append(f"wall {guid} was on {_story_text(before, was_stories)} at preview and is on "
                       f"{_story_text(after, now_stories)} now" + (", but was moved or changed" if before == after else ""))
    more = f"; and {len(walls) - 10} more" if len(walls) > 10 else ""
    return (f"Host walls of new doors or windows changed since the preview: {'; '.join(changes)}{more}. Nothing was "
            "written and the plan_token is used up. Check the walls, then preview again and ask for confirmation.")


def _new_element_stories(commands, previewed, answers, state) -> dict:
    """The story of the new elements of the batch, grouped by command, story and what decides it: the story written
    in the item, or for a door or window the story its host wall is on now. No story is given for a copy, for an item
    with a home story link, for an opening in a wall the same batch creates, or for an element that another command of
    the batch, before or after, may move or put on another story, itself or its host wall."""
    current, stories = state["story"], state["stories"]
    hosts = _opening_hosts(commands)
    created: dict[int, list] = {}
    for i, story, basis, item in _new_elements(previewed):
        created.setdefault(i, []).append((story, basis, item))
    rows = []
    for i, items in created.items():
        for n, (story, basis, item) in enumerate(items):
            guid = source = None
            wall_changed = ()
            changed = () if basis == "copy" else _changed_by(previewed, i, _created_guids(answers, i, n, len(items)))
            if i in hosts:
                guid, source = hosts[i][n]
                story = _whole(state["elements"].get(guid, {}).get("floorIndex"))
                wall = guid or (_literal_guid(item.get("ownerWallId")) if isinstance(item, dict) else None)
                wall_changed = tuple(j for j in _changed_by(previewed, i, [wall]) if j != source)
                basis = "owner_wall_command" if guid is None else "owner_wall_changed" if wall_changed else "owner_wall"
            if changed and basis not in ("owner_wall_command", "owner_wall_changed"):
                basis = "changed_in_batch"
            rows.append((i, basis, None if changed or wall_changed else story, guid, source, wall_changed, changed))
    groups: dict[tuple, int] = {}
    for row in rows:
        groups[row] = groups.get(row, 0) + 1
    return {"current_story": _story_label(current, stories),
            "bound_to_current_story": state["bound"],
            "stories": [{"commandIndex": i, "command": commands[i]["command"], "count": count,
                         "story": _story_label(story, stories), "basis": basis}
                        | ({"owner_wall_guid": guid} if guid else {})
                        | ({"owner_wall_command_index": source} if source is not None else {})
                        | ({"owner_wall_changed_by_command_indexes": list(wall_changed)} if wall_changed else {})
                        | ({"changed_by_command_indexes": list(changed)} if changed else {})
                        for (i, basis, story, guid, source, wall_changed, changed), count in groups.items()]}


def _wall_bottoms(commands, resolved, answers, stories) -> list[dict]:
    """The bottom of every new wall as an absolute elevation, or None and why it is not known. Tapir 3.0.0 and 3.2.0
    (CreateWallsCommand::SetTypeSpecificParameters) set the bottom offset of a wall with a written floorIndex to
    zCoordinate, 0 when it is not written, after the tool defaults and the favorite, so neither brings an offset in."""
    rows = []
    for i, name, n, item, story in _written_items(commands):
        if name != "CreateWalls":
            continue
        level, z = _level(story, stories), item.get("zCoordinate", 0.0)
        count = len(_items(commands[i], "wallsData"))
        changed = _changed_by(resolved, i, _created_guids(answers, i, n, count))
        reason = None
        if changed:
            named = " and ".join(f"command {j} ({commands[j]['command']})" for j in changed)
            reason = f"Changed in the same batch by {named}, which may move the wall."
        elif _relative_link(name, item):
            reason = "The item sets a home story link that counts from the current story and can decide the story."
        elif "bottomOffset" in item:
            reason = "The item also writes bottomOffset, which would replace zCoordinate."
        elif _has_key(z, "resultOf"):
            reason = "zCoordinate is a resultOf reference; its value is not written in the batch."
        elif _metres(z) is None:
            reason = f"zCoordinate is {_short(z)}, which is no height in metres."
        elif level is None:
            reason = "The level of the written story could not be read. The batch cannot be applied like this."
        row = {"commandIndex": i, "item": n}
        if isinstance(item.get("id"), str) and item["id"]:
            row["id"] = item["id"]
        row |= {"story": _story_label(story, stories) | {"level_m": level}, "zCoordinate": item.get("zCoordinate"),
                "bottom_elevation_m": None if reason else round(level + z, 6)}
        if "zCoordinate" not in item:
            row["zCoordinate_note"] = "Not written: Tapir uses 0, the level of the written story."
        if reason:
            row["reason"] = reason
        rows.append(row | ({"changed_by_command_indexes": list(changed)} if changed else {}))
    return rows


def _wall_elevations(rows) -> dict:
    """The walls of the preview, at most SHOWN one by one, and all of them grouped by story and elevation."""
    groups: dict[tuple, dict] = {}
    for row in rows:
        key = (row["story"]["index"], row["bottom_elevation_m"], row.get("reason"))
        group = groups.setdefault(key, {"story": row["story"], "bottom_elevation_m": row["bottom_elevation_m"],
                                        "count": 0} | ({"reason": row["reason"]} if "reason" in row else {}))
        group["count"] += 1
    return {"walls": rows[:SHOWN], "walls_total": len(rows), "walls_omitted": max(0, len(rows) - SHOWN),
            "groups": list(groups.values())}


def _wall_note(elevations) -> str:
    note = (_WALL_Z + " Before asking for confirmation, tell the user the absolute bottom elevation of the new walls "
            "from wall_elevations.groups, which counts all of them, in metres above project zero. Where "
            "bottom_elevation_m is null, say that it is not known and give the reason. apply_command_batch refuses the "
            "batch when the level of a story written for a new wall has changed, and after the write it reads the "
            "bottom of every new wall back; a difference, or a wall that cannot be compared, is no success.")
    if elevations["walls_omitted"]:
        note += (f" {elevations['walls_omitted']} walls are omitted from wall_elevations.walls; tell the user how many. "
                 "wall_elevations.groups includes them.")
    return note


# These only write data of an element and cannot move it or change its story.
_KEEPS_PLACE = {"SetPropertyValuesOfElements", "SetClassificationsOfElements"}


def _created_guids(answers, index, position, count) -> list[str]:
    """The GUID the trial run gave the item at this position, or all of the command when they do not match the items."""
    response = answers[index].get("response") if index < len(answers) else None
    rows = response.get("elements") if isinstance(response, dict) else None
    own = _element_guids(rows[position]) if isinstance(rows, list) and len(rows) == count else []
    return own or _element_guids(response)


def _changed_by(commands, index, guids) -> tuple[int, ...]:
    """The commands other than index, before or after it, that write to one of these elements and may move it or change
    its story. A copy leaves its source in place."""
    found = []
    for i, command in enumerate(commands):
        name = command["command"]
        if i == index or name in _KEEPS_PLACE:
            continue
        written = command if name not in _COPIES else [
            item for item in _items(command, _COPIES[name]) if not (isinstance(item, dict) and item.get("copy") is True)]
        if set(guids) & set(_element_guids(written)):
            found.append(i)
    return tuple(found)


def _check_story(previewed, current, stories) -> None:
    """For a batch bound to the current story: refuse when that is not the story of the preview any more."""
    if current is None:
        raise ac.ArchicadDataError(_STORY_UNREADABLE)
    if current != previewed:
        was, now = _story_text(previewed, stories), _story_text(current, stories)
        raise ac.ArchicadDataError(
            f"The current story was {was} at preview and is {now} now. The batch creates a door, a window or a copy, "
            "which have no story field, or sets a home story link, so the result could be on another story than "
            f"previewed. Nothing was written and the plan_token is used up. Switch Archicad back to {was}, or stay on "
            f"{now} if the elements belong there, then preview again and ask for confirmation.")


def _with_home_story(row: dict, current: int) -> dict:
    """The row with every homeStoryDifference (home story minus current story) replaced by the home story itself.
    A link that does not lead to the element's floorIndex is kept as read together with the current story, so it only
    matches while the same story is current."""
    home = _whole(row.get("floorIndex"))

    def walk(node):
        if isinstance(node, list):
            return [walk(v) for v in node]
        if not isinstance(node, dict):
            return node
        out = {k: walk(v) for k, v in node.items()}
        if "homeStoryDifference" in node:
            difference = _whole(node["homeStoryDifference"])
            if home is not None and difference is not None and current + difference == home:
                del out["homeStoryDifference"]
                out["homeStory"] = home
            else:
                out["currentStory"] = current
        return out

    return walk(row)


def _state(gw, port, commands):
    """What the batch refers to: elements as read, and the same rows without values relative to the current story
    (compared), which are the ones to compare between two reads."""
    hosts = {guid for openings in _opening_hosts(commands).values() for guid, _ in openings if guid}
    referenced = _element_guids(commands)
    guids = list(dict.fromkeys([*referenced, *sorted(hosts)]))
    bound = _bound_to_current_story(commands)
    needed = guids or bound or any(True for _ in _new_elements(commands))
    story, stories = _story_settings(gw, port) if needed else (None, [])
    if bound and story is None:
        raise ac.ArchicadDataError(_STORY_UNREADABLE)
    try:
        elements = copy.deepcopy(dict(zip(guids, ac.details_of(gw, port, guids, FIELDS) if guids else [])))
    except Exception as error:
        if not hosts:
            raise
        raise ac.ArchicadDataError("Could not read the opening host wall. Nothing was written. Check the wall "
                                   "and preview again.") from error
    for guid in sorted(hosts):
        row = elements.get(guid, {})
        if row.get("type") != "Wall" or _whole(row.get("floorIndex")) is None or not isinstance(row.get("details"), dict):
            raise ac.ArchicadDataError(f"Could not read host wall {guid} and its home story. Nothing was written. "
                                       "Check the wall and preview again.")
    compared = elements
    if _has_key(list(elements.values()), "homeStoryDifference"):
        story_after = _current_story(gw, port)
        if story is None or story_after is None:
            raise ac.ArchicadDataError("Could not read the current story, which the home story of the elements is "
                                       "counted from. The batch was not applied. Preview again.")
        if story != story_after:
            raise ac.ArchicadDataError("The current story changed while the elements were being read. The batch was "
                                       "not applied. Preview again.")
        compared = {g: _with_home_story(row, story) for g, row in elements.items()}
    return {"elements": elements, "compared": compared, "story": story, "stories": stories, "bound": bound,
            "host_walls": sorted(hosts - set(referenced)), "hosts": sorted(hosts),
            "properties": _read_properties(gw, port, _property_writes(commands))}


def _same_model(a, b) -> bool:
    return all(a[key] == b[key] for key in ("compared", "properties", "project"))


@dataclass
class _BatchPlan:
    commands: list
    undo_name: str
    elements: dict
    properties: dict
    story: int | None = field(compare=False)  # checked on its own, so that the refusal can name the stories
    stories: list = field(compare=False)  # for the story names in a refusal


def _batch_plan(commands, undo_name, state):
    return _BatchPlan(commands, undo_name, state["compared"], state["properties"],
                      state["story"] if state["bound"] else None, state["stories"])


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


def _prepare(gw, port, commands, undo_name, was=None) -> tuple[list[dict], str, dict]:
    """Read and check what the batch refers to. was: the stories of the preview, when this is the apply."""
    commands = _validate(commands)
    project = _project(gw, port)
    state = _state(gw, port, commands)
    if _project(gw, port) != project:
        raise ac.ArchicadDataError(STALE_PREVIEW)
    state["project"] = project
    if was is None:
        _refuse_unknown_stories(commands, state["stories"])
    else:  # before anything else is compared, so that the refusal can name the story and its levels
        _check_written_stories(commands, was, state["stories"])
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
    try:
        left = _exists(gw, port, [g for g in _element_guids(answers) if g not in known])
        snapshot = _state(gw, port, commands) | {"project": _project(gw, port)}
    except Exception as error:
        reason = str(error).replace("Nothing was written. ", "").removesuffix(" Nothing was written.")
        raise ac.ArchicadDataError(
            "The trial run was sent, but Archicad could not confirm that it was rolled back. "
            "Check the model and undo in Archicad (Ctrl+Z) if needed. Do not apply this batch. "
            f"Verification error ({type(error).__name__}): {reason}"
        ) from error
    if left or not _same_model(snapshot, before):
        raise ac.ArchicadDataError("The model is not the same after the trial run, so the rollback was not complete. "
                                   "Check the model and undo in Archicad (Ctrl+Z). Do not apply this batch.")
    if before["bound"] and snapshot["story"] != before["story"]:
        raise ac.ArchicadDataError("The current story changed during the trial run, which was rolled back; nothing "
                                   "changed. Stay on the story where the new elements belong and preview again.")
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
    placed = _new_element_stories(commands, previewed, answers, before)
    if placed["stories"]:
        out["new_elements"] = placed
    story_note = ""
    if before["bound"]:
        story_note = (f" The current story is {_story_text(before['story'], before['stories'])}. The batch creates a "
                      "door, a window or a copy, which have no story field, or sets a home story link, so "
                      "apply_command_batch refuses the batch when another story is current then.")
    if placed["stories"]:
        story_note += (" Tell the user the story of the new elements from new_elements before asking for "
                       "confirmation; where story is null, say that it could not be determined. After the write, "
                       "apply_command_batch reads the story of every new element back and compares it with the written "
                       "one, a door or window with the story of its host wall; a difference or an unreadable story is "
                       "reported and is no success. Copies cannot be read back.")
    if res.get("success") is True and (bottoms := _wall_bottoms(commands, previewed, answers, before["stories"])):
        out["wall_elevations"] = _wall_elevations(bottoms)
        story_note += _wall_note(out["wall_elevations"])
    for row in placed["stories"]:
        source = row.get("owner_wall_command_index")
        by = sorted({*([] if source is None else [source]), *row.get("owner_wall_changed_by_command_indexes", []),
                     *row.get("changed_by_command_indexes", [])})
        if by:
            wall = (f" in wall {row['owner_wall_guid']}" if "owner_wall_guid" in row else
                    f" in walls created by command {source}" if source is not None else "")
            named = " and ".join(f"command {i} ({commands[i]['command']})" for i in by)
            story_note += (f" No story is shown for {row['count']} new element(s) of command {row['commandIndex']} "
                           f"({row['command']}){wall}: another command of this batch creates or may change the element "
                           f"or its host wall. Their story is decided by {named} and was not checked. Say so; do not "
                           "report it as checked. It is read back after the write.")
    if not res.get("success"):
        return out | {"failure": res.get("failure"), "plan_token": None,
                      "note": ("The trial run failed and was rolled back; nothing changed. Fix the command and "
                               "preview again." + _result_of_failure_note(res) + omitted_note)}
    plan = _batch_plan(commands, undo_name, before)
    token = issue_preview(gw, port, before["project"], "command_batch", (commands, undo_name), plan, store=_previews)
    return out | {"plan_token": token,
                  "note": ("Archicad ran the batch and rolled it back; nothing changed. GUIDs in trial_answers no longer "
                           "exist. Show the user what will change. apply_command_batch runs the commands of this "
                           "preview and takes none itself." + SINGLE_USE_NOTE
                           + story_note + omitted_note + delete_note)}


def _shown(name: str, rows: list) -> dict:
    """At most SHOWN entries of a list, with the number of all of them and of those left out."""
    return {name: rows[:SHOWN], f"{name}_total": len(rows), f"{name}_omitted": max(0, len(rows) - SHOWN)}


def _omitted_note(result) -> str:
    left_out = [f"{count} from {key.removesuffix('_omitted')}" for key, count in result.items()
                if key.endswith("_omitted") and count]
    if not left_out:
        return ""
    return (f" Each list of the read-back has at most {SHOWN} entries. Omitted: {', '.join(left_out)}. The result was "
            "judged from all of them; tell the user the totals (the fields ending in _total) and how many are omitted.")


def _property_checks(writes, values):
    """Differences that were read come before values that could not be confirmed, so a cut list shows them first."""
    mismatches, unconfirmed, failures = [], [], []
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
        (unconfirmed if reason else mismatches).append(mismatch)
    return mismatches + unconfirmed, failures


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


def _story_targets(commands, resolved, answers):
    """Each new element whose story is read back: command index, item position, the GUID Tapir answered (None when
    the answer does not give one for this item), the story written for it, and for a door or window, which has no
    story field, the GUID of its host wall as the batch sent it. Copies are not here: Tapir returns no GUID for them."""
    for i, command in enumerate(commands):
        name = command["command"]
        if name not in _NEW_ELEMENTS:
            continue
        key, field = _NEW_ELEMENTS[name]
        items, sent = _items(command, key), _items(resolved[i], key)
        response = answers[i].get("response")
        made = response.get("elements") if isinstance(response, dict) else None
        aligned = isinstance(made, list) and len(made) == len(items)
        for n, item in enumerate(items):
            target = {"commandIndex": i, "command": name, "item": n, "opening": field is None,
                      "guid": _literal_guid(made[n].get("elementId")) if aligned and isinstance(made[n], dict) else None}
            if field:
                yield target | {"story": _written_story(name, item)}
            else:
                owner = sent[n].get("ownerWallId") if n < len(sent) and isinstance(sent[n], dict) else None
                yield target | {"wall": _literal_guid(owner)}


def _story_checks(targets, rows, deleted, stories) -> dict:
    """Compare the story each new element is on with the story written for it, and a door or window with the story
    its host wall is on after the write. A story that cannot be read is no success either. An element the batch
    deleted again, or one that is listed as created_but_missing, is not judged a second time."""
    checked, mismatches, unreadable = 0, [], []
    for target in targets:
        guid, where = target["guid"], {k: target[k] for k in ("commandIndex", "command", "item")}
        if guid in deleted or (guid and "error" in rows[guid]):
            continue
        expected, reason = target.get("story"), None
        if guid is None:
            reason = "Tapir returned no GUID for this new element, so its story could not be read."
        elif target["opening"]:
            wall = target["wall"]
            wall_row = rows.get(wall) if wall else None
            expected = _whole(wall_row.get("floorIndex")) if wall_row and "error" not in wall_row else None
            if wall is None:
                reason = "The host wall could not be told from the batch answers, so the story could not be compared."
            elif expected is None:
                reason = f"The story of host wall {wall} could not be read."
        actual = _whole(rows[guid].get("floorIndex")) if guid else None
        if not reason and expected is None:
            reason = "No story was written for this new element."
        if not reason and actual is None:
            reason = "Archicad returned no story for this new element."
        owner = {"owner_wall_guid": target["wall"]} if target.get("wall") else {}
        if reason:
            unreadable.append(where | {"guid": guid, "reason": reason} | owner)
        elif actual != expected:
            mismatches.append(where | {"guid": guid, "expected": _story_label(expected, stories),
                                       "read_back": _story_label(actual, stories)} | owner)
        else:
            checked += 1
    return {"stories_checked": checked, "story_mismatch": mismatches, "story_unreadable": unreadable}


def _wall_checks(gw, port, bottoms, targets, rows, deleted) -> dict:
    """Compare the bottom of each new wall with the elevation of the preview. Tapir gives bottomOffset above the
    wall's own home story (the reading of heights.wall_base), so the level of the story read back is added, from the
    stories as they are after the write. A wall whose elevation the preview did not know is not counted as checked."""
    if not bottoms:
        return {}
    guids = {(t["commandIndex"], t["item"]): t["guid"] for t in targets}
    stories = _story_settings(gw, port)[1]
    checked, mismatches, unverified = 0, [], []
    for bottom in bottoms:
        guid = guids.get((bottom["commandIndex"], bottom["item"]))
        if guid in deleted or (guid and "error" in rows[guid]):
            continue  # deleted again by the batch, or listed as created_but_missing
        row = rows[guid] if guid else {}
        expected, level = bottom["bottom_elevation_m"], _level(_whole(row.get("floorIndex")), stories)
        details = row.get("details")
        offset = _metres(details.get("bottomOffset")) if isinstance(details, dict) else None
        actual = None if level is None or offset is None else round(level + offset, 6)
        if guid is None:
            reason = "Tapir returned no GUID for this new wall, so its bottom could not be read."
        elif expected is None:
            reason = f"The preview could not tell the elevation. {bottom['reason']}"
        elif offset is None:
            reason = "Archicad returned no bottom offset for this new wall."
        elif level is None:
            reason = "The level of the story this new wall is on could not be read."
        else:
            reason = None
        found = {"commandIndex": bottom["commandIndex"], "item": bottom["item"], "guid": guid,
                 "expected_m": expected, "read_back_m": actual}
        if reason:
            unverified.append(found | {"reason": reason})
        elif abs(actual - expected) > WALL_BOTTOM_TOLERANCE_M + 1e-9:
            mismatches.append(found)
        else:
            checked += 1
    return {"wall_elevations_checked": checked, "wall_elevation_mismatch": mismatches,
            "wall_elevation_unverified": unverified}


def _verify(gw, port, commands, before, answers, copies=0):
    resolved = _resolve_commands(commands, answers)
    deleted = set(_element_guids([c for c in resolved if c["command"] == "DeleteElements"]))
    created = [g for g in _element_guids(answers) if g not in before["elements"] and g not in deleted]
    targets = list(_story_targets(commands, resolved, answers))
    walls = [t["wall"] for t in targets if t.get("wall")]
    news = [t["guid"] for t in targets if t["guid"]]
    affected = list(dict.fromkeys([*before["elements"], *created, *sorted(deleted), *news, *walls]))
    rows = _read_elements(gw, port, affected, FIELDS)
    still_there = sorted(g for g in deleted if "error" not in rows[g])
    lost = [g for g in before["elements"] if g not in deleted and "error" in rows[g]]
    missing = [g for g in created if "error" in rows[g]]
    writes = {pair: value for pair, value in _property_writes(resolved).items() if pair[0] not in deleted}
    readable = {pair: value for pair, value in writes.items() if pair[0] not in lost and pair[0] not in missing}
    mismatches, failures = _property_checks(readable, _read_properties(gw, port, readable))
    stories = _story_checks(targets, rows, deleted, before["stories"])
    failures += [f"Command {row['commandIndex']} ({row['command']}), item {row['item']}: {row['reason']}"
                 for row in stories["story_unreadable"]]
    walls_read = _wall_checks(gw, port, _wall_bottoms(commands, resolved, answers, before["stories"]), targets, rows,
                              deleted)
    failures += [f"Command {row['commandIndex']} (CreateWalls), item {row['item']}: bottom elevation not checked. "
                 f"{row['reason']}" for row in walls_read.get("wall_elevation_unverified", [])]
    if copies:
        failures.append(f"The story of {copies} requested copy item(s) could not be read back: Tapir does not return "
                        "the GUID of a copy.")
    wrote_props = {e for e, _ in writes}
    unchanged = [g for g, row in before["elements"].items()
                 if g not in deleted and g not in wrote_props and g not in before["host_walls"] and rows[g] == row]
    found = {"created": sorted(set(created) - set(missing)), "created_but_missing": missing,
             "deleted_but_present": still_there, "unexpectedly_missing": lost, "property_mismatch": mismatches,
             "no_visible_change": unchanged, "read_back_errors": failures, **stories, **walls_read}
    # Judged from the full lists; only what is returned is cut.
    verification = ("unverified" if failures else
                    "mismatch" if missing or still_there or lost or mismatches or stories["story_mismatch"]
                    or walls_read.get("wall_elevation_mismatch") else "checked")
    listed = {}
    for name, value in found.items():
        listed |= _shown(name, value) if isinstance(value, list) else {name: value}
    return {**listed, "verification": verification,
            "not_checked": ("Elements in no_visible_change read the same as before; look at them in Archicad. Of new "
                            "elements, only their existence, their story and the bottom elevation of walls are read "
                            "back; copies are not read back at all. Other requested values than properties, and layer, classification or property "
                            "definitions, are not compared one by one.")}


def apply_command_batch_impl(gw: ArchicadGateway, port: int, plan_token_: str, *, allow_delete: bool = False) -> dict:
    with apply_preview(gw, port, plan_token_, "command_batch", store=_previews) as run:
        expected = run.previewed()
        commands, undo_name, before = _prepare(gw, port, *run.inputs, was=expected.stories)
        walls = {g: expected.elements[g] for g in before["hosts"] if before["compared"][g] != expected.elements[g]}
        if walls:  # the refusal names the walls
            raise ac.ArchicadDataError(_host_walls_changed(walls, before["compared"], expected.stories,
                                                           before["stories"]))
        plan = _batch_plan(commands, undo_name, before)
        if plan != expected:
            raise ac.ArchicadDataError(STALE_PREVIEW)
        if before["bound"]:
            _check_story(expected.story, before["story"], before["stories"])
        confirmation_error = None
        if any(c["command"].startswith("Delete") for c in commands) and not allow_delete:
            confirmation_error = ("The batch deletes data. Ask the user to approve the deletion explicitly, then "
                                  "pass allow_delete=true.")
        run.consume(plan, writes=len(commands), confirmation_error=confirmation_error)
        run.sends_later = True
    try:
        return _apply_claimed(gw, port, run, commands, undo_name, before, expected)
    finally:
        run.outcome.closed = True


def _apply_claimed(gw, port, run, commands, undo_name, before, expected) -> dict:
    # The token is claimed: from here on nothing makes it usable again, and a refusal says that it is used up.
    if before["bound"] or any(True for _ in _written_items(commands)):
        # Tapir cannot do these checks inside the write batch.
        current, stories = _story_settings(gw, port)
        _check_project_before_sending(run)  # the last read: the comparisons below ask Archicad nothing
        _check_written_stories(commands, expected.stories, stories)
        if before["bound"]:
            _check_story(expected.story, current, stories)
    # Without the read of the stories, the project check of run.consume is the last read before sending.
    return _execute(gw, port, run, commands, undo_name, before)


def _check_project_before_sending(run) -> None:
    """The project check of the shared write flow, once more after the token is claimed: reading the stories took
    another round trip, in which the user can open another project."""
    try:
        run.check_project()
    except Exception as error:
        what = ("The open project is not the one of the preview any more." if str(error) == STALE_PREVIEW else
                f"Could not read which project is open ({type(error).__name__}: {error}).")
        raise ac.ArchicadDataError(f"{what} Nothing was written and the plan_token is used up. Check which project is "
                                   "open in Archicad, then preview again and ask for confirmation.") from error


def _execute(gw, port, run, commands, undo_name, before):
    params = {"commands": commands, "undoName": undo_name}
    check_model = CHECK_MODEL
    run.mark_sent(len(commands))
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
        if known_failure:
            for _ in commands:
                run.answered(None)
        note = "Archicad reported that no changes were kept. Preview again." if known_failure else check_model
        return {"success": False, "written": False if known_failure else None, "batch_response": res,
                "failure": res.get("failure"), "rolled_back": rolled_back,
                "note": note + _result_of_failure_note(res)} | (
                    {} if known_failure else {"verification": "unverified"})

    for index in range(len(commands)):
        run.answered(f"command {index}")
    answers = res.get("results")
    undo = f"If you need to revert the batch, check Archicad's Undo menu for '{undo_name}' before pressing Ctrl+Z."
    result = {"written": True, "undo_name": undo_name, "answers": answers, "batch_response": res}
    copies = _copy_report(commands, answers)
    if copies:
        result |= copies
        undo = f"{copies['copies_not_checked']['note']} {undo}"
    try:
        if not isinstance(answers, list) or [a.get("command") for a in answers] != [c["command"] for c in commands]:
            raise ac.ArchicadDataError("ExecuteCommands did not return one answer per command in order.")
        if _project(gw, port) != before["project"]:
            raise ac.ArchicadDataError("The project changed before read-back.")
        requested = copies["copies_not_checked"]["requested"] if copies else 0
        checks = _verify(gw, port, commands, before, answers, requested)
        if _project(gw, port) != before["project"]:
            raise ac.ArchicadDataError("The project changed during read-back.")
        result.update(checks)
    except Exception as error:  # keep the upstream write receipt when verification fails
        result.update(_shown("read_back_errors", [f"{type(error).__name__}: {error}"]), verification="unverified")
    omitted = _omitted_note(result)
    if result["verification"] == "unverified":
        return result | {"success": False, "note": f"Archicad applied the batch, but read-back was incomplete. "
                                                   f"{undo} {check_model}{omitted}"}
    return result | {"success": result["verification"] == "checked", "note": undo + omitted}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_command_batch(port: int, commands: list[dict[str, Any]], undo_name: str | None = None) -> dict[str, Any]:
        """Trial-run a batch of Tapir write commands and roll it back, for work no dedicated tool covers.
        commands: [{"command": "MoveElements", "parameters": {...}}, ...] in Tapir's own format, 1-50 of the
        commands ExecuteCommands supports (create, modify, move, delete elements; layers; properties;
        classifications). A value may be {"resultOf": {"commandIndex": 0, "path": "elements[0].elementId"}}.
        A property write with valueStatus Default or UserUndefined must not carry propertyValue; both tools refuse it.
        Archicad briefly runs the batch and rolls it back. The preview distinguishes literal text, undefined values
        and requests to restore defaults. It lists up to 100 elements and 100 property changes, with totals and
        omitted counts. Every new element must name its story as a whole number in its item: floorInd for arcs,
        circles, hatches, hotspots, lines, polylines and splines, floorIndex for the other elements. Without it the
        batch is refused before anything runs; a story is never guessed from the current story or an elevation. A
        story index the project does not have is refused too, before the trial run, with the stories it has.
        For CreateWalls, zCoordinate is the height above the written story, not an absolute elevation (0 if not
        written). wall_elevations gives the absolute bottom elevation in metres: up to 100 walls one by one, and all
        of them in groups by story and elevation. Tell the user these elevations before asking for confirmation;
        bottom_elevation_m is null with a reason where it is not known.
        Doors and windows have no story field: give ownerWallId, they go on the story of that wall, which is read
        and bound (owner_wall_guid); apply refuses when the wall changed. new_elements gives the story of new
        elements. With a door, a window, a copy or a home story link in the batch, apply refuses when another story
        is current by then. A host wall made by the same batch is named by owner_wall_command_index and is not
        checked. When another command of the batch, before or after, touches a new element
        (changed_by_command_indexes) or its host wall (owner_wall_changed_by_command_indexes), story is null and was
        not checked. The returned commands are names.
        Review the original commands input for full details: apply runs exactly those and takes none itself.
        Its single-use plan_token binds this project, port and server process.
        Prefer the dedicated preview tools when one fits."""
        _validate(commands)  # before the gateway: creating it can already query Archicad
        return preview_command_batch_impl(gateway_provider(), port, commands, undo_name)

    def apply_command_batch(port: int, plan_token: str, allow_delete: bool = False) -> dict[str, Any]:
        """Run a batch exactly as previewed, as one undo step, then read the elements back. Call only after the user
        confirmed the preview. The plan_token is consumed before dispatch. If the write result is unknown, check
        the model before previewing again. Check verification first. Incomplete read-back keeps the batch response
        and reports unverified. Detailed read-back fields may be absent. The story of every new element is read back
        and compared with the written one, a door or window with its host wall: story_mismatch and story_unreadable
        name the elements, and either one is no success. Each list has at most 100 entries, with <list>_total and
        <list>_omitted next to it; success and verification count all of them, so report the totals. The bottom of
        every new wall is read back too and compared with the elevation of the preview (1 mm):
        wall_elevation_mismatch and wall_elevation_unverified name the walls, and either one is no success. Copies cannot be listed or read back, so a batch with
        copies is reported as unverified: tell the user what copies_not_checked says. Refused when a host wall
        changed since the preview, a story written for a new element is gone or is another one, the level of a
        story written for a new wall changed, or the current story for a batch bound to it.
        Set allow_delete only when the user explicitly approved deleting."""
        return apply_command_batch_impl(gateway_provider(), port, plan_token, allow_delete=allow_delete)

    return add_tools(server, [
        (preview_command_batch, "Preview Command Batch"),
        (apply_command_batch, "Apply Command Batch"),
    ])
