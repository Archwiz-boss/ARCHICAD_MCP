"""DXF reading and column/beam creation (batch 3f). Methods: domain/dxf-column-beam-import-archicad.md.

DXF files are read locally with the optional ezdxf package (pip extra "dxf"); DWG must be saved as DXF first.
Creation goes through CreateColumns / CreateBeams with a computed preview, plan_token and read-back."""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from types import SimpleNamespace as NS
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools import beam_lines, duplicates
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.char_widths import limits, text_limits
from archicad_study_mcp.tools.mtext_format import WIDTH_FACTORS, read_mtext, within
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.edits import plan_token
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.undo import outcome, undo_note

UNIT_SCALE = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}  # $INSUNITS -> metres
MAX_ITEMS = 2000
WRITE_BATCH = 200
SHOWN_ROWS = 60  # rows of the plan a preview lists; apply writes all of them
SIZE_TOL = 1e-4
# Two columns of one story whose centres are this close are one column: the distance within which the method this
# follows drops a second column. See the domain file.
SAME_COLUMN_M = 0.05
# Two beams of one story whose ends are this close, in plan and in height together, are one beam. The method this follows
# gives no distance for beams; this is the one for columns, far below the depth of a beam, so that a beam above
# another one is never taken for the same beam. See the domain file.
SAME_BEAM_M = 0.05
BENT_BEAM = 1000.0  # see _beam_points
# When four corners are a rectangle. The first two values are those of the method this follows (IsRectangularQuad and
# DedupPoints of DwgColumnExecutor.cs), the third is its size step; see the domain file.
CORNER_COS = 0.05  # largest cosine of a corner: 2.9 degrees off a right angle
SAME_POINT_M = 0.0003048  # 0.001 ft: closer points are one point
SIDE_TOL_M = 0.005  # opposite sides may differ by this
COLUMN_SIDE_M = (0.1, 3.0)  # the method's range of column sides; others are kept, but shown for the user to confirm
SHOWN_PLACES = 5
MAX_MARKS_NAMED = 20
MAX_LISTED = 200  # rows listed per reason; the count is always complete


def _open(path: str):
    try:
        import ezdxf  # noqa: PLC0415
    except ImportError as exc:
        raise ac.ArchicadDataError("Reading DXF needs the optional 'ezdxf' package (install the 'dxf' extra).") from exc
    if not path.lower().endswith(".dxf"):
        raise ac.ArchicadDataError("Only .dxf files are read; save a DWG as DXF first.")
    if not os.path.isfile(path):
        raise ac.ArchicadDataError(f"File not found: {path}")
    doc = ezdxf.readfile(path)
    units = doc.header.get("$INSUNITS", 0)
    return doc, UNIT_SCALE.get(units), units


def _scale(units_scale, override):
    if override:
        return override
    if units_scale is None:
        raise ac.ArchicadDataError("The DXF has no usable $INSUNITS; pass unit_scale (e.g. 0.001 for mm).")
    return units_scale


def read_dxf_layers_impl(path: str) -> dict:
    doc, sc, units = _open(path)
    counts: dict[str, Counter] = {}
    for e in doc.modelspace():
        counts.setdefault(e.dxf.layer, Counter())[e.dxftype()] += 1
    return {"insunits": units, "metres_per_unit": sc,
            "layers": sorted(({"layer": k, "entities": dict(v), "total": sum(v.values())} for k, v in counts.items()),
                             key=lambda r: -r["total"])}


def _points(e) -> list[tuple[float, float]] | None:
    t = e.dxftype()
    if t == "LWPOLYLINE":
        return [(p[0], p[1]) for p in e.get_points("xy")]
    if t == "POLYLINE":
        return [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    return None


def _outline(e) -> tuple[list[tuple[float, float]], bool, bool]:
    """Vertices of a polyline, whether it is marked closed, and whether a segment is an arc."""
    if e.dxftype() == "LWPOLYLINE":
        rows = e.get_points("xyb")
        return [(p[0], p[1]) for p in rows], bool(e.closed), any(abs(p[2]) > 1e-9 for p in rows)
    return _points(e), bool(e.is_closed), any(abs(getattr(v.dxf, "bulge", 0.0) or 0.0) > 1e-9 for v in e.vertices)


def rectangle_corners(points: list[tuple[float, float]], closed: bool, curved: bool = False) -> tuple[list, str | None]:
    """The four corners of a closed rectangle, or the reason why this outline (in metres) is none."""
    pts: list[tuple[float, float]] = []
    for p in points:
        if not pts or math.dist(p, pts[-1]) > SAME_POINT_M:
            pts.append(p)
    while len(pts) > 1 and math.dist(pts[0], pts[-1]) <= SAME_POINT_M:
        pts.pop()
        closed = True
    if not closed:
        return [], "not closed"
    if curved:
        return [], "has arc segments"
    if len(pts) != 4:
        return [], "not four corners"
    sides = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:] + pts[:1])]
    length = [math.hypot(*s) for s in sides]
    if any(abs(sides[i][0] * sides[i - 1][0] + sides[i][1] * sides[i - 1][1]) > CORNER_COS * length[i] * length[i - 1]
           for i in range(4)):
        return [], "corners are not right angles"
    if max(abs(length[0] - length[2]), abs(length[1] - length[3])) > SIDE_TOL_M:
        return [], "opposite sides differ in length"
    return pts, None


def read_dxf_columns_impl(path: str, layer: str, text_layer: str | None = None, unit_scale: float | None = None,
                          label_radius_m: float = 1.0) -> dict:
    doc, sc0, _ = _open(path)
    sc = _scale(sc0, unit_scale)
    cols, skipped = [], Counter()
    refused: dict[str, list[dict]] = {}  # reason -> first vertex of every polyline that is no rectangle
    msp = doc.modelspace()
    for e in msp.query(f'*[layer=="{layer}"]'):
        t = e.dxftype()
        if t == "CIRCLE":
            c = e.dxf.center
            cols.append({"x": c.x * sc, "y": c.y * sc, "width": 2 * e.dxf.radius * sc, "depth": 2 * e.dxf.radius * sc,
                         "angle": 0.0, "round": True})
            continue
        if t in ("LWPOLYLINE", "POLYLINE"):
            raw, closed, curved = _outline(e)
            raw = [(x * sc, y * sc) for x, y in raw]
            pts, reason = rectangle_corners(raw, closed, curved)
            if reason is None:
                (x0, y0), (x1, y1), (x2, y2), _ = pts
                cols.append({"x": sum(p[0] for p in pts) / 4, "y": sum(p[1] for p in pts) / 4,
                             "width": math.hypot(x1 - x0, y1 - y0), "depth": math.hypot(x2 - x1, y2 - y1),
                             "angle": math.atan2(y1 - y0, x1 - x0), "round": False})
                continue
            refused.setdefault(reason, []).extend({"x": round(x, 6), "y": round(y, 6)} for x, y in raw[:1])
        skipped[t] += 1
    if text_layer:
        labels = []
        for e in msp.query(f'TEXT MTEXT[layer=="{text_layer}"]'):
            p = e.dxf.insert
            txt = e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text
            labels.append((p.x * sc, p.y * sc, txt.strip()))
        for c in cols:
            near = min(labels, key=lambda l: math.hypot(l[0] - c["x"], l[1] - c["y"]), default=None)
            if near and math.hypot(near[0] - c["x"], near[1] - c["y"]) <= label_radius_m:
                c["label"] = near[2]
    for c in cols:
        for k in ("x", "y", "width", "depth"):
            c[k] = round(c[k], 6)
        c["angle"] = round(c["angle"], 6)
    sizes = Counter((c["width"], c["depth"]) for c in cols)
    unusual = [c for c in cols if min(c["width"], c["depth"]) < COLUMN_SIDE_M[0] or max(c["width"], c["depth"]) > COLUMN_SIDE_M[1]]
    warning = {"unusual_sizes": unusual[:MAX_LISTED], "unusual_size_count": len(unusual),
               "warning": f"{len(unusual)} columns have a side below {COLUMN_SIDE_M[0] * 1000:g} mm or above "
                          f"{COLUMN_SIDE_M[1] * 1000:g} mm (unusual_sizes). They are still in columns, not rounded. Ask "
                          "the user which of them are columns, and check the drawing unit if there are many."
               } if unusual else {}
    return {"layer": layer, "metres_per_unit": sc, "columns": cols[:MAX_ITEMS], "count": len(cols),
            "sizes": [{"width_m": w, "depth_m": d, "count": n} for (w, d), n in sizes.most_common()],
            "skipped_entities": dict(skipped),
            "skipped_polylines": [{"reason": reason, "count": len(at), "at": at[:SHOWN_PLACES]}
                                  for reason, at in sorted(refused.items(), key=lambda r: -len(r[1]))],
            "note": "Closed rectangular polylines become rectangular columns (centre, sides, rotation); circles become "
                    "round columns. Other shapes are counted in skipped_entities; skipped_polylines gives the reason "
                    f"why a polyline is no rectangle and the first vertex of up to {SHOWN_PLACES} of them, in metres of "
                    "the drawing. Show the user what was skipped."} | warning


