"""Structure and setting-out (batch 3c). Methods: domain/beam-slab-alignment-archicad.md,
domain/ifc-structural-review-archicad.md, domain/grid-setout-archicad.md."""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.edits import TOL, _results, plan_token
from archicad_study_mcp.tools import duplicates
from archicad_study_mcp.tools.layers import _layers, _with_official_names
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story
from archicad_study_mcp.tools.undo import outcome, undo_note

STRUCTURAL_IFC = ["IfcBeam", "IfcColumn", "IfcMember", "IfcSlab", "IfcFooting", "IfcPile", "IfcWall"]
BEAM_BATCH = 100
# Two grid lines whose ends are this close are the same line. It is the distance at which the method this follows joins
# lines into one axis; see the domain file.
SAME_GRID_M = 0.005


# ---------------------------------------------------------------- beam top to slab

ALIGNMENTS = {
    "slab_top": "the structural slabs are drawn up to the sides of the beam: beam top = top of those slabs",
    "slab_bottom": "the structural slab passes over the beam: beam top = underside of that slab",
}
BEAM_SAMPLES = 9  # upstream beamSampleCount
END_INSET = 0.05  # share of the beam length left out at each end; upstream asks for an inset but gives no number
SIDE_OUT_M = 0.05  # how far outside the two sides of the beam a slab is looked for (slab_top)
SAME_HEIGHT_M = 0.001  # slabs whose heights differ by no more than this count as one height
MIN_POINTS = BEAM_SAMPLES // 2 + 1  # on one line: less than this is not the slab along the beam
# Values of the element category Structural Function. The names follow the language of Archicad, the GUIDs do not
# (Tapir 3.2.0, archicad-addon/Sources/GraphicOverrideCriterion.cpp, kStructuralFunctionValues).
STRUCTURAL_FUNCTIONS = {
    "c852bd7d-1198-2802-7e37-e4925b997b8b": "load_bearing",
    "539ea1f2-e319-7d11-7cac-ccaa638fad6e": "non_load_bearing",
    "cccc2e1f-54e6-8534-eea0-f571386498e1": "undefined",
}


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _top_above_ref(anchor: str | None, h: float | None) -> tuple[float | None, str | None]:
    """Distance from the beam reference line up to the beam top, from the cross-section anchor point."""
    a = anchor or "TopCenter"
    warn = None if anchor else "anchorPoint missing; assumed TopCenter"
    if a.startswith("Top"):
        return 0.0, warn
    if not _number(h):
        return None, "beam height unreadable or not the same along the beam"
    return (h / 2 if a in ("Center", "MiddleLeft", "MiddleRight") else h), warn


def _beam_section(d: dict) -> tuple[float | None, float | None]:
    """(width, height) of the cross section, None where unreadable or not the same along the whole beam. Tapir gives
    the start of the first segment as the beam's own width and height."""
    out = []
    for key, end in (("width", "endWidth"), ("height", "endHeight")):
        sizes = [d.get(key)]
        for s in d.get("segments") or []:
            shape = s.get("geometry") or {}
            sizes += [shape[key]] if key in shape else []
            sizes += [shape.get(end)] if shape.get("isHomogeneous") is False else []
        same = all(_number(v) and v > 0 and abs(v - sizes[0]) <= TOL for v in sizes)
        out.append(float(sizes[0]) if same else None)
    return out[0], out[1]


def _beam_axis_shift(d: dict, width: float | None) -> tuple[float | None, str | None]:
    """How far the middle of the beam lies to the left of its reference line, seen from start to end, or why this is
    unknown. A positive offset moves the beam to the left; an anchor on the left edge puts the beam on the right."""
    anchor, offset = d.get("anchorPoint") or "TopCenter", d.get("offset")
    if not _number(offset):
        return None, "reference line offset unreadable"
    side = -0.5 if anchor.endswith("Left") else 0.5 if anchor.endswith("Right") else 0.0
    if side and width is None:
        return None, "beam width unreadable or not the same along the beam"
    shift = offset + (side * width if side else 0.0)
    if d.get("isFlipped") and abs(shift) > TOL:
        return None, "flipped beam with its reference line off the middle: which side the beam lies on is not known"
    return shift, None


def _beam_geometry(d: dict, base: float, alignment: str) -> tuple[dict | None, str | None]:
    """Heights and sample points of a straight, level beam, or the reason why it is left out."""
    if d.get("isSlanted") or abs(d.get("slantAngle") or 0.0) > 1e-9 or abs(d.get("verticalCurveHeight") or 0) > 0 \
            or d.get("beamShape") == "VerticallyCurved":
        return None, "slanted or vertically curved"
    if d.get("beamShape") == "HorizontallyCurved" or abs(d.get("arcAngle") or 0.0) > 1e-9:
        return None, "curved in plan"
    if abs(d.get("profileAngle") or 0.0) > 1e-9:
        return None, "cross section rotated around the beam axis"
    b, e, level = d.get("begCoordinate"), d.get("endCoordinate"), d.get("level")
    if not b or not e or not _number(level):
        return None, "geometry unreadable"
    dx, dy = e["x"] - b["x"], e["y"] - b["y"]
    length = math.hypot(dx, dy)
    if length <= SAME_HEIGHT_M:
        return None, "geometry unreadable"
    width, height = _beam_section(d)
    up, warn = _top_above_ref(d.get("anchorPoint"), height)
    if up is None:
        return None, warn
    shift, why = _beam_axis_shift(d, width)
    if shift is None:
        return None, why
    if alignment == "slab_top" and width is None:
        return None, "beam width unreadable or not the same along the beam"
    lines = {"along": shift} if alignment == "slab_bottom" else \
        {"left": shift + width / 2 + SIDE_OUT_M, "right": shift - width / 2 - SIDE_OUT_M}
    steps = [END_INSET + (1 - 2 * END_INSET) * i / (BEAM_SAMPLES - 1) for i in range(BEAM_SAMPLES)]
    points = {name: [(b["x"] + dx * t - dy / length * out, b["y"] + dy * t + dx / length * out) for t in steps]
              for name, out in lines.items()}
    profile = "complex profile: its nominal width and height are used" if d.get("profileId") else None
    return {"level": float(level), "top": base + float(level) + up, "points": points,
            "warnings": [w for w in (warn, profile) if w]}, None


