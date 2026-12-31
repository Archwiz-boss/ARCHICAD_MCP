"""threshold-opening-takeoff: count doors/windows by the zones on their two sides.
Method: domain/opening-count-by-zone.md."""

from __future__ import annotations

import re
from collections import Counter
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.stories import resolve_story

RELATION_BATCH = 50
MAX_LIST = 300
OPENING_TYPES = {"Door", "Window", "Skylight"}
GROUP_MODES = ("libpart", "id", "width")
# Zones with one of these words in their number or name are outdoors. The owner's choice: the wall between a balcony or
# terrace zone and a room is an exterior wall, and the doors and windows in it are exterior openings.
OUTDOOR_ZONE_KEYWORDS = ["陽台", "陽臺", "露台", "露臺"]
TERRACE_KEYWORDS = ["露台", "露臺", "terrace"]
BALCONY_KEYWORDS = ["陽台", "陽臺", "balcony"]
_SEP = re.compile(r"[\s\-_/．.、,，()（）]+")
_ASCII = re.compile(r"^[a-z0-9 ]+$")


def keyword_hit(text: str | None, keywords: list[str]) -> str | None:
    """Return the first keyword found in text. ASCII keywords need word boundaries on a separator-normalised
    copy ('ups' must not hit 'GROUPS'); CJK keywords match as substrings with separators removed."""
    if not text:
        return None
    low = text.lower()
    spaced = " " + _SEP.sub(" ", low).strip() + " "
    compact = _SEP.sub("", low)
    for k in keywords:
        kl = k.lower().strip()
        if not kl:
            continue
        if _ASCII.match(kl):
            if re.search(rf"(?<![a-z0-9]){re.escape(_SEP.sub(' ', kl).strip())}(?![a-z0-9])", spaced):
                return k
        elif _SEP.sub("", kl) in compact:
            return k
    return None


def _room(ref) -> str | None:
    return ref.get("guid") if isinstance(ref, dict) else None


def same_zone_report(rows: list[dict], note: str) -> dict:
    """The openings with the same zone on both sides, for the user to check: cut to MAX_LIST, all of them counted."""
    return {"count": len(rows), "openings": rows[:MAX_LIST], "truncated": len(rows) > MAX_LIST} \
        | ({"note": note} if rows else {})