def _straight_segments(entities, sc: float) -> tuple[list[tuple], int]:
    """Every straight piece as (start, end, handle) in metres, with the closing side of closed polylines; arcs counted."""
    out, arcs = [], 0
    for e in entities:
        name, t = getattr(e.dxf, "handle", None), e.dxftype()
        if t == "LINE":
            out.append(((e.dxf.start.x * sc, e.dxf.start.y * sc), (e.dxf.end.x * sc, e.dxf.end.y * sc), str(name)))
        elif t in ("LWPOLYLINE", "POLYLINE"):
            pts, closed, _ = _outline(e)
            bulges = ([p[0] for p in e.get_points("b")] if t == "LWPOLYLINE"
                      else [getattr(v.dxf, "bulge", 0.0) or 0.0 for v in e.vertices])
            pts = [(x * sc, y * sc) for x, y in pts]
            for i in range(len(pts) if closed else len(pts) - 1):
                if abs(bulges[i]) > 1e-9:
                    arcs += 1
                else:
                    out.append((pts[i], pts[(i + 1) % len(pts)], f"{name}#{i + 1}"))
    return out, arcs


def _listed(not_built: dict[str, list[dict]]) -> list[dict]:
    return [{"reason": reason, "count": len(rows), "rows": [r | {"not_built": reason} for r in rows[:MAX_LISTED]], "omitted": max(0, len(rows) - MAX_LISTED)}
            for reason, rows in sorted(not_built.items(), key=lambda r: -len(r[1]))]


def _double_line_warning(entities, sc: float) -> str | None:
    found = beam_lines.find_double_lines(_straight_segments(entities, sc)[0])
    pairs = found["beams"] + [r for reason in (beam_lines.WALL_CORNER, beam_lines.SMALL_RECTANGLE,
                                                         beam_lines.NOT_PARALLEL)
                              for r in found["not_built"].get(reason, [])]
    unclear = len(found["not_built"].get(beam_lines.SEVERAL_PARTNERS, []))
    if not pairs and not unclear:
        return None
    widths = sorted(w for r in pairs for w in r.get("drawn_widths") or [r["width"]])
    apart = f" {widths[0]:g} to {widths[-1]:g} m apart" if widths else ""
    return (f"This layer looks like beams drawn as two lines: {len(pairs)} pairs of parallel lines{apart}, and {unclear} "
            "more lines with several possible partners. Read as single lines, one such beam becomes two. Ask the user, "
            "then read again with double_line=true.")


def read_dxf_beams_impl(path: str, layer: str, unit_scale: float | None = None, min_length_m: float = 0.3,
                        double_line: bool = False, min_width_m: float = beam_lines.MIN_WIDTH_M,
                        max_width_m: float = beam_lines.MAX_WIDTH_M, min_overlap_m: float = beam_lines.MIN_OVERLAP_M,
                        parallel_tolerance_deg: float = beam_lines.PARALLEL_DEG, text_layer_x: str | None = None,
                        text_layer_y: str | None = None, size_table: list[dict] | None = None,
                        skip_beams: int = 0) -> dict:
    if skip_beams < 0:
        raise ac.ArchicadDataError("skip_beams must be 0 or more.")
    if not 0 < min_width_m < max_width_m or min_overlap_m <= 0 or not 0 < parallel_tolerance_deg <= 18:
        raise ac.ArchicadDataError("Give 0 < min_width_m < max_width_m, min_overlap_m > 0 and a "
                                   "parallel_tolerance_deg above 0 and up to 18.")
    if size_table and not (text_layer_x or text_layer_y):
        raise ac.ArchicadDataError("A size_table needs the layer of the beam marks: text_layer_x, text_layer_y or both.")
    try:
        table = beam_lines.read_size_table(size_table) if size_table is not None else None
    except ValueError as exc:
        raise ac.ArchicadDataError(str(exc)) from exc
    doc, sc0, _ = _open(path)
    sc = _scale(sc0, unit_scale)
    out = _read_beams(doc, layer, sc, min_length_m, double_line, min_width_m, max_width_m, min_overlap_m,
                      parallel_tolerance_deg)
    if text_layer_x or text_layer_y:
        _add_marks(out, _beam_texts(doc, text_layer_x, text_layer_y, sc), table)
    _return_part(out, skip_beams)
    if "not_built" in out:
        out["not_built"] = _listed(out["not_built"])
    return out


def _warn(out: dict, text: str) -> None:
    out["warning"] = f"{out['warning']} {text}" if out.get("warning") else text


def _return_part(out: dict, skip: int) -> None:
    """Return at most MAX_ITEMS beams, and say how many are missing and how to get them."""
    total = len(out["beams"])
    out["beams"] = out["beams"][skip:skip + MAX_ITEMS]
    returned = len(out["beams"])
    if returned == total:
        return
    out["not_returned"] = total - returned
    rest = skip + returned < total
    _warn(out, f"{total} beams in all: {returned} are returned (after skipping {skip}), {total - returned} are not returned."
          + (f" Read again with skip_beams={skip + returned} for the next ones." if rest else ""))


def _read_beams(doc, layer, sc, min_length_m, double_line, min_width_m, max_width_m, min_overlap_m, tolerance) -> dict:
    """The beams of one layer, not cut to MAX_ITEMS yet; not_built is still {reason: rows}."""
    entities = list(doc.modelspace().query(f'*[layer=="{layer}"]'))
    if double_line:
        return _read_double_lines(entities, layer, sc, min_length_m, min_width_m, max_width_m, min_overlap_m,
                                  tolerance)
    segs, skipped = [], Counter()
    for e in entities:
        t = e.dxftype()
        if t == "LINE":
            pairs = [((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))]
        elif (pts := _points(e)) and len(pts) >= 2:
            pairs = list(zip(pts, pts[1:]))
        else:
            skipped[t] += 1
            continue
        for (x0, y0), (x1, y1) in pairs:
            if math.hypot(x1 - x0, y1 - y0) * sc >= min_length_m:
                segs.append({"start": {"x": round(x0 * sc, 6), "y": round(y0 * sc, 6)},
                             "end": {"x": round(x1 * sc, 6), "y": round(y1 * sc, 6)}})
    warning = _double_line_warning(entities, sc)
    return {"layer": layer, "metres_per_unit": sc, "beams": segs, "count": len(segs),
            "skipped_entities": dict(skipped),
            "note": "Single lines are read as beam axes. Double-line beam outlines need their centrelines drawn first."
            } | ({"warning": warning} if warning else {})


