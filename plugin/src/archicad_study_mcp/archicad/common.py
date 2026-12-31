"""Shared Archicad access helpers. All take a gateway and a port."""

from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable, Iterator

from archicad_study_mcp.connection import ArchicadGateway

BATCH = 500
GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class ArchicadDataError(RuntimeError):
    """The model answered, but the data cannot be used as asked."""


def eid(guid: str) -> dict:
    return {"elementId": {"guid": guid}}


def pid(guid: str) -> dict:
    return {"propertyId": {"guid": guid}}


def guid_of(item: dict) -> str | None:
    return (item.get("elementId") or {}).get("guid")


def guid_spelling(seen: Iterable[str] = ()) -> Callable[[Any], Any]:
    """A function that gives every GUID the spelling it was first seen with, so GUIDs that differ only in letter case
    compare equal while answers keep a spelling Archicad gave. Anything that is no text passes through."""
    first = {g.lower(): g for g in seen}
    return lambda guid: first.setdefault(guid.lower(), guid) if isinstance(guid, str) else guid


def chunks(seq: list, size: int = BATCH) -> Iterator[list]:
    for i in range(0, len(seq), size):
        yield seq[i : i + size]


def error_text(item: Any) -> str | None:
    if isinstance(item, dict) and "error" in item:
        err = item["error"] or {}
        return f"{err.get('code')}: {err.get('message')}"
    return None


# ---- elements -------------------------------------------------------------

MODEL_WINDOWS = {"FloorPlan", "3DModel"}


def current_window(gw: ArchicadGateway, port: int) -> str:
    return gw.tapir(port, "GetCurrentWindowType", {}).get("currentWindowType") or "Unknown"


def require_model_window(gw: ArchicadGateway, port: int) -> None:
    """Archicad lists the elements of the window in front: from a section it returns only what the section shows,
    without an error. Refuse instead of answering with a partial list."""
    win = current_window(gw, port)
    if win not in MODEL_WINDOWS:
        raise ArchicadDataError(f"The window in front in Archicad is {win}; element lists read from it are incomplete. "
                                "Bring the floor plan or the 3D window to the front and call again. Nothing was changed.")


def elements_by_type(gw: ArchicadGateway, port: int, element_type: str, filters: Iterable[str] | None = None,
                     any_window: bool = False, database: str | None = None) -> list[str]:
    """GUIDs of one element type in the model. any_window reads whatever window is in front; database reads one
    layout, worksheet or other database by its GUID, whichever window is in front."""
    params: dict[str, Any] = {"elementType": element_type}
    if database:
        params["databases"] = [{"databaseId": {"guid": database}}]
    elif not any_window:
        require_model_window(gw, port)
    flt = list(filters or [])
    if flt:
        params["filters"] = flt
    res = gw.tapir(port, "GetElementsByType", params)
    if res.get("cancelled"):
        raise ArchicadDataError("GetElementsByType was cancelled in Archicad; the list is incomplete.")
    # one element listed again in other letter case is still one element: keep the first spelling
    first: dict[str, str] = {}
    for g in map(guid_of, res.get("elements", [])):
        if g:
            first.setdefault(g.lower(), g)
    return list(first.values())


def selected_elements(gw: ArchicadGateway, port: int) -> list[str]:
    res = gw.official(port, "API.GetSelectedElements", {})
    return [g for g in (guid_of(e) for e in res.get("elements", [])) if g]


def details_of(gw: ArchicadGateway, port: int, guids: list[str], fields: list[str]) -> list[dict]:
    """GetDetailsOfElements aligned with input; error entries kept as {'error':...}."""
    out: list[dict] = []
    for part in chunks(guids):
        res = gw.tapir(port, "GetDetailsOfElements", {"elements": [eid(g) for g in part], "fields": fields})
        if res.get("cancelled"):
            raise ArchicadDataError("GetDetailsOfElements was cancelled in Archicad.")
        rows = res.get("detailsOfElements", [])
        if len(rows) != len(part):
            raise ArchicadDataError("GetDetailsOfElements returned a list not aligned with the input.")
        out.extend(rows)
    return out


def text_memo_unreadable(details: dict) -> bool:
    """Tapir returns empty text and zero paragraphs when it cannot read the text memo."""
    paragraphs = details.get("paragraphCount")
    return details.get("text") == "" and not (type(paragraphs) in (int, float) and 0 < paragraphs < math.inf)


def element_types(gw: ArchicadGateway, port: int, guids: list[str]) -> list[str | None]:
    out: list[str | None] = []
    for part in chunks(guids):
        res = gw.official(port, "API.GetTypesOfElements", {"elements": [eid(g) for g in part]})
        for row in res.get("typesOfElements", []):
            out.append(row.get("typeOfElement", {}).get("elementType") if "typeOfElement" in row else None)
    return out


