"""Shared Archicad access helpers. All take a gateway and a port."""

from __future__ import annotations

import re
from typing import Any, Iterable, Iterator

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
    return [g for g in (guid_of(e) for e in res.get("elements", [])) if g]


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
    visible = set(elements_by_type(gw, port, "Zone", ["IsVisibleByLayer"]))
    hidden = [g for g in elements_by_type(gw, port, "Zone") if g not in visible]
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

def stories(gw: ArchicadGateway, port: int) -> list[dict]:
    res = gw.tapir(port, "GetStories", {})
    return list(res.get("stories", []))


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


def resolve_property(gw: ArchicadGateway, port: int, ref: str, cache: dict | None = None) -> dict:
    """Resolve a property reference to {'guid','name','group'}.

    Accepted forms:
      - a GUID string
      - 'BuiltIn:<nonLocalizedName>'   e.g. BuiltIn:General_ElementID
      - '<group>/<name>'               as shown by list_properties (localized)
    """
    ref = ref.strip()
    if GUID_RE.match(ref):
        return {"guid": ref, "name": None, "group": None, "ref": ref}
    if ref.lower().startswith("builtin:"):
        name = ref.split(":", 1)[1]
        res = gw.official(port, "API.GetPropertyIds", {"properties": [{"type": "BuiltIn", "nonLocalizedName": name}]})
        item = (res.get("properties") or [{}])[0]
        if err := error_text(item):
            raise ArchicadDataError(f"Built-in property {name!r} not found ({err}). Use list_properties to pick one.")
        return {"guid": item["propertyId"]["guid"], "name": name, "group": "BuiltIn", "ref": ref}
    if "/" in ref:
        group, name = (s.strip() for s in ref.split("/", 1))
        props = cache.setdefault("all", None) if cache is not None else None
        if props is None:
            props = all_properties(gw, port)
            if cache is not None:
                cache["all"] = props
        hits = [p for p in props if p.get("propertyGroupName") == group and p.get("propertyName") == name]
        if not hits:
            raise ArchicadDataError(f"Property {ref!r} not found. Use list_properties to search.")
        if len(hits) > 1:
            raise ArchicadDataError(f"Property {ref!r} is ambiguous ({len(hits)} matches); pass its GUID.")
        p = hits[0]
        return {"guid": p["propertyId"]["guid"], "name": name, "group": group, "ref": ref,
                "editable": p.get("propertyIsEditable"), "measure": p.get("propertyMeasureType")}
    raise ArchicadDataError(f"Unrecognised property reference {ref!r}. Use a GUID, 'BuiltIn:<name>' or '<group>/<name>'.")


def property_values(gw: ArchicadGateway, port: int, guids: list[str], prop_guids: list[str],
                    si_units: bool = True) -> list[list[dict]]:
    """Return per element a list of {'value': str} or {'error': str}, aligned with inputs."""
    out: list[list[dict]] = []
    for part in chunks(guids):
        res = gw.tapir(port, "GetPropertyValuesOfElements", {
            "elements": [eid(g) for g in part],
            "properties": [pid(p) for p in prop_guids],
            "useSIUnits": si_units,
        })
        if res.get("cancelled"):
            raise ArchicadDataError("GetPropertyValuesOfElements was cancelled in Archicad.")
        rows = res.get("propertyValuesForElements", [])
        if len(rows) != len(part):
            raise ArchicadDataError("GetPropertyValuesOfElements returned a list not aligned with the input.")
        for row in rows:
            if err := error_text(row):
                out.append([{"error": err}] * len(prop_guids))
                continue
            cells = []
            for cell in row.get("propertyValues", []):
                if err := error_text(cell):
                    cells.append({"error": err})
                else:
                    cells.append({"value": (cell.get("propertyValue") or {}).get("value")})
            if len(cells) != len(prop_guids):
                raise ArchicadDataError("Property value row not aligned with requested properties.")
            out.append(cells)
    return out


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