def _read_double_lines(entities, layer, sc, min_length_m, min_width_m, max_width_m, min_overlap_m, tolerance) -> dict:
    skipped = Counter(e.dxftype() for e in entities if e.dxftype() not in ("LINE", "LWPOLYLINE", "POLYLINE"))
    segments, arcs = _straight_segments(entities, sc)
    found = beam_lines.find_double_lines(segments, min_width_m, max_width_m, min_overlap_m, tolerance, min_length_m)
    beams = found["beams"]
    return {"layer": layer, "metres_per_unit": sc, "mode": "double_line",
            "limits": {"min_width_m": min_width_m, "max_width_m": max_width_m, "min_overlap_m": min_overlap_m,
                       "parallel_tolerance_deg": tolerance},
            "beams": beams, "count": len(beams),
            "directions": dict(Counter(b["direction"] for b in beams)),
            "widths": [{"width_m": w, "count": n} for w, n in sorted(Counter(b["width"] for b in beams).items())],
            "not_built": found["not_built"], "one_sided_breaks": found["one_sided_breaks"][:MAX_LISTED],
            "one_sided_break_count": len(found["one_sided_breaks"]),
            "skipped_entities": dict(skipped) | ({"polyline arc segments": arcs} if arcs else {}),
            "note": "Two parallel lines are one beam: its centreline and width; lines holds the DXF handles of both "
                    "sides. Show the user the widths, every reason in not_built with its count, and one_sided_breaks "
                    "(one side of a beam is interrupted, the pieces stay separate). Nothing in not_built is a beam "
                    "until the user confirms it. If lines could pair with more than one line, ask for the widest beam "
                    "on the drawing and read again with that max_width_m. The limits are recorded by the upstream "
                    "method and to be checked by the user."}


def _beam_texts(doc, layer_x, layer_y, sc) -> list[dict]:
    """Texts of the mark layers with their point, angle and the beam direction their layer stands for. area is None where
    the format of the text does not tell for certain where its letters are."""
    layers = {layer_x: "xy"} if layer_x == layer_y else {layer_x: "x", layer_y: "y"}
    out = []
    for layer, axes in layers.items():
        if not layer:
            continue
        for e in doc.modelspace().query(f'TEXT MTEXT[layer=="{layer}"]'):
            area = _text_centres(e, _text_angle(e))
            x, y, angle = _text_place(e)
            out.append({"readings": [e.plain_text()] if area else _readings(e), "x": x * sc, "y": y * sc,
                        "angle": angle % 180.0, "axes": axes, "area": area and [(x * sc, y * sc) for x, y in area]})
    return out


_FIT, _BETWEEN_POINTS = 5, (3, 5)  # halign of a TEXT drawn between two points; 3 also changes its height
_SLANT_MAX_DEG = 30.0
_LINE_SPACING = (0.25, 4.0)  # what AutoCAD accepts
_TEXT_CODE = re.compile(r"%%[uok]", re.IGNORECASE)  # lines under, over and through a TEXT


def _readings(e) -> list[str]:
    """What a text with codes that are not understood may say; the first that holds a mark counts,
    before all one of the size table. Only for listing it."""
    if e.dxftype() == "TEXT":
        return [e.plain_text()]
    # Without the codes, as their two readers in ezdxf see it; and cut at every code, for those that were not closed.
    plain = [e.plain_text(), e.plain_text(fast=False)]
    cut = re.sub(r"\\[A-Za-z][^;\\{}]*;", " ", e.text)
    unclosed = "\\" in plain[0] or not plain[1].strip()
    left_over = [*re.sub(r"\\\S*", " ", cut).split(), *re.split(r"[\\{};|\s]+", cut)] if unclosed else []
    return [re.sub(r"[{}]", " ", text) for text in (*plain, cut, *left_over)]


def _text_place(e) -> tuple[float, float, float]:
    """The point the drawing gives for a text, and its angle, as seen from above."""
    x, y = _text_anchor(e)
    angle = _text_angle(e)
    if _from_above(e):
        return x, y, angle
    ocs, turn = e.ocs(), math.radians(angle)
    way = ocs.to_wcs((math.cos(turn), math.sin(turn), 0.0))
    if e.dxftype() == "TEXT":  # the point of an MTEXT does not turn with it
        x, y, _ = ocs.to_wcs((x, y, 0.0))
    return x, y, math.degrees(math.atan2(way[1], way[0]))


def _from_above(e) -> bool:
    x, y, z = getattr(e.dxf, "extrusion", (0.0, 0.0, 1.0))
    return abs(x) < 1e-6 and abs(y) < 1e-6 and z > 0


def _text_anchor(e) -> tuple[float, float]:
    """The point the drawing gives for a text, in its own plane."""
    p = e.dxf.insert
    if e.dxftype() == "TEXT" and (h := getattr(e.dxf, "halign", 0)) | getattr(e.dxf, "valign", 0) and e.dxf.hasattr("align_point"):
        q = e.dxf.align_point
        return ((p.x + q.x) / 2, (p.y + q.y) / 2) if h in _BETWEEN_POINTS else (q.x, q.y)
    return p.x, p.y


def _text_angle(e) -> float:
    if e.dxftype() != "TEXT":
        return e.get_rotation() or 0.0
    if getattr(e.dxf, "halign", 0) in _BETWEEN_POINTS and e.dxf.hasattr("align_point"):
        p, q = e.dxf.insert, e.dxf.align_point
        if math.dist((p.x, p.y), (q.x, q.y)) > 0:
            return math.degrees(math.atan2(q.y - p.y, q.x - p.x))
    return getattr(e.dxf, "rotation", 0.0) or 0.0


def _text_centres(e, angle: float) -> list[tuple[float, float]] | None:
    """The corners of the area in which the centre of a text lies, whatever its font; None where its format is not one of
    the few that are fully understood. Then the user is asked (decision of the project owner, 2027-01-01): do not add an
    estimate for another format here.

    The drawing does not tell how wide a text is: that depends on the font of the program that shows it. So the area goes
    from half the least to half the greatest length its letters can have (char_widths), and across within its height."""
    slant = _style_slant(e)
    if slant is None or not _from_above(e) or not math.isfinite(angle):
        return None
    box = (_text_box if e.dxftype() == "TEXT" else _mtext_box)(e)
    if box is None:
        return None
    lines, height, tall, narrow, wide, side, up, middle = box
    if side is None:  # spread between two points
        u0 = u1 = lean = 0.0
    else:
        shown = [line.strip() for line in lines]
        before = max(text_limits(line[:len(line) - len(line.lstrip())])[1] for line in lines) * wide
        after = max(text_limits(line[len(line.rstrip()):])[1] for line in lines) * wide
        least, most = (max(text_limits(line)[k] for line in shown) for k in (0, 1))
        lean = max((limits(line[0])[2] + limits(line[-1])[2]) / 2 if line else 0.0 for line in shown) * wide
        spaces = max(before, after)
        short, long = least / 2 * narrow, most / 2 * wide + spaces
        u0, u1 = {1: (short, long), -1: (-long, -short), 0: (-spaces / 2, spaces / 2)}[side]
    # The signs at the ends do not fill their places evenly, and slanting letters lean over.
    loose = lean + tall * math.tan(math.radians(slant))
    v0, v1 = {1: (0.0, tall), -1: (-tall, 0.0), 0: (-middle, middle)}[up]
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    x, y = _text_anchor(e)
    return [(x + u * c - v * s, y + u * s + v * c) for u, v in
            ((u0 - loose, v0), (u1 + loose, v0), (u1 + loose, v1), (u0 - loose, v1))]


def _text_box(e) -> tuple | None:
    """Lines, letter height, height of all lines, least and greatest size of the letters along the line, the side of the
    point on which the text stands (None: between two points; across: up), and how far its middle may be off the point."""
    get = lambda name, default: getattr(e.dxf, name, default)  # noqa: E731
    height, width, h, v = get("height", 0.0), get("width", 1.0), get("halign", 0), get("valign", 0)
    text = _TEXT_CODE.sub("", e.dxf.text)
    if not 0 < height < math.inf or not within(width, WIDTH_FACTORS) or get("text_generation_flag", 0):
        return None
    if "%%" in text or "^" in text or "\\" in text or any(ord(sign) < 32 for sign in text):
        return None
    if h not in (0, 1, 2, 4, _FIT) or v not in (0, 1, 2, 3) or (h in (4, _FIT) and v) or ((h or v) and not e.dxf.hasattr("align_point")):
        return None
    if h == _FIT and math.dist((e.dxf.insert.x, e.dxf.insert.y), (e.dxf.align_point.x, e.dxf.align_point.y)) <= 0:
        return None
    size = height * width
    return ([text], height, height, size, size, {0: 1, 2: -1, _FIT: None}.get(h, 0), 0 if h == 4 else {2: 0, 3: -1}.get(v, 1),
            height / 4)


