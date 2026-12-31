"""Regulatory review data (batch 2c). Methods: domain/exterior-openings-review-archicad.md and
domain/parking-space-check-archicad.md. These tools gather evidence; they never output a compliance verdict."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.archicad import heights
from archicad_study_mcp.archicad import operation
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.openings import (BALCONY_KEYWORDS, OUTDOOR_ZONE_KEYWORDS, TERRACE_KEYWORDS,
                                               keyword_hit, same_zone_report)
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import (_on_story, _relation_warnings, _relations, other_story_openings,
                                               same_zone_row, unread_warnings)
from archicad_study_mcp.tools.walls import _side

STATUS = "pending: design-review data only; verify the rule, ratio and area basis against the official code"
# 建築技術規則建築設計施工編第 42 條第 4 款; which openings it applies to is the user's designation.
DEEP_BALCONY_FACTOR = 0.7


# ---------------------------------------------------------------- exterior openings by zone

def _indoor_across(wall: dict, room_sides: set[str | None], indoor: list[dict]) -> bool:
    """Whether an indoor zone lies, or may lie, across the wall from the rooms on it. Zone outlines are compared too,
    so a zone whose wall relation is missing counts. True when the sides cannot be told."""
    if len(room_sides) != 1 or None in room_sides:
        return True
    b, e = wall.get("begCoordinate"), wall.get("endCoordinate")
    if not b or not e:
        return True
    length = math.hypot(e["x"] - b["x"], e["y"] - b["y"])
    steps = max(1, math.ceil(length / 0.5))
    return any(_side(wall, d, length * i / steps, length * (i + 1) / steps) not in (None, *room_sides)
               for d in indoor for i in range(steps))

def get_exterior_openings_by_zone_impl(gw: ArchicadGateway, port: int, story: str | int,
                                       exclude_zone_keywords: list[str] | None = None,
                                       required_ratio: float | None = None,
                                       band_below_top_m: float | None = None,
                                       apply_operation_factors: bool = False,
                                       opening_types: dict[str, str] | None = None,
                                       type_property: str | None = None,
                                       type_classification_system: str | None = None,
                                       type_value_map: dict[str, str] | None = None,
                                       operation_factors: dict[str, float] | None = None,
                                       required_effective_ratio: float | None = None,
                                       outdoor_zone_keywords: list[str] | None = None,
                                       deep_balcony_openings: list[str] | None = None) -> dict:
    only_with_factors = {"opening_types": opening_types, "type_property": type_property,
                         "type_classification_system": type_classification_system, "type_value_map": type_value_map,
                         "operation_factors": operation_factors, "required_effective_ratio": required_effective_ratio}
    given = [k for k, v in only_with_factors.items() if v is not None]
    if apply_operation_factors:
        if band_below_top_m is None:
            raise ac.ArchicadDataError("apply_operation_factors needs band_below_top_m: the effective area is counted "
                                       "inside the band below the zone top (the method uses 0.8).")
        if type_property and type_classification_system:
            raise ac.ArchicadDataError("Give type_property or type_classification_system, not both.")
        if type_value_map is not None and not (type_property or type_classification_system):
            raise ac.ArchicadDataError("type_value_map needs type_property or type_classification_system.")
        factors, factors_used = operation.factor_table(operation_factors)
        mapping = operation.value_map(type_value_map)
        operation.check_ratio(required_effective_ratio)
    elif given:
        raise ac.ArchicadDataError(f"{', '.join(given)} only work with apply_operation_factors true.")
    table = ac.stories(gw, port)
    st, levels = resolve_story(gw, port, story, table), heights.story_levels(table)
    idx = st["index"]
    other_zones: dict[str, dict] = {}
    zone_ids, zone_rows, zone_bad = _on_story(gw, port, "Zone", idx, ["type", "floorIndex", "details"], other_zones)
    zrel = _relations(gw, port, zone_ids, "zoneRelations")
    same = ac.guid_spelling(zone_ids)
    outdoor_kw = list(OUTDOOR_ZONE_KEYWORDS if outdoor_zone_keywords is None else outdoor_zone_keywords)
    # Balconies and terraces are not a side with a room. A zone of another story can be related to an opening too.
    outdoor: dict[str, dict] = {}
    for z, row in (zone_rows | other_zones).items():
        d = row.get("details") or {}
        if hit := keyword_hit(f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(), outdoor_kw):
            outdoor[same(z)] = {"guid": z, "number": d.get("numberStr"), "name": d.get("name"), "matched_keyword": hit}
    wall_zones: dict[str, set[str]] = defaultdict(set)
    for z, rel in zrel.items():
        if z in outdoor:
            continue
        for wp in (rel or {}).get("wallParts") or []:
            w = same(ac.guid_of(wp))
            if w:
                wall_zones[w].add(z)

    openings: dict[str, dict] = {}
    offsets: dict[str, float | None] = {}  # centre of the opening along its wall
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
            offsets[gid] = heights.finite_number(d.get("centerOffset"))
    orel = _relations(gw, port, list(openings), "openingRelations")
    owners = {same(o["owner"]): o["owner"] for o in openings.values() if o["owner"]}
    owner_details = ac.details_of(gw, port, list(owners.values()), ["floorIndex", "details"])
    # An outer wall often runs along several rooms, so look at the side the zones are on, not at their number.
    sides_of: dict[str, set[str | None]] = defaultdict(set)
    wall_d = {w: row.get("details") or {} for w, row in zip(owners, owner_details)}
    for z, zr in zrel.items():
        if z in outdoor:
            continue
        for wp in (zr or {}).get("wallParts") or []:
            if (w := same(ac.guid_of(wp))) in wall_d:
                sides_of[w].add(_side(wall_d[w], zone_rows[z].get("details") or {},
                                      float(wp.get("begDistance") or 0.0), float(wp.get("endDistance") or 0.0)))
    # A wall base is given above the wall's own home story, a zone top above the zone's: bring both to the zone's story.
    wall_base = heights.wall_bases(dict(zip(owners, owner_details)), idx, levels)

    outdoor_walls = {same(w) for z, rel in zrel.items() if z in outdoor
                     for wp in (rel or {}).get("wallParts") or [] if (w := ac.guid_of(wp))}
    outdoor_parts: dict[str, list[tuple[str, float, float]]] = defaultdict(list)
    for z, rel in zrel.items():
        for wp in ((rel or {}).get("wallParts") or []) if z in outdoor else []:
            if not ac.guid_of(wp):
                continue
            outdoor_parts[same(ac.guid_of(wp))].append(
                (z, float(wp.get("begDistance") or 0.0), float(wp.get("endDistance") or 0.0)))
    indoor = [zone_rows[z].get("details") or {} for z in zone_ids if z not in outdoor]
    across: dict[str, bool] = {}

    kw = list(exclude_zone_keywords or [])
    per_zone: dict[str, list[dict]] = defaultdict(list)
    interior, no_zone, same_zone = 0, 0, []
    outdoor_only, used_outdoor, unrelated = [], {}, []
    zoned_walls = {same(w) for rel in zrel.values() for wp in (rel or {}).get("wallParts") or []
                   if (w := ac.guid_of(wp))}
    for oid, o in openings.items():
        rel = orel.get(oid) or {}
        sides = [same(s) for s in ((rel.get("fromRoom") or {}).get("guid"), (rel.get("toRoom") or {}).get("guid")) if s]
        owner = same(o["owner"])
        wall_one_side = owner is not None and (len(wall_zones.get(owner, ())) == 1 or (
            len(sides_of[owner]) == 1 and None not in sides_of[owner]))
        if not sides:
            no_zone += 1
            if owner in zoned_walls:
                unrelated.append({"guid": oid, "type": o["type"], "id": o["id"], "libpart": o["libpart"]})
            continue
        rooms = [s for s in sides if s not in outdoor]
        beyond = next((outdoor[s] for s in sides if s in outdoor), None)
        used_outdoor.update({s: outdoor[s] for s in sides if s in outdoor})
        if not rooms:
            outdoor_only.append({"guid": oid, "type": o["type"], "id": o["id"], "libpart": o["libpart"],
                                 "outdoor_zones": [{k: outdoor[s][k] for k in ("guid", "number", "name")}
                                                   for s in dict.fromkeys(sides)],
                                 "owner_wall_has_room_zone": owner is not None and bool(wall_zones.get(owner))})
            continue
        one_side = len(rooms) == 1
        # A balcony changes the reading only of the openings related to it. For the others on its wall, the wall stays
        # two-sided while an indoor zone may be across it.
        if wall_one_side and beyond is None and owner in outdoor_walls:
            if owner not in across:
                across[owner] = _indoor_across(wall_d.get(owner, {}), sides_of[owner], indoor)
            wall_one_side = not across[owner]
        # Related to the room only, but placed where an outdoor zone runs along the other side of the wall.
        maybe = None
        if len(sides) == 1 and beyond is None and offsets[oid] is not None and owner in outdoor_parts:
            room_sides = sides_of[owner]
            maybe = next((outdoor[z] for z, beg, end in outdoor_parts[owner]
                          if min(beg, end) <= offsets[oid] <= max(beg, end) and len(room_sides) == 1
                          and None not in room_sides
                          and _side(wall_d.get(owner, {}), zone_rows[z].get("details") or {}, beg, end)
                          not in (None, *room_sides)), None)
        skipped = not (wall_one_side or one_side)  # the final reading: nothing below changes it
        if len(sides) == 2 and sides[0] == sides[1] and sides[0] in zone_rows:
            d = zone_rows[sides[0]].get("details") or {}
            if not keyword_hit(f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip(), kw):
                w, h = heights.finite_number(o["width_m"]), heights.finite_number(o["height_m"])
                area = None if w is None or h is None else w * h
                same_zone.append(same_zone_row(o | {"width_m": w, "height_m": h}, area, sides[0], d)
                                 | {"skipped_as_interior": skipped})
        if skipped:
            interior += 1
            continue
        if wall_one_side and one_side and beyond:
            evidence = ("exterior candidate: every room zone along the owner wall is on one side of it, and the other "
                        "side of the opening is the outdoor zone in adjoins_outdoor_zone")
        elif wall_one_side and one_side and maybe:
            evidence = ("exterior candidate: every room zone along the owner wall is on one side of it; an outdoor zone "
                        "is on the other side here but is not related to the opening (may_adjoin_outdoor_zone)")
        elif wall_one_side and one_side:
            evidence = ("exterior candidate: every zone along the owner wall is on one side of it, "
                        "and the other side of the opening has no zone")
        else:
            evidence = "uncertain: only one of the two exterior signals holds"
        adjoins = {"adjoins_outdoor_zone": {k: beyond[k] for k in ("guid", "number", "name")}} if beyond else {}
        if maybe:
            adjoins = {"may_adjoin_outdoor_zone": {k: maybe[k] for k in ("guid", "number", "name")}}
        for z in dict.fromkeys(rooms):  # once per zone, also when the zone is on both sides
            per_zone[z].append(o | {"evidence": evidence} | adjoins)

    deep = None  # None: the user designated nothing; an empty list says that no balcony is deep
    if deep_balcony_openings is not None:
        deep = {operation.opening_of(k, openings, "deep_balcony_openings"): k for k in deep_balcony_openings}

    tops = heights.zone_tops(gw, port, zone_ids)
    out_zones = []
    for z in zone_ids:
        d = zone_rows[z].get("details") or {}
        label = f"{d.get('numberStr') or ''} {d.get('name') or ''}".strip()
        if z in outdoor or keyword_hit(label, kw):
            continue
        area = geo.polygon(d.get("polygonOutline") or [], d.get("polygonArcs"), d.get("holes"))["area_m2"]
        top, why = tops[z]
        rows, total, band_known, band_unknown, warnings = [], 0.0, [], 0, []
        if top is None:
            warnings.append(f"zone top not read from Archicad ({why}); zone_top_m and the band areas are left empty")
        for o in per_zone.get(z, []):
            w, h = heights.finite_number(o["width_m"]), heights.finite_number(o["height_m"])
            o = o | {"width_m": w, "height_m": h}
            if w is None or h is None:
                warnings.append(f"{o['id'] or o['guid']}: size missing")
                rows.append(o | {"area_m2": None} | ({} if band_below_top_m is None else {"band_area_m2": None}))
                band_unknown += 1
                continue
            a = w * h
            total += a
            row = o | {"area_m2": a}
            if band_below_top_m is not None:
                base, base_err = wall_base.get(same(o["owner"]), (None, "wall base missing"))
                op_bottom, op_top, lacking = heights.opening_span(base, o["sill_m"], h, base_error=base_err)
                if top is None or lacking:
                    row["band_area_m2"] = None
                    band_unknown += 1
                    if lacking:
                        warnings.append(f"{o['id'] or o['guid']}: band area not computed ({lacking})")
                else:
                    row["band_area_m2"] = w * heights.span_overlap(op_bottom, op_top, top - band_below_top_m, top)
                    row["opening_bottom_m"], row["opening_top_m"] = op_bottom, op_top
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
        compared = rec["ratio"]
        if deep is not None:
            for row in rows:
                factor = DEEP_BALCONY_FACTOR if row["guid"] in deep else 1.0
                row["daylight_area_m2"] = None if row["area_m2"] is None else row["area_m2"] * factor
            rec["daylight_area_m2"] = sum(r["daylight_area_m2"] for r in rows if r["daylight_area_m2"] is not None)
            compared = rec["daylight_ratio"] = (rec["daylight_area_m2"] / area) if area else None
        if required_ratio is not None and compared is not None:
            rec["below_required"] = compared < required_ratio
        out_zones.append(rec)

    other_story, other_warnings = other_story_openings(
        gw, port, idx, others, {r["guid"]: zone_rows[r["guid"]].get("details") or {} for r in out_zones}, openings, orel,
        tops, levels, zone_bad)
    listed_rows = {o["guid"]: o for r in out_zones for o in r["openings"]}
    balcony_warnings, deep_report = _balcony_notes(listed_rows, deep, outdoor)
    if any(o["owner_wall_has_room_zone"] for o in outdoor_only):
        balcony_warnings.append("Some openings in outdoor_only_openings are related to outdoor zones only although "
                                "there is a room along their wall. Check whether they belong to a room; they are "
                                "not counted.")
    unrelated_note = (f"{len(unrelated)} openings have no zone on either side although their wall has zone records, so "
                      "their relations may be missing. They are not counted; check them "
                      "(unrelated_openings_on_zone_walls).")
    # Without outdoor zones the old fields stay as they were; the field below then carries the reminder.
    if unrelated and outdoor:
        balcony_warnings.append(unrelated_note)
    result = {
        "story": {"index": idx, "name": st.get("name")},
        "status": STATUS,
        "warnings": (_relation_warnings(gw, port, idx, zone_ids, openings, orel) + unread_warnings(zone_bad, opening_bad)
                     + other_warnings + balcony_warnings),
        "parameters": {"required_ratio": required_ratio, "band_below_top_m": band_below_top_m,
                       "exclude_zone_keywords": kw, "outdoor_zone_keywords": outdoor_kw},
        "zones": sorted(out_zones, key=lambda r: (str(r["number"] or ""), str(r["name"] or ""))),
        "same_zone_both_sides": same_zone_report(
            same_zone, "Archicad gives the same zone on both sides of these openings. The list is for the user to check: it "
                       "shows at most 300 and does not say what was counted. skipped_as_interior only says whether the "
                       "exterior filter left the opening out. One that stayed counts once in opening_area_m2 when its width "
                       "and height are known, and in band_area_m2 only with the part inside the band."),
        "other_story_openings": other_story,
        "outdoor_zones": sorted((z for k, z in outdoor.items() if k in zone_rows or k in used_outdoor),
                                key=lambda z: (str(z["number"] or ""), str(z["name"] or ""))),
        "outdoor_only_openings": same_zone_report(
            outdoor_only, "Only outdoor zones are related to these openings, so they count for no room. "
                          "The list shows at most 300."),
        "interior_openings_skipped": interior,
        "openings_without_zone": no_zone,
        "unreadable": {"zones": zone_bad, "openings": opening_bad},
        "note": ("Opening area is the nominal width × height, not glazing or openable area. Exterior status comes "
                 "from zone relations, not wall function. Heights are above this story: zone top = the top "
                 "elevation Archicad shows for the zone, floor thickness included; opening bottom = owner wall base "
                 "(home story level + bottom offset, converted to this story) + sill height. "
                 "Curtain wall panels and skylights are not included."),
    }
    if unrelated:
        result["unrelated_openings_on_zone_walls"] = same_zone_report(unrelated, unrelated_note)
    if outdoor:
        result["note"] += (" Zones in outdoor_zones are treated as outdoors, by their number or name only. Balcony "
                           "depth is not measured.")
    if deep is not None:
        result["parameters"]["deep_balcony_openings"] = list(deep_balcony_openings)
        result["deep_balcony"] = deep_report
    if not apply_operation_factors:
        return result

    designated = operation.designations(opening_types, openings)
    listed = list(dict.fromkeys(o["guid"] for r in out_zones for o in r["openings"]))
    source = "property" if type_property else "classification" if type_classification_system else None
    wanted = [g for g in listed if g not in designated and openings[g]["type"] != "Door"]
    read = {}
    if type_property:
        read = operation.property_texts(gw, port, type_property, wanted)
    elif type_classification_system:
        read = operation.classification_texts(gw, port, type_classification_system, wanted)
    typed = {g: operation.judge(openings[g], factors, designated.get(g), source, read.get(g), mapping) for g in listed}
    for rec in out_zones:
        operation.add_effective(rec, typed, required_effective_ratio)
    counts: dict[str, int] = defaultdict(int)
    for t in typed.values():
        counts[t.kind or "unknown"] += 1
    result["parameters"] |= {"apply_operation_factors": True} | only_with_factors
    result["smoke_exhaust_factors"] = {
        "factors": factors_used,
        "openings_by_type": dict(sorted(counts.items())),
        "designations_not_used": [{"guid": g, "key": key, "type": kind,
                                   "reason": "the opening is in no zone list of this result"}
                                  for g, (kind, key) in designated.items() if g not in typed],
        "reminders": [
            "The factors are a project decision, not law: the regulations give no factor.",
            "The zone top stands in for the ceiling. Under this assumption, a lower actual ceiling would make the height "
            "band move down, and openings currently outside it may enter the band.",
            "Areas are nominal width × height inside the band, times the factor; they are not measured openable areas.",
            "The status stays pending: no pass or fail. Curtain wall panels and skylights are not included.",
        ],
    }
    return result


def _balcony_notes(listed: dict[str, dict], deep: dict[str, str] | None,
                   outdoor: dict[str, dict]) -> tuple[list[str], dict | None]:
    """The warnings about balconies and terraces, and what was done with deep_balcony_openings. listed are the
    opening rows of the result by GUID."""
    labels = {g: f"{z['number'] or ''} {z['name'] or ''}" for g, o in listed.items()
              if (z := o.get("adjoins_outdoor_zone"))}
    terrace = {g for g, label in labels.items() if keyword_hit(label, TERRACE_KEYWORDS)}
    adjoining = [g for g, o in listed.items() if "adjoins_outdoor_zone" in o]
    maybe = [g for g, o in listed.items() if "may_adjoin_outdoor_zone" in o and g not in (deep or {})]
    out = [f"{len(maybe)} openings may adjoin a balcony or terrace that Archicad did not relate to them "
           "(may_adjoin_outdoor_zone). They are counted; ask the user to check them."] if maybe else []
    if deep is None:
        balcony = len(adjoining) - len(terrace)
        return out + ([f"{balcony} openings adjoin a balcony and no daylight discount was applied. Give those behind "
                       "a balcony deeper than 2 m in deep_balcony_openings (the depth is not measured)."]
                      if balcony else []), None
    used = [g for g in deep if g in listed]
    lone = [g for g in used if g not in adjoining]
    report = {"factor": DEEP_BALCONY_FACTOR, "openings": used,
              "designations_not_used": [{"guid": g, "key": key, "reason": "the opening is in no zone list of this result"}
                                        for g, key in deep.items() if g not in listed],
              "without_adjoining_outdoor_zone": lone}

    def names(guids: list[str]) -> str:
        return ", ".join(str(listed[g]["id"] or g) for g in guids)

    if on_terrace := [g for g in used if g in terrace]:
        out.append(f"Discounted although they adjoin a terrace: {names(on_terrace)}. 第 42 條第 4 款寫「露臺除外」; "
                   "ask the user to confirm.")
    if unclear := [g for g in used if g in labels and g not in terrace
                   and not keyword_hit(labels[g], BALCONY_KEYWORDS)]:
        out.append(f"The names of the zones beside {names(unclear)} do not tell a balcony or a terrace; 第 42 條第 4 款"
                   "寫「露臺除外」, so check that they are not terraces.")
    if lone:
        out.append(f"Discounted with no adjoining outdoor zone in the model: {names(lone)}. Confirm that a balcony "
                   "or corridor deeper than 2 m is outside them.")
    return out, report


# ---------------------------------------------------------------- parking

def check_parking_spaces_impl(gw: ArchicadGateway, port: int, story: str | int | None = None,
                              libpart_keywords: list[str] | None = None,
                              min_width_m: float | None = None, min_length_m: float | None = None,
                              accessible_keywords: list[str] | None = None,
                              accessible_min_width_m: float | None = None,
                              group_property: str | None = None,
                              accessible_min_length_m: float | None = None) -> dict:
    standard_source = "default (建築技術規則建築設計施工編第 60 條)"
    accessible_source = "default (建築物無障礙設施設計規範 804.1)"

    def threshold(given, default, source):
        return (default, source) if given is None else (given, "given in this call")

    min_width_m, width_from = threshold(min_width_m, 2.5, standard_source)
    min_length_m, length_from = threshold(min_length_m, 5.5, standard_source)
    accessible_min_width_m, acc_width_from = threshold(accessible_min_width_m, 3.5, accessible_source)
    # Never inherits min_length_m: the accessible length is longer than the standard one.
    accessible_min_length_m, acc_length_from = threshold(accessible_min_length_m, 6.0, accessible_source)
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
        a, b = ac.plain_number(dim.get("x")), ac.plain_number(dim.get("y"))
        width = None if a is None or b is None else min(a, b)
        length = None if width is None else max(a, b)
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
            continue
        need_l = accessible_min_length_m if s["accessible"] else min_length_m
        if s["width_m"] + 1e-6 < need_w or s["length_m"] + 1e-6 < need_l:
            undersized.append(s | {"required": {"width_m": need_w, "length_m": need_l}})

    return {
        "story": {"index": idx, "name": st.get("name")} if st else None,
        "status": STATUS,
        "rules": {"libpart_keywords": lib_kw, "accessible_keywords": acc_kw, "min_width_m": min_width_m,
                  "min_length_m": min_length_m, "accessible_min_width_m": accessible_min_width_m,
                  "accessible_min_length_m": accessible_min_length_m,
                  "thresholds": {
                      "standard": {"min_width_m": min_width_m, "width_source": width_from,
                                   "min_length_m": min_length_m, "length_source": length_from},
                      "accessible": {"min_width_m": accessible_min_width_m, "width_source": acc_width_from,
                                     "min_length_m": accessible_min_length_m, "length_source": acc_length_from}},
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
                                      band_below_top_m: float | None = None,
                                      apply_operation_factors: bool = False,
                                      opening_types: dict[str, str] | None = None,
                                      type_property: str | None = None,
                                      type_classification_system: str | None = None,
                                      type_value_map: dict[str, str] | None = None,
                                      operation_factors: dict[str, float] | None = None,
                                      required_effective_ratio: float | None = None,
                                      outdoor_zone_keywords: list[str] | None = None,
                                      deep_balcony_openings: list[str] | None = None) -> dict:
        """Per-zone exterior window/door evidence for daylight and smoke-exhaust reviews on one story: opening
        sizes, exterior evidence from zone relations, opening-to-floor-area ratio and, with band_below_top_m,
        the opening area inside a band below the zone top Archicad shows (floor thickness included). An opening
        counts at most once per zone. band_area_m2 is null, not 0, when an opening could not be computed;
        band_area_known_m2 has the known part. other_story_openings lists openings left out because of their story.
        same_zone_both_sides lists openings to check, not what was counted. Read-only; returns pending design-review data,
        never a compliance verdict.

        Zones named 陽台、陽臺、露台、露臺 (outdoor_zone_keywords changes the words, [] turns this off) are outdoors: they
        are listed in outdoor_zones, not as rooms, and a door or window from a room to one is an exterior opening of
        the room, marked adjoins_outdoor_zone. deep_balcony_openings [GUID or Element ID] are the openings the user
        says are behind a balcony deeper than 2 m: their daylight area counts 70% in daylight_area_m2 and
        daylight_ratio, which below_required then uses; opening_area_m2, ratio and smoke exhaust areas do not change.
        The depth is never measured or guessed.

        apply_operation_factors (natural smoke exhaust, needs band_below_top_m) adds per opening a type, factor and
        effective_area_m2, from: opening_types {GUID or Element ID: type}; else the value of type_property or
        type_classification_system, read through type_value_map {value: type} when given; else words in the library
        part name. Types: casement, sliding, awning, louver, fixed. operation_factors {type: 0-1} overrides the owner's
        factors (a project decision, not law). Unknown types (doors not designated, folding or combined windows,
        unclear names) keep a null type and factor and stay in unknown_openings. A numeric zero band_area_m2 gives
        zero effective area even for an unknown type. The zone-top-as-ceiling assumption sets the height band.
        A lower actual ceiling moves the band down and may bring those openings into it. The zone's effective_area_m2
        and effective_ratio are null if any band area is missing or any unknown type has nonzero band area.
        unknown_openings_count includes all unknown types. unknown_openings_affecting_effective_area_count counts
        unknown types with nonzero or missing band area. While the zone total is null, effective_area_known_part_m2
        reports any computable portion. required_effective_ratio (for example 0.02) flags effective_below_required;
        required_ratio stays on the whole openings."""
        return get_exterior_openings_by_zone_impl(gateway_provider(), port, story, exclude_zone_keywords,
                                                  required_ratio, band_below_top_m, apply_operation_factors,
                                                  opening_types, type_property, type_classification_system,
                                                  type_value_map, operation_factors, required_effective_ratio,
                                                  outdoor_zone_keywords, deep_balcony_openings)

    def check_parking_spaces(port: int, story: str | None = None, libpart_keywords: list[str] | None = None,
                             min_width_m: float | None = None, min_length_m: float | None = None,
                             accessible_keywords: list[str] | None = None,
                             accessible_min_width_m: float | None = None, group_property: str | None = None,
                             accessible_min_length_m: float | None = None) -> dict:
        """Count parking-space objects (library part name keywords) by group and list those below the minimum
        width/length. Standard spaces default to 2.5 x 5.5 m; accessible spaces (library part name keywords) have
        their own minimums, default 3.5 x 6.0 m, and do not take min_width_m or min_length_m. rules.thresholds
        states each value used and where it came from. Read-only; pending design-review data, not a compliance
        verdict."""
        return check_parking_spaces_impl(gateway_provider(), port, story, libpart_keywords, min_width_m,
                                         min_length_m, accessible_keywords, accessible_min_width_m, group_property,
                                         accessible_min_length_m)

    return add_tools(server, [(get_exterior_openings_by_zone, "Get Exterior Openings by Zone"),
                              (check_parking_spaces, "Check Parking Spaces")])
