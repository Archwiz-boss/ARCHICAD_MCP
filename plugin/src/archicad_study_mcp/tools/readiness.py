"""Checks before issuing drawings: zones without a name or number, and views that are on no layout.
Method: domain/model-qa-archicad.md.

The source of a placed drawing is read from the drawing element itself (GetDetailsOfElements on the layout databases:
linkType, linkPath, sourceNavigatorItemId), as Tapir 3.0.0 and later report it. A layout database GUID is only ever
sent in "databases"."""

from __future__ import annotations

from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit
from archicad_study_mcp.tools.sheets import MAPS, VIEW_TYPES, _flatten, _label, _without_project_item

# Link types of the Drawing Manager whose drawing shows a file, another project or an Add-On: no view of this project.
EXTERNAL_LINKS = {"ExternalView", "Drawing", "DXF_DWG", "PDF", "Image", "PlotMaker", "AddOn"}


# Navigator items that hold other items. Tapir leaves "children" out both for an empty one and when it could not read
# them, so the two are told apart by childCount.
CONTAINERS = {"BookItem", "ProjectItem", "SubSetItem", "MasterFolderItem", "FolderItem"}


def _unread_branches(node: dict, top: str) -> list[str]:
    """The names of the items whose children did not all arrive, or whose number of children is not known."""
    children = [c.get("navigatorItem", c) for c in node.get("children") or []]
    count, kind = node.get("childCount"), node.get("type")
    short = (count > len(children) if isinstance(count, (int, float)) else not children and kind in CONTAINERS)
    found = [node.get("name") or top] if short and kind not in ("LayoutItem", "MasterLayoutItem") else []
    return found + [name for child in children for name in _unread_branches(child, top)]


def _read_tree(gw: ArchicadGateway, port: int, which: str) -> tuple[list[dict], list[str]]:
    res = gw.tapir(port, "GetNavigatorItemTree", {"navigatorMapId": MAPS[which], "includeChildCount": True})
    root = res.get("navigatorItemTree")
    if not isinstance(root, dict):
        raise ac.ArchicadDataError("GetNavigatorItemTree returned no tree.")
    top = "layout book" if which == "layout" else "View Map"
    unread = _unread_branches(root, top)  # before the project item is taken out of the tree
    return _flatten(_without_project_item(root, MAPS[which])), unread


def _zone_names_and_numbers(gw: ArchicadGateway, port: int) -> dict:
    zones = ac.elements_by_type(gw, port, "Zone")
    missing_name, missing_number, unreadable = [], [], []
    for guid, row in zip(zones, ac.details_of(gw, port, zones, ["floorIndex", "details"])):
        d = row.get("details") or {}
        name, number = d.get("name"), d.get("numberStr")
        if "error" in row or not isinstance(name, str) or not isinstance(number, str):
            unreadable.append(guid)
            continue
        item = {"guid": guid, "story_index": row.get("floorIndex"), "name": name, "number": number}
        if not name.strip():
            missing_name.append(item)
        if not number.strip():
            missing_number.append(item)
    return {"count": len(zones), "missing_name": missing_name, "missing_number": missing_number,
            "unreadable": unreadable}


def _layout_drawings(gw: ArchicadGateway, port: int) -> tuple[list[tuple[str, str]], list[dict], list[str]]:
    """Return drawing GUIDs with layout labels, unreadable layouts, and unreadable navigator branches."""
    items, branches = _read_tree(gw, port, "layout")
    unread = []
    pages = [i for i in items if i["type"] in ("LayoutItem", "MasterLayoutItem")]
    if not pages:
        return [], unread, branches
    rows = gw.tapir(port, "GetDatabaseIdFromNavigatorItemId", {
        "navigatorItemIds": [{"navigatorItemId": {"guid": p["guid"]}} for p in pages]}).get("databases") or []
    if len(rows) != len(pages):
        raise ac.ArchicadDataError("GetDatabaseIdFromNavigatorItemId returned a list not aligned with the input.")
    drawings = []
    for page, row in zip(pages, rows):
        label = _label(page) if page["type"] == "LayoutItem" else f"master layout {_label(page)}"
        database = (row.get("databaseId") or {}).get("guid")
        if not database:
            unread.append({"layout": label, "error": ac.error_text(row) or "no database"})
            continue
        res = gw.tapir(port, "GetElementsByType", {"elementType": "Drawing",
                                                   "databases": [{"databaseId": {"guid": database}}]})
        status = res.get("executionResultForDatabases") or []
        if res.get("cancelled") or len(status) != 1 or not status[0].get("success"):
            unread.append({"layout": label, "error": (ac.error_text(status[0]) if status else None)
                           or "Archicad did not confirm the layout; open it once and run the check again"})
            continue
        found = res.get("elements")
        guids = [ac.guid_of(e) for e in found] if isinstance(found, list) else [None]
        if not all(guids):
            unread.append({"layout": label, "error": "the answer did not name every drawing on it"})
        drawings.extend((label, g) for g in guids if g)
    return drawings, unread, branches


