"""model-consistency-checks (subset). Method: domain/model-consistency-archicad.md."""

from __future__ import annotations

from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools

DEFAULT_MARK_PROPERTY = "BuiltIn:General_ElementID"
# Built-in names confirmed on Archicad 28 only; if another version rejects them, pick properties with list_properties.
DEFAULT_AREA_A = "BuiltIn:Zone_CalculatedArea"
DEFAULT_AREA_B = "BuiltIn:Zone_MeasuredArea"


def check_duplicate_marks_impl(gw: ArchicadGateway, port: int, element_types: list[str] | None = None,
                               mark_property: str = DEFAULT_MARK_PROPERTY) -> dict:
    types = element_types or ["Door", "Window"]
    prop = ac.resolve_property(gw, port, mark_property)
    report = {}
    for t in types:
        guids = ac.elements_by_type(gw, port, t)
        values = ac.property_values(gw, port, guids, [prop["guid"]], si_units=False,
                                    availability=True) if guids else []
        by_mark: dict[str, list[str]] = {}
        empty, errors = [], []
        for g, cells in zip(guids, values):
            c = cells[0]
            if "error" in c:
                errors.append(g)
            elif not (c.get("value") or "").strip():
                empty.append(g)
            else:
                by_mark.setdefault(c["value"].strip(), []).append(g)
        dups = [{"mark": m, "count": len(gs), "elements": gs} for m, gs in sorted(by_mark.items()) if len(gs) > 1]
        report[t] = {"elements": len(guids), "duplicates": dups, "empty_mark": empty, "unreadable": errors,
                     "not_available": [g for g, c in zip(guids, values) if c[0].get("not_available")]}
    return {"mark_property": prop["ref"], "by_type": report,
            "note": "Same type only; a Door and a Window sharing a mark are not reported. Empty marks are "
                    "listed separately. not_available names the unreadable ones the property does not exist for."}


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
    def check_duplicate_marks(port: int, element_types: list[str] | None = None,
                              mark_property: str = DEFAULT_MARK_PROPERTY) -> dict:
        """Find duplicate marks (Element ID by default) within each element type (Door and Window by default).
        Empty and unreadable marks are listed separately. Read-only."""
        return check_duplicate_marks_impl(gateway_provider(), port, element_types, mark_property)

    def check_zone_area_definitions(port: int, area_property_a: str = DEFAULT_AREA_A,
                                    area_property_b: str = DEFAULT_AREA_B, tolerance_m2: float = 0.01) -> dict:
        """Compare two area properties on every Zone (by default calculated vs measured area) and list zones where
        they differ beyond the tolerance. If the default built-in names are rejected, pick properties with list_properties."""
        return check_zone_area_definitions_impl(gateway_provider(), port, area_property_a, area_property_b, tolerance_m2)

    return add_tools(server, [
        (check_duplicate_marks, "Check Duplicate Marks"),
        (check_zone_area_definitions, "Check Zone Area Definitions"),
    ])