def _slab_region(d: dict) -> tuple[list[tuple], float]:
    """The edges and the area of a slab without its holes, arcs included. Tapir repeats the first point at the end of
    an outline, and an arc on the last edge ends at that repeated point."""
    def closed(ring):
        outline = ring.get("polygonOutline") or []
        last = len(outline) - 1
        if last > 0 and outline[0] == outline[last]:
            return ring | {"polygonArcs": [a | {k: 0 if a[k] == last else a[k] for k in ("begIndex", "endIndex")}
                                           for a in ring.get("polygonArcs") or []]}
        return ring
    shape = closed(d) | {"holes": [closed(h) for h in d.get("holes") or []]}
    size = geo.polygon(shape["polygonOutline"], shape.get("polygonArcs"), shape["holes"])
    return geo.region_edges(shape), size["area_m2"]


def _read_slabs(gw, port, levels: dict[int, float]) -> tuple[list[dict], int]:
    """Every slab of the project with its heights and layer index, and how many could not be read."""
    guids = ac.elements_by_type(gw, port, "Slab")
    slabs, bad = [], 0
    for gid, row in zip(guids, ac.details_of(gw, port, guids, ["type", "id", "floorIndex", "layerIndex", "details"])):
        d = row.get("details") or {}
        level, below, story = d.get("level"), d.get("offsetFromTop"), row.get("floorIndex")
        if "error" in row or not d.get("polygonOutline") or not _number(d.get("thickness")) or not _number(level) \
                or not _number(below) or not _number(story) or int(story) not in levels:
            bad += 1
            continue
        (edges, area), top = _slab_region(d), levels[int(story)] + level + below
        slabs.append({"guid": gid, "id": row.get("id"), "layer_index": row.get("layerIndex"), "edges": edges,
                      "box": (min(min(e[0], e[2]) for e in edges), min(min(e[1], e[3]) for e in edges),
                              max(max(e[0], e[2]) for e in edges), max(max(e[1], e[3]) for e in edges)),
                      "area": area, "top": top, "bottom": top - d["thickness"],
                      "level_offset": round(level + below - d["thickness"], 6),
                      "composite": d.get("structureType") == "Composite"})
    return slabs, bad


def _read_structural_functions(gw, port, guids: list[str]) -> list[tuple[str | None, str | None]]:
    """(value, None) per element, or (None, reason) where Archicad does not give the Structural Function."""
    out: list[tuple[str | None, str | None]] = []
    for part in ac.chunks(guids):
        try:
            rows = gw.tapir(port, "GetCategoryValuesOfElements", {
                "elements": [ac.eid(x) for x in part], "categories": ["StructuralFunction"]}
                            ).get("categoryValuesOfElements") or []
        except Exception as e:  # none of these slabs counts as structural, and the preview says so
            out += [(None, f"GetCategoryValuesOfElements failed ({type(e).__name__})")] * len(part)
            continue
        if len(rows) != len(part):
            raise ac.ArchicadDataError("GetCategoryValuesOfElements results not aligned with the input.")
        for row in rows:
            value = next((((v.get("categoryValueId") or {}).get("guid") or "").lower()
                          for v in row.get("categoryValues") or [] if v.get("type") == "StructuralFunction"), None)
            out.append((STRUCTURAL_FUNCTIONS.get(value, "other"), None) if value else
                       (None, "Structural Function not given by Archicad"))
    return out


def _filter_slabs(gw, port, slabs: list[dict], structural_layers: list[str] | None, load_bearing_only: bool,
                  tally: bool) -> dict:
    """Set status match, excluded or unreadable on every slab, and count them. A slab has to meet every condition given; a
    condition that cannot be read is never met. tally reads both values whatever the conditions, to show the choices.
    The layer name is always read, because the preview shows it; only a filter by layer needs it."""
    wanted = {str(n).strip().lower() for n in structural_layers or [] if str(n).strip()}
    try:
        names = {int(r["index"]): r.get("name") for r in _with_official_names(gw, port, _layers(gw, port))
                 if _number(r.get("index"))}
    except Exception:
        if wanted or tally:
            raise
        names = {}
    if missing := sorted(wanted - {(n or "").strip().lower() for n in names.values()}):
        raise ac.ArchicadDataError(f"No layer named {', '.join(missing)}. Give the whole layer names, as list_layers "
                                   "shows them.")
    for s in slabs:
        s["layer"] = names.get(int(s["layer_index"])) if _number(s["layer_index"]) else None
    if load_bearing_only or tally:
        for s, (value, why) in zip(slabs, _read_structural_functions(gw, port, [s["guid"] for s in slabs])):
            s["function"], s["function_error"] = value, why
    reasons: Counter = Counter()
    for s in slabs:
        met = []
        if wanted:
            met.append(None if s["layer"] is None else s["layer"].strip().lower() in wanted)
        if load_bearing_only:
            met.append(None if s["function"] is None else s["function"] == "load_bearing")
        s["status"] = "excluded" if False in met else "unreadable" if None in met else "match"
        if s["status"] == "unreadable":
            reasons[s.get("function_error") or "layer not given by Archicad"] += 1
    count = Counter(s["status"] for s in slabs)
    return {"structural_layers": structural_layers if wanted else None, "load_bearing_only": load_bearing_only,
            "combined_with": "and" if wanted and load_bearing_only else None,
            "matched": count["match"], "excluded": count["excluded"], "unreadable": count["unreadable"],
            "unreadable_reasons": dict(sorted(reasons.items())),
            "groups": [{"layer": layer, "structural_function": function, "status": status, "slabs": n}
                       for (layer, function, status), n in sorted(Counter(
                           (s.get("layer"), s.get("function"), None if tally else s["status"]) for s in slabs
                       ).items(), key=str)]}


