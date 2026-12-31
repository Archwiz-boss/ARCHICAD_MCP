"""model-consistency-checks (subset). Method: domain/model-consistency-archicad.md."""

from __future__ import annotations

import unicodedata
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools

DEFAULT_MARK_PROPERTY = "BuiltIn:General_ElementID"
# Built-in names confirmed on Archicad 28 only; if another version rejects them, pick properties with list_properties.
DEFAULT_AREA_A = "BuiltIn:Zone_CalculatedArea"
DEFAULT_AREA_B = "BuiltIn:Zone_MeasuredArea"
# The two readings of "duplicate mark": shared by different types, or by more than one element.
JUDGEMENTS = ("types", "elements")
TYPED_ELEMENTS = {"Door", "Window", "Skylight"}  # element types with a library part and an opening size


def normalise_mark(value: str) -> str:
    """The key marks are compared by: NFKC (full width to half width), no whitespace at all, upper case."""
    return "".join(unicodedata.normalize("NFKC", value).split()).upper()


def _type_of(row: dict) -> tuple[str, float, float] | None:
    """Library part and opening size, which stand for a type; None when they cannot be read."""
    d = row.get("details") or {}
    name, width, height = (d.get("libPart") or {}).get("name"), d.get("width"), d.get("height")
    if "error" in row or not name or not isinstance(width, (int, float)) or not isinstance(height, (int, float)):
        return None
    return name, round(float(width), 3), round(float(height), 3)


def _type_fields(found: tuple[str, float, float] | None) -> dict:
    if found is None:
        return {"type_unreadable": True}
    return dict(zip(("library_part", "width_m", "height_m"), found))


def check_duplicate_marks_impl(gw: ArchicadGateway, port: int, element_types: list[str] | None = None,
                               mark_property: str = DEFAULT_MARK_PROPERTY, judgement: str | None = None) -> dict:
    defaulted = judgement is None
    judgement = "types" if defaulted else judgement
    if judgement not in JUDGEMENTS:
        raise ac.ArchicadDataError(
            'judgement is "types" (one mark on different types; a door or window schedule, where many elements share '
            'a mark; the default) or "elements" (one mark on more than one element; every element has its own '
            'number). Use the reading this case already settled. A read-only screening without one may use "types": '
            'say so and offer the element-by-element check. Ask the user before changing or signing off anything '
            'on it.')
    types = element_types or ["Door", "Window"]
    if judgement == "types" and set(types) - TYPED_ELEMENTS:
        raise ac.ArchicadDataError(f'judgement "types" covers {sorted(TYPED_ELEMENTS)} only; use "elements" for '
                                   f'{sorted(set(types) - TYPED_ELEMENTS)}.')
    prop = ac.resolve_property(gw, port, mark_property)
    report = {}
    for t in types:
        guids = ac.elements_by_type(gw, port, t)
        values = ac.property_values(gw, port, guids, [prop["guid"]], si_units=False,
                                    availability=True) if guids else []
        by_mark: dict[str, list[tuple[str, str]]] = {}
        empty, errors = [], []
        for g, cells in zip(guids, values):
            c = cells[0]
            if "error" in c or (c.get("value") is None and not c.get("undefined")):
                errors.append(g)
                continue
            original = c.get("value") or ""
            if mark := normalise_mark(original):
                by_mark.setdefault(mark, []).append((g, original))
            else:
                empty.append(g)
        shared = {m: found for m, found in sorted(by_mark.items()) if len(found) > 1}
        type_of: dict[str, tuple | None] = {}
        if judgement == "types" and shared:
            ids = [g for found in shared.values() for g, _ in found]
            type_of = {g: _type_of(row) for g, row in zip(ids, ac.details_of(gw, port, ids, ["type", "details"]))}
        dups, undetermined = [], []
        for mark, found in shared.items():
            items = [{"guid": g, "original_mark": original}
                     | (_type_fields(type_of[g]) if judgement == "types" else {}) for g, original in found]
            entry = {"mark": mark, "original_marks": sorted({original for _, original in found}),
                     "count": len(found), "elements": [g for g, _ in found], "items": items}
            if judgement == "elements":
                dups.append(entry)
                continue
            known = {type_of[g] for g, _ in found} - {None}
            entry["type_count"] = len(known)
            if len(known) > 1:
                dups.append(entry)
            elif any(type_of[g] is None for g, _ in found):
                undetermined.append(entry)
        report[t] = {"elements": len(guids), "duplicates": dups, "empty_mark": empty, "unreadable": errors,
                     "not_available": [g for g, c in zip(guids, values) if c[0].get("not_available")]} \
            | ({"type_undetermined": undetermined} if judgement == "types" else {})
    return {"mark_property": prop["ref"], "judgement": judgement, "judgement_defaulted": defaulted,
            "by_type": report,
            "note": "Each element type is checked on its own; a Door and a Window sharing a mark are not reported. "
                    "mark is the compared value (NFKC, no spaces, upper case); original_marks are what the model "
                    "holds. Show the user both. Empty marks are listed separately. not_available names the unreadable "
                    "ones the property does not exist for."
                    + (' A type here is the library part with its opening width and height, so one name in two sizes is '
                       'two types. type_undetermined lists marks that could not be judged because a type could not be '
                       'read.' if judgement == "types" else "")
                    + (' judgement was not given, so "types" was used: say so and offer the element-by-element check.'
                       if defaulted else "")}


