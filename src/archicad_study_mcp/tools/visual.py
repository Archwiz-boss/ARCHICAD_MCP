"""element-coloring as transient Highlight. Method: domain/element-highlight-by-value.md."""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal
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
RESERVED = ac.VALUE_LABELS + r"|\(other: \d+ values\)"
ERROR_COLOR = [0, 0, 0, 255]
EMPTY_COLOR = [85, 0, 119, 255]  # deep purple: stands out on a white plan, also with colour vision deficiency


_DECIMAL = re.compile(r"-?(\d+\.\d+)(e[+-]?\d+)?", re.IGNORECASE)


def _short(value: str) -> str:
    """A number without the tail of binary rounding: 1.2344999999999999 -> 1.2345. Only decimals of 16 or more
    significant digits have such a tail; they are rounded to 12. Small numbers stay plain decimals unless they came
    with an exponent."""
    m = _DECIMAL.fullmatch(value)
    if not m or len(m.group(1).replace(".", "").lstrip("0")) < 16:
        return value
    text = format(float(value), ".12g")
    return text if m.group(2) else format(Decimal(text), "f")


def _shown(values: list[str]) -> dict[str, str]:
    """{value: text for the legend}, shortened unless two groups would then look the same, and in quotation marks when
    it equals a label of the legend itself. The groups themselves are made from the exact text."""
    short = {v: _short(v) for v in values}
    seen = Counter(short.values())
    return {v: ac.typed_label(s if seen[s] == 1 else v, RESERVED) for v, s in short.items()}


def highlight_elements_by_value_impl(gw: ArchicadGateway, port: int, element_guids: list[str], property_ref: str,
                                     wireframe_3d: bool = False) -> dict:
    if not element_guids:
        raise ac.ArchicadDataError("No elements given.")
    if len(element_guids) > MAX_ELEMENTS:
        raise ac.ArchicadDataError(f"At most {MAX_ELEMENTS} elements per highlight.")
    prop = ac.resolve_property(gw, port, property_ref)
    values = ac.property_values(gw, port, element_guids, [prop["guid"]], si_units=True, availability=True)

    groups: dict[str, list[str]] = {}
    errors, empty, absent = [], [], 0
    for g, cells in zip(element_guids, values):
        c = cells[0]
        if "error" in c:
            errors.append(g)
            absent += bool(c.get("not_available"))
        elif c.get("value") in (None, ""):
            empty.append(g)
        else:
            groups.setdefault(c["value"], []).append(g)

    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    overflow = len(ordered) > len(PALETTE)
    named = ordered[: len(PALETTE) - 1] if overflow else ordered
    shown = _shown([v for v, _ in ordered])
    legend, elements, colors = [], [], []
    for i, (value, guids) in enumerate(named):
        legend.append({"value": shown[value], "count": len(guids), "rgba": PALETTE[i]}
                      | ({"exact_value": value} if shown[value] != value else {}))
        elements += guids
        colors += [PALETTE[i]] * len(guids)
    if overflow:
        rest = ordered[len(PALETTE) - 1 :]
        other = [g for _, gs in rest for g in gs]
        legend.append({"value": f"(other: {len(rest)} values)", "count": len(other), "rgba": PALETTE[-1],
                       "values": [shown[v] for v, _ in rest]}
                      | ({"exact_values": [v for v, _ in rest]} if any(shown[v] != v for v, _ in rest) else {}))
        elements += other
        colors += [PALETTE[-1]] * len(other)
    for guids, color, label in ((empty, EMPTY_COLOR, "(empty)"), (errors, ERROR_COLOR, "(unreadable)")):
        if guids:
            legend.append({"value": label, "count": len(guids), "rgba": color}
                          | ({"not_available": absent} if guids is errors and absent else {}))
            elements += guids
            colors += [color] * len(guids)

    res = gw.tapir(port, "HighlightElements", {"elements": [ac.eid(g) for g in elements],
                                                "highlightedColors": colors, "wireframe3D": wireframe_3d})
    if res.get("success") is False:
        raise ac.ArchicadDataError(f"HighlightElements failed: {ac.error_text(res)}")
    return {"property": prop["ref"], "groups": len(ordered), "legend": legend,
            "note": "Highlight is temporary and does not change the model. Values compared in SI units. "
                    "Call clear_highlight to remove it. not_available counts the unreadable elements the property "
                    "does not exist for." + ac.LABEL_NOTE}


def clear_highlight_impl(gw: ArchicadGateway, port: int) -> dict:
    res = gw.tapir(port, "HighlightElements", {"elements": [], "highlightedColors": [], "wireframe3D": False})
    if res.get("success") is False:
        raise ac.ArchicadDataError(f"HighlightElements failed: {ac.error_text(res)}")
    return {"cleared": True}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def highlight_elements_by_value(port: int, element_guids: list[str], property_ref: str, wireframe_3d: bool = False) -> dict:
        """Temporarily highlight elements in Archicad, one colour per distinct value of a property (SI units).
        Returns the colour legend; exact_value (exact_values for the merged "other" row) is added where
        the legend shortens a number or puts a value in quotation marks because it equals a legend label. Values that are empty or
        undefined share deep purple, unreadable ones are black. Does not change the model."""
        return highlight_elements_by_value_impl(gateway_provider(), port, element_guids, property_ref, wireframe_3d)

    def clear_highlight(port: int) -> dict:
        """Open-source Archwiz Bridge tool: remove any highlight set by highlight_elements_by_value."""
        return clear_highlight_impl(gateway_provider(), port)

    return add_tools(server, [
        (highlight_elements_by_value, "Highlight Elements by Property Value"),
        (clear_highlight, "Clear Highlight"),
    ])