def _slab_hits(slab: dict, points: dict[str, list[tuple[float, float]]]) -> dict[str, set[int]]:
    """Which sample points of each line lie on the slab."""
    x0, y0, x1, y1 = slab["box"]
    return {name: {i for i, (x, y) in enumerate(line)
                   if x0 <= x <= x1 and y0 <= y <= y1 and geo.inside_region(x, y, slab["edges"])}
            for name, line in points.items()}


def _covered(hits: list[dict]) -> dict[str, int]:
    """How many sample points of each line lie on at least one of these slabs."""
    return {name: len(set().union(*(h["hits"][name] for h in hits))) for name in hits[0]["hits"]}


def _upstream_order(hit: dict) -> tuple:
    """The upstream order for the slab above a beam: most sample points, then the underside lowest in relation to the
    slab's own story, then the larger area, then the smaller distance to the beam top."""
    return -hit["points"], hit["slab"]["level_offset"], -round(hit["slab"]["area"], 3), abs(hit["move"]), \
        hit["slab"]["guid"]


def _describe(hit: dict, alignment: str) -> dict:
    s = hit["slab"]
    return {"slab": s["id"] or s["guid"], "slab_guid": s["guid"], "slab_layer": s["layer"],
            f"{alignment}_m": round(hit["height"], 6), "points": hit["points"],
            "points_by_line": {name: len(found) for name, found in hit["hits"].items()}, "shift_m": round(hit["move"], 6)}


def _choose_slab(alignment: str, hits: list[dict], max_gap_m: float, search_m: float) -> tuple[list[dict], str | None]:
    """(slabs, None) with the slabs at the target height, the leading one first; (slabs, reason) when the user has to
    decide; or ([], reason) when no slab can be used. hits holds the structural slabs at the sample points."""
    if alignment == "slab_bottom":
        near = sorted((h for h in hits if abs(h["move"]) <= search_m + TOL), key=_upstream_order)
    else:
        near = sorted((h for h in hits if abs(h["move"]) <= max_gap_m + TOL),
                      key=lambda h: (-h["points"], h["slab"]["guid"]))
    where = "beside the beam" if alignment == "slab_top" else "over the beam axis"
    if not near:
        far = min(hits, key=lambda h: abs(h["move"]), default=None)
        reach = max_gap_m if alignment == "slab_top" else search_m
        return [], (f"no slab that counts as structural {where} within {reach} m" + (
            f"; the nearest is {far['slab']['id'] or far['slab']['guid']}, {far['move']:+.3f} m" if far else ""))
    reachable = [h for h in near if abs(h["move"]) <= max_gap_m + TOL]
    if abs(near[0]["move"]) > max_gap_m + TOL:
        first = near[0]
        return [], (f"the slab over most of the beam is {first['slab']['id'] or first['slab']['guid']} "
                    f"({first['slab']['guid']}), {first['move']:+.3f} m away, more than max_gap_m {max_gap_m}")
    if max(h["height"] for h in reachable) - min(h["height"] for h in reachable) > SAME_HEIGHT_M:
        order = "; the candidates are in the order of the upstream rule, and none is chosen"
        return reachable, "the structural slabs at this beam have different heights" + (
            order if alignment == "slab_bottom" else "")
    # An edge beam has a slab on one side only, so the better covered line counts, not both together.
    if (most := max(_covered(reachable).values())) < MIN_POINTS and abs(reachable[0]["move"]) > TOL:
        return reachable, (f"the structural slabs {where} lie on only {most} of {BEAM_SAMPLES} sample points of a line, "
                           f"fewer than {MIN_POINTS}; too little to move the beam without the user's decision")
    return reachable, None


def _unreadable_note(alignment: str, geometry: dict, slabs: list[dict]) -> list[str]:
    """What to say about slabs at the sample points of which it is not known whether they are structural, however far
    from the beam top they are. The nearest three are named."""
    side = "top" if alignment == "slab_top" else "bottom"
    found = sorted((abs(s[side] - geometry["top"]), s["guid"], s) for s in slabs if s["status"] == "unreadable"
                   and any(_slab_hits(s, geometry["points"]).values()))
    if not found:
        return []
    names = [f"{s['id'] or guid} ({guid}, layer {s['layer'] or 'unreadable'}, {side} {s[side] - geometry['top']:+.3f} m "
             "from the beam top)" for _, guid, s in found[:3]]
    return [f"{len(found)} slab(s) at the sample points could not be checked against the filter, not used: "
            + ", ".join(names) + (f" and {len(found) - 3} more" if len(found) > 3 else "")]


