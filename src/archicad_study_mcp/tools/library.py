"""Attributes, library parts and MEP preference tables (batch 3b). Methods: domain/library-part-inventory-archicad.md,
domain/attribute-inventory-archicad.md, domain/mep-preference-tables-archicad.md. All read-only: deleting library
parts or attributes and editing MEP tables are left to Archicad's own dialogs after the user reviews these lists."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit

PLACED_TYPES = ("Object", "Door", "Window", "Lamp", "Skylight")
ATTRIBUTE_TYPES = ["layer", "fill", "surface", "buildingMaterial", "composite", "profile", "lineType", "penTable",
                   "zoneCategory"]
MAX_LIST = 300


def get_library_part_usage_impl(gw: ArchicadGateway, port: int, keyword: str | None = None,
                                include_unused: bool = True) -> dict:
    used: dict[str, Counter] = defaultdict(Counter)
    hotlinked: Counter = Counter()
    bad = 0
    for etype in PLACED_TYPES:
        guids = ac.elements_by_type(gw, port, etype)
        for row in ac.details_of(gw, port, guids, ["type", "details", "hotlinkId"]):
            if "error" in row:
                bad += 1
                continue
            name = ((row.get("details") or {}).get("libPart") or {}).get("name") or ""
            if keyword and not keyword_hit(name or "(unnamed)", [keyword]):
                continue
            name = ac.typed_label(name, r"\(unnamed\)") if name else "(unnamed)"
            used[name][etype] += 1
            if row.get("hotlinkId"):
                hotlinked[name] += 1
    placed = sorted(({"libpart": n, "count": sum(c.values()), "by_type": dict(c), "in_hotlinks": hotlinked[n]}
                     for n, c in used.items()), key=lambda r: (-r["count"], r["libpart"]))
    out = {"placed": placed[:MAX_LIST], "placed_libpart_count": len(placed), "unreadable": bad}
    if include_unused:
        res = gw.tapir(port, "GetUnusedLibraryParts", {})
        unused = [u for u in res.get("unusedLibraryParts") or []
                  if not keyword or keyword_hit(u.get("documentName"), [keyword])]
        out |= {"unused": [{"name": u.get("documentName"), "file": u.get("fileName"), "type": u.get("typeId")}
                           for u in unused[:MAX_LIST]],
                "unused_count": len(unused), "unused_list_complete": bool(res.get("complete")),
                "unused_warnings": res.get("warnings") or []}
    out["note"] = ("Placed counts cover Objects, Doors, Windows, Lamps and Skylights in the model. 'Unused' means no "
                   "element in the floor plan, views or layouts is placed from it; if unused_list_complete is false a "
                   "listed part may still be used. Nothing is deleted." + ac.LABEL_NOTE)
    return out


def get_unused_attributes_impl(gw: ArchicadGateway, port: int, types: list[str] | None = None) -> dict:
    bad = [t for t in types or [] if t not in ATTRIBUTE_TYPES]
    if bad:
        raise ac.ArchicadDataError(f"Unknown attribute types {bad}; use {ATTRIBUTE_TYPES}.")
    res = gw.tapir(port, "GetUnusedAttributes", {"types": types} if types else {})
    rows = []
    for s in res.get("attributeTypes") or []:
        un = s.get("unusedAttributes") or []
        rows.append({"type": s.get("type"), "total": s.get("attributeCount"), "used": s.get("usedCount"),
                     "archicad_used": s.get("archicadUsedCount"), "unused_count": len(un),
                     "unused": [{"index": u.get("index"), "name": u.get("name")} for u in un[:MAX_LIST]]})
    return {"attribute_types": rows, "warnings": res.get("warnings") or [],
            "note": "Review the list, then purge in Archicad with Attribute Manager or Delete and Replace; this tool "
                    "never deletes. When 'used' and 'archicad_used' differ, trust neither blindly and check in Archicad."}


def list_building_materials_impl(gw: ArchicadGateway, port: int, keyword: str | None = None) -> dict:
    heads = gw.tapir(port, "GetAttributesByType", {"attributeType": "BuildingMaterial"}).get("attributes") or []
    if keyword:
        heads = [h for h in heads if keyword_hit(h.get("name"), [keyword])]
    heads = heads[:MAX_LIST]
    mats = gw.tapir(port, "GetBuildingMaterials", {"attributeIds": [{"attributeId": h["attributeId"]} for h in heads]}
                    ).get("buildingMaterials") or [] if heads else []
    surf_idx = {m.get("cutSurfaceIndex") for m in mats if isinstance(m, dict) and m.get("cutSurfaceIndex")}
    surf_names = {}
    if surf_idx:
        for s in gw.tapir(port, "GetAttributesByType", {"attributeType": "Surface"}).get("attributes") or []:
            if int(s.get("index", -1)) in surf_idx:
                surf_names[int(s["index"])] = s.get("name")
    rows, errors = [], 0
    for m in mats:
        if not isinstance(m, dict) or "error" in m:
            errors += 1
            continue
        rows.append({"index": m.get("index"), "name": m.get("name"), "id": m.get("id"),
                     "manufacturer": m.get("manufacturer"), "cut_surface": surf_names.get(m.get("cutSurfaceIndex")),
                     "cut_fill_index": m.get("cutFillIndex"), "priority": m.get("connPriority"),
                     "thermal_conductivity": m.get("thermalConductivity"), "density": m.get("density")})
    return {"building_materials": rows, "count": len(rows), "unreadable": errors,
            "note": "For a white render model use a Graphic Override rule or 3D style in Archicad instead of editing "
                    "materials; building materials are shared by every element that uses them."}


def get_mep_preference_tables_impl(gw: ArchicadGateway, port: int, domain: str = "Piping") -> dict:
    if domain not in ("Piping", "Ventilation", "CableCarrier"):
        raise ac.ArchicadDataError("domain must be Piping, Ventilation or CableCarrier.")
    res = gw.tapir(port, "GetMEPPreferenceTables", {"domain": domain})
    tables = []
    for t in res.get("tables") or []:
        rows = t.get("rows") or []
        dia = [r.get("diameter") for r in rows if isinstance(r.get("diameter"), (int, float))]
        dup = sorted({round(d * 1000, 3) for d in dia if dia.count(d) > 1})
        tables.append({"name": t.get("name"), "guid": t.get("guid"), "editable": t.get("isEditable"),
                       "row_count": len(rows),
                       "diameters_mm": sorted(round(d * 1000, 3) for d in dia),
                       "duplicate_diameters_mm": dup,
                       "invalid_rows": [r.get("index") for r in rows if r.get("isValid") is False]})
    other = {k: len(res.get(k) or []) for k in ("rectangularTables", "cableCarrierTables") if res.get(k)}
    return {"domain": domain, "tables": tables, "other_tables": other,
            "note": "Sizes are converted from metres to mm for display. Whether a size is used in the model is not "
                    "checked here; edit tables in Archicad's MEP Preferences after review."}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_library_part_usage(port: int, keyword: str | None = None, include_unused: bool = True) -> dict:
        """Library parts placed in the model with counts by element type (and how many sit in hotlinks), plus the
        loaded library parts nothing is placed from. Optional name keyword. Read-only; nothing is deleted."""
        return get_library_part_usage_impl(gateway_provider(), port, keyword, include_unused)

    def get_unused_attributes(port: int, types: list[str] | None = None) -> dict:
        """Unused attributes per type (layer, fill, surface, buildingMaterial, composite, profile, lineType, penTable,
        zoneCategory) with totals. Read-only; purge in Archicad after review."""
        return get_unused_attributes_impl(gateway_provider(), port, types)

    def list_building_materials(port: int, keyword: str | None = None) -> dict:
        """Building materials with ID, manufacturer, cut surface, cut fill, intersection priority and physical
        properties, optionally filtered by name keyword. Read-only."""
        return list_building_materials_impl(gateway_provider(), port, keyword)

    def get_mep_preference_tables(port: int, domain: str = "Piping") -> dict:
        """MEP segment preference tables of a domain (Piping, Ventilation, CableCarrier): sizes in mm, duplicate and
        invalid rows. Read-only."""
        return get_mep_preference_tables_impl(gateway_provider(), port, domain)

    return add_tools(server, [
        (get_library_part_usage, "Get Library Part Usage"),
        (get_unused_attributes, "Get Unused Attributes"),
        (list_building_materials, "List Building Materials"),
        (get_mep_preference_tables, "Get MEP Preference Tables"),
    ])