def check_zone_area_definitions_impl(gw: ArchicadGateway, port: int, area_property_a: str = DEFAULT_AREA_A,
                                     area_property_b: str = DEFAULT_AREA_B, tolerance_m2: float = 0.01) -> dict:
    pa = ac.resolve_property(gw, port, area_property_a)
    pb = ac.resolve_property(gw, port, area_property_b)
    zones = ac.elements_by_type(gw, port, "Zone")
    values = ac.property_values(gw, port, zones, [pa["guid"], pb["guid"]], si_units=True,
                                availability=True) if zones else []
    differ, unreadable, same = [], [], 0
    for z, (a, b) in zip(zones, values):
        va, vb = ac.numeric(a.get("value")), ac.numeric(b.get("value"))
        if va is None or vb is None:
            absent = [side for side, c in (("a", a), ("b", b)) if c.get("not_available")]
            unreadable.append({"guid": z, "a": a.get("value", a.get("error")), "b": b.get("value", b.get("error"))}
                              | ({"not_available": absent} if absent else {}))
        elif abs(va - vb) > tolerance_m2:
            differ.append({"guid": z, "a_m2": va, "b_m2": vb, "diff_m2": round(va - vb, 4)})
        else:
            same += 1
    return {"property_a": pa["ref"], "property_b": pb["ref"], "zones": len(zones), "consistent": same,
            "inconsistent": differ, "unreadable": unreadable, "tolerance_m2": tolerance_m2,
            "note": ("The two area properties can be calculated differently, so a difference is not by itself a modelling "
                     "error. Before any area summary, ask the user which area to use, what the deduction settings are, "
                     "and whether the zones have been updated in Archicad. "
                     "Zone areas are never a building-permit basis. A zone is in unreadable "
                     "when at least one side gave no number; the other side can still be a valid number, given as text "
                     "such as \"5\". not_available names the sides whose property does not exist for that zone. On a side "
                     "not named there, null means empty; any other text is the value as read or an error message, and "
                     "no field tells which.")}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_duplicate_marks(port: int, judgement: str | None = None,
                              element_types: list[str] | None = None,
                              mark_property: str = DEFAULT_MARK_PROPERTY) -> dict:
        """Find duplicate marks (Element ID by default) within each element type (Door and Window by default).
        judgement is the reading of "duplicate". "types" (default): one mark on different types, a type being library
        part + opening width and height; many elements may share a mark. "elements": one mark on more than one element,
        when each has its own number. Use the reading this case already settled. A read-only screening without one may
        use the default: say so and offer the element-by-element check. Ask before changing or signing off anything on
        it.
        Marks are compared after NFKC, removing all spaces and upper-casing; the original marks are returned too.
        Empty and unreadable marks are listed separately. Read-only."""
        return check_duplicate_marks_impl(gateway_provider(), port, element_types, mark_property, judgement)

    def check_zone_area_definitions(port: int, area_property_a: str = DEFAULT_AREA_A,
                                    area_property_b: str = DEFAULT_AREA_B, tolerance_m2: float = 0.01) -> dict:
        """Compare two area properties on every Zone (by default calculated vs measured area) and list zones where
        they differ beyond the tolerance. If the default built-in names are rejected, pick properties with list_properties."""
        return check_zone_area_definitions_impl(gateway_provider(), port, area_property_a, area_property_b, tolerance_m2)

    return add_tools(server, [
        (check_duplicate_marks, "Check Duplicate Marks"),
        (check_zone_area_definitions, "Check Zone Area Definitions"),
    ])