def _slab_warnings(alignment: str, hits: list[dict], chosen: list[dict], by_user: bool, max_gap_m: float) -> list[str]:
    """What is not certain about the slabs used for a beam. Structural slabs beyond max_gap_m, such as those of the
    next story, are not mentioned."""
    s, height, out = chosen[0]["slab"], chosen[0]["height"], []
    if thin := [f"{name} {n} of {BEAM_SAMPLES}" for name, n in _covered(chosen).items() if n < BEAM_SAMPLES]:
        out.append(f"not every sample point lies on a slab at this height ({', '.join(thin)})")
    if by_user and s["status"] != "match":
        out.append("the slab named in target_slabs does not meet the filter" if s["status"] == "excluded" else
                   "whether the slab named in target_slabs meets the filter could not be read"
                   if s["status"] == "unreadable" else "no filter was given; the slab named in target_slabs is used")
    if other := [h for h in hits if h["slab"]["status"] == "match" and abs(h["move"]) <= max_gap_m + TOL
                 and abs(h["height"] - height) > SAME_HEIGHT_M]:
        out.append(f"{len(other)} other structural slab(s) at the sample points at another height, not used")
    if composite := [h["slab"]["id"] or h["slab"]["guid"] for h in chosen if h["slab"]["composite"]]:
        out.append(f"composite slab ({', '.join(composite)}): its {'top' if alignment == 'slab_top' else 'underside'} is "
                   "that of the whole slab, finishes included")
    return out


def _beam_row(b: str, label: str, alignment: str, geometry: dict, chosen: list[dict], by_user: bool) -> dict:
    """One line of the preview: heights before and after, and the slab they come from."""
    lead = chosen[0]
    s = lead["slab"]
    return {"guid": b, "beam": label, "basis": alignment, "chosen_by": "user" if by_user else "rule",
            "slab": s["id"] or s["guid"], "slab_guid": s["guid"], "slab_layer": s["layer"],
            "old_level_m": geometry["level"], "new_level_m": round(geometry["level"] + lead["move"], 6),
            "shift_m": round(lead["move"], 6),
            "beam_top_m": round(geometry["top"], 6), "new_beam_top_m": round(lead["height"], 6),
            "slab_top_m": round(s["top"], 6), "slab_bottom_m": round(s["bottom"], 6),
            "points_per_line": BEAM_SAMPLES, "slabs": [_describe(h, alignment) for h in chosen]}


def _target_slabs(target_slabs: dict[str, str] | None, beams: list[str], slabs: list[dict]) -> dict[str, dict]:
    """The slab the user named for a beam, by beam GUID."""
    known, by_guid = {b.lower(): b for b in beams}, {s["guid"].lower(): s for s in slabs}
    out = {}
    for beam, slab in (target_slabs or {}).items():
        if str(beam).lower() not in known:
            raise ac.ArchicadDataError(f"target_slabs: {beam} is not a beam of this preview (story and beam_guids).")
        if str(slab).lower() not in by_guid:
            raise ac.ArchicadDataError(f"target_slabs: {slab} is not a slab whose geometry can be read.")
        out[known[str(beam).lower()]] = by_guid[str(slab).lower()]
    return out


def _missing_choices(alignment, structural_layers, load_bearing_only, target_slabs, beam_guids) -> list[dict]:
    """What the user still has to choose before anything can be planned. Nothing is guessed."""
    out = []
    if alignment is None:
        out.append({"setting": "alignment", "options": dict(ALIGNMENTS)})
    named = {str(b).lower() for b in target_slabs or {}}
    if not any(str(n).strip() for n in structural_layers or []) and not load_bearing_only and not (
            beam_guids and all(str(b).lower() in named for b in beam_guids)):
        out.append({"setting": "structural slabs", "options": {
            "structural_layers": "the whole names of the layers that hold the structural slabs",
            "load_bearing_only": "true: only slabs whose Structural Function is Load-Bearing",
            "both": "a slab has to meet both conditions"}})
    return out


def _beam_stories(gw, port, story) -> tuple[dict, dict[int, float]]:
    return resolve_story(gw, port, story), {int(s["index"]): float(s.get("level") or 0.0) for s in ac.stories(gw, port)}