def zone_layer_warnings(gw: ArchicadGateway, port: int, story_index: int | None) -> list[str]:
    """Archicad leaves zones on hidden layers out of the two sides of an opening, without an error. Hidden walls, doors and windows
    do not matter: their relations stay complete (checked on Archicad 28). story_index None means every story."""
    visible = {g.lower() for g in elements_by_type(gw, port, "Zone", ["IsVisibleByLayer"])}
    hidden = [g for g in elements_by_type(gw, port, "Zone") if g.lower() not in visible]
    if story_index is not None and hidden:
        hidden = [g for g, row in zip(hidden, details_of(gw, port, hidden, ["floorIndex"]))
                  if "error" in row or row.get("floorIndex") is None or int(row["floorIndex"]) == story_index]
    if not hidden:
        return []
    return [f"{len(hidden)} zones in scope are on hidden layers. Archicad does not relate doors and windows to hidden "
            "zones, so this result is incomplete. Show the zone layers and run it again."]


def explain_not_editable(gw: ArchicadGateway, port: int, etype: str, skipped: list[dict],
                         any_window: bool = False) -> None:
    """Archicad also counts elements on hidden layers as not editable. Name that reason in skipped, in place."""
    rows = [s for s in skipped if s.get("guid") and str(s.get("reason", "")).startswith("not editable")]
    if not rows:
        return
    visible = set(elements_by_type(gw, port, etype, ["IsVisibleByLayer"], any_window))
    for s in rows:
        if s["guid"] not in visible:
            s["reason"] = "on a hidden layer, so Archicad does not let it be edited; show the layer and preview again"


# ---- stories --------------------------------------------------------------

def story_settings(gw: ArchicadGateway, port: int) -> dict:
    """GetStories as Tapir answers it: the stories plus skipNullFloor, which changes the numbers Archicad shows."""
    return gw.tapir(port, "GetStories", {})


def stories(gw: ArchicadGateway, port: int) -> list[dict]:
    return list(story_settings(gw, port).get("stories", []))


def show_story(gw: ArchicadGateway, port: int, index: int) -> None:
    """Bring a story to the front before creating elements on it. Creating elements on a story that is not shown can
    make Archicad open a dialog, and every call then times out until someone answers it."""
    res = gw.tapir(port, "ChangeWindow", {"windowType": "FloorPlan", "storyIndex": index})
    if not res.get("success"):
        raise ArchicadDataError(f"Could not switch Archicad to story {index} ({error_text(res)}); nothing was created.")


def restore_window(gw: ArchicadGateway, port: int, before: str, story_index: int | None) -> str:
    """Go back to the floor plan or 3D window that was in front before a command changed it. Returns the window that
    is in front now."""
    now = current_window(gw, port)
    if now == before or before not in MODEL_WINDOWS:
        return now
    params: dict[str, Any] = {"windowType": before}
    if before == "FloorPlan" and story_index is not None:
        params["storyIndex"] = story_index
    gw.tapir(port, "ChangeWindow", params)
    return current_window(gw, port)


# ---- properties -----------------------------------------------------------

def all_properties(gw: ArchicadGateway, port: int) -> list[dict]:
    res = gw.tapir(port, "GetAllProperties", {"includeAvailability": False})
    return list(res.get("properties", []))


def property_ref(prop: dict) -> str:
    """The '<group>/<name>' reference of a GetAllProperties item. Either part may hold a slash itself."""
    return f"{prop.get('propertyGroupName')}/{prop.get('propertyName')}"