def count_openings_by_zone_impl(gw: ArchicadGateway, port: int, story: str | int | None = None,
                                opening_types: list[str] | None = None,
                                exclude_zone_keywords: list[str] | None = None,
                                exclude_libpart_keywords: list[str] | None = None,
                                group_by: str = "libpart") -> dict:
    types = opening_types or ["Door"]
    bad = set(types) - OPENING_TYPES
    if bad:
        raise ac.ArchicadDataError(f"Unsupported opening types {sorted(bad)}. Allowed: {sorted(OPENING_TYPES)}")
    zone_kw = list(exclude_zone_keywords or [])
    lib_kw = list(exclude_libpart_keywords or [])
    prop = None
    if group_by not in GROUP_MODES:
        prop = ac.resolve_property(gw, port, group_by, {})
    st = resolve_story(gw, port, story) if story is not None else None
    idx = st["index"] if st else None

    guids: list[str] = []
    for t in types:
        guids.extend(ac.elements_by_type(gw, port, t))
    openings: dict[str, dict] = {}
    unreadable = 0
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "details", "hotlinkId"])):
        if "error" in row:
            unreadable += 1
            continue
        if idx is not None and (row.get("floorIndex") is None or int(row["floorIndex"]) != idx):
            continue
        d = row.get("details") or {}
        openings[gid] = {"guid": gid, "type": row.get("type"), "id": row.get("id"),
                         "libpart": (d.get("libPart") or {}).get("name"), "width_m": d.get("width"),
                         "hotlinked": bool(row.get("hotlinkId"))}

    order = list(openings)
    same = ac.guid_spelling()
    sides: dict[str, list[str]] = {}
    no_relation: list[dict] = []
    for part in ac.chunks(order, RELATION_BATCH):
        res = gw.tapir(port, "GetRelationsOfElements", {"elements": [ac.eid(x) for x in part]})
        rels = res.get("relations", [])
        if len(rels) != len(part):
            raise ac.ArchicadDataError("GetRelationsOfElements results not aligned with the input.")
        for gid, rel in zip(part, rels):
            orl = rel.get("openingRelations") if isinstance(rel, dict) else None
            if orl is None:
                no_relation.append({"guid": gid, "error": ac.error_text(rel)})
                sides[gid] = []
                continue
            sides[gid] = [same(z) for z in (_room(orl.get("fromRoom")), _room(orl.get("toRoom"))) if z]

    zone_ids = list(dict.fromkeys(z for zs in sides.values() for z in zs))
    zones: dict[str, dict] = {}
    for zid, row in zip(zone_ids, ac.details_of(gw, port, zone_ids, ["details"])):
        d = (row.get("details") or {}) if "error" not in row else {}
        zones[zid] = {"guid": zid, "number": d.get("numberStr"), "name": d.get("name"),
                      "unreadable": "error" in row}

    prop_values: dict[str, object] = {}
    if prop:
        ids = list(openings)
        for gid, cells in zip(ids, ac.property_values(gw, port, ids, [prop["guid"]], True, availability=True)):
            prop_values[gid] = ac.value_or_error(cells[0])

    included, excluded, no_zone = [], [], []
    for gid in order:
        o = openings[gid]
        zs = [zones[z] for z in sides.get(gid, []) if z in zones]
        o = o | {"zones": [{"number": z["number"], "name": z["name"]} for z in zs]}
        if not zs:
            no_zone.append(o)
            continue
        hit = next((f"zone '{z['name'] or z['number']}' matches '{k}'"
                    for z in zs for k in [keyword_hit(f"{z['number'] or ''} {z['name'] or ''}", zone_kw)] if k), None)
        if not hit:
            k = keyword_hit(o["libpart"], lib_kw)
            hit = f"library part '{o['libpart']}' matches '{k}'" if k else None
        if hit:
            excluded.append(o | {"reason": hit})
        else:
            included.append(o)

    def key(o: dict) -> str:
        if prop:
            return ac.group_label(prop_values.get(o["guid"]))
        if group_by == "id":
            return ac.typed_label(o["id"], r"\(no id\)") if o["id"] else "(no id)"
        if group_by == "width":
            return f"{round(o['width_m'] * 1000)} mm" if isinstance(o["width_m"], (int, float)) else "(no width)"
        return ac.typed_label(o["libpart"], r"\(no library part\)") if o["libpart"] else "(no library part)"

    groups: dict[str, dict] = {}
    for o in included:
        gk = groups.setdefault(key(o), {"count": 0, "opening_width_sum_m": 0.0, "missing_width": 0})
        gk["count"] += 1
        if isinstance(o["width_m"], (int, float)):
            gk["opening_width_sum_m"] = round(gk["opening_width_sum_m"] + o["width_m"], 6)
        else:
            gk["missing_width"] += 1
    # Counted by zone GUID: an opening with one zone on both sides counts once there.
    by_guid: Counter = Counter()
    same_zone = []
    for o in included:
        ends = [z for z in sides[o["guid"]] if z in zones]
        by_guid.update(set(ends))
        if len(ends) == 2 and ends[0] == ends[1]:
            same_zone.append({k: o[k] for k in ("guid", "type", "id", "libpart")}
                             | {"zone": {k: zones[ends[0]][k] for k in ("guid", "number", "name")}})
    labels: dict[str, str] = {}
    for zid in by_guid:
        label = f"{zones[zid]['number'] or ''} {zones[zid]['name'] or ''}".strip()
        labels[zid] = ac.typed_label(label, r"\(unnamed zone\)") if label else "(unnamed zone)"
    # Repeat until every zone has its own key: a zone's real name can equal another zone's name with its GUID added.
    while len(set(labels.values())) < len(labels):
        shared = Counter(labels.values())
        labels = {zid: label if shared[label] == 1 else f"{label} [{zid}]" for zid, label in labels.items()}
    per_zone = {label: by_guid[zid] for zid, label in labels.items()}

    warnings = ac.zone_layer_warnings(gw, port, idx)
    if order and not zone_ids:
        warnings.append("None of the openings has a zone on either side. Check that zones exist and reach "
                        "the walls, and that their layers are shown, before using these counts.")

    counted = [prop_values.get(o["guid"]) for o in included]
    warnings += ac.unreadable_warning(counted, "counted openings", prop["ref"] if prop else "",
                                      "They are in the group '(unreadable)', apart from '(empty)'.")

    return {
        "story": {"index": idx, "name": st.get("name")} if st else None,
        "opening_types": types,
        "warnings": warnings,
        "rules": {"exclude_zone_keywords": zone_kw, "exclude_libpart_keywords": lib_kw,
                  "group_by": prop["ref"] if prop else group_by},
        "total_openings": len(order),
        "included": len(included),
        "groups": dict(sorted(groups.items(), key=lambda kv: (-kv[1]["count"], kv[0]))),
        "per_zone": dict(sorted(per_zone.items())),
        "same_zone_both_sides": same_zone_report(
            same_zone, "Archicad gives the same zone on both sides of these openings; each counts once in per_zone. Ask "
                       "the user to check them: the zone boundary may not separate two rooms, the opening may "
                       "really be inside one room, or its other side may have no zone."),
        "excluded": excluded,
        "no_zone": no_zone,
        "no_relation": no_relation,
        "one_sided": sum(1 for o in included if len(o["zones"]) == 1),
        "unreadable": {"openings": unreadable, "zones": sum(1 for z in zones.values() if z["unreadable"]),
                       "group_property": sum(map(ac.is_unreadable, counted)),
                       "group_property_not_available": ac.not_available_count(counted)},
        "by_type": dict(Counter(o["type"] for o in included)),
        "note": ("per_zone counts an opening once per zone, and in both zones when its sides differ, so its sum can "
                 "exceed included. Zones with the same number and name carry their GUID. An opening touching an excluded zone on either side is excluded. Openings with no zone on either "
                 "side are listed in no_zone and not counted. opening_width_sum_m is the opening width in metres, "
                 "not a threshold length; agree the length source with the user before using it." + ac.LABEL_NOTE),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def count_openings_by_zone(port: int, story: str | None = None, opening_types: list[str] | None = None,
                               exclude_zone_keywords: list[str] | None = None,
                               exclude_libpart_keywords: list[str] | None = None,
                               group_by: str = "libpart") -> dict:
        """Count doors (or windows/skylights) by the zones on their two sides, for threshold and opening takeoffs.
        per_zone counts an opening once per zone, also when the same zone is on both sides; those are listed in
        same_zone_both_sides for the user to check. Excludes an opening when either side's zone number/name or its library part name matches a keyword.
        group_by: 'libpart', 'id', 'width', or a property reference. Read-only."""
        return count_openings_by_zone_impl(gateway_provider(), port, story, opening_types, exclude_zone_keywords,
                                           exclude_libpart_keywords, group_by)

    return add_tools(server, [(count_openings_by_zone, "Count Openings by Zone")])