def build_beam_alignment_plan(gw, port, story, alignment: str, structural_layers: list[str] | None = None,
                              load_bearing_only: bool = False, target_slabs: dict[str, str] | None = None,
                              max_gap_m: float = 1.0, search_distance_m: float = 3.0,
                              beam_guids: list[str] | None = None) -> dict:
    if not (_number(max_gap_m) and _number(search_distance_m) and 0 < max_gap_m <= search_distance_m):
        raise PreviewInputError("max_gap_m must be positive and not more than search_distance_m.")
    st, levels = _beam_stories(gw, port, story)
    idx = int(st["index"])
    beams, brows, bbad = _on_story(gw, port, "Beam", idx, ["type", "id", "floorIndex", "details", "hotlinkId"])
    plan, skipped, decide, state, unchanged, aligned = [], [], [], [], 0, []
    if beam_guids:
        wanted, here = {b.lower(): b for b in beam_guids}, {b.lower() for b in beams}
        skipped += [{"beam": b, "guid": b, "reason": "no readable beam with this GUID has this home story"}
                    for low, b in wanted.items() if low not in here]
        beams = [b for b in beams if b.lower() in wanted]
    slabs, sbad = _read_slabs(gw, port, levels)
    named = _target_slabs(target_slabs, beams, slabs)
    filtered = _filter_slabs(gw, port, slabs, structural_layers, load_bearing_only, tally=False)
    filtered["unreadable_geometry"] = sbad
    if not filtered["structural_layers"] and not load_bearing_only:  # every beam has its slab named by the user
        for s in slabs:
            s["status"] = "unfiltered"
        filtered |= {"matched": 0, "groups": []}
    editable = set(ac.elements_by_type(gw, port, "Beam", ["IsEditable"]))
    base = levels.get(idx, 0.0)
    for b in beams:
        label = brows[b].get("id") or b
        if brows[b].get("hotlinkId") or b not in editable:
            skipped.append({"beam": label, "guid": b, "reason": "hotlinked" if brows[b].get("hotlinkId") else
                            "not editable (locked layer, Teamwork reservation, ...)"})
            continue
        geometry, why = _beam_geometry(brows[b].get("details") or {}, base, alignment)
        if geometry is None:
            skipped.append({"beam": label, "guid": b, "reason": why})
            continue
        state.append((b, geometry["level"], geometry["top"], geometry["points"]))
        hits = []
        for s in slabs:
            if s["status"] == "match" or s is named.get(b):
                found = _slab_hits(s, geometry["points"])
                if n := sum(len(x) for x in found.values()):
                    height = s["top" if alignment == "slab_top" else "bottom"]
                    hits.append({"slab": s, "hits": found, "points": n, "height": height,
                                 "move": height - geometry["top"]})
        if b in named:
            chosen = [h for h in hits if h["slab"] is named[b]]
            why = None if chosen else (f"the slab named in target_slabs ({named[b]['guid']}) is at none of the sample "
                                       "points of this beam")
            if chosen and abs(chosen[0]["move"]) > max_gap_m + TOL:
                chosen, why = [], (f"the slab named in target_slabs ({named[b]['guid']}) is {chosen[0]['move']:+.3f} m "
                                   f"away, more than max_gap_m {max_gap_m}")
        else:
            chosen, why = _choose_slab(alignment, hits, max_gap_m, search_distance_m)
        warnings = list(geometry["warnings"])
        if chosen and not why:
            warnings += _slab_warnings(alignment, hits, chosen, b in named, max_gap_m)
        warnings += _unreadable_note(alignment, geometry, [s for s in slabs if s is not named.get(b)])
        noted = {"warning": "; ".join(warnings)} if warnings else {}
        if chosen and why:
            decide.append({"beam": label, "guid": b, "old_level_m": geometry["level"],
                           "beam_top_m": round(geometry["top"], 6), "points_per_line": BEAM_SAMPLES, "reason": why,
                           "candidates": [_describe(h, alignment) for h in chosen]} | noted)
        elif why:
            skipped.append({"beam": label, "guid": b, "reason": why} | noted)
        elif abs(chosen[0]["move"]) <= TOL:
            unchanged += 1
            aligned += [{"beam": label, "guid": b} | noted] if noted else []
        else:
            plan.append(_beam_row(b, label, alignment, geometry, chosen, b in named) | noted)
    ac.explain_not_editable(gw, port, "Beam", skipped)
    token = plan_token("beams", idx, alignment, max_gap_m, search_distance_m, filtered, state, slabs,
                       {b: s["guid"] for b, s in named.items()}, [(r["guid"], r["new_level_m"]) for r in plan])
    return {"story": {"index": idx, "name": st.get("name")}, "alignment": alignment, "slab_filter": filtered,
            "plan": plan, "needs_decision": decide, "skipped": skipped, "unchanged": unchanged,
            "unchanged_warnings": aligned, "unreadable": bbad + sbad, "plan_token": token}


def preview_beam_slab_alignment_impl(gw, port, story, alignment=None, structural_layers=None, load_bearing_only=False,
                                     target_slabs=None, max_gap_m=1.0, search_distance_m=3.0, beam_guids=None) -> dict:
    project = project_identity(gw, port)
    if alignment is not None and alignment not in ALIGNMENTS:
        raise PreviewInputError(f"alignment must be one of {', '.join(ALIGNMENTS)}.")
    if missing := _missing_choices(alignment, structural_layers, load_bearing_only, target_slabs, beam_guids):
        st, levels = _beam_stories(gw, port, story)
        slabs, bad = _read_slabs(gw, port, levels)
        groups = _filter_slabs(gw, port, slabs, None, False, tally=True)["groups"]
        return {"story": {"index": int(st["index"]), "name": st.get("name")}, "needs_choice": missing, "plan": [],
                "slab_groups": [{k: v for k, v in r.items() if k != "status"} for r in groups], "unreadable_slabs": bad,
                "plan_token": None, "preview_only": True,
                "note": "Nothing is planned yet and there is no plan_token. Ask the user to choose the settings in "
                        "needs_choice; do not choose for them. slab_groups counts all slabs of the project by layer and "
                        "Structural Function (null: not readable)."}
    inputs = (story, alignment, structural_layers, load_bearing_only, target_slabs, max_gap_m, search_distance_m,
              beam_guids)
    p = build_beam_alignment_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "beam_slab_alignment", inputs, p)
    return p | {"plan_token": token, "preview_only": True,
                "note": ("Computed from a read of the model; nothing changed (ModifyBeams has no dryRun). Only the beams in "
                         "plan are written. Beams in needs_decision are not: show the candidates, and preview again with "
                         "the slab the user picks in target_slabs. Show every warning, those in unchanged_warnings too. "
                         "Check slab_filter with the user. Check one calibration beam in Archicad before the batch.") + SINGLE_USE_NOTE}


def apply_beam_slab_alignment_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "beam_slab_alignment") as run:
        p = build_beam_alignment_plan(gw, port, *run.inputs)
        run.consume(p, writes=len(p["plan"]))
        failed, wrote = [], []
        for part in ac.chunks(p["plan"], BEAM_BATCH):
            run.sending(len(part))
            res = gw.tapir(port, "ModifyBeams", {"beamsWithDetails": [
                {"elementId": {"guid": r["guid"]}, "level": r["new_level_m"]} for r in part]})
            for r, x in zip(part, _results(res, len(part), "ModifyBeams")):
                run.answered(r["guid"] if x.get("success") else None)
                wrote.append(outcome(x, x.get("success")))
                if not x.get("success"):
                    failed.append({"beam": r["beam"], "error": ac.error_text(x)})
        ids = [r["guid"] for r in p["plan"]]
        mismatched = []
        for r, row in zip(p["plan"], ac.details_of(gw, port, ids, ["details"])):
            got = (row.get("details") or {}).get("level")
            if not isinstance(got, (int, float)) or abs(got - r["new_level_m"]) > 1e-4:
                mismatched.append({"beam": r["beam"], "expected": r["new_level_m"], "read_back": got})
        return with_preview_result({
            "story": p["story"], "attempted": len(ids), "write_failed": failed, "read_back_mismatch": mismatched,
            "skipped": p["skipped"], "needs_decision": p["needs_decision"],
            "success": not failed and not mismatched, "note": undo_note(wrote, BEAM_BATCH, "beams")})


