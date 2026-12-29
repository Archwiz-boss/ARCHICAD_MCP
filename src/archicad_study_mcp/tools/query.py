"""element-query: explore -> align -> extract. Method: domain/element-query.md."""

from __future__ import annotations

from typing import Any, Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools

MAX_ROWS = 200
FILTERS = {"IsEditable", "IsVisibleByLayer", "IsVisibleByRenovation", "IsVisibleByStructureDisplay", "IsVisibleIn3D",
           "OnActualFloor", "OnActualLayout", "InMyWorkspace", "IsIndependent", "InCroppedView", "HasAccessRight",
           "IsOverriddenByRenovation", "IncludeSubElemObjects"}


def _page(items: list, offset: int, limit: int) -> tuple[list, dict]:
    """One page of items. Out-of-range offset and limit are both brought to the nearest valid value."""
    offset, limit = max(0, offset), max(1, min(limit, MAX_ROWS))
    page = items[offset : offset + limit]
    return page, {"total": len(items), "offset": offset,
                  "next_offset": offset + len(page) if offset + len(page) < len(items) else None}


def list_properties_impl(gw: ArchicadGateway, port: int, search: str = "", offset: int = 0, limit: int = 50) -> dict:
    props = ac.all_properties(gw, port)
    s = search.strip().lower()
    hits = [p for p in props if not s or s in (p.get("propertyName") or "").lower()
            or s in (p.get("propertyGroupName") or "").lower()]
    page, paging = _page(hits, offset, limit)
    return {
        **paging,
        "properties": [{
            "ref": ac.property_ref(p),
            "guid": p["propertyId"]["guid"],
            "type": p.get("propertyType"),
            "value_type": p.get("propertyValueType"),
            "measure": p.get("propertyMeasureType"),
            "editable": p.get("propertyIsEditable"),
            "expression_based": p.get("isExpressionBased"),
        } for p in page],
    }


def _story_index_set(gw: ArchicadGateway, port: int, guids: list[str]) -> list[float | None]:
    rows = ac.details_of(gw, port, guids, ["floorIndex"])
    return [None if "error" in r else r.get("floorIndex") for r in rows]


def find_elements_impl(gw: ArchicadGateway, port: int, element_type: str, filters: list[str] | None = None,
                       story_index: int | None = None, selection_only: bool = False,
                       offset: int = 0, limit: int = 100) -> dict:
    bad = set(filters or []) - FILTERS
    if bad:
        raise ac.ArchicadDataError(f"Unknown filters {sorted(bad)}. Allowed: {sorted(FILTERS)}")
    guids = ac.elements_by_type(gw, port, element_type, filters)
    scope = "project"
    if selection_only:
        sel = set(ac.selected_elements(gw, port))
        if not sel:
            return {"scope": "selection", "total": 0, "elements": [], "note": "Nothing is selected; not widening to the whole project."}
        guids = [g for g in guids if g in sel]
        scope = "selection"
    unavailable = 0
    if story_index is not None:
        idx = _story_index_set(gw, port, guids)
        unavailable = sum(1 for i in idx if i is None)
        guids = [g for g, i in zip(guids, idx) if i is not None and int(i) == story_index]
    page, paging = _page(guids, offset, limit)
    return {
        "scope": scope,
        "element_type": element_type,
        "filters": filters or [],
        "story_index": story_index,
        **paging,
        "unavailable_count": unavailable,
        "elements": page,
    }


def get_element_table_impl(gw: ArchicadGateway, port: int, guids: list[str], properties: list[str],
                           si_units: bool = True) -> dict:
    if not guids:
        return {"columns": [], "rows": [], "note": "No elements given."}
    if len(guids) > MAX_ROWS:
        raise ac.ArchicadDataError(f"At most {MAX_ROWS} elements per call; page with find_elements offset/limit.")
    cache: dict = {}
    resolved = [ac.resolve_property(gw, port, p, cache) for p in properties]
    values = ac.property_values(gw, port, guids, [r["guid"] for r in resolved], si_units, availability=True)
    columns = list(properties)  # as the caller wrote them, so a listed ref finds its own column
    rows = []
    for g, cells in zip(guids, values):
        row: dict[str, Any] = {"guid": g}
        for col, cell in zip(columns, cells):
            row[col] = {"undefined": True} if cell.get("undefined") else \
                ac.value_or_error(cell)
        rows.append(row)
    return {"columns": columns, "si_units": si_units, "rows": rows,
            "note": "Per cell: text is a value, \"\" is an empty text, {\"undefined\": true} means undefined (nobody "
                    "filled it in, or a user set it to undefined), "
                    "{\"error\": ...} means it could not be read; with \"not_available\": true the property does not "
                    "exist for that element, otherwise Archicad has not evaluated it or the read failed. Do not count one as another."}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def list_properties(port: int, search: str = "", offset: int = 0, limit: int = 50) -> dict:
        """Search the project's property definitions by name or group (step 1 'explore' of element-query).
        Returns 'ref' strings (group/name) and GUIDs to pass to get_element_table. When several properties share a
        ref, only the GUID works. An offset below 0 counts as 0."""
        return list_properties_impl(gateway_provider(), port, search, offset, limit)

    def find_elements(port: int, element_type: str, filters: list[str] | None = None, story_index: int | None = None,
                      selection_only: bool = False, offset: int = 0, limit: int = 100) -> dict:
        """List element GUIDs of one Archicad element type (Wall, Slab, Zone, Door, Window, Object, Column, Beam...).
        Optional Tapir filters (AND), a story index (from get_stories), or only the current selection.
        story_index is the 'index' of get_stories, not its 'shown_number'. An offset below 0 counts as 0.
        An empty selection returns nothing; it never widens to the whole project."""
        return find_elements_impl(gateway_provider(), port, element_type, filters, story_index, selection_only, offset, limit)

    def get_element_table(port: int, element_guids: list[str], properties: list[str], si_units: bool = True) -> dict:
        """Open-source Archwiz Bridge tool: read property values for up to 200 elements. properties: GUIDs, 'BuiltIn:<name>' or '<group>/<name>'
        from list_properties. si_units=True returns locale-independent SI numbers (m, m², m³, degrees; recommended
        for maths). si_units=False uses the project's calculation units, which can differ from what the element
        settings dialog shows. An undefined value is {"undefined": true}; an unreadable one is {"error": ...}, with
        "not_available": true when the property does not exist for that element."""
        return get_element_table_impl(gateway_provider(), port, element_guids, properties, si_units)

    return add_tools(server, [
        (list_properties, "List Properties"),
        (find_elements, "Find Elements"),
        (get_element_table, "Get Element Property Table"),
    ])
