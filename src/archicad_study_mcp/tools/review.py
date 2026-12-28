"""Regulatory review data (batch 2c). Methods: domain/exterior-openings-review-archicad.md and
domain/parking-space-check-archicad.md. These tools gather evidence; they never output a compliance verdict."""

from __future__ import annotations

from collections import defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import keyword_hit, same_zone_report
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import (_on_story, _relation_warnings, _relations, other_story_openings,
                                               same_zone_row)
from archicad_study_mcp.tools.walls import _side

STATUS = "pending: design-review data only; verify the rule, ratio and area basis against the official code"
# Zone height is measured from the top of the floor finish, so offset + height falls short by the floor thickness.
ZONE_TOP_PROPERTY = "BuiltIn:General_TopElevationToHomeStory"


# ---------------------------------------------------------------- exterior openings by zone

def _zone_tops(gw: ArchicadGateway, port: int, zone_ids: list[str]) -> dict[str, tuple[float | None, str | None]]:
    """Per zone the top elevation above its home story as Archicad shows it, or None and why it could not be read. Whatever
    goes wrong with this read, the opening areas do not need it, so nothing is raised."""
    if not zone_ids:
        return {}
    try:
        prop = ac.resolve_property(gw, port, ZONE_TOP_PROPERTY)["guid"]
        cells = [row[0] for row in ac.property_values(gw, port, zone_ids, [prop])]
    except Exception as e:
        return {z: (None, f"{type(e).__name__}: {e}") for z in zone_ids}
    out = {}
    for z, cell in zip(zone_ids, cells):
        top = ac.plain_number(cell.get("value"))
        out[z] = (top, None if top is not None else str(cell.get("error") or f"value {cell.get('value')!r}"))
    return out