# ---------------------------------------------------------------- IFC structural review

def find_ifc_structural_candidates_impl(gw: ArchicadGateway, port: int, ifc_types: list[str] | None = None,
                                        element_types: list[str] | None = None) -> dict:
    want = set(ifc_types or STRUCTURAL_IFC)
    scan = element_types or ["Object", "Morph", "Beam", "Column", "Slab", "Wall"]
    native = {"Beam": "IfcBeam", "Column": "IfcColumn", "Slab": "IfcSlab", "Wall": "IfcWall"}
    by_pair: Counter = Counter()
    candidates, bad = [], 0
    for etype in scan:
        guids = ac.elements_by_type(gw, port, etype)
        for part in ac.chunks(guids):
            res = gw.tapir(port, "GetIFCTypeOfElements", {"elements": [ac.eid(x) for x in part]})
            rows = res.get("elementIFCTypes") or []
            if len(rows) != len(part):
                raise ac.ArchicadDataError("GetIFCTypeOfElements results not aligned with the input.")
            for gid, row in zip(part, rows):
                if not isinstance(row, dict) or "error" in row:
                    bad += 1
                    continue
                ifc = row.get("ifcType") or ""
                if ifc not in want:
                    continue
                by_pair[(etype, ifc)] += 1
                if native.get(etype) != ifc:
                    candidates.append({"guid": gid, "element_type": etype, "ifc_type": ifc})
    return {"by_element_and_ifc_type": [{"element_type": e, "ifc_type": i, "count": n}
                                        for (e, i), n in sorted(by_pair.items())],
            "non_native_candidates": candidates[:500], "candidate_count": len(candidates), "unreadable": bad,
            "note": "Candidates are elements exported as a structural IFC type that are not the matching native "
                    "Archicad tool (e.g. an Object exported as IfcBeam). Rebuilding them as native elements is a "
                    "separate, user-confirmed step."}


# ---------------------------------------------------------------- grids

def get_grids_impl(gw: ArchicadGateway, port: int) -> dict:
    ac.require_model_window(gw, port)
    rows = gw.tapir(port, "GetGridElements", {"includeParameters": False}).get("gridElements") or []
    out = []
    for r in rows:
        pos, ang, ln = r.get("pos") or {}, float(r.get("angle") or 0.0), float(r.get("length") or 0.0)
        out.append({"guid": ac.guid_of(r), "story_index": r.get("floorIndex"), "start": pos,
                    "end": {"x": round(pos.get("x", 0) + ln * math.cos(ang), 6),
                            "y": round(pos.get("y", 0) + ln * math.sin(ang), 6)},
                    "angle_deg": round(math.degrees(ang), 6), "length_m": ln, "library_part": r.get("libraryPartName")})
    return {"grid_elements": out, "count": len(out),
            "note": "Grid elements placed with the Grid Tool. Labels are GDL parameters and are not read here."}


GRID_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"  # no I or O, which read as 1 and 0


def grid_letter(index: int) -> str:
    """Default letter of the index-th grid line (0 = A): after Z come AA, AB ..., still without I and O."""
    name, n = "", index + 1
    while n:
        n, r = divmod(n - 1, len(GRID_LETTERS))
        name = GRID_LETTERS[r] + name
    return name


def build_grid_plan(x_spacings_m: list[float], y_spacings_m: list[float], origin_x_m: float = 0.0,
                    origin_y_m: float = 0.0, extension_m: float = 2.0, x_labels: list[str] | None = None,
                    y_labels: list[str] | None = None, story_index: int | None = None,
                    label_parameter: str | None = None) -> dict:
    if any(s <= 0 for s in x_spacings_m + y_spacings_m):
        raise PreviewInputError("Spacings must be positive.")
    xs = [origin_x_m]
    for s in x_spacings_m:
        xs.append(xs[-1] + s)
    ys = [origin_y_m]
    for s in y_spacings_m:
        ys.append(ys[-1] + s)
    xl = x_labels or [str(i + 1) for i in range(len(xs))]
    yl = y_labels or [grid_letter(i) for i in range(len(ys))]
    if len(xl) != len(xs) or len(yl) != len(ys):
        raise PreviewInputError(f"Need {len(xs)} x labels and {len(ys)} y labels.")
    y0, y1, x0, x1 = ys[0] - extension_m, ys[-1] + extension_m, xs[0] - extension_m, xs[-1] + extension_m
    plan = [{"label": lab, "start": {"x": x, "y": y0}, "end": {"x": x, "y": y1}} for lab, x in zip(xl, xs)]
    plan += [{"label": lab, "start": {"x": x0, "y": y}, "end": {"x": x1, "y": y}} for lab, y in zip(yl, ys)]
    token = plan_token("grids", story_index, label_parameter, plan)
    return {"story_index": story_index, "label_parameter": label_parameter, "plan": plan, "x_positions_m": xs,
            "y_positions_m": ys, "plan_token": token}