def resolve_property(gw: ArchicadGateway, port: int, ref: str, cache: dict | None = None) -> dict:
    """Resolve a property reference to {'guid','name','group'}.

    Accepted forms:
      - a GUID string
      - 'BuiltIn:<nonLocalizedName>'   e.g. BuiltIn:General_ElementID
      - '<group>/<name>'               as shown by list_properties (localized)

    A group may itself be called 'BuiltIn:...', so with a slash the listed references are searched first.
    """
    as_given, ref = ref, ref.strip()
    if GUID_RE.match(ref):
        return {"guid": ref, "name": None, "group": None, "ref": ref}
    if ref.lower().startswith("builtin:") and "/" not in ref:
        name = ref.split(":", 1)[1]
        res = gw.official(port, "API.GetPropertyIds", {"properties": [{"type": "BuiltIn", "nonLocalizedName": name}]})
        item = (res.get("properties") or [{}])[0]
        if err := error_text(item):
            raise ArchicadDataError(f"Built-in property {name!r} not found ({err}). Use list_properties to pick one.")
        return {"guid": item["propertyId"]["guid"], "name": name, "group": "BuiltIn", "ref": ref}
    if "/" in ref:
        props = cache.setdefault("all", None) if cache is not None else None
        if props is None:
            props = all_properties(gw, port)
            if cache is not None:
                cache["all"] = props

        def loose(text: str) -> list[str]:
            return [s.strip() for s in text.split("/")]

        # compare whole references: the first slash is not always the one between group and name. The exact text comes
        # first, then one that differs only in spaces at the ends (some built-in names end with a space)
        hits = [p for p in props if property_ref(p) == as_given] or \
               [p for p in props if property_ref(p).strip() == ref] or \
               [p for p in props if loose(property_ref(p)) == loose(ref)]
        if not hits:
            raise ArchicadDataError(f"Property {ref!r} not found. Use list_properties to search.")
        if len(hits) > 1:
            guids = ", ".join(p["propertyId"]["guid"] for p in hits[:10])
            raise ArchicadDataError(f"Property {ref!r} is ambiguous ({len(hits)} matches); pass its GUID instead. "
                                    f"Candidates: {guids}.")
        p = hits[0]
        return {"guid": p["propertyId"]["guid"], "name": p.get("propertyName"), "group": p.get("propertyGroupName"),
                "ref": ref, "editable": p.get("propertyIsEditable"), "measure": p.get("propertyMeasureType")}
    raise ArchicadDataError(f"Unrecognised property reference {ref!r}. Use a GUID, 'BuiltIn:<name>' or '<group>/<name>'.")


# Tapir writes an undefined value as this text: nobody filled it in, or a user set it to undefined. The text alone
# proves nothing: a user can type it too.
UNDEFINED_TEXT = "<Undefined>"


def _mark_undefined(gw: ArchicadGateway, port: int, guids: list[str], prop_guids: list[str],
                    rows: list[list[dict]]) -> None:
    """Replace, in place, the texts that stand for an undefined value by {'value': None, 'undefined': True}.
    The typed command gives the real status; it is asked only for elements and properties with a <...> text. When it
    fails, only the cells with the undefined mark become errors; every other value was read and stays."""
    def suspect(cell: dict) -> bool:
        v = cell.get("value")
        return isinstance(v, str) and v.startswith("<") and v.endswith(">")

    at = [(r, c) for r, row in enumerate(rows) for c, cell in enumerate(row) if suspect(cell)]
    if not at:
        return
    rs = {r: i for i, r in enumerate(sorted({r for r, _ in at}))}  # row -> place in the typed answer
    cs = {c: i for i, c in enumerate(sorted({c for _, c in at}))}
    try:
        typed = gw.tapir(port, "GetTypedPropertyValuesOfElements", {
            "elements": [eid(guids[r]) for r in rs], "properties": [pid(prop_guids[c]) for c in cs],
        }).get("propertyValuesForElements", [])
        failure = None if len(typed) == len(rs) else "the answer is not aligned with the input"
    except Exception as e:  # any failure of this extra call; the values themselves are already here
        typed, failure = [], f"{type(e).__name__}: {e}"
    for r, c in at:
        row = {} if failure else typed[rs[r]]
        cells = row.get("propertyValues") or []
        cell = cells[cs[c]] if len(cells) == len(cs) else {}
        status = (cell.get("propertyValue") or {}).get("status")
        if status == "userUndefined":
            rows[r][c] = {"value": None, "undefined": True}
        elif status != "normal" and rows[r][c]["value"] == UNDEFINED_TEXT:
            rows[r][c] = {"error": f"Archicad gives the text {UNDEFINED_TEXT}, and its status could not be read "
                                   f"({failure or error_text(row) or error_text(cell) or status}): undefined, or "
                                   "text a user typed."}


def _cell(cell: dict) -> dict:
    if (err := error_text(cell)) is None:
        return {"value": (cell.get("propertyValue") or {}).get("value")}
    return {"error": err} | ({"not_available": True} if cell.get("isAvailable") is False else {})


def property_values(gw: ArchicadGateway, port: int, guids: list[str], prop_guids: list[str],
                    si_units: bool = True, raw: bool = False, availability: bool = False) -> list[list[dict]]:
    """Return per element a list of {'value': str} or {'error': str}, aligned with inputs. An undefined
    value (nobody filled it in, or a user set it to undefined) is {'value': None, 'undefined': True}; raw=True keeps
    Tapir's text for it instead. availability=True asks Tapir in the same call whether the property exists for the
    element: an error for that reason carries 'not_available': True, any other error is a failed read. Read
    tools ask, and a write tool that has to tell the two apart in a refusal."""
    extra = {"includeAvailability": True} if availability else {}
    out: list[list[dict]] = []
    for part in chunks(guids):
        res = gw.tapir(port, "GetPropertyValuesOfElements", {
            "elements": [eid(g) for g in part],
            "properties": [pid(p) for p in prop_guids],
            "useSIUnits": si_units,
        } | extra)
        if res.get("cancelled"):
            raise ArchicadDataError("GetPropertyValuesOfElements was cancelled in Archicad.")
        rows = res.get("propertyValuesForElements", [])
        if len(rows) != len(part):
            raise ArchicadDataError("GetPropertyValuesOfElements returned a list not aligned with the input.")
        table: list[list[dict]] = []
        for row in rows:
            if err := error_text(row):
                table.append([{"error": err} for _ in prop_guids])
                continue
            cells = [_cell(c) for c in row.get("propertyValues", [])]
            if len(cells) != len(prop_guids):
                raise ArchicadDataError("Property value row not aligned with requested properties.")
            table.append(cells)
        if not raw:
            _mark_undefined(gw, port, part, prop_guids, table)
        out.extend(table)
    return out