def _drawing_details(gw: ArchicadGateway, port: int, guids: list[str]) -> list[dict]:
    out: list[dict] = []
    for part in ac.chunks(guids):
        res = gw.tapir(port, "GetDetailsOfElements", {"elements": [ac.eid(g) for g in part],
                                                      "readFromOtherDatabases": True, "fields": ["type", "details"]})
        rows = res.get("detailsOfElements") or []
        if res.get("cancelled") or len(rows) != len(part):
            raise ac.ArchicadDataError("GetDetailsOfElements was cancelled or returned a list not aligned with the input.")
        out.extend(rows)
    return out


def _views_on_layouts(gw: ArchicadGateway, port: int, exclude_keywords: list[str]) -> dict:
    items, unread_folders = _read_tree(gw, port, "view")
    views = [i for i in items if i["type"] in VIEW_TYPES]
    drawings, unread_pages, branches = _layout_drawings(gw, port)
    unread = [{"layout": name, "error": "the layouts in it could not be read from the navigator"} for name in branches]
    unread.extend(unread_pages)
    placed: dict[str, list[str]] = {}  # view guid in lower case -> layouts
    external, unknown = [], []
    for (layout, guid), row in zip(drawings, _drawing_details(gw, port, [g for _, g in drawings])):
        d = row.get("details") or {}
        link, source = d.get("linkType"), (d.get("sourceNavigatorItemId") or {}).get("guid")
        item = {"drawing_guid": guid, "layout": layout}
        if link == "InternalView" and source:
            placed.setdefault(source.lower(), []).append(layout)
        elif link in EXTERNAL_LINKS:
            # only the file name: the folders of a path name people and projects
            file = str(d.get("linkPath") or "").replace("\\", "/").rsplit("/", 1)[-1]
            external.append(item | {"link_type": link} | ({"file": file} if file else {}))
        else:
            unknown.append(item | {"link_type": link})
    view_guids = {v["guid"].lower() for v in views if v["guid"]}
    other_source = sum(len(layouts) for source, layouts in placed.items() if source not in view_guids)
    # Never tried live: if the source of a drawing were another kind of GUID than the View Map's, nothing would match.
    nothing_matches = bool(placed) and not view_guids & placed.keys()
    warnings = []
    if branches:
        warnings.append(f"The layouts in {', '.join(branches)} could not be read: unmatched views are in "
                        "not_determined.")
    if unread_folders:
        warnings.append(f"The View Map folders {', '.join(unread_folders)} could not be read: the views in them were "
                        "not checked.")
    if nothing_matches:
        warnings.append(f"{other_source} drawings show a view of this project, but none of their sources is a view of "
                        "the View Map, so the comparison cannot be relied on: unmatched views are in not_determined.")
    elif other_source:
        warnings.append(f"{other_source} drawings have a source that is not in the View Map; some views listed as not "
                        "placed may in fact be on a layout.")
    certain = not unknown and not unread and not nothing_matches
    on_layouts, missing, excluded = 0, [], []
    for v in views:
        entry = {"view": _label(v), "folder": v["path"], "type": v["type"], "guid": v["guid"]}
        if exclude_keywords and (keyword_hit(_label(v), exclude_keywords) or keyword_hit(v["path"], exclude_keywords)):
            excluded.append(entry)
        elif v["guid"] and v["guid"].lower() in placed:
            on_layouts += 1  # a view counts once, however many drawings show it
        else:
            missing.append(entry)
    return {"view_count": len(views), "on_layouts": on_layouts,
            "not_on_layouts": missing if certain else [], "not_determined": [] if certain else missing,
            "excluded": excluded, "exclude_keywords": exclude_keywords,
            "external_drawings": external, "drawings_with_unknown_source": unknown, "unread_layouts": unread,
            "drawings_of_other_items": other_source, "warnings": warnings}


def check_issue_readiness_impl(gw: ArchicadGateway, port: int,
                               exclude_view_keywords: list[str] | None = None) -> dict:
    return {
        "zones": _zone_names_and_numbers(gw, port),
        "views": _views_on_layouts(gw, port, [k for k in exclude_view_keywords or [] if k.strip()]),
        "note": ("zones: name and number as the zone settings hold them; a blank one is missing, one that could not be "
                 "read is in unreadable and was not checked. views: the views of the View Map compared with the source "
                 "view of every drawing on the layouts and master layouts. Some views are not meant to be issued (working "
                 "plans, 3D views, checking schedules): list not_on_layouts for the user to judge, or run again with "
                 "exclude_view_keywords (matched against 'ID name' and folder). external_drawings show a file or another "
                 "project, so they count for no view here. If a drawing has an unknown source or a layout was not read, "
                 "the unmatched views are in not_determined: it is not known whether they are placed. Relay warnings. "
                 "drawings_of_other_items show something that is not a View Map view, such as a Project Map item."),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_issue_readiness(port: int, exclude_view_keywords: list[str] | None = None) -> dict:
        """Before issuing drawings: zones (all stories) without a name or a number, and View Map views that are on no
        layout. Views that are never issued can be left out by keyword (exclude_view_keywords, matched against
        'ID name' and folder). Drawings that show an external file or another project, or whose source cannot be read,
        are listed apart; with an unreadable source the unmatched views are not_determined, not unplaced. Read-only."""
        return check_issue_readiness_impl(gateway_provider(), port, exclude_view_keywords)

    return add_tools(server, [(check_issue_readiness, "Check Issue Readiness")])