def _story_question(gw, port) -> dict:
    """The stories to choose from when the user named none. Nothing is chosen here, not even the shown story."""
    answer = {"needs_choice": ["story"], "plan": [], "plan_token": None, "preview_only": True}
    wait = "Nothing is planned and there is no plan_token. "
    try:
        settings = ac.story_settings(gw, port)
        rows, skips_zero = list(settings.get("stories") or []), settings.get("skipNullFloor")
        if not rows or not all(isinstance(s, dict) and isinstance(s.get("index"), int) for s in rows):
            raise ac.ArchicadDataError("Archicad's answer has no usable story list.")
    except Exception as e:
        return answer | {"stories": None, "note": wait + f"The stories could not be read ({type(e).__name__}: {e}). "
                         "Tell the user, ask which story the grid goes on, and do not guess."}
    shown = settings.get("actStory")
    stories = [{"index": s["index"],
                "shown_number": s["index"] if s["index"] < 0 else
                s["index"] + skips_zero if isinstance(skips_zero, bool) else None,
                "name": s.get("name"), "level_m": s.get("level"), "shown_now": s["index"] == shown}
               for s in sorted(rows, key=lambda s: s["index"])]
    unknown = "" if any(s["shown_now"] for s in stories) else " Archicad did not say which story it shows."
    return answer | {"stories": stories, "note": wait + (
        "Ask the user which story the grid goes on, every time; do not choose, also not the shown one (shown_now). "
        "List the stories by name and level, mark the shown one, and preview again with story.") + unknown}


def _existing_lines(gw, port, story_index: int) -> tuple[list[duplicates.Shape], int, int]:
    """The grid lines of one story, how many could not be read, and the number of grid elements in the project.
    According to its source code, Tapir lists those on hidden layers too."""
    ac.require_model_window(gw, port)
    rows = duplicates.reply_rows(gw, port, "GetGridElements", {"includeParameters": False}, "gridElements")
    lines, unreadable = [], 0
    for r in rows:
        guid, story, pos = duplicates.guid_in(r), r.get("floorIndex"), r.get("pos")
        if guid and duplicates.finite(story) and story == int(story) and story != story_index:
            continue
        x, y = (pos.get("x"), pos.get("y")) if isinstance(pos, dict) else (None, None)
        angle, length = r.get("angle"), r.get("length")
        if not guid or story != story_index or not duplicates.finite(story, x, y, angle, length) or length <= 0:
            unreadable += 1
            continue
        lines.append(duplicates.Shape(((x, y), (x + length * math.cos(angle), y + length * math.sin(angle))), (), guid))
    return lines, unreadable, len(rows)


def _grid_preview_plan(gw, port, x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m,
                       x_labels, y_labels, story, label_parameter, approved_duplicates):
    """The grid lines, the story they go to and what is already there, which is what the model decides here."""
    st = resolve_story(gw, port, story)
    index = int(st["index"])
    p = build_grid_plan(x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m, x_labels,
                        y_labels, index, label_parameter)
    lines, unreadable, total = _existing_lines(gw, port, index)
    rows = [duplicates.Shape(tuple((r[k]["x"], r[k]["y"]) for k in ("start", "end"))) for r in p["plan"]]
    found = duplicates.compare(rows, lines, SAME_GRID_M, approved_duplicates, ("grids", index))
    return p | {"story_name": st.get("name"), "plan": [p["plan"][i] for i in found["build"]],
                "_rows": p["plan"], "_found": found, "_unreadable": unreadable, "_total": total}


def preview_create_grids_impl(gw, port, x_spacings_m, y_spacings_m, origin_x_m=0.0, origin_y_m=0.0,
                              extension_m=2.0, x_labels=None, y_labels=None, story=None,
                              label_parameter=None, approved_duplicates=None) -> dict:
    project = project_identity(gw, port)
    if story is None:
        return _story_question(gw, port)
    inputs = (x_spacings_m, y_spacings_m, origin_x_m, origin_y_m, extension_m, x_labels, y_labels, story,
              label_parameter, approved_duplicates)
    p = _grid_preview_plan(gw, port, *inputs)
    checked, first, note = duplicates.listing(gw, port, p["_found"], p["_rows"], "Object", p["_unreadable"])
    token = issue_preview(gw, port, project, "create_grids", inputs, p) if p["plan"] else None
    return {k: v for k, v in p.items() if not k.startswith("_")} | checked | {
        "plan_token": token, "existing_grid_elements": p["_total"], "preview_only": True,
        "note": first + ("Nothing changed. Vertical lines run along Y (labelled by x_labels), horizontal ones along X. "
                 "Labels are written only if label_parameter names the marker's GDL text parameter; otherwise "
                 "set them in Archicad.") + note + (SINGLE_USE_NOTE if token else "")}