def _mtext_box(e) -> tuple | None:
    """The same for an MTEXT."""
    get = lambda name, default: getattr(e.dxf, name, default)  # noqa: E731
    height, at, spacing = get("char_height", 0.0), get("attachment_point", 1), get("line_spacing_factor", 1.0)
    if not 0 < height < math.inf or at not in range(1, 10) or not within(spacing, _LINE_SPACING):
        return None
    if get("flow_direction", 1) not in (1, 5) or e.has_columns:  # 5: as the style, which does not run downwards
        return None
    style_width = _text_style(e).dxf.width
    found = read_mtext(e.text, height, style_width) if within(style_width, WIDTH_FACTORS) else None
    if found is None:
        return None
    lines, height, narrow, wide, mixed = found
    column = get("width", 0.0) or 0.0
    if column and not max(text_limits(line)[1] for line in lines) * wide <= column:  # a line may be broken, or stick out
        return None
    tall = height * (1 + 5 / 3 * max(1.0, spacing) * (len(lines) - 1))
    middle = tall / 2 if mixed or (len(lines) > 1 and not all(line.strip() for line in lines)) else height / 4
    return lines, height, tall, narrow, wide, (1, 0, -1)[(at - 1) % 3], (-1, 0, 1)[(at - 1) // 3], middle


def _text_style(e):
    styles, name = e.doc.styles, getattr(e.dxf, "style", "Standard")
    return styles.get(name) if styles.has_entry(name) else None


def _style_slant(e) -> float | None:
    """How far the letters lean over, in degrees; None where the style is missing, mirrored or not written in lines."""
    style = _text_style(e)
    if style is None or style.dxf.flags & 4 or style.dxf.generation_flags:
        return None
    if any((name or "").startswith("@") for name in (style.dxf.font, style.dxf.bigfont, style.get_extended_font_data()[0])):
        return None  # letters lying on their side, for writing downwards
    slants = [abs(style.dxf.oblique), abs(getattr(e.dxf, "oblique", 0.0)) if e.dxftype() == "TEXT" else 0.0]
    return max(slants) if all(within(s, (0.0, _SLANT_MAX_DEG)) for s in slants) else None


def _add_marks(out: dict, texts: list[dict], table: dict | None) -> None:
    """Keep only the beams with one mark (and, with a table, its size); list every other beam under not_built."""
    found = beam_lines.assign_marks(out["beams"], texts, table)
    if len(texts) == sum(found["other_texts"].values()):
        _warn(out, f"No beam mark was read on the text layers ({len(texts)} other texts), so no beam is ready; check "
                   "text_layer_x and text_layer_y.")
    unknown = Counter(r["mark"] for r in found["unsure_marks"] if r.get("position") == beam_lines.UNKNOWN)
    if unknown:
        few = ", ".join(sorted(unknown)[:SHOWN_PLACES]) + (", ..." if len(unknown) > SHOWN_PLACES else "")
        _warn(out, f"{sum(unknown.values())} marks have a text format that does not tell their position "
                   f"(文字格式無法判斷位置): {few}. They are the unsure_marks with position \"{beam_lines.UNKNOWN}\"; their "
                   "beams are only the nearest ones for reference, not a complete list. Tell the user this once, and ask "
                   "them to look at the drawing and name the beam of each.")
    if table and not table["exact"] and not table["rest"]:
        _warn(out, "size_table is empty, so no mark has a size.")
    beams = found["beams"]
    marks = Counter((b["id"], b.get("width"), b.get("height")) for b in beams)
    out |= {"beams": beams, "count": len(beams), "not_built": out.get("not_built", {}) | found["not_built"],
            "marks": [{"id": i, "count": n} | {k: v for k, v in (("width_m", w), ("height_m", h)) if v is not None}
                      for (i, w, h), n in sorted(marks.items(), key=lambda r: tuple(map(str, r[0])))],
            "unsure_marks": found["unsure_marks"][:MAX_LISTED], "unsure_mark_count": len(found["unsure_marks"]),
            "unused_marks": found["unused_marks"][:MAX_LISTED], "unused_mark_count": len(found["unused_marks"]),
            "other_texts": dict(Counter(found["other_texts"]).most_common(SHOWN_PLACES)),
            "other_text_count": sum(found["other_texts"].values()),
            "note": out["note"] + (
                " beams holds only the beams with exactly one mark" + (" and its size from size_table" if table else
                "; they have no height yet: ask the user for the size table (mark, width_m, height_m) and read again") +
                ". Every beam without a mark, with two marks, with a mark that may belong to another beam, with a mark outside the table or with a drawn width that "
                f"differs from the table by more than {beam_lines.WIDTH_TOL_M * 1000:g} mm is in not_built; the user "
                "decides. Tell the user about unused_marks (no beam got them)."
                " The depth is never read from the plan.")}


# ---------------------------------------------------------------- creation

def plan_listing(plan: list[dict], size_of: Callable[[dict], tuple]) -> tuple[dict, str]:
    """What a preview says about its plan: the first rows, how many are left out, and every row counted by size.

    size_of gives a row's size as (field, value) pairs. The sizes are never cut. The second value is the sentence for
    the note, empty when every row is listed."""
    listed = plan[:SHOWN_ROWS]
    omitted = len(plan) - len(listed)
    sizes = [dict(size) | {"count": n} for size, n in Counter(map(size_of, plan)).most_common()]
    note = (f" Apply writes all {len(plan)} items, but plan lists only the first {len(listed)}; {omitted} are not "
            "listed. Before asking the user to confirm, tell them the total, how many are not listed, and the count "
            "of each size in sizes (it covers all items).") if omitted else ""
    return {"plan": listed, "plan_total": len(plan), "plan_listed": len(listed), "plan_omitted": omitted,
            "sizes": sizes}, note


def _column_size(c: dict, height_m: float) -> tuple:
    if c["round"] and c["width"] == c["depth"]:
        section = (("shape", "round"), ("diameter_m", c["width"]))
    else:
        section = (("shape", "round" if c["round"] else "rectangular"), ("width_m", c["width"]), ("depth_m", c["depth"]))
    return section + (("height_m", height_m),)

def _story_level(gw, port, story) -> tuple[int, float, str | None]:
    st = resolve_story(gw, port, story)
    return int(st["index"]), float(st.get("level") or 0.0), st.get("name")


def _number(value, name: str, positive: bool = False):
    """The value if it is a finite number (above 0 for a size); anything else gets no plan_token."""
    if not beam_lines.is_finite(value) or (positive and value <= 0):
        shown = "a whole number out of range" if isinstance(value, int) and not beam_lines.is_finite(value + 0) else repr(value)
        raise PreviewInputError(f"{name} must be a number{' > 0' if positive else ''}, not {shown}.")
    return value


def _shift(p, dx, dy, name: str):
    """The point with the offset; two finite numbers can still add up to none."""
    return {axis: round(_number(p[axis] + d, f"{name}: {axis} with the offset"), 6) for axis, d in (("x", dx), ("y", dy))}


def _material(gw, port, ref: str | None) -> dict | None:
    """A building material by exact name or GUID."""
    if not ref:
        return None
    heads = gw.tapir(port, "GetAttributesByType", {"attributeType": "BuildingMaterial"}).get("attributes") or []
    hits = [h for h in heads if ref in (h.get("name"), h["attributeId"]["guid"])]
    if len(hits) != 1:
        raise ac.ArchicadDataError(f"Building material {ref!r} {'is ambiguous' if hits else 'not found'}; use the exact "
                                   "name from list_building_materials.")
    return {"guid": hits[0]["attributeId"]["guid"], "name": hits[0].get("name")}


def _existing(gw, port, element_type: str, story_index: int, shape_of: Callable[[str, dict], duplicates.Shape | None],
              ) -> tuple[list[duplicates.Shape], int]:
    """The elements of one type on one story as shapes, and how many could not be read. An element whose story is not
    known counts as not read: it may stand on this one."""
    guids, unreadable = duplicates.elements_of_type(gw, port, element_type)
    found = []
    for guid, row in zip(guids, duplicates.rows_of(gw, port, "GetDetailsOfElements", guids, "detailsOfElements",
                                                   fields=["type", "floorIndex", "details"])):
        story = row.get("floorIndex")
        known = "error" not in row and row.get("type") == element_type and duplicates.finite(story) and story == int(story)
        if known and story != story_index:
            continue
        details = row.get("details")
        try:  # one element in a form that is not understood must not end the preview
            shape = shape_of(guid, details) if known and isinstance(details, dict) else None
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            shape = None
        if shape is None:
            unreadable += 1
        else:
            found.append(shape)
    return found, unreadable


def _size(*values) -> tuple[float, ...]:
    """Sizes to compare. One that Archicad does not give as a number above 0 becomes -1, which no planned size is, so
    the element still holds its place and counts as another size."""
    return tuple(float(v) if duplicates.finite(v) and v > 0 else -1.0 for v in values)


def _first_segment(d: dict) -> dict:
    segments = d.get("segments")
    first = segments[0] if isinstance(segments, list) and segments else None
    return first if isinstance(first, dict) else {}


def _column_shape(guid: str | None, d: dict) -> duplicates.Shape | None:
    """An existing column by its centre. Its rotation is not compared: Tapir is not known to give it."""
    at, seg = d.get("origin"), _first_segment(d)
    if not isinstance(at, dict) or not duplicates.finite(at.get("x"), at.get("y")):
        return None
    return duplicates.Shape(((float(at["x"]), float(at["y"])),), _size(seg.get("width"), seg.get("depth"), d.get("height"))
                            + (float(seg.get("circleBased") is True),), guid)


def _beam_points(start: dict, end: dict, z: float, bent: str = "") -> tuple[tuple[float, ...], ...]:
    """The two ends of a beam as they are compared: x, y, the level of the reference line, and two more values that
    are the same at both ends and keep beams apart that must not count as one.

    A beam shorter than twice the tolerance has both ends near both ends of any other short beam that starts at the
    same point, whatever its direction. So short beams carry their direction, the same for both ways round: the two
    values differ by more than the tolerance beyond about 14 degrees, and from those of every longer beam. A beam that
    is curved or slanted (bent) is given values no other beam has: its ends say too little about where it is."""
    dx, dy = end["x"] - start["x"], end["y"] - start["y"]
    length = math.hypot(dx, dy)
    if bent:
        more = (BENT_BEAM, BENT_BEAM)
    elif 0 < length < 2 * SAME_BEAM_M:
        angle = 2 * math.atan2(dy, dx)
        more = (2 * SAME_BEAM_M * math.cos(angle), 2 * SAME_BEAM_M * math.sin(angle))
    else:
        more = (0.0, 0.0)
    return tuple((float(p["x"]), float(p["y"]), float(z)) + more for p in (start, end))


def _turns(value) -> bool:
    """Whether a value that is 0 for a straight, level beam says otherwise. One that is no number does."""
    return value is not None and value is not False and not (duplicates.finite(value) and abs(value) <= 1e-9)


def _beam_shape(guid: str | None, d: dict) -> duplicates.Shape | None:
    """An existing beam by the two ends of its reference line, at the level Archicad gives for it. place says whether it
    is curved or slanted, and between which levels its body lies when that can be told: the anchor of the cross section
    says how far the top is above the reference line (no anchor: at the top, the tool default)."""
    ends, z = [d.get("begCoordinate"), d.get("endCoordinate")], d.get("zCoordinate")
    if not all(isinstance(p, dict) and duplicates.finite(p.get("x"), p.get("y")) for p in ends) or not duplicates.finite(z):
        return None
    section = _first_segment(d).get("geometry")
    section = section if isinstance(section, dict) else {}
    width, height = _size(section.get("width", d.get("width")), section.get("height", d.get("height")))
    bent = ""
    if _turns(d.get("arcAngle")) or d.get("beamShape") == "HorizontallyCurved":
        bent = "curved in plan"
    elif any(_turns(d.get(k)) for k in ("isSlanted", "slantAngle", "verticalCurveHeight")) or \
            d.get("beamShape") == "VerticallyCurved":
        bent = "slanted or curved in height"
    anchor = d.get("anchorPoint") if isinstance(d.get("anchorPoint"), str) else "Top"
    body: tuple = ()
    if height > 0 and not bent:
        top = float(z) + (0.0 if anchor.startswith("Top") else height / 2 if anchor in (
            "Center", "MiddleLeft", "MiddleRight") else height)
        body = (top, top - height)
    return duplicates.Shape(_beam_points(*ends, z, bent), (width, height), guid, (bent, body))


def _bodies_cross(a: tuple, b: tuple) -> bool:
    """Whether two beams share some height. a and b are (top, bottom); an empty one is not known and shares none."""
    return bool(a and b) and min(a[0], b[0]) - max(a[1], b[1]) > 1e-6


def _in_plan(shape: duplicates.Shape) -> duplicates.Shape:
    return duplicates.Shape(tuple(p[:2] for p in shape.points))


def _beams_overlap(a: duplicates.Shape, b: duplicates.Shape, tolerance: float) -> bool:
    """Beams that are not one beam but are told to the user: at the same place in plan at another level, or on one line
    for a part of their length, at any level."""
    a, b = _in_plan(a), _in_plan(b)
    return duplicates.distance(a, b) <= tolerance + 1e-9 or duplicates.line_overlap(a, b, tolerance)


def _beam_rows(plan: list[dict], z: float, existing: list[duplicates.Shape]) -> list[duplicates.Shape]:
    """The planned beams as they are compared, each with the section it will really get.

    A beam at the place in plan of an existing one at another level is no duplicate by the distance of its ends. But if
    the two would share some height, it is most likely the same beam at another level. Such a beam is compared at the
    level of the existing one, so that it is a duplicate; its own level stays in place, which is part of its approval.
    The new beam is taken to hang below its reference line, as with the top anchor of the tool default."""
    cell = 1.0
    near: dict[tuple[int, int], list[duplicates.Shape]] = {}
    for other in existing:
        if not other.place[0] and other.place[1]:
            for p in other.points:
                near.setdefault((math.floor(p[0] / cell), math.floor(p[1] / cell)), []).append(other)
    shapes = []
    for b in plan:
        size, place = _size(b["width"], b["height"]), ("" if b["id"] is None else str(b["id"]), float(z))
        shape = duplicates.Shape(_beam_points(b["start"], b["end"], z), size, None, place)
        x, y = (math.floor(v / cell) for v in shape.points[0][:2])
        others = {id(o): o for dx in (-1, 0, 1) for dy in (-1, 0, 1) for o in near.get((x + dx, y + dy), ())}
        crossing = []
        for other in others.values():
            moved = duplicates.Shape(_beam_points(b["start"], b["end"], other.points[0][2]), size, None, place)
            if duplicates.distance(moved, other) <= SAME_BEAM_M + 1e-9:
                if duplicates.distance(shape, other) <= SAME_BEAM_M + 1e-9:
                    crossing = []  # already a duplicate where it is
                    break
                if _bodies_cross((z, z - b["height"]), other.place[1]):
                    crossing.append((abs(other.points[0][2] - z), other.guid or "", moved))
        shapes.append(min(crossing)[2] if crossing else shape)
    return shapes


def _beam_levels(checked: dict, plan: dict) -> str:
    """Add to the existing beams in both lists how much higher each lies and what else tells it from the new one.
    Returns the sentences for the note."""
    found, z = plan["_found"], plan["reference_line_m"]
    there = {guid: geometry for guid, geometry in found["nearby"]}
    counts = {"other_level_not_created": 0, "same_place_other_level": 0, "curved_or_slanted": 0}
    lists = {key: sorted(found[key], key=lambda d: (d["create"], d["kind"], d["row"])) if key == "duplicates"
             else found[key] for key in ("duplicates", "overlaps")}  # in the order of the listing
    for key, entries in lists.items():
        for n, entry in enumerate(entries):
            row, hits = plan["_rows"][entry["row"]], []
            new = duplicates.Shape(tuple((row[end]["x"], row[end]["y"]) for end in ("start", "end")))
            for hit in entry["existing"]:
                points, (bent, body) = there[hit if isinstance(hit, str) else hit["guid"]][0], \
                    there[hit if isinstance(hit, str) else hit["guid"]][2]
                higher = round(points[0][2] - z, 6) + 0.0
                same = duplicates.distance(new, duplicates.Shape(tuple(tuple(p[:2]) for p in points))) <= SAME_BEAM_M + 1e-9
                # a duplicate whose ends are farther away than the tolerance is one only because the two share height
                apart = key == "overlaps" or duplicates.distance(
                    duplicates.Shape(tuple(p + (z,) for p in new.points)),
                    duplicates.Shape(tuple(tuple(p[:3]) for p in points))) > SAME_BEAM_M + 1e-9
                hits.append({"level_difference_m": higher} | ({"same_place_in_plan": True} if same and key == "overlaps" else {})
                            | ({"curved_or_slanted": bent} if bent else {})
                            | ({"crosses_in_height": True} if apart and _bodies_cross(
                                (z, z - row["height"]), tuple(body)) else {}))
            if key == "duplicates":
                counts["other_level_not_created"] += any("crosses_in_height" in h for h in hits)
            else:
                counts["same_place_other_level"] += any(h.get("same_place_in_plan") and "curved_or_slanted" not in h for h in hits)
                counts["curved_or_slanted"] += any("curved_or_slanted" in h for h in hits)
            if n < len(checked[key]):
                for shown, more in zip(checked[key][n]["existing"], hits):
                    shown.update(more)
    checked |= counts
    note = ""
    if counts["other_level_not_created"]:
        note += (f" {counts['other_level_not_created']} of the duplicates are at another level than the existing beam "
                 "(level_difference_m is the existing reference line minus the new one), but the two would share some "
                 "height (crosses_in_height): the new beam taken to hang below its reference line, the existing one as "
                 "its anchor says. That is most likely the same beam, so they are not created unless the user names them.")
    if counts["same_place_other_level"]:
        note += (f" {counts['same_place_other_level']} of the overlaps are at the place of a beam at another level "
                 "(same_place_in_plan, level_difference_m) and share no height with it, or the height of that beam is "
                 "not known. They may be an upper and a lower beam, so they are created; tell the user each of them.")
    if counts["curved_or_slanted"]:
        note += (f" {counts['curved_or_slanted']} of the overlaps are at a beam that is curved or slanted "
                 "(curved_or_slanted). Only its two ends were compared, which does not tell where it runs, so they are "
                 "created; tell the user each of them.")
    return note


def _checked(rows: list[dict], shapes: list[duplicates.Shape], existing: list[duplicates.Shape],
             unreadable: int, tolerance: float, approved, scope: tuple, **how) -> dict:
    """The rows that are built, and for the plan what was found at their places: an apply compares it again."""
    found = duplicates.compare(shapes, existing, tolerance, approved, scope, **how)
    return {"plan": [rows[i] for i in found["build"]], "_rows": [{"item": n} | row for n, row in enumerate(rows, start=1)],
            "_found": found, "_unreadable": unreadable}


def _public(plan: dict) -> dict:
    return {k: v for k, v in plan.items() if not k.startswith("_")}


def _build_columns_plan(gw, port, story, columns: list[dict], height_m: float, dx_m: float = 0.0,
                                dy_m: float = 0.0, favorite_name: str | None = None,
                                building_material: str | None = None,
                                approved_duplicates: list[str] | None = None) -> dict:
    if not columns or len(columns) > MAX_ITEMS:
        raise PreviewInputError(f"Give 1 to {MAX_ITEMS} columns.")
    _number(height_m, "height_m", positive=True)
    for key, value in (("dx_m", dx_m), ("dy_m", dy_m)):
        _number(value, key)
    if not building_material and not favorite_name:
        raise PreviewInputError("Name a building_material (from list_building_materials) or a Column favorite. Without "
                                   "one the column takes the tool default, and a profile there ignores width and depth.")
    mat = _material(gw, port, building_material)
    idx, lvl, name = _story_level(gw, port, story)
    plan = []
    for n, c in enumerate(columns, start=1):
        who = f"Column {n} ({c.get('label') or c.get('id') or 'no mark'})"
        for key in ("x", "y", "width", "depth", "angle"):
            _number(c.get(key, 0.0 if key == "angle" else None), f"{who}: {key}", positive=key in ("width", "depth"))
        p = _shift(c, dx_m, dy_m, who)
        plan.append({"x": p["x"], "y": p["y"], "width": c["width"], "depth": c["depth"], "angle": c.get("angle", 0.0),
                     "round": bool(c.get("round")), "id": c.get("label") or c.get("id")})
    existing, unreadable = _existing(gw, port, "Column", idx, _column_shape)
    # place: the mark and the rotation, so that an approval ends when they change
    shapes = [duplicates.Shape(((float(c["x"]), float(c["y"])),), _size(c["width"], c["depth"], height_m) + (float(c["round"]),),
                               None, ("" if c["id"] is None else str(c["id"]), float(c["angle"]))) for c in plan]
    checked = _checked(plan, shapes, existing, unreadable, SAME_COLUMN_M, approved_duplicates,
                       ("create_columns", idx), overlap=lambda a, b, tolerance: False)
    plan = checked["plan"]
    token = plan_token("cols", idx, lvl, height_m, favorite_name, mat, plan)
    return checked | {"story": {"index": idx, "name": name, "level_m": lvl}, "count": len(plan),
            "height_m": height_m, "favorite_name": favorite_name, "building_material": mat, "plan_token": token, "preview_only": True,
            "note": "Nothing changed. Apply switches Archicad to this story. Columns stand on the story level; check the offset (dx_m, dy_m) aligns the DXF "
                    "with the model grid before applying."}


def preview_create_columns_impl(gw, port, story, columns: list[dict], height_m: float, dx_m: float = 0.0,
                                dy_m: float = 0.0, favorite_name: str | None = None,
                                building_material: str | None = None,
                                approved_duplicates: list[str] | None = None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, columns, height_m, dx_m, dy_m, favorite_name, building_material, approved_duplicates)
    plan = _build_columns_plan(gw, port, *inputs)
    checked, first, note = duplicates.listing(gw, port, plan["_found"], plan["_rows"], "Column", plan["_unreadable"])
    token = issue_preview(gw, port, project, "create_columns", inputs, plan) if plan["plan"] else None
    listing, omitted_note = plan_listing(plan["plan"], lambda c: _column_size(c, plan["height_m"]))
    return _public(plan) | listing | checked | {
        "plan_token": token, "note": first + plan["note"] + omitted_note + note + (SINGLE_USE_NOTE if token else "")}


def apply_create_columns_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "create_columns") as run:
        prev = _build_columns_plan(gw, port, *run.inputs)
        _same_surroundings(run, prev)
        idx, lvl = prev["story"]["index"], prev["story"]["level_m"]
        data = []
        for c in prev["plan"]:
            it = {"coordinates": {"x": c["x"], "y": c["y"], "z": lvl}, "floorIndex": idx,
                  "height": prev["height_m"], "width": c["width"], "depth": c["depth"],
                  "axisRotationAngle": c["angle"], "circleBased": c["round"]}
            if c["id"]:
                it["id"] = str(c["id"])
            if prev["favorite_name"]:
                it["favoriteName"] = prev["favorite_name"]
            if prev["building_material"]:
                it["buildingMaterialId"] = {"guid": prev["building_material"]["guid"]}
            data.append(it)
        run.consume(prev, writes=len(data))
        return with_preview_result(_create(run, gw, port, "CreateColumns", "columnsData", data, "Column", idx, _column_differences))


