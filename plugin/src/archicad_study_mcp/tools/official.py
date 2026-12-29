"""Reads that only the official JSON API offers; Tapir has no equivalent (0.15.0). Methods:
domain/project-standards-archicad.md, domain/zone-contents-archicad.md. All read-only."""

from __future__ import annotations

import base64
import binascii
from collections import Counter
from typing import Callable

from mcp.server.mcpserver import Image

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.stories import resolve_story

FOLDER_TYPES = ("BuildingMaterial", "Composite", "Fill", "Layer", "LayerCombination", "Line", "PenTable", "Profile",
                "Surface", "ZoneCategory")
ZONE_ELEMENT_TYPES = ("Wall", "Column", "Beam", "Window", "Door", "Object", "Lamp", "Slab", "Roof", "Mesh", "Zone",
                      "CurtainWall", "Shell", "Skylight", "Morph", "Stair", "Railing", "Opening")
ZONE_BATCH = 50
MAX_ROWS = 500
IMAGE_SIZE = (64, 2048)
SIGNATURES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"))


def _one_by_name(rows: list[dict], name: str, what: str) -> dict:
    hits = [r for r in rows if r.get("name") == name]
    if not hits:
        hits = [r for r in rows if name and name.lower() in (r.get("name") or "").lower()]
    if len(hits) == 1:
        return hits[0]
    names = [r.get("name") for r in (hits or rows)]
    more = f" and {len(names) - 30} more" if len(names) > 30 else ""
    raise ac.ArchicadDataError(f"{what} {name!r} {'is ambiguous' if hits else 'not found'}. Candidates: {names[:30]}{more}")


