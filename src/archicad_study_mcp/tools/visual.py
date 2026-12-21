"""element-coloring as transient Highlight. Method: domain/element-highlight-by-value.md."""

from __future__ import annotations

from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools

MAX_ELEMENTS = 5000
# Colour-blind-friendly categorical palette (Okabe-Ito), RGBA.
PALETTE = [
    [230, 159, 0, 255], [86, 180, 233, 255], [0, 158, 115, 255], [240, 228, 66, 255],
    [0, 114, 178, 255], [213, 94, 0, 255], [204, 121, 167, 255], [120, 120, 120, 255],
]
ERROR_COLOR = [0, 0, 0, 255]
EMPTY_COLOR = [200, 200, 200, 255]


def highlight_elements_by_value_impl(gw: ArchicadGateway, port: int, element_guids: list[str], property_ref: str,
                                     wireframe_3d: bool = False) -> dict:
    if not element_guids:
        raise ac.ArchicadDataError("No elements given.")
    if len(element_guids) > MAX_ELEMENTS:
        raise ac.ArchicadDataError(f"At most {MAX_ELEMENTS} elements per highlight.")
    prop = ac.resolve_property(gw, port, property_ref)
    values = ac.property_values(gw, port, element_guids, [prop["guid"]], si_units=True)

    groups: dict[str, list[str]] = {}
    errors, empty = [], []
    for g, cells in zip(element_guids, values):
        c = cells[0]
        if "error" in c:
            errors.append(g)
        elif c.get("value") in (None, ""):
            empty.append(g)
        else:
            groups.setdefault(c["value"], []).append(g)

    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    overflow = len(ordered) > len(PALETTE)
    named = ordered[: len(PALETTE) - 1] if overflow else ordered
    legend, elements, colors = [], [], []
    for i, (value, guids) in enumerate(named):
        legend.append({"value": value, "count": len(guids), "rgba": PALETTE[i]})
        elements += guids
        colors += [PALETTE[i]] * len(guids)
    if overflow:
        rest = ordered[len(PALETTE) - 1 :]
        other = [g for _, gs in rest for g in gs]
        legend.append({"value": f"(other: {len(rest)} values)", "count": len(other), "rgba": PALETTE[-1],
                       "values": [v for v, _ in rest]})
        elements += other
        colors += [PALETTE[-1]] * len(other)
    for guids, color, label in ((empty, EMPTY_COLOR, "(empty)"), (errors, ERROR_COLOR, "(unreadable)")):
        if guids:
            legend.append({"value": label, "count": len(guids), "rgba": color})
            elements += guids
            colors += [color] * len(guids)

    res = gw.tapir(port, "HighlightElements", {"elements": [ac.eid(g) for g in elements],
                                                "highlightedColors": colors, "wireframe3D": wireframe_3d})
    if res.get("success") is False:
        raise ac.ArchicadDataError(f"HighlightElements failed: {ac.error_text(res)}")
    return {"property": prop["ref"], "groups": len(ordered), "legend": legend,
            "note": "Highlight is temporary and does not change the model. Values compared in SI units. "
                    "Call clear_highlight to remove it."}


def clear_highlight_impl(gw: ArchicadGateway, port: int) -> dict:
    res = gw.tapir(port, "HighlightElements", {"elements": [], "highlightedColors": [], "wireframe3D": False})
    if res.get("success") is False:
        raise ac.ArchicadDataError(f"HighlightElements failed: {ac.error_text(res)}")
    return {"cleared": True}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def highlight_elements_by_value(port: int, element_guids: list[str], property_ref: str, wireframe_3d: bool = False) -> dict:
        """Temporarily highlight elements in Archicad, one colour per distinct value of a property (SI units).
        Returns the colour legend. Empty and unreadable values get their own colours. Does not change the model."""
        return highlight_elements_by_value_impl(gateway_provider(), port, element_guids, property_ref, wireframe_3d)

    def clear_highlight(port: int) -> dict:
        """Remove any highlight set by highlight_elements_by_value."""
        return clear_highlight_impl(gateway_provider(), port)

    return add_tools(server, [
        (highlight_elements_by_value, "Highlight Elements by Property Value"),
        (clear_highlight, "Clear Highlight"),
    ])