def _same_surroundings(run, plan: dict) -> None:
    """Refuse the apply when the elements at the planned places are not those of the preview."""
    before = run.previewed()
    duplicates.changed([before[k] for k in ("_found", "_unreadable")], [plan[k] for k in ("_found", "_unreadable")])


def _differs(got, want) -> bool:
    return not isinstance(got, (int, float)) or abs(got - want) > SIZE_TOL


def _column_differences(want: dict, d: dict) -> dict:
    """What Archicad built differently from what was asked, as {field: {asked, read_back}}."""
    seg = (d.get("segments") or [{}])[0]
    got = {"section": seg.get("structureType"), "round": seg.get("circleBased"), "width_m": seg.get("width"),
           "depth_m": seg.get("depth"), "height_m": d.get("height"), "x": (d.get("origin") or {}).get("x"),
           "y": (d.get("origin") or {}).get("y")}
    asked = {"section": "Basic", "round": want["circleBased"], "width_m": want["width"], "depth_m": want["depth"],
             "height_m": want["height"], "x": want["coordinates"]["x"], "y": want["coordinates"]["y"]}
    return {k: {"asked": v, "read_back": got[k]} for k, v in asked.items()
            if (got[k] != v if isinstance(v, (str, bool)) else _differs(got[k], v))}