def apply_create_grids_impl(gw, port, plan_token_: str) -> dict:
    with apply_preview(gw, port, plan_token_, "create_grids") as run:
        p, before = _grid_preview_plan(gw, port, *run.inputs), run.previewed()
        duplicates.changed([before[k] for k in ("_found", "_unreadable")], [p[k] for k in ("_found", "_unreadable")])
        p["_total"] = before["_total"]  # grid lines elsewhere do not matter
        idx, label_parameter = p["story_index"], p["label_parameter"]
        data = []
        for r in p["plan"]:
            it = {"begCoordinate": r["start"], "endCoordinate": r["end"], "floorIndex": idx}
            if label_parameter:
                it["parameters"] = [{"name": label_parameter, "value": r["label"]}]
            data.append(it)
        run.consume(p, writes=len(data))
        ac.show_story(gw, port, idx)
        run.sending(len(data))
        out = gw.tapir(port, "CreateGridElements", {"gridElements": data}).get("elements") or []
        if len(out) != len(data):
            raise ac.ArchicadDataError("CreateGridElements results not aligned with the input; check the model.")
        created, failed, wrote = [], [], []
        for r, x in zip(p["plan"], out):
            gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
            run.answered(gid)
            wrote.append(outcome(x, gid))
            (created.append((r, gid)) if gid else failed.append({"label": r["label"], "error": ac.error_text(x)}))
        ac.require_model_window(gw, port)
        # only the new lines matter here; another one that cannot be read must not stop the check
        now = {guid.lower(): r.get("pos") for r in duplicates.reply_rows(
            gw, port, "GetGridElements", {"includeParameters": False}, "gridElements") if (guid := duplicates.guid_in(r))}
        mismatched = []
        for r, gid in created:
            got = now.get(gid.lower())
            if not isinstance(got, dict) or not duplicates.finite(got.get("x"), got.get("y")) or any(
                    abs(got[k] - r["start"][k]) > 1e-4 for k in "xy"):
                mismatched.append({"label": r["label"], "guid": gid, "read_back": got})
        return with_preview_result({
            "attempted": len(data), "created": [{"label": r["label"], "guid": gid} for r, gid in created],
            "write_failed": failed, "read_back_mismatch": mismatched,
            "success": not failed and not mismatched,
            "note": undo_note(wrote, max(len(data), 1), "grid lines")})


# ---------------------------------------------------------------- registration

def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_beam_slab_alignment(port: int, story: str, alignment: str | None = None,
                                    structural_layers: list[str] | None = None, load_bearing_only: bool = False,
                                    target_slabs: dict[str, str] | None = None, max_gap_m: float = 1.0,
                                    search_distance_m: float = 3.0, beam_guids: list[str] | None = None) -> dict:
        """Preview moving straight, level beams of one story up or down to the structural slabs. Nothing changes.
        alignment: slab_top = the slabs are drawn up to the sides of the beam and the tops are flush; slab_bottom = the
        slab passes over the beam, whose top meets the underside. The user chooses it, and how structural slabs are
        recognised: structural_layers (whole layer names), load_bearing_only (Structural Function), or both. Without
        these choices the answer is needs_choice, without a plan_token; never choose for the user.
        plan: old and new level, shift, target slab and basis per beam. slab_filter: slabs matched, excluded, unreadable.
        needs_decision: beams whose structural slabs have different heights or lie on too few sample points; preview
        again with target_slabs {beam GUID: slab GUID} for the slab the user picks. Any of these rows can carry a
        warning, and beams that are already aligned have theirs in unchanged_warnings: show them all.
        max_gap_m: largest shift. search_distance_m: how far slab_bottom looks for slabs."""
        return preview_beam_slab_alignment_impl(gateway_provider(), port, story, alignment, structural_layers,
                                                load_bearing_only, target_slabs, max_gap_m, search_distance_m, beam_guids)

    def apply_beam_slab_alignment(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_beam_slab_alignment using its single-use plan_token and the same port.
        Call only after the user confirmed that preview (ideally after a one-beam trial). Checks every result and
        reads the levels back."""
        return apply_beam_slab_alignment_impl(gateway_provider(), port, plan_token)

    def find_ifc_structural_candidates(port: int, ifc_types: list[str] | None = None,
                                       element_types: list[str] | None = None) -> dict:
        """Counts elements by Archicad tool and IFC type for structural IFC types, and lists elements exported as a
        structural type that are not the matching native tool (e.g. Objects as IfcBeam). Read-only."""
        return find_ifc_structural_candidates_impl(gateway_provider(), port, ifc_types, element_types)

    def get_grids(port: int) -> dict:
        """Grid elements placed with the Grid Tool: start, end, angle, length, story. Read-only."""
        return get_grids_impl(gateway_provider(), port)

    def preview_create_grids(port: int, x_spacings_m: list[float], y_spacings_m: list[float], origin_x_m: float = 0.0,
                             origin_y_m: float = 0.0, extension_m: float = 2.0, x_labels: list[str] | None = None,
                             y_labels: list[str] | None = None, story: str | None = None,
                             label_parameter: str | None = None,
                             approved_duplicates: list[str] | None = None) -> dict:
        """Preview an orthogonal grid from bay spacings (metres) and an origin: one vertical line per x position and
        one horizontal line per y position, extended by extension_m. Default labels: 1, 2, 3 ... for vertical lines
        from left to right; A, B, C ... for horizontal lines from bottom to top, without I and O (after Z: AA, AB).
        x_labels / y_labels are used exactly as given. Each plan line shows its label. Nothing changes.
        story: name or index, named by the user; never choose it, not even the shown one. Without it the answer is
        needs_choice with the stories (the shown one marked) and no plan_token: ask the user. Lines where the story already has the same line are listed in
        duplicates and not created. approved_duplicates: approval_id of each duplicate the user, after seeing that list,
        asked to create anyway; never fill it in for the user."""
        return preview_create_grids_impl(gateway_provider(), port, x_spacings_m, y_spacings_m, origin_x_m,
                                         origin_y_m, extension_m, x_labels, y_labels, story, label_parameter,
                                         approved_duplicates)

    def apply_create_grids(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_create_grids using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Reads the grid elements back. Refuses if other lines are at the planned
        places by then."""
        return apply_create_grids_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (preview_beam_slab_alignment, "Preview Beam Slab Alignment"),
        (apply_beam_slab_alignment, "Apply Beam Slab Alignment"),
        (find_ifc_structural_candidates, "Find IFC Structural Candidates"),
        (get_grids, "Get Grids"),
        (preview_create_grids, "Preview Create Grids"),
        (apply_create_grids, "Apply Create Grids"),
    ])
