"""Read the format codes inside an MTEXT, but only those whose effect on the place of the text is certain.

The list is kept narrow on purpose (decision of the project owner, 2027-01-01): a mark goes to a beam by itself only when
its text format is fully understood. Every sign of the text is read in order; at the first one that is not on the list the
whole text counts as not understood, and the user is asked. Do not add a code because it can be estimated."""

from __future__ import annotations

import re

WIDTH_FACTORS = (0.25, 4.0)  # what an ordinary drawing uses; outside of it the user is asked
SPACING_FACTORS = (0.75, 4.0)  # what the AutoCAD editor accepts
HEIGHT_FACTORS = (0.1, 10.0)  # against the height of the MTEXT

_NUMBER = r"(?:(?:0|[1-9][0-9]*)(?:\.[0-9]+)?|\.[0-9]+)"
_CODE = re.compile(rf"""\\(?:
    (?P<line>P)
    |[LlOoKk]                                     # lines under, over and through the letters
    |C(?P<colour>[0-9]{{1,3}});
    |c(?P<rgb>[0-9]{{1,8}});
    |[fF][^@|;\\{{}}^%\x00-\x1f][^|;\\{{}}^%\x00-\x1f]*(?:\|b[01]\|i0(?:\|c[0-9]{{1,3}}\|p[0-9]{{1,3}})?)?;   # no slanting font
    |(?P<name>[HWT])(?P<number>{_NUMBER})(?P<factor>x?);
    )""", re.VERBOSE)


def within(value: float, limits: tuple[float, float]) -> bool:
    return limits[0] <= value <= limits[1]


def read_mtext(raw: str, height: float, width: float) -> tuple[list[str], float, float, float, bool] | None:
    """The lines, the greatest letter height, the least and the greatest height times width factor and spacing, and whether
    letters of different height occur. None when any part of the text is not understood.

    height and width are the letter height of the MTEXT and the width factor of its style."""
    now, outer = (height, width, 1.0), []
    lines, used, at = [""], set(), 0
    while at < len(raw):
        sign = raw[at]
        if sign == "\\":
            code = _CODE.match(raw, at)
            if not code:
                return None
            at = code.end()
            if code["line"]:
                used.add(now)
                lines.append("")
            elif int(code["colour"] or 0) > 256 or int(code["rgb"] or 0) > 0xFFFFFF:
                return None
            elif code["name"]:
                now = _changed(now, code["name"], float(code["number"]), bool(code["factor"]), height, width)
                if now is None:
                    return None
            continue
        at += 1
        if sign == "{":
            outer.append(now)
        elif sign == "}":
            if not outer:
                return None
            now = outer.pop()
        elif sign == "^" or ord(sign) < 32 or raw.startswith("%%", at - 1):
            return None
        else:
            used.add(now)
            lines[-1] += sign
    if outer:
        return None
    used = used or {now}
    heights = [h for h, _, _ in used]
    # Whether the spacing widens the letters or only the gaps between them is left open.
    return (lines, max(heights), min(h * w * min(1.0, t) for h, w, t in used), max(h * w * max(1.0, t) for h, w, t in used),
            len(set(heights)) > 1)


def _changed(now, name, value, factor, height, width):
    """The letter height, width factor and spacing behind a code, or None when its effect is not certain."""
    h, w, t = now
    if name == "H":
        if factor:
            if h != height:  # a factor of the present height or of that of the MTEXT: programs differ
                return None
            value *= height
        return (value, w, t) if within(value, (HEIGHT_FACTORS[0] * height, HEIGHT_FACTORS[1] * height)) else None
    if factor:
        return None
    if name == "W":  # with a factor in the style as well it is not certain whether this one replaces it
        return (h, value, t) if width == 1.0 and within(value, WIDTH_FACTORS) else None
    return (h, w, value) if within(value, SPACING_FACTORS) else None