def _beam_differences(want: dict, d: dict) -> dict:
    seg = ((d.get("segments") or [{}])[0].get("geometry")) or {}
    got = {"section": seg.get("structureType"), "width_m": seg.get("width", d.get("width")),
           "height_m": seg.get("height", d.get("height")), "reference_line_m": d.get("zCoordinate")}
    asked = {"section": "Basic", "width_m": want["width"], "height_m": want["height"],
             "reference_line_m": want["zCoordinate"]}
    for end, key in (("start", "begCoordinate"), ("end", "endCoordinate")):
        for ax in ("x", "y"):
            asked[f"{end}_{ax}"], got[f"{end}_{ax}"] = want[key][ax], (d.get(key) or {}).get(ax)
    return {k: {"asked": v, "read_back": got[k]} for k, v in asked.items()
            if (got[k] != v if isinstance(v, str) else _differs(got[k], v))}


def _beam_name(n: int, beam: dict) -> str:
    return f"Beam {n} ({beam.get('id') or 'no mark'})"


def _beam_section(n: int, beam: dict, batch: dict) -> dict:
    """Width and height of one beam: its own, else the ones of the batch."""
    out = {}
    for key, default in batch.items():
        value = beam.get(key) if beam.get(key) is not None else default
        if value is None:
            raise PreviewInputError(f"{_beam_name(n, beam)} has no {key}, and no {key}_m is given for the batch.")
        out[key] = _number(value, f"{_beam_name(n, beam)}: {key}", positive=True)
    return out