def get_exterior_openings_by_zone_impl(gw: ArchicadGateway, port: int, story: str | int,
                                       exclude_zone_keywords: list[str] | None = None,
                                       required_ratio: float | None = None,
                                       band_below_top_m: float | None = None) -> dict:
    st = resolve_story(gw, port, story)
    idx = st["index"]
    zone_ids, zone_rows, zone_bad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"])
    zrel = _relations(gw, port, zone_ids, "zoneRelations")
    same = ac.guid_spelling(zone_ids)
    wall_zones: dict[str, set[str]] = defaultdict(set)
    for z, rel in zrel.items():
        for wp in (rel or {}).get("wallParts") or []:
            w = same(ac.guid_of(wp))
            if w:
                wall_zones[w].add(z)

    openings: dict[str, dict] = {}
    others: dict[str, dict] = {}
    opening_bad = 0
    for etype in ("Window", "Door"):
        guids, rows, bad = _on_story(gw, port, etype, idx, ["type", "id", "floorIndex", "details"],
                                     others)
        opening_bad += bad
        for gid in guids:
            d = rows[gid].get("details") or {}
            openings[gid] = {"guid": gid, "type": etype, "id": rows[gid].get("id"),
                             "libpart": (d.get("libPart") or {}).get("name"),
                             "owner": (d.get("ownerElementId") or {}).get("guid"),
                             "width_m": d.get("width"), "height_m": d.get("height"),
                             "sill_m": d.get("sillHeight")}
    orel = _relations(gw, port, list(openings), "openingRelations")
    owners = {same(o["owner"]): o["owner"] for o in openings.values() if o["owner"]}
    wall_base = {}
    owner_details = ac.details_of(gw, port, list(owners.values()), ["floorIndex", "details"])
    # An outer wall often runs along several rooms, so look at the side the zones are on, not at their number.
    sides_of: dict[str, set[str | None]] = defaultdict(set)
    wall_d = {w: row.get("details") or {} for w, row in zip(owners, owner_details)}
    for z, zr in zrel.items():
        for wp in (zr or {}).get("wallParts") or []:
            if (w := same(ac.guid_of(wp))) in wall_d:
                sides_of[w].add(_side(wall_d[w], zone_rows[z].get("details") or {},
                                      float(wp.get("begDistance") or 0.0), float(wp.get("endDistance") or 0.0)))
    # A wall base is given above the wall's own home story, a zone top above the zone's: bring both to the zone's story.
    levels = {s.get("index"): ac.plain_number(s.get("level")) for s in ac.stories(gw, port)}
    for w, row in zip(owners, owner_details):
        offset, floor = ac.plain_number((row.get("details") or {}).get("bottomOffset")), row.get("floorIndex")
        if offset is None:
            wall_base[w] = (None, "wall base missing")
        elif floor == idx:
            wall_base[w] = (offset, None)
        elif levels.get(floor) is None or levels.get(idx) is None:
            wall_base[w] = (None, "the wall has another home story and a story level is missing")
        else:
            wall_base[w] = (levels[floor] + offset - levels[idx], None)

    kw = list(exclude_zone_keywords or [])
    per_zone: dict[str, list[dict]] = defaultdict(list)
    interior, same_zone = 0, []
    for oid, o in openings.items():
        rel = orel.get(oid) or {}
        sides = [same(s) for s in ((rel.get("fromRoom") or {}).get("guid"), (rel.get("toRoom") or {}).get("guid")) if s]
        owner = same(o["owner"])
        wall_one_side = owner is not None and (len(wall_zones.get(owner, ())) == 1 or (
            len(sides_of[owner]) == 1 and None not in sides_of[owner]))
        one_side = len(sides) == 1
        if not sides:
            continue
        if len(sides) == 2 and sides[0] == sides[1] and sides[0] in zone_rows:
            d = zone_rows[sides[0]].get("details") or {}
            if not keyword_hit(f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(), kw):
                sized = all(isinstance(o[k], (int, float)) for k in ("width_m", "height_m"))
                same_zone.append(same_zone_row(o, o["width_m"] * o["height_m"] if sized else None, sides[0], d)
                                 | {"skipped_as_interior": not wall_one_side})
        if wall_one_side and one_side:
            evidence = ("exterior candidate: every zone along the owner wall is on one side of it, "
                        "and the other side of the opening has no zone")
        elif wall_one_side or one_side:
            evidence = "uncertain: only one of the two exterior signals holds"
        else:
            interior += 1
            continue
        for z in dict.fromkeys(sides):  # once per zone, also when the zone is on both sides
            per_zone[z].append(o | {"evidence": evidence})

    tops = _zone_tops(gw, port, zone_ids)
    out_zones = []
    for z in zone_ids:
        d = zone_rows[z].get("details") or {}
        label = f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip()
        if keyword_hit(label, kw):
            continue
        area = geo.polygon(d.get("polygonOutline") or [], d.get("polygonArcs"), d.get("holes"))["area_m2"]
        top, why = tops[z]
        rows, total, band_known, band_unknown, warnings = [], 0.0, [], 0, []
        if top is None:
            warnings.append(f"zone top not read from Archicad ({why}); zone_top_m and the band areas are left empty")
        for o in per_zone.get(z, []):
            w, h, sill = o["width_m"], o["height_m"], ac.plain_number(o["sill_m"])
            if not all(isinstance(v, (int, float)) for v in (w, h)):
                warnings.append(f"{o['id'] or o['guid']}: size missing")
                rows.append(o | {"area_m2": None} | ({} if band_below_top_m is None else {"band_area_m2": None}))
                band_unknown += 1
                continue
            a = w * h
            total += a
            row = o | {"area_m2": a}
            if band_below_top_m is not None:
                base, lacking = wall_base.get(same(o["owner"]), (None, "wall base missing"))
                if sill is None:
                    lacking = "sill height missing"
                if top is None or lacking:
                    row["band_area_m2"] = None
                    band_unknown += 1
                    if lacking:
                        warnings.append(f"{o['id'] or o['guid']}: band area not computed ({lacking})")
                else:
                    bottom = base + sill
                    lo, hi = max(bottom, top - band_below_top_m), min(bottom + h, top)
                    row["band_area_m2"] = w * max(0.0, hi - lo)
                    row["opening_bottom_m"], row["opening_top_m"] = bottom, bottom + h
                    band_known.append(row["band_area_m2"])
            rows.append(row)
        rec = {"guid": z, "number": d.get("numberStr"), "name": d.get("name"), "polygon_area_m2": area,
               "zone_top_m": top, "openings": rows, "opening_area_m2": total,
               "ratio": (total / area) if area else None, "warnings": warnings}
        if band_below_top_m is not None:
            known = sum(band_known) if band_known or not band_unknown else None
            rec["band_area_m2"] = known if top is not None and not band_unknown else None
            rec["band_area_known_m2"] = known if top is not None else None
            rec["band_openings_unknown"] = band_unknown
            rec["band_ratio"] = (rec["band_area_m2"] / area) if area and rec["band_area_m2"] is not None else None
            if band_unknown:
                warnings.append(f"{band_unknown} openings have no band area, so band_area_m2 is left empty, not zero; "
                                "band_area_known_m2 holds the part that could be computed")
        if required_ratio is not None and rec["ratio"] is not None:
            rec["below_required"] = rec["ratio"] < required_ratio
        out_zones.append(rec)

    other_story, other_warnings = other_story_openings(gw, port, others, [r["guid"] for r in out_zones])
    return {
        "story": {"index": idx, "name": st.get("name")},
        "status": STATUS,
        "warnings": _relation_warnings(gw, port, idx, zone_ids, openings, orel) + other_warnings,
        "parameters": {"required_ratio": required_ratio, "band_below_top_m": band_below_top_m,
                       "exclude_zone_keywords": kw},
        "zones": sorted(out_zones, key=lambda r: (str(r["number"] or ""), str(r["name"] or ""))),
        "same_zone_both_sides": same_zone_report(
            same_zone, "Archicad gives the same zone on both sides of these openings. The list is for the user to check: it "
                       "shows at most 300 and does not say what was counted. skipped_as_interior only says whether the "
                       "exterior filter left the opening out. One that stayed counts once in opening_area_m2 when its width "
                       "and height are known, and in band_area_m2 only with the part inside the band."),
        "other_story_openings": other_story,
        "interior_openings_skipped": interior,
        "unreadable": {"zones": zone_bad, "openings": opening_bad},
        "note": ("Opening area is the nominal width × height, not glazing or openable area. Exterior status comes "
                 "from zone relations, not wall function. Heights are above this story: zone top = the top "
                 "elevation Archicad shows for the zone, floor thickness included; opening bottom = owner wall base "
                 "(home story level + bottom offset, converted to this story) + sill height. "
                 "Curtain wall panels and skylights are not included."),
    }