def plain_number(value: Any) -> float | None:
    """A finite number, or a text that can only mean one ('2.8'). None for NaN, infinity, yes/no values and texts with a
    comma or a space, which could be a decimal mark or a thousands separator."""
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?", value.strip()):
        value = float(value)
    return float(value) if type(value) in (int, float) and math.isfinite(value) else None


def value_or_error(cell: dict) -> Any:
    """The value of a property_values cell, None when empty by definition (undefined), or {'error': ...} when it could
    not be read. Use this instead of .get('value'), which turns a failed read into a missing value."""
    return {k: v for k, v in cell.items() if k != "value"} if "error" in cell else cell.get("value")


def is_unreadable(value: Any) -> bool:
    return isinstance(value, dict) and "error" in value


def not_available_count(values: Iterable[Any]) -> int:
    """How many value_or_error results are errors because the property does not exist for the element."""
    return sum(1 for v in values if is_unreadable(v) and v.get("not_available"))


VALUE_LABELS = r"\((?:empty|unreadable)\)"
LABEL_NOTE = " A name or value typed exactly like a label in parentheses, such as (empty), is shown in quotation marks."


def typed_label(text: str, reserved: str = VALUE_LABELS) -> str:
    """Text from the model as a group name. Text that equals one of the tool's own labels (a regular expression) is
    put in quotation marks, and so is text that already looks like that, so two groups never share a name."""
    return f'"{text}"' if re.fullmatch(f'"*(?:{reserved})"*', text, re.DOTALL) else text


def group_label(value: Any) -> str:
    """Group name of a value_or_error result."""
    return "(unreadable)" if is_unreadable(value) else "(empty)" if value in (None, "") else typed_label(str(value))


def unreadable_warning(values: Iterable[Any], what: str, ref: str, effect: str) -> list[str]:
    """A warning for the value_or_error results that could not be read, or nothing."""
    bad = [v for v in values if is_unreadable(v)]
    if not bad:
        return []
    absent = not_available_count(bad)
    why = [f"{n} {text}" for n, text in ((absent, "not available for the element"),
                                         (len(bad) - absent, "available but not evaluated, or a read error")) if n]
    return [f"The property {ref!r} could not be read on {len(bad)} {what} ({', '.join(why)}). {effect}"]


def property_text(value: Any) -> str:
    """Tapir's SetPropertyValuesOfElements takes every value as text, whatever the property type."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def same_property_value(sent: Any, got: Any) -> bool:
    """Compare a written value with the text read back: Archicad returns True/False and rounds numbers for display."""
    if got is None:
        return False
    if isinstance(sent, bool):
        return str(got).strip().lower() == property_text(sent)
    if isinstance(sent, (int, float)):
        text = str(got).strip().replace(",", ".")
        num = numeric(text)
        if num is None:
            return False
        decimals = len(text.split(".", 1)[1]) if "." in text and "e" not in text.lower() else 0
        return abs(num - sent) <= 0.5 * 10 ** -decimals + 1e-9
    return got == sent


def set_property_values(gw: ArchicadGateway, port: int, items: list[tuple[str, str, Any]], dry_run: bool) -> list[dict]:
    """items: (element_guid, property_guid, value). Returns executionResults aligned with items."""
    results: list[dict] = []
    for part in chunks(items):
        res = gw.tapir(port, "SetPropertyValuesOfElements", {
            "elementPropertyValues": [
                {"elementId": {"guid": e}, "propertyId": {"guid": p}, "propertyValue": {"value": property_text(v)}}
                for e, p, v in part
            ],
            "dryRun": dry_run,
        })
        if dry_run and not res.get("dryRun"):
            raise ArchicadDataError("Tapir ignored dryRun (Tapir older than 3.0.0?). Nothing is safe to assume; stop.")
        rows = res.get("executionResults", [])
        if len(rows) != len(part):
            raise ArchicadDataError("SetPropertyValuesOfElements results not aligned with the input.")
        results.extend(rows)
    return results


def numeric(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value.replace(",", "."))
    except ValueError:
        return None