def _left_out_before(beams: list[dict], plan: list[dict]) -> str | None:
    """One message about the beams that come from not_built: why they were left out, and the section they get now."""
    reasons: dict[str, dict] = {}
    for b, row in zip(beams, plan):
        if reason := b.get("not_built"):
            batch = " and ".join(key for key in ("width", "height") if b.get(key) is None)
            size = f"{row['width']:g} x {row['height']:g} m" + (f", {batch} from the batch" if batch else "")
            marks, _ = reasons.setdefault(reason, {}).setdefault(size, ({}, []))
            if mark := b.get("id") or "/".join(b.get("marks") or []):
                marks[str(mark)] = None
            reasons[reason][size][1].append(b)
    if not reasons:
        return None
    parts, total = [], 0
    for reason, sizes in reasons.items():
        texts = []
        for size, (marks, rows) in sizes.items():
            total += len(rows)
            names = ", ".join(list(marks)[:MAX_MARKS_NAMED]) + (f" and {len(marks) - MAX_MARKS_NAMED} more marks"
                                                              if len(marks) > MAX_MARKS_NAMED else "")
            texts.append(f"{len(rows)}{f' ({names})' if names else ''} as {size}")
        parts.append(f"{reason}: {', '.join(texts)}")
    return (f"Tell the user first: {total} of these {len(plan)} beams were not built when the drawing was read, and would "
            f"be created now. {'; '.join(parts)}.")


def _count_marks(plan: list[dict]) -> list[dict]:
    """Every mark with its size and count, all rows of the plan; empty when no beam has a mark."""
    marks = Counter((str(b["id"]) if b["id"] else None, b["width"], b["height"]) for b in plan)
    if not any(mark for mark, _, _ in marks):
        return []
    return [{"id": mark, "width_m": w, "height_m": h, "count": n}
            for (mark, w, h), n in sorted(marks.items(), key=lambda r: (r[0][0] is None, r[0][0] or "", r[0][1:]))]


def _build_beams_plan(gw, port, story, beams: list[dict], level_m: float, width_m: float | None = None,
                              height_m: float | None = None, dx_m: float = 0.0, dy_m: float = 0.0, favorite_name: str | None = None,
                              building_material: str | None = None,
                              approved_duplicates: list[str] | None = None) -> dict:
    if not beams or len(beams) > MAX_ITEMS:
        raise PreviewInputError(f"Give 1 to {MAX_ITEMS} beams.")
    for key, value in (("width_m", width_m), ("height_m", height_m)):
        if value is not None:
            _number(value, key, positive=True)
    for key, value in (("level_m", level_m), ("dx_m", dx_m), ("dy_m", dy_m)):
        _number(value, key)
    for n, b in enumerate(beams, start=1):
        for end in ("start", "end"):
            for axis in ("x", "y"):
                _number((b.get(end) or {}).get(axis), f"{_beam_name(n, b)}: {end} {axis}")
    batch = {"width": width_m, "height": height_m}
    mat = _material(gw, port, building_material)
    idx, lvl, name = _story_level(gw, port, story)
    _number(lvl + level_m, "The reference line (story level + level_m)")
    plan = [{**{end: _shift(b[end], dx_m, dy_m, f"{_beam_name(n, b)}: {end}") for end in ("start", "end")},
             **_beam_section(n, b, batch), "id": b.get("id")} for n, b in enumerate(beams, start=1)]
    z = round(lvl + level_m, 6)
    existing, unreadable = _existing(gw, port, "Beam", idx, _beam_shape)
    shapes = _beam_rows(plan, z, existing)
    checked = _checked(plan, shapes, existing, unreadable, SAME_BEAM_M, approved_duplicates,
                       ("create_beams", idx), overlap=_beams_overlap)
    plan = checked["plan"]
    token = plan_token("beams", idx, lvl, level_m, favorite_name, mat, plan)
    return checked | {"story": {"index": idx, "name": name, "level_m": lvl}, "count": len(plan),
            "reference_line_m": z, "favorite_name": favorite_name, "building_material": mat,
            "plan_token": token, "preview_only": True,
            "note": "Nothing changed. Apply switches Archicad to this story. Without building_material a profile in "
                    "the Beam tool default or favorite ignores width and height; apply reports that as a mismatch. level_m is the beam reference line above the story level (with the default top "
                    "anchor, the beam top). Batch by type (girders, secondary beams, ground beams) as separate runs."}


def preview_create_beams_impl(gw, port, story, beams: list[dict], level_m: float, width_m: float | None = None,
                              height_m: float | None = None, dx_m: float = 0.0, dy_m: float = 0.0, favorite_name: str | None = None,
                              building_material: str | None = None,
                              approved_duplicates: list[str] | None = None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material, approved_duplicates)
    plan = _build_beams_plan(gw, port, *inputs)
    checked, first, note = duplicates.listing(gw, port, plan["_found"], plan["_rows"], "Beam", plan["_unreadable"])
    note += _beam_levels(checked, plan)
    token = issue_preview(gw, port, project, "create_beams", inputs, plan) if plan["plan"] else None
    listing, omitted_note = plan_listing(plan["plan"], lambda b: (("width_m", b["width"]), ("height_m", b["height"])))
    if marks := _count_marks(plan["plan"]):
        listing["marks"] = marks
        sizes = Counter(m["id"] for m in marks if m["id"])
        if several := [mark for mark, n in sizes.items() if n > 1]:
            listing["marks_with_several_sizes"] = several
        omitted_note += (" The mark is written as Element ID. Show the user marks: the count and size of every mark"
                         + (", and that marks_with_several_sizes have more than one size." if several else "."))
    warning = _left_out_before([beams[i] for i in plan["_found"]["build"]], plan["plan"])
    return ({"warning": warning} if warning else {}) | _public(plan) | listing | checked | {
        "plan_token": token, "note": first + plan["note"] + omitted_note + note + (SINGLE_USE_NOTE if token else "")}