# ---------------------------------------------------------------- parking

def check_parking_spaces_impl(gw: ArchicadGateway, port: int, story: str | int | None = None,
                              libpart_keywords: list[str] | None = None,
                              min_width_m: float = 2.5, min_length_m: float = 5.5,
                              accessible_keywords: list[str] | None = None,
                              accessible_min_width_m: float = 3.5,
                              group_property: str | None = None) -> dict:
    lib_kw = list(libpart_keywords or ["停車", "車位", "parking"])
    acc_kw = list(accessible_keywords or ["無障礙", "accessible", "disabled"])
    st = resolve_story(gw, port, story) if story is not None else None
    idx = st["index"] if st else None
    guids = ac.elements_by_type(gw, port, "Object")
    spaces, unreadable = [], 0
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "details", "hotlinkId"])):
        if "error" in row:
            unreadable += 1
            continue
        if idx is not None and (row.get("floorIndex") is None or int(row["floorIndex"]) != idx):
            continue
        d = row.get("details") or {}
        lib = (d.get("libPart") or {}).get("name")
        if not keyword_hit(lib, lib_kw):
            continue
        dim = d.get("dimensions") or {}
        a, b = dim.get("x"), dim.get("y")
        width = min(a, b) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
        length = max(a, b) if width is not None else None
        spaces.append({"guid": gid, "id": row.get("id"), "libpart": lib, "floor_index": row.get("floorIndex"),
                       "width_m": width, "length_m": length, "hotlinked": bool(row.get("hotlinkId")),
                       "accessible": bool(keyword_hit(lib, acc_kw))})

    prop_vals: dict[str, object] = {}
    prop = None
    if group_property and spaces:
        prop = ac.resolve_property(gw, port, group_property, {})
        ids = [s["guid"] for s in spaces]
        for gid, cells in zip(ids, ac.property_values(gw, port, ids, [prop["guid"]], True, availability=True)):
            prop_vals[gid] = ac.value_or_error(cells[0])

    groups: dict[str, int] = defaultdict(int)
    undersized, no_size = [], []
    for s in spaces:
        if prop:
            s["group"] = ac.group_label(prop_vals.get(s["guid"]))
        else:
            s["group"] = "accessible" if s["accessible"] else "standard"
        groups[s["group"]] += 1
        need_w = accessible_min_width_m if s["accessible"] else min_width_m
        if s["width_m"] is None:
            no_size.append(s)
        elif s["width_m"] + 1e-6 < need_w or s["length_m"] + 1e-6 < min_length_m:
            undersized.append(s | {"required": {"width_m": need_w, "length_m": min_length_m}})

    return {
        "story": {"index": idx, "name": st.get("name")} if st else None,
        "status": STATUS,
        "rules": {"libpart_keywords": lib_kw, "accessible_keywords": acc_kw, "min_width_m": min_width_m,
                  "min_length_m": min_length_m, "accessible_min_width_m": accessible_min_width_m,
                  "group_by": prop["ref"] if prop else "accessible/standard"},
        "warnings": ac.unreadable_warning(prop_vals.values(), "parking spaces", prop["ref"] if prop else "",
                                          "They are in the group '(unreadable)', apart from '(empty)'."),
        "total": len(spaces),
        "groups": dict(sorted(groups.items())),
        "below_minimum": undersized,
        "size_unknown": no_size,
        "hotlinked": sum(1 for s in spaces if s["hotlinked"]),
        "unreadable": unreadable,
        "unreadable_group_property": sum(map(ac.is_unreadable, prop_vals.values())),
        "group_property_not_available": ac.not_available_count(prop_vals.values()),
        "spaces": spaces,
        "note": ("Parking spaces are Objects whose library part name matches a keyword; their footprint is the "
                 "object's bounding dimensions (short side = width). Minimums are design-review inputs, not a "
                 "verified code reading. Headroom (2.1 m) is not checked here." + ac.LABEL_NOTE),
    }


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def get_exterior_openings_by_zone(port: int, story: str, exclude_zone_keywords: list[str] | None = None,
                                      required_ratio: float | None = None,
                                      band_below_top_m: float | None = None) -> dict:
        """Per-zone exterior window/door evidence for daylight and smoke-exhaust reviews on one story: opening
        sizes, exterior evidence from zone relations, opening-to-floor-area ratio and, with band_below_top_m,
        the opening area inside a band below the zone top Archicad shows (floor thickness included). An opening
        counts at most once per zone. band_area_m2 is null, not 0, when an opening could not be computed;
        band_area_known_m2 has the known part.
        same_zone_both_sides lists openings to check, not what was counted. Read-only; returns pending design-review data,
        never a compliance verdict."""
        return get_exterior_openings_by_zone_impl(gateway_provider(), port, story, exclude_zone_keywords,
                                                  required_ratio, band_below_top_m)

    def check_parking_spaces(port: int, story: str | None = None, libpart_keywords: list[str] | None = None,
                             min_width_m: float = 2.5, min_length_m: float = 5.5,
                             accessible_keywords: list[str] | None = None, accessible_min_width_m: float = 3.5,
                             group_property: str | None = None) -> dict:
        """Count parking-space objects (library part name keywords) by group and list those below the given
        minimum width/length, with accessible spaces checked against their own width. Read-only; pending
        design-review data, not a compliance verdict."""
        return check_parking_spaces_impl(gateway_provider(), port, story, libpart_keywords, min_width_m,
                                         min_length_m, accessible_keywords, accessible_min_width_m, group_property)

    return add_tools(server, [(get_exterior_openings_by_zone, "Get Exterior Openings by Zone"),
                              (check_parking_spaces, "Check Parking Spaces")])