def get_profile_preview_impl(gw: ArchicadGateway, port: int, profile: str, width: int = 600,
                             height: int = 600) -> tuple[dict, bytes, str]:
    """(info, image bytes, format) of one profile's cross-section."""
    if not all(IMAGE_SIZE[0] <= v <= IMAGE_SIZE[1] for v in (width, height)):
        raise ac.ArchicadDataError(f"width and height must be {IMAGE_SIZE[0]}-{IMAGE_SIZE[1]} pixels.")
    heads = gw.tapir(port, "GetAttributesByType", {"attributeType": "Profile"}).get("attributes") or []
    head = _one_by_name(heads, profile, "Profile")
    res = gw.official(port, "API.GetProfileAttributePreview", {
        "attributeIds": [{"attributeId": {"guid": head["attributeId"]["guid"]}}], "imageWidth": width,
        "imageHeight": height, "backgroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0}})
    item = (res.get("previewImages") or [{}])[0]
    if err := ac.error_text(item):
        raise ac.ArchicadDataError(f"Archicad returned no preview for {head['name']!r}: {err}")
    content = (item.get("image") or {}).get("content") or ""
    try:
        data = base64.b64decode(content.split(",", 1)[-1] if content.startswith("data:") else content, validate=True)
    except binascii.Error as e:
        raise ac.ArchicadDataError("The preview is not valid base64.") from e
    fmt = next((f for sig, f in SIGNATURES if data.startswith(sig)), None)
    if fmt is None:
        raise ac.ArchicadDataError("The preview is empty or in an image format this tool does not know.")
    return ({"profile": head["name"], "guid": head["attributeId"]["guid"], "index": head.get("index"),
             "width_px": width, "height_px": height,
             "note": "The picture carries no scale. Do not read dimensions from it."}, data, fmt)


def get_attribute_folders_impl(gw: ArchicadGateway, port: int, attribute_type: str,
                               include_names: bool = False) -> dict:
    if attribute_type not in FOLDER_TYPES:
        raise ac.ArchicadDataError(f"attribute_type must be one of {list(FOLDER_TYPES)}.")
    root = gw.official(port, "API.GetAttributeFolderStructure", {"attributeType": attribute_type}).get("attributeFolder")
    if not isinstance(root, dict):
        raise ac.ArchicadDataError("Archicad returned no folder structure.")
    folders: list[dict] = []

    def walk(folder: dict, path: list[str]) -> int:
        names = [(a.get("attribute") or {}).get("name") for a in folder.get("attributes") or []]
        row = {"path": "/".join(path) or "(root)", "depth": len(path), "attributes": len(names)}
        if include_names:
            row["names"] = names[:MAX_ROWS]
        folders.append(row)
        total = len(names)
        for sub in folder.get("subfolders") or []:
            f = sub.get("attributeFolder") or {}
            total += walk(f, [*path, f.get("name") or "?"])
        row["attributes_with_subfolders"] = total
        return total

    total = walk(root, [])
    empty = [f["path"] for f in folders if f["depth"] and f["attributes_with_subfolders"] == 0]
    return {"attribute_type": attribute_type, "attribute_count": total, "folder_count": len(folders) - 1,
            "in_root": folders[0]["attributes"], "empty_folders": empty, "folders": folders[:MAX_ROWS],
            "truncated": len(folders) > MAX_ROWS,
            "note": "Read-only. Move attributes or delete folders in Archicad's Attribute Manager."}


def get_classification_tree_impl(gw: ArchicadGateway, port: int, system: str | None = None,
                                 keyword: str | None = None, max_depth: int | None = None) -> dict:
    systems = gw.official(port, "API.GetAllClassificationSystems", {}).get("classificationSystems") or []
    listed = [{"name": s.get("name"), "version": s.get("version"), "source": s.get("source")} for s in systems]
    if system is None:
        return {"systems": listed, "note": "Pass one of these names as 'system' to read its items."}
    if max_depth is not None and max_depth < 1:
        raise ac.ArchicadDataError("max_depth must be at least 1.")
    chosen = _one_by_name(systems, system, "Classification system")
    tree = gw.official(port, "API.GetAllClassificationsInSystem",
                       {"classificationSystemId": chosen["classificationSystemId"]}).get("classificationItems") or []
    rows, ids, total = [], Counter(), 0

    def walk(items: list[dict], path: list[str]) -> None:
        nonlocal total
        for wrap in items:
            it = wrap.get("classificationItem") or {}
            total += 1
            ids[it.get("id")] += 1
            kids = it.get("children") or []
            here = [*path, it.get("id") or "?"]
            hit = not keyword or keyword_hit(f"{it.get('id') or ''} {it.get('name') or ''}", [keyword])
            if hit and (max_depth is None or len(here) <= max_depth):
                rows.append({"id": it.get("id"), "name": it.get("name"), "path": " > ".join(here), "depth": len(here),
                             "children": len(kids), "guid": (it.get("classificationItemId") or {}).get("guid")})
            walk(kids, here)

    walk(tree, [])
    return {"system": {"name": chosen.get("name"), "version": chosen.get("version")}, "item_count": total,
            "matching": len(rows), "items": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS,
            "duplicate_ids": sorted(str(i) for i, n in ids.items() if n > 1)}


def get_zone_contents_impl(gw: ArchicadGateway, port: int, story: str | int,
                           element_types: list[str] | None = None, include_guids: bool = False) -> dict:
    bad = [t for t in element_types or [] if t not in ZONE_ELEMENT_TYPES]
    if bad:
        raise ac.ArchicadDataError(f"Unknown element types {bad}; use {list(ZONE_ELEMENT_TYPES)}.")
    st = resolve_story(gw, port, story)
    zones, unreadable = [], 0
    guids = ac.elements_by_type(gw, port, "Zone")
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["floorIndex", "details"])):
        if "error" in row or row.get("floorIndex") is None:
            unreadable += 1
        elif int(row["floorIndex"]) == st["index"]:
            d = row.get("details") or {}
            zones.append({"guid": gid, "number": d.get("numberStr"), "name": d.get("name")})
    related: list[list[str] | None] = []
    failed = []
    for part in ac.chunks(zones, ZONE_BATCH):
        params: dict = {"zones": [ac.eid(z["guid"]) for z in part]}
        if element_types:
            params["elementTypes"] = element_types
        rows = gw.official(port, "API.GetElementsRelatedToZones", params).get("elementsRelatedToZones") or []
        if len(rows) != len(part):
            raise ac.ArchicadDataError("GetElementsRelatedToZones results not aligned with the input.")
        for z, r in zip(part, rows):
            if "elements" in r:
                related.append([g for g in (ac.guid_of(e) for e in r["elements"]) if g])
            else:
                related.append(None)
                failed.append(z | {"error": ac.error_text(r)})
    every = list(dict.fromkeys(g for r in related for g in r or []))
    types = dict(zip(every, ac.element_types(gw, port, every)))
    out, uses = [], Counter()
    for z, r in zip(zones, related):
        if r is None:
            continue
        uses.update(set(r))
        row = z | {"counts": dict(Counter(types.get(g) or "(unreadable)" for g in r))}
        if include_guids:
            row["elements"] = [{"guid": g, "type": types.get(g)} for g in r]
        out.append(row)
    return {"story": {"index": st["index"], "name": st.get("name")}, "zones": out, "zone_count": len(zones),
            "distinct_elements": dict(Counter(types.get(g) or "(unreadable)" for g in every)),
            "elements_in_more_than_one_zone": sum(1 for n in uses.values() if n > 1),
            "failed_zones": failed, "unreadable_zones": unreadable,
            "note": "Related elements are Archicad's own zone relations: bounding walls count for the zones on both "
                    "sides, so per-zone counts must not be added up. Use distinct_elements for totals."}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_profile_preview(port: int, profile: str, width: int = 600, height: int = 600) -> list:
        """Picture of a complex profile's cross-section, by profile name (or a unique part of it). The picture has no
        scale: never read dimensions from it. Read-only."""
        info, data, fmt = get_profile_preview_impl(gateway_provider(), port, profile, width, height)
        return [info, Image(data=data, format=fmt)]

    def get_attribute_folders(port: int, attribute_type: str, include_names: bool = False) -> dict:
        """Attribute Manager folder tree of one attribute type (Layer, Surface, BuildingMaterial, Composite, Profile,
        Fill, Line, PenTable, LayerCombination, ZoneCategory) with counts per folder, attributes left in the root and
        empty folders. Needs Archicad 27 or later. Read-only."""
        return get_attribute_folders_impl(gateway_provider(), port, attribute_type, include_names)

    def get_classification_tree(port: int, system: str | None = None, keyword: str | None = None,
                                max_depth: int | None = None) -> dict:
        """Items of a classification system with their path, plus duplicate item IDs; filter by keyword or depth.
        Without 'system' it lists the systems in the project. Read-only."""
        return get_classification_tree_impl(gateway_provider(), port, system, keyword, max_depth)

    def get_zone_contents(port: int, story: str | int, element_types: list[str] | None = None,
                          include_guids: bool = False) -> dict:
        """Elements related to each Zone of one story, counted by type (furniture, lamps, doors, walls...), with
        distinct totals. Also works on Archicad 25. Read-only."""
        return get_zone_contents_impl(gateway_provider(), port, story, element_types, include_guids)

    return add_tools(server, [
        (get_profile_preview, "Get Profile Preview"),
        (get_attribute_folders, "Get Attribute Folders"),
        (get_classification_tree, "Get Classification Tree"),
        (get_zone_contents, "Get Zone Contents"),
    ])