def apply_create_beams_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "create_beams") as run:
        prev = _build_beams_plan(gw, port, *run.inputs)
        _same_surroundings(run, prev)
        idx, z = prev["story"]["index"], prev["reference_line_m"]
        data = []
        for b in prev["plan"]:
            it = {"begCoordinate": b["start"], "endCoordinate": b["end"], "floorIndex": idx,
                  "zCoordinate": z, "width": b["width"], "height": b["height"]}
            if b.get("id"):
                it["id"] = str(b["id"])
            if prev["favorite_name"]:
                it["favoriteName"] = prev["favorite_name"]
            if prev["building_material"]:
                it["buildingMaterialId"] = {"guid": prev["building_material"]["guid"]}
            data.append(it)
        run.consume(prev, writes=len(data))
        return with_preview_result(_create(run, gw, port, "CreateBeams", "beamsData", data, "Beam", idx, _beam_differences))


def _create(run, gw, port, command, key, data, etype, story_index, differences) -> dict:
    """Create, then read every element back: that it exists and that it has the size and place that were asked for."""
    ac.show_story(gw, port, story_index)
    created, asked, failed, wrote = [], [], [], []
    for part in ac.chunks(data, WRITE_BATCH):
        run.sending(len(part))
        out = gw.tapir(port, command, {key: part}).get("elements") or []
        if len(out) != len(part):
            raise ac.ArchicadDataError(f"{command} results not aligned with the input; check the model.")
        for want, x in zip(part, out):
            gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
            run.answered(gid)
            wrote.append(outcome(x, gid))
            if gid:
                created.append(gid)
                asked.append(want)
            else:
                failed.append({"item": len(created) + len(failed), "error": ac.error_text(x)})
    missing, mismatched = [], []
    for gid, want, row in zip(created, asked, ac.details_of(gw, port, created, ["type", "details"])):
        if "error" in row or row.get("type") != etype:
            missing.append(gid)
        elif diff := differences(want, row.get("details") or {}):
            mismatched.append({"guid": gid, "differences": diff})
    note = undo_note(wrote, WRITE_BATCH, "elements")
    if mismatched:
        note = "Some elements do not have the size or place that was asked for (read_back_mismatch). " + note
    return {"attempted": len(data), "created": len(created), "guids": created[:200], "write_failed": failed[:50],
            "read_back_missing": missing, "read_back_mismatch": mismatched[:50], "mismatch_count": len(mismatched),
            "success": not failed and not missing and not mismatched, "note": note}


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def read_dxf_layers(path: str) -> dict:
        """Layers of a local DXF file with entity counts by type and the drawing unit. Reads the file only."""
        return read_dxf_layers_impl(path)

    def read_dxf_columns(path: str, layer: str, text_layer: str | None = None, unit_scale: float | None = None,
                         label_radius_m: float = 1.0) -> dict:
        """Columns from a DXF layer: closed rectangular polylines (centre, sides, rotation) and circles, in metres, with
        the nearest label from text_layer and a size summary. Open polylines and shapes without right angles are no
        columns; skipped_polylines gives reasons and counts, unusual_sizes the columns with a side below 100 mm or above
        3000 mm for the user to confirm. Reads the file only."""
        return read_dxf_columns_impl(path, layer, text_layer, unit_scale, label_radius_m)

    def read_dxf_beams(path: str, layer: str, unit_scale: float | None = None, min_length_m: float = 0.3,
                       double_line: bool = False, min_width_m: float = 0.1, max_width_m: float = 2.5,
                       min_overlap_m: float = 0.3, parallel_tolerance_deg: float = 0.5,
                       text_layer_x: str | None = None, text_layer_y: str | None = None,
                       size_table: list[dict] | None = None, skip_beams: int = 0) -> dict:
        """Beam axes from a DXF layer (lines and polyline segments) in metres. Reads the file only.

        double_line=true: beams are drawn as two parallel lines; returns centreline and width of each pair, and lists
        what is no clear pair in not_built. Without it every line is one beam, with a warning if pairs are likely.
        text_layer_x / text_layer_y: layers with the marks of X and Y beams (the same name twice if they share one).
        size_table: rows of mark, width_m, height_m given by the user; marks are case-sensitive and "其餘 b開頭" covers
        the other marks that begin with b. Beams without one clear mark and size are listed in not_built.
        At most 2000 beams are returned; warning says how many are left and which skip_beams reads them."""
        return read_dxf_beams_impl(path, layer, unit_scale, min_length_m, double_line, min_width_m, max_width_m,
                                   min_overlap_m, parallel_tolerance_deg, text_layer_x, text_layer_y, size_table, skip_beams)

    def preview_create_columns(port: int, story: str, columns: list[dict], height_m: float, dx_m: float = 0.0,
                               dy_m: float = 0.0, favorite_name: str | None = None,
                               building_material: str | None = None,
                               approved_duplicates: list[str] | None = None) -> dict:
        """Preview creating columns (from read_dxf_columns) on a story with a height and an alignment offset.
        Needs a building_material (name from list_building_materials) or a Column favorite. Nothing changes; returns
        a plan_token. Columns whose centre is within 50 mm of a column of that story, or of an earlier one of the
        batch, are listed in duplicates and not created. approved_duplicates: approval_id of each duplicate the user,
        after seeing that list, asked to create anyway; never fill it in for the user."""
        return preview_create_columns_impl(gateway_provider(), port, story, columns, height_m, dx_m, dy_m,
                                           favorite_name, building_material, approved_duplicates)

    def apply_create_columns(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_create_columns using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Switches Archicad to that story, then reads size, shape,
        height and position back. Refuses if other columns are at the planned places by then."""
        return apply_create_columns_impl(gateway_provider(), port, plan_token)

    def preview_create_beams(port: int, story: str, beams: list[dict], level_m: float, width_m: float | None = None,
                             height_m: float | None = None, dx_m: float = 0.0, dy_m: float = 0.0,
                             favorite_name: str | None = None, building_material: str | None = None,
                             approved_duplicates: list[str] | None = None) -> dict:
        """Preview creating beams (from read_dxf_beams) on a story at level_m above it. A beam's own width, height and id
        (its mark, written as Element ID) are used; width_m and height_m are for the beams without their own.
        Nothing changes; returns the count of every mark and size and a plan_token. Beams whose two ends are within
        50 mm (plan and level together, drawn either way) of a beam of that story, or of an earlier one of the batch,
        are listed in duplicates and not created; so are beams at the place in plan of a beam at another level that
        would share some height with it. A beam above or below another one, on the same line with another length, or
        with the ends of a curved or slanted beam is listed in overlaps and created. approved_duplicates: approval_id of each duplicate
        the user, after seeing that list, asked to create anyway; never fill it in for the user."""
        return preview_create_beams_impl(gateway_provider(), port, story, beams, level_m, width_m, height_m, dx_m,
                                         dy_m, favorite_name, building_material, approved_duplicates)

    def apply_create_beams(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_create_beams using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Switches Archicad to that story, then reads section size,
        axis and level back. Refuses if other beams are at the planned places by then."""
        return apply_create_beams_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (read_dxf_layers, "Read DXF Layers"),
        (read_dxf_columns, "Read DXF Columns"),
        (read_dxf_beams, "Read DXF Beams"),
        (preview_create_columns, "Preview Create Columns"),
        (apply_create_columns, "Apply Create Columns"),
        (preview_create_beams, "Preview Create Beams"),
        (apply_create_beams, "Apply Create Beams"),
    ])
