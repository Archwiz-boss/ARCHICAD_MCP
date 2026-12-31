"""Clear dimensions of rooms. Method: domain/room-clear-dimension-archicad.md.

From the middle of a Zone a ray goes out to both sides in each of its two directions, and the first wall or column face
it meets on either side is dimensioned (upstream: CreateDimensionByRay). CreateAssociativeDimensions has no dryRun, so
the preview is computed from a read of the model and bound to a plan_token; apply recomputes it, refuses if it changed
and reads every value back.

Not confirmed in Archicad: which side of a wall FACE_INDEX stands for, whether a dimension attaches to the corner of a
column, and whether the dimensions follow a moved wall."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from threading import Lock
from typing import Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad import geometry as geo
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.dxf import SHOWN_ROWS
from archicad_study_mcp.tools.egress import _body_centres
from archicad_study_mcp.tools.layers import _layers, _with_official_names
from archicad_study_mcp.tools.sheets import DIMENSION_TOL, WRITE_BATCH, _guid_text, _pt, _shown, _unit
from archicad_study_mcp.tools.stories import resolve_story
from archicad_study_mcp.tools.takeoff import _on_story, _relations
from archicad_study_mcp.tools.undo import outcome, undo_note, undo_steps
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, PreviewInputError, apply_preview, issue_preview, project_identity, with_preview_result,
)
from archicad_study_mcp.tools.zones import polygon_centroid

FACES = ("finish", "structure")
# One apply at a time per port, so that the second one sees what the first one wrote.
_apply_locks: dict[int, Lock] = defaultdict(Lock)
# API_Base inIndex of the two faces of a wall. Tapir's own checks use 10 and 20, without saying which side is which.
FACE_INDEX = {"outside": 10, "inside": 20}
LINE_OFFSET_M = 0.5  # upstream: the dimension line lies 500 mm beside the ray
EDGE_TOLERANCE_M = 0.1  # set here, not an upstream value: a face farther than this beyond the Zone is another room's
CONTACT_M = 0.01  # own value: up to this gap two outlines touch (Zone edge and wall, finish wall and wall behind it)
THIN_WALL_M = 0.05  # own value: a wall up to this thickness is named when it is taken for the structure
COLUMN_NOTCH_M = 0.01  # a corner of the Zone this close to a column comes from the column, not from the room's shape
SAME_M = 0.001  # differences up to 1 mm between a Zone, a 3D box and the elements are not mentioned
SAME_READING_M = 1e-6  # two readings of an unchanged model may differ by this much
MEASURED = re.compile(r"\d+(\.\d+)?(?= mm? )")  # a length in a reason or remark
PARALLEL = 1e-6  # sine of the angle between two faces that still count as parallel
SQUARE = math.sin(math.radians(1))  # a Zone edge may be drawn this far off the wall; the dimension follows the wall
Edge = tuple[float, float, float, float, str]  # x1, y1, x2, y2 and what it is: "10", "20", "column" or "end"


# ---------------------------------------------------------------- geometry

def _strip(b: dict, e: dict, left: float, right: float, tags=("end", "end")) -> list[Edge]:
    """Outline of a straight wall between two distances from its reference line, positive on the left."""
    ux, uy, _ = _unit(b, e)

    def at(p, off):
        return float(p["x"]) - uy * off, float(p["y"]) + ux * off

    bl, el, br, er = at(b, left), at(e, left), at(b, right), at(e, right)
    return [(*bl, *el, tags[0]), (*br, *er, tags[1]), (*bl, *br, "end"), (*el, *er, "end")]


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Corners of the convex hull, counter-clockwise, without points on its sides."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return []

    def half(seq):
        out: list[tuple[float, float]] = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 1e-9:
                out.pop()
            out.append(p)
        return out[:-1]

    return half(pts) + half(pts[::-1])


def _ring(corners: list[tuple[float, float]], tag: str) -> list[Edge]:
    return [(*p, *q, tag) for p, q in zip(corners, corners[1:] + corners[:1])]


def _crossings(o: tuple, u: tuple, edges: list) -> list[tuple[float, tuple]]:
    """(distance, edge) for every edge a ray from o along the unit vector u crosses, nearest first."""
    out = []
    for edge in edges:
        x1, y1, x2, y2 = edge[:4]
        s1 = u[0] * (y1 - o[1]) - u[1] * (x1 - o[0])
        s2 = u[0] * (y2 - o[1]) - u[1] * (x2 - o[0])
        if (s1 > 0) == (s2 > 0):
            continue
        k = s1 / (s1 - s2)
        t = (x1 + k * (x2 - x1) - o[0]) * u[0] + (y1 + k * (y2 - y1) - o[1]) * u[1]
        if t >= 0:
            out.append((t, edge))
    return sorted(out, key=lambda c: c[0])


def _inside(o: tuple, body: dict) -> bool:
    return any(geo.inside_region(*o, [e[:4] for e in edges]) for edges in body["regions"])


def _side_vector(edge: tuple) -> tuple[float, float]:
    ln = math.hypot(edge[2] - edge[0], edge[3] - edge[1])
    return (edge[2] - edge[0]) / ln, (edge[3] - edge[1]) / ln


# ---------------------------------------------------------------- walls and columns

def _wall_body(d: dict, centre: float | None) -> tuple[list[list[Edge]], str | None]:
    """The outlines of a wall in plan, and why its faces cannot be dimensioned. Where the side of the body is not known
    the outline covers both sides: the wall is then found, but never dimensioned on a guess."""
    b, e = d.get("begCoordinate"), d.get("endCoordinate")
    t = max(ac.plain_number(d.get("begThickness")) or 0.0, ac.plain_number(d.get("endThickness")) or 0.0)
    if d.get("polygonOutline"):
        return [[(*x, "end") for x in geo._flat_edges(d["polygonOutline"], d.get("polygonArcs"))]], "polygonal wall"
    if not b or not e or not _unit(b, e) or t <= 0:
        return [], "wall geometry not readable"
    if angle := d.get("arcAngle") or 0.0:
        # which side a curved wall bends to is not documented, so both are kept clear
        chords = [c for sign in (1, -1) for c in geo._flat_edges(
            [b, e], [{"begIndex": 0, "endIndex": 1, "arcAngle": sign * angle}])[:-1]]
        return [_strip(_pt(*c[:2]), _pt(*c[2:]), t, -t) for c in chords if _unit(_pt(*c[:2]), _pt(*c[2:]))], "curved wall"
    if d.get("geometryType", "Straight") != "Straight":
        return [_strip(b, e, t, -t)], "wall with two thicknesses"
    if d.get("profileType", "Normal") != "Normal":
        return [_strip(b, e, t, -t)], "slanted wall"
    if centre is None:
        return [_strip(b, e, t, -t)], "the side of its reference line on which the wall lies is not known"
    regions = [_strip(b, e, centre + t / 2, centre - t / 2)]
    if d.get("structureType", "Basic") != "Basic":
        return regions, "composite or complex profile wall, where a dimension shows the core, not the surface"
    where = str(d.get("referenceLineLocation") or "").removeprefix("Core")
    if d.get("offset") or where not in ("Outside", "Center", "Inside") or \
            abs(abs(centre) - (0.0 if where == "Center" else t / 2)) > 1e-9:
        return regions, "the reference line is not on a face or in the middle of the wall"
    # The reference line lies on the outside or on the inside face, so the body is on its other side. In the middle, the
    # outside is on the left, or on the right of a flipped wall.
    outside_left = {"Outside": centre < 0, "Inside": centre > 0, "Center": not d.get("flipped")}[where]
    tags = [str(FACE_INDEX["outside" if left == outside_left else "inside"]) for left in (True, False)]
    return [_strip(b, e, centre + t / 2, centre - t / 2, tags)], None


def _column_body(d: dict, box: dict | None, snaps: list[dict]) -> tuple[list[list[Edge]], str | None]:
    """The outline of a column in plan from its snap points, the points a dimension can attach to. It has to fill the
    3D box, or the snap points are not on the surface."""
    corners = _hull([(float(s["coordinate"]["x"]), float(s["coordinate"]["y"])) for s in snaps])
    if box:
        x0, x1, y0, y1 = (float(box[k]) for k in ("xMin", "xMax", "yMin", "yMax"))
    else:
        o, r = d.get("origin") or {}, max(d.get("width") or 0.0, d.get("depth") or 0.0)
        if not o or r <= 0:
            return [], "column geometry not readable"
        x0, x1, y0, y1 = o["x"] - r, o["x"] + r, o["y"] - r, o["y"] + r
    around = [_ring([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "end")]
    if d.get("circleBased"):
        return around, "round column"
    if d.get("isSlanted"):
        return around, "slanted column"
    if (d.get("veneer") or {}).get("thickness"):
        return around, "column with a veneer"
    if not box or len(corners) != 4:
        return around, "the four corners of the column could not be read"
    xs, ys = zip(*corners)
    if max(abs(min(xs) - x0), abs(max(xs) - x1), abs(min(ys) - y0), abs(max(ys) - y1)) > SAME_M:
        return around, "the corners of the column do not match its 3D box"
    return [_ring(corners, "column")], None


def _aligned(gw, port, command: str, key: str, guids: list[str]) -> list[dict]:
    out: list[dict] = []
    for part in ac.chunks(guids):
        rows = gw.tapir(port, command, {"elements": [ac.eid(g) for g in part]}).get(key) or []
        if len(rows) != len(part):
            raise ac.ArchicadDataError(f"{command} returned a list not aligned with the input.")
        out.extend(rows)
    return out


def _bodies(gw, port, idx: int, levels: dict[int, float], layers: dict, finish: set | None) -> tuple[list[dict], dict]:
    """Every visible wall and column, on any story: upstream, too, only finds what the view shows."""
    out, left_out = [], Counter()
    for kind in ("Wall", "Column"):
        visible = ac.elements_by_type(gw, port, kind, ["IsVisibleByLayer"])
        left_out["hidden"] += len(ac.elements_by_type(gw, port, kind)) - len(visible)
        found = []
        for g, row in zip(visible, ac.details_of(gw, port, visible, ["id", "floorIndex", "layerIndex", "details",
                                                                     "hotlinkId"])):
            if "error" in row or row.get("floorIndex") is None:
                left_out["unreadable"] += 1
                continue
            found.append({"guid": g, "details": row.get("details") or {}, "row": row})
        if kind == "Wall":
            shapes = [_wall_body(f["details"], c) for f, c in zip(found, _body_centres(gw, port, found))]
        else:
            ids = [f["guid"] for f in found]
            boxes = _aligned(gw, port, "Get3DBoundingBoxes", "boundingBoxes3D", ids) if ids else []
            snaps = _aligned(gw, port, "GetSnapPointsOfElements", "snapPointsOfElements", ids) if ids else []
            for f, s in zip(found, snaps):
                f["snaps"] = s.get("snapPoints") or []
            shapes = [_column_body(f["details"], b.get("boundingBox3D"), f["snaps"]) for f, b in zip(found, boxes)]
        for f, (regions, why) in zip(found, shapes):
            d, row = f["details"], f["row"]
            floor, layer = int(row["floorIndex"]), row.get("layerIndex")
            if not regions:
                left_out["unreadable"] += 1
                continue
            if row.get("hotlinkId"):
                why = "hotlinked"
            elif floor != idx:
                why = f"its home story is another one (index {floor})"
            bottom = levels.get(floor, 0.0) + (ac.plain_number(d.get("bottomOffset")) or 0.0)
            out.append({"guid": f["guid"], "type": kind, "id": row.get("id") or f["guid"], "home": floor == idx,
                        "layer": layers.get(layer), "thickness_m": d.get("begThickness") if kind == "Wall" else None,
                        "finish": None if finish is None else kind == "Wall" and layer in finish,
                        "regions": regions, "why": why, "snaps": f.get("snaps") or [],
                        "bottom": bottom, "top": bottom + (ac.plain_number(d.get("height")) or 0.0)})
    return out, dict(left_out)


# ---------------------------------------------------------------- rooms

def _concave(outline: list[tuple[float, float]], columns: list[dict]) -> bool:
    """Whether the room itself has an inner corner. Corners cut out by a column do not count: a ray stops there."""
    pts = [p for p, q in zip(outline, outline[1:] + outline[:1]) if math.dist(p, q) > SAME_M]
    turns = []
    for a, p, b in zip(pts[-1:] + pts[:-1], pts, pts[1:] + pts[:1]):
        cross = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
        turns.append((cross / (math.dist(a, p) * math.dist(p, b)), p))
    ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) > 0
    inner = [p for s, p in turns if (s if ccw else -s) < -1e-6]
    return any(not any(geo.distance_to_ring(*p, [_pt(*e[:2]) for e in c["regions"][0]]) <= COLUMN_NOTCH_M
                       for c in columns) for p in inner)


def _directions(outline: list[tuple[float, float]], arcs) -> list[tuple[float, float]]:
    """The direction of the room's longest straight edge and the one across it, the one nearer to X first."""
    curved = {frozenset((a["begIndex"], a["endIndex"])) for a in arcs}
    edges = [(math.dist(p, q), p, q) for i, (p, q) in enumerate(zip(outline, outline[1:] + outline[:1]))
             if frozenset((i, (i + 1) % len(outline))) not in curved and math.dist(p, q) > SAME_M]
    ln, p, q = max(edges, key=lambda e: round(e[0], 6), default=(1.0, (0.0, 0.0), (1.0, 0.0)))
    u = ((q[0] - p[0]) / ln, (q[1] - p[1]) / ln)
    pair = [u, (-u[1], u[0])]
    return sorted((v if (v[0], v[1]) > (1e-9, 0) or abs(v[0]) <= 1e-9 < v[1] else (-v[0], -v[1]) for v in pair),
                  key=lambda v: -abs(v[0]))


def _direction_name(u: tuple[float, float]) -> str:
    deg = math.degrees(math.atan2(u[1], u[0])) % 180
    return "X" if min(deg, 180 - deg) < 0.01 else "Y" if abs(deg - 90) < 0.01 else f"{deg:.2f} degrees from X"


def _first_face(o, u, bodies, zone_edges, structure: bool, related: set | None
                ) -> tuple[dict | None, tuple | None, str | None, float, str | None]:
    """The first body on a ray: (body, edge, why it cannot be used, distance of the Zone edge, finish wall in front).

    A body counts only when it is shown to belong to this room. Where Archicad lists the walls that border the Zone
    (related), a wall has to be on that list, even when it stands inside the Zone: it could reach in from the next room.
    A column, and any wall of a Zone without such a list, has to stand inside the Zone or touch its edge. Behind a finish wall it has to touch that wall."""
    edge_at = _crossings(o, u, zone_edges)[0][0]
    hits = []
    for body in bodies:
        crossed = [c for edges in body["regions"] for c in _crossings(o, u, edges)]
        if not crossed:
            continue
        near = min(crossed, key=lambda c: c[0])
        hits.append((round(near[0], 6), body["why"] is not None, body["guid"], body, near[1],
                     max(c[0] for c in crossed)))
    front, back = None, 0.0  # the last finish wall passed, and how far it reaches
    for t, _, _, body, edge, far in sorted(hits, key=lambda h: h[:3]):
        if t > max(edge_at, back) + EDGE_TOLERANCE_M:
            break
        name = f"{body['type']} {body['id']}"
        if front:
            if t > back + CONTACT_M:
                return body, None, (f"{name}, {(t - back) * 1000:.0f} mm behind Wall {front['id']}: there is a gap behind "
                                    "the finish wall, so what is behind it is not known"), edge_at, front["id"]
        elif not (body["guid"].lower() in related if related is not None and body["type"] == "Wall"
                  else t <= edge_at + CONTACT_M):
            if t < edge_at - SAME_M:
                return body, None, (f"{name}: stands in the room, but Archicad does not list it as a boundary of this "
                                    "Zone"), edge_at, None
            return body, None, (f"{name}, {(t - edge_at) * 1000:.0f} mm outside the Zone: not shown to be a boundary of "
                                "this room (open side, or a wall of another room)"), edge_at, None
        if structure and body["finish"]:
            front, back = body, max(back, far)
            continue
        found = front["id"] if front else None
        if body["why"]:
            return body, None, f"{name}: {body['why']}", edge_at, found
        if edge[4] == "end":
            return body, None, f"{name}: the end of the wall, not a face", edge_at, found
        side = _side_vector(edge)
        if abs(side[0] * u[0] + side[1] * u[1]) > SQUARE:
            return body, None, f"{name}: the face is oblique to this direction", edge_at, found
        return body, edge, None, edge_at, found
    if front:
        return None, None, f"Wall {front['id']}: no wall or column behind this finish wall", edge_at, front["id"]
    return None, None, ("no wall or column at the edge of the Zone (open side, or a curtain wall or another kind of "
                        "element)"), edge_at, None


def _measure(o, u, bodies, zone_edges, structure: bool, related: set | None) -> tuple[dict | None, str | None]:
    """One dimension through o along u, or why there is none."""
    (a, ea, why_a, za, fa), (b, eb, why_b, zb, fb) = (_first_face(o, v, bodies, zone_edges, structure, related)
                                                     for v in ((-u[0], -u[1]), u))
    if why_a or why_b:
        return None, "; ".join(dict.fromkeys(w for w in (why_a, why_b) if w))
    sa, sb = _side_vector(ea), _side_vector(eb)
    if abs(sa[0] * sb[1] - sa[1] * sb[0]) > PARALLEL:
        return None, f"{a['type']} {a['id']} and {b['type']} {b['id']}: the two faces are not parallel"
    n = (sa[1], -sa[0]) if sa[1] * u[0] - sa[0] * u[1] > 0 else (-sa[1], sa[0])
    n = tuple(0.0 if abs(k) < 1e-12 else k for k in n)
    at = [edge[0] * n[0] + edge[1] * n[1] for edge in (ea, eb)]
    if at[1] - at[0] <= SAME_M:
        return None, "the two faces are less than 1 mm apart"
    beside = (o[0] + n[1] * LINE_OFFSET_M, o[1] - n[0] * LINE_OFFSET_M)
    clear = geo.inside_region(*beside, zone_edges) and not any(_inside(beside, body) for body in bodies)
    ref = beside if clear else o
    ends, points = [], []
    for body, edge in ((a, ea), (b, eb)):
        if edge[4] == "column":
            corner = min((edge[:2], edge[2:4]), key=lambda c: (round(math.dist(c, ref), 6), c))
            snap = min(body["snaps"], key=lambda s: math.dist(corner, (s["coordinate"]["x"], s["coordinate"]["y"])))
            points.append({"elementId": {"guid": body["guid"]}, "line": False, "inIndex": int(snap["inIndex"])})
        else:
            points.append({"elementId": {"guid": body["guid"]}, "line": True, "inIndex": int(edge[4])})
        ends.append({k: body[k] for k in ("type", "id", "guid", "layer", "thickness_m", "finish")})
    return {"clear_m": round(at[1] - at[0], 6), "zone_m": round(za + zb, 6), "from": ends[0], "to": ends[1],
            "reference_point": _pt(*ref), "direction": {"x": n[0], "y": n[1]}, "witness_points": points,
            "faces_at": at, "_edges": (ea, eb), "_ends": ((a, fa), (b, fb))}, None


NO_FINISH = "no finish wall at this end"
NOT_CONFIRMED = ("which face of a wall the dimension takes", "dimensions to columns",
                 "whether the dimensions follow a moved wall", "openings in the walls at the ends")


def _remarks(row: dict, zone: dict, face: str, layers_given: bool) -> list[str]:
    out = []
    for end, (body, front) in zip((row["from"], row["to"]), row["_ends"]):
        name = f"{end['type']} {end['id']}"
        if face == "finish" and layers_given and end["finish"] is False:
            out.append(f"{NO_FINISH}: the dimension goes to {name}")
        if face == "structure" and end["type"] == "Wall":
            thin = (end["thickness_m"] or 0.0) <= THIN_WALL_M
            doubt = [f"it is only {(end['thickness_m'] or 0.0) * 1000:.0f} mm thick"] * thin + [
                f"{NO_FINISH} in front of it"] * (layers_given and not front)
            if doubt:
                out.append(f"check that {name} is the structure: {' and '.join(doubt)}")
        middle = (zone["bottom"] + zone["top"]) / 2
        if body["top"] <= middle or body["bottom"] >= middle:
            out.append(f"{name} covers less than half of the height of the Zone")
    if abs(row["clear_m"] - row["zone_m"]) > SAME_M:
        out.append(f"the Zone measures {row['zone_m']:.3f} m here")
    return out


def _match_key(points: list[dict]) -> tuple:
    """What two planned witness points are attached to. A face is told by its index; of a column only the element
    counts, because either corner of a face gives the same dimension."""
    return tuple(sorted(((_guid_text(p["elementId"]), p["inIndex"] if p["line"] else None) for p in points), key=str))


def _bordering(gw, port, zones: list[str]) -> dict[str, set[str]]:
    """The walls Archicad lists as bordering each Zone, in lower case. A Zone without any is left out: there, and where
    the command is refused or missing (Archicad 25), only contact with the edge of the Zone counts."""
    try:
        relations = _relations(gw, port, zones, "zoneRelations")
    except Exception:
        return {}
    walls = {z: {w.lower() for part in (rel or {}).get("wallParts") or [] if (w := ac.guid_of(part))}
             for z, rel in relations.items()}
    return {z: listed for z, listed in walls.items() if listed}


COMPLETE, PARTLY, UNREADABLE = "complete", "partly", "unreadable"
ALREADY = "already dimensioned between the same two faces"
MAYBE_ALREADY = ("an existing dimension agrees in everything that could be read of it, but not everything could be read or it "
                 "is not attached to a wall: it cannot be excluded that this one is already there")
UNKNOWN_DIMENSIONS = ("an existing dimension of this story could not be read at all: it cannot be excluded that this one is "
                      "already there")


def _read_existing(row, gid: str) -> tuple[str, list[dict]]:
    """One existing dimension: COMPLETE, PARTLY or UNREADABLE, and its segments. What a segment does not say is None;
    a value of the wrong kind makes the whole dimension UNREADABLE. Never raises."""
    def pair(item, key):
        """A point or a vector as (x, y), None when it is absent."""
        if item.get(key) is None:
            return None
        xy = tuple(ac.plain_number(item[key][k]) for k in ("x", "y"))
        if None in xy:
            raise ValueError(key)
        return xy

    def end(p):
        guid, line, index = p.get("baseElementId"), p.get("line"), p.get("inIndex")
        if guid is not None and not _guid_text(guid) or line is not None and not isinstance(line, bool) or \
                index is not None and type(index) not in (int, float):
            raise ValueError("witness point")
        return {"guid": _guid_text(guid), "line": line, "index": index, "at": pair(p, "coordinate")}

    try:
        points = row["witnessPoints"]
        if "error" in row or _guid_text(row.get("elementId")) not in (None, gid.lower()) or not isinstance(points, list) \
                or len(points) < 2:
            return UNREADABLE, []
        n = pair(row, "direction")
        if n and not (size := math.hypot(*n)):
            return UNREADABLE, []
        ends, segments = [end(p) for p in points], []
        for a, b, last in zip(ends, ends[1:], points[1:]):
            value = ac.plain_number(last.get("dimensionValue"))
            if value is None and last.get("dimensionValue") is not None:
                return UNREADABLE, []
            segments.append({"ends": (a, b), "value": value, "direction": n and (n[0] / size, n[1] / size)})
    except (AttributeError, KeyError, TypeError, ValueError):
        return UNREADABLE, []
    if all(seg["value"] is None and not any(e["guid"] or e["at"] for e in seg["ends"]) for seg in segments):
        return UNREADABLE, []
    whole = all(None not in (seg["value"], seg["direction"]) and all(
        e["guid"] and e["line"] is not None and (e["index"] is not None or not e["line"]) for e in seg["ends"])
        for seg in segments)
    return COMPLETE if whole else PARTLY, segments


def _existing(gw, port, idx: int) -> tuple[list[dict], dict[str, int]]:
    """The segments of the dimensions of the story, and how many dimensions were read in which way."""
    dims, _, lost = _on_story(gw, port, "Dimension", idx, ["floorIndex"])
    try:
        rows = _aligned(gw, port, "GetDimensionData", "dimensionsData", dims) if dims else []
    except Exception:  # the command failed as a whole: every dimension is unreadable, the preview still lists that
        rows = [None] * len(dims)
    out, states = [], Counter({UNREADABLE: lost})
    for gid, row in zip(dims, rows):
        state, segments = _read_existing(row, gid)
        states[state] += 1
        out += segments
    return out, {k: states[k] for k in (COMPLETE, PARTLY, UNREADABLE)}


def _same_end(have: dict, want: dict, edge: tuple, n: tuple) -> bool | None:
    """Whether an end of an existing dimension is this planned end: True, False, or None when what can be read agrees
    but does not settle it. The place decides only where the attachment does not."""
    if have["guid"] and have["guid"] != _guid_text(want["elementId"]):
        return False
    if have["guid"] and have["line"] is not None:
        if not want["line"] and not have["line"]:
            return True  # either corner of the face of a column gives the same dimension
        if want["line"] and have["line"] and have["index"] is not None:
            return have["index"] == want["inIndex"]
    if have["at"]:
        x, y = have["at"]
        off = abs((x - edge[0]) * n[0] + (y - edge[1]) * n[1])
        along, side = [(p[0] - edge[0]) * -n[1] + (p[1] - edge[1]) * n[0] for p in ((x, y), edge[2:4])], SAME_M
        if off > side or not min(0.0, along[1]) - side <= along[0] <= max(0.0, along[1]) + side:
            return False
    return None


def _duplicate(row: dict, existing: list[dict], unreadable: int) -> str | None:
    """Why a planned dimension is left out because of an existing one: it is there, or that cannot be excluded. One
    thing that is clearly different is enough to keep it."""
    n, wants = (row["direction"]["x"], row["direction"]["y"]), row["witness_points"]
    maybe = False
    for seg in existing:
        value, v = seg["value"], seg["direction"]
        if value is not None and abs(value - row["clear_m"]) > DIMENSION_TOL or \
                v is not None and abs(v[0] * n[1] - v[1] * n[0]) >= 1e-3:
            continue
        for ends in (seg["ends"], seg["ends"][::-1]):
            same = [_same_end(have, want, edge, n) for have, want, edge in zip(ends, wants, row["_edges"])]
            if False in same:
                continue
            if None not in (*same, value, v):
                return ALREADY
            maybe = True
    return MAYBE_ALREADY if maybe else UNKNOWN_DIMENSIONS if unreadable else None


def _finish_layers(gw, port, names: list[str] | None) -> tuple[dict, set | None]:
    """Layer names by index, and the indexes of the finish layers: None when the user named none."""
    layers = {r.get("index"): r.get("name") for r in _with_official_names(gw, port, _layers(gw, port))}
    if names is None:
        return layers, None
    wanted = {n.strip().casefold(): n for n in names}
    found = {i for i, name in layers.items() if (name or "").strip().casefold() in wanted}
    missing = [n for k, n in wanted.items() if k not in {(layers[i] or "").strip().casefold() for i in found}]
    if missing:
        raise PreviewInputError(f"No layer is called {', '.join(map(repr, missing))}. Layers are matched by their whole "
                                "name: look it up with list_layers and ask the user.")
    return layers, found


def build_room_dimension_plan(gw, port, story, face: str | None = None, finish_layers: list[str] | None = None,
                              zone_guids: list[str] | None = None, measure_points: dict | None = None,
                              favorite_name: str | None = None) -> dict:
    if face not in FACES:
        raise PreviewInputError(
            "face is required and has no default. Ask the user which face to dimension: \"finish\" (the first face from "
            "inside the room, such as a plaster or tile wall drawn on its own) or \"structure\" (the wall behind it). "
            "Ask in the same question on which layers those thin finish walls are (finish_layers).")
    if face == "structure" and finish_layers is None:
        raise PreviewInputError(
            "face \"structure\" needs finish_layers. Ask the user on which layers the thin finish walls (plaster, tiles) "
            "are drawn, and give the whole names; if the project has no such walls, give an empty list [].")
    st = resolve_story(gw, port, story)
    idx = int(st["index"])
    levels = {int(s["index"]): float(s.get("level") or 0.0) for s in ac.stories(gw, port)}
    layers, finish = _finish_layers(gw, port, finish_layers)
    zones, rows, unread_zones = _on_story(gw, port, "Zone", idx, ["floorIndex", "details"])
    spelled = {z.lower(): z for z in zones}
    try:
        points_of = {k.lower(): [(float(p["x"]), float(p["y"])) for p in v] for k, v in (measure_points or {}).items()}
    except (KeyError, TypeError, ValueError):
        raise PreviewInputError("measure_points has to be {zone_guid: [{\"x\": ..., \"y\": ...}]} in metres.") from None
    asked = {z.lower() for z in zone_guids or []}
    unknown = sorted((asked | set(points_of)) - set(spelled))
    if unknown:
        raise PreviewInputError(f"Not a Zone of story {st.get('name')!r}: {', '.join(unknown[:10])}.")
    if asked:
        zones = [z for z in zones if z.lower() in asked]
        if outside := sorted(set(points_of) - asked):
            raise PreviewInputError(f"measure_points names a Zone that is not in zone_guids: {', '.join(outside[:10])}.")
    bodies, left_out = _bodies(gw, port, idx, levels, layers, finish)
    existing, dims_read = _existing(gw, port, idx)
    bordering = _bordering(gw, port, zones)
    distance_only = 0
    plan, skipped = [], []
    for z in sorted(zones, key=lambda z: (str((rows[z].get("details") or {}).get("numberStr") or ""), z)):
        d = rows[z].get("details") or {}
        label = " ".join(str(d[k]) for k in ("numberStr", "name") if d.get(k)) or z
        who = {"zone": label, "zone_guid": z}
        outline = [(float(p["x"]), float(p["y"])) for p in d.get("polygonOutline") or []]
        if len(outline) > 1 and math.dist(outline[0], outline[-1]) < 1e-9:
            outline.pop()
        if len(outline) < 3:
            skipped.append(who | {"direction": None, "reason": "the outline of the Zone could not be read"})
            continue
        # an arc that ends at the closing point ends at the first point, which is listed only once here
        arcs = [a | {k: int(a[k]) % len(outline) for k in ("begIndex", "endIndex")} for a in d.get("polygonArcs") or []]
        bottom = levels.get(idx, 0.0) + (ac.plain_number(d.get("bottomOffset")) or 0.0)
        zone = {"bottom": bottom, "top": bottom + (ac.plain_number(d.get("height")) or 0.0)}
        middle = (zone["bottom"] + zone["top"]) / 2
        # an element of another story counts when it stands at mid-height of the room, not when it only touches it
        near = [b for b in bodies if (b["bottom"] < zone["top"] - SAME_M and b["top"] > zone["bottom"] + SAME_M
                                      if b["home"] else b["bottom"] < middle < b["top"])]
        given = points_of.get(z.lower())
        if given:
            origins = given
        elif _concave(outline, [b for b in near if b["type"] == "Column"]):
            skipped.append(who | {"direction": None, "reason": (
                "the room is not convex (L-shaped or similar), so its middle does not stand for the whole room: give "
                "measure_points for it")})
            continue
        else:
            origins = [polygon_centroid([_pt(*p) for p in outline])]
        related = bordering.get(z)
        distance_only += related is None
        zone_edges = geo._flat_edges([_pt(*p) for p in outline], arcs)
        for o in origins:
            at = who | ({"measure_point": _pt(*o)} if given else {})
            if o is None or not geo.inside_region(*o, zone_edges):
                skipped.append(at | {"direction": None, "reason": "the measuring point is not inside the Zone"})
                continue
            if body := next((b for b in near if _inside(o, b)), None):
                skipped.append(at | {"direction": None, "reason":
                                     f"the measuring point is inside {body['type']} {body['id']}"})
                continue
            for u in _directions(outline, arcs):
                name = _direction_name(u)
                row, why = _measure(o, u, near, zone_edges, face == "structure", related)
                if row and (twin := next((r for r in plan if _match_key(r["witness_points"]) ==
                                          _match_key(row["witness_points"])
                                          and abs(r["clear_m"] - row["clear_m"]) <= DIMENSION_TOL), None)):
                    row, why = None, f"the same two faces are already dimensioned in this preview for {twin['zone']}"
                if row and (why_not := _duplicate(row, existing, dims_read[UNREADABLE])):
                    row, why = None, why_not
                if row is None:
                    skipped.append(at | {"direction": name, "reason": why})
                    continue
                remarks = _remarks(row, zone, face, bool(finish_layers))
                del row["_ends"], row["_edges"]
                plan.append(at | {"direction_name": name} | row | {"remarks": remarks})
    done = Counter(r["zone_guid"] for r in plan)
    missing = {s["zone_guid"] for s in skipped}
    no_finish = sum(any(NO_FINISH in t for t in r["remarks"]) for r in plan)
    return {"story": {"index": idx, "name": st.get("name")}, "face": face, "finish_layers": finish_layers,
            "favorite_name": favorite_name, "plan": plan, "skipped": skipped,
            "summary": {"zones": len(zones), "dimensions": len(plan),
                        "zones_complete": sum(z not in missing for z in done),
                        "zones_partly": sum(z in missing for z in done), "zones_without": len(zones) - len(done),
                        "ends_without_finish_wall": no_finish if finish_layers else None,
                        "zone_size_differs": sum(abs(r["clear_m"] - r["zone_m"]) > SAME_M for r in plan),
                        "zones_without_boundary_data": distance_only,
                        "existing_dimensions_partly_read": dims_read[PARTLY]},
            "not_considered": {"hidden_walls_and_columns": left_out.get("hidden", 0),
                               "unreadable_walls_and_columns": left_out.get("unreadable", 0),
                               "unreadable_zones": unread_zones, "unreadable_dimensions": dims_read[UNREADABLE]}}


def _listed(name: str, rows: list[dict]) -> dict:
    return {name: rows[:SHOWN_ROWS], f"{name}_total": len(rows), f"{name}_omitted": max(0, len(rows) - SHOWN_ROWS)}


def preview_room_clear_dimensions_impl(gw, port, story, face=None, finish_layers=None, zone_guids=None,
                                       measure_points=None, favorite_name=None) -> dict:
    project = project_identity(gw, port)
    inputs = (story, face, finish_layers, zone_guids, measure_points, favorite_name)
    p = build_room_dimension_plan(gw, port, *inputs)
    token = issue_preview(gw, port, project, "room_clear_dimensions", inputs, p)
    remarks = [{"zone": r["zone"], "direction": r["direction_name"], "clear_m": r["clear_m"], "remarks": r["remarks"]}
               for r in p["plan"] if r["remarks"]]
    shown = [{k: v for k, v in r.items() if k != "faces_at"} for r in p["plan"]]
    warnings = []
    if p["finish_layers"] is None:
        warnings.append("No finish layer was given: thin finish walls are not told from structural walls, so a room without "
                        "its finish walls is not noticed.")
    if p["summary"]["zones_without_boundary_data"]:
        warnings.append(f"Archicad lists no bordering walls for {p['summary']['zones_without_boundary_data']} Zone(s): there a "
                        f"wall counts when it touches the Zone edge ({CONTACT_M * 1000:.0f} mm).")
    if len(p["plan"]) > SHOWN_ROWS:
        warnings.append(f"Apply writes all {len(p['plan'])} dimensions; plan lists the first {SHOWN_ROWS}.")
    if n := sum(p["not_considered"].values()):
        warnings.append(f"{n} element(s) were hidden or could not be read, see not_considered.")
    return p | _listed("plan", shown) | _listed("skipped", p["skipped"]) | _listed("exceptions", remarks) | {
        "skipped_by_reason": dict(Counter(s["reason"].split(": ", 1)[-1] for s in p["skipped"]).most_common(20)),
        "warnings": warnings, "not_confirmed_live": list(NOT_CONFIRMED), "plan_token": token, "preview_only": True,
        "note": "Nothing changed: tell the user the warnings, exceptions and skipped directions first." + SINGLE_USE_NOTE}


# ---------------------------------------------------------------- apply

def _read_value(row, gid: str, planned: dict) -> tuple[float | None, str | None, bool]:
    """(value, what is wrong or could not be read, whether the dimension is known to be wrong)."""
    if not isinstance(row, dict) or "error" in row:
        return None, f"the dimension could not be read ({ac.error_text(row)})", False
    if _guid_text(row.get("elementId")) != gid.lower():
        return None, "the data returned is not for this dimension", False
    points = row.get("witnessPoints")
    if not isinstance(points, list) or len(points) != 2:
        return None, "the dimension does not have exactly two readable witness points", False
    if any(p.get("content") != "MeasuredValue" for p in points):
        return None, "the dimension shows a typed text, not the measured value", False
    value = ac.plain_number(points[1].get("dimensionValue"))
    if value is None:
        return None, "the measured value is missing", False
    if sorted(str(_guid_text(p.get("baseElementId"))) for p in points) != sorted(
            _guid_text(p["elementId"]) for p in planned["witness_points"]):
        return value, "a witness point is not attached to the planned wall or column", True
    faces = {_guid_text(p["elementId"]): p["inIndex"] for p in planned["witness_points"] if p["line"]}
    if any(p.get("inIndex") is not None and p["inIndex"] != faces.get(_guid_text(p.get("baseElementId")), p["inIndex"])
           for p in points):
        return value, "a witness point is attached to another face number than planned", True
    if abs(value - planned["clear_m"]) > DIMENSION_TOL:
        return value, "another value than previewed", True
    n = planned["direction"]
    at = sorted(p["coordinate"]["x"] * n["x"] + p["coordinate"]["y"] * n["y"] for p in points)
    if any(abs(got - want) > DIMENSION_TOL for got, want in zip(at, planned["faces_at"])):
        return value, "a witness point is on another face than planned", True
    # Right as far as it can be read. It is only checked when that tells the two faces of each wall apart.
    if any(_guid_text(p["baseElementId"]) in faces and (p.get("inIndex") is None or p.get("line") is not True)
           for p in points):
        return value, "the face number of a wall was not returned", False
    if any(e["type"] == "Wall" and (e["thickness_m"] or 0.0) <= DIMENSION_TOL for e in (planned["from"], planned["to"])):
        return value, "a wall is not thicker than the tolerance, so its two faces cannot be told apart", False
    return value, None, False


def _read_values(gw, port, made: list[tuple[dict, str]]) -> list[tuple[float | None, str | None, bool]]:
    """Never raises: the dimensions exist, so what cannot be read is reported as not checked."""
    if not made:
        return []
    try:
        rows = _aligned(gw, port, "GetDimensionData", "dimensionsData", [gid for _, gid in made])
    except Exception as e:
        return [(None, f"GetDimensionData failed ({type(e).__name__}: {e})", False)] * len(made)
    out = []
    for (planned, gid), row in zip(made, rows):
        try:
            out.append(_read_value(row, gid, planned))
        except Exception as e:
            out.append((None, f"the data returned for the dimension could not be used ({type(e).__name__}: {e})", False))
    return out


def _same_plan(a, b, limit: float = SAME_READING_M, text: bool = False) -> bool:
    """Equal, apart from coordinates that differ by no more than SAME_READING_M between two readings of the model."""
    if isinstance(a, dict) and isinstance(b, dict):
        # A length comes from two coordinates and is rounded; the texts repeat such lengths.
        return a.keys() == b.keys() and all(
            _same_plan(v, b[k], 3 * SAME_READING_M if k in ("clear_m", "zone_m") else SAME_READING_M,
                       k in ("reason", "remarks")) for k, v in a.items())
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_same_plan(x, y, limit, text) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= limit + 1e-12
    if text and isinstance(a, str) and isinstance(b, str):
        return MEASURED.sub("", a) == MEASURED.sub("", b)
    return a == b


def _all_there(before: dict, now: dict) -> bool:
    """Whether everything the preview planned is dimensioned by now, or was already when it was made."""
    def key(row):
        return row["zone_guid"], str(row.get("measure_point")), row.get("direction_name") or row["direction"]
    there = {key(s) for s in now["skipped"] if s["reason"] == ALREADY}
    wanted = before["plan"] or before["skipped"]
    return bool(wanted) and all(key(row) in there for row in wanted)


def apply_room_clear_dimensions_impl(gw, port, plan_token_: str) -> dict:
    # The token is looked up before the lock: a token in use is refused at once, another one waits and reads again.
    with apply_preview(gw, port, plan_token_, "room_clear_dimensions") as run, _apply_locks[port]:
        p = build_room_dimension_plan(gw, port, *run.inputs)
        if _all_there(run.previewed(), p):
            raise ac.ArchicadDataError("All of these are already dimensioned: nothing was added, and there is no need to "
                                       "preview again.")
        if not p["plan"]:
            raise ac.ArchicadDataError("The plan is empty: no Zone could be dimensioned. Nothing was created.")
        run.consume(p, writes=len(p["plan"]))
        ac.show_story(gw, port, p["story"]["index"])
        if not _same_plan(build_room_dimension_plan(gw, port, *run.inputs), p):
            raise ac.ArchicadDataError("The model or what is visible changed when the floor plan was shown. Nothing was "
                                       "created. Preview again and ask for confirmation.")
        created, failed, differ, unchecked, wrote = [], [], [], [], []
        for part in ac.chunks(p["plan"], WRITE_BATCH):
            data = [{"referencePoint": r["reference_point"], "direction": r["direction"],
                     "floorIndex": p["story"]["index"], "witnessPoints": r["witness_points"]}
                    | ({"favoriteName": p["favorite_name"]} if p["favorite_name"] else {}) for r in part]
            run.sending(len(part))
            out = gw.tapir(port, "CreateAssociativeDimensions", {"dimensionsData": data}).get("elements") or []
            if len(out) != len(part):
                raise ac.ArchicadDataError("CreateAssociativeDimensions results not aligned with the input.")
            made = []
            for r, x in zip(part, out):
                gid = ac.guid_of(x) if isinstance(x, dict) and "error" not in x else None
                run.answered(gid)
                wrote.append(outcome(x, gid))
                if gid:
                    made.append((r, gid))
                else:
                    failed.append({"zone": r["zone"], "direction": r["direction_name"], "error": ac.error_text(x)})
            for (r, gid), (value, reason, wrong) in zip(made, _read_values(gw, port, made)):
                row = {"zone": r["zone"], "direction": r["direction_name"], "dimension_guid": gid,
                       "expected_value_m": r["clear_m"], "read_value_m": value}
                created.append(row)
                if reason:
                    (differ if wrong else unchecked).append(row | {"reason": reason})
            if differ:  # a wrong face would be wrong in every room, so the rest is not written
                break
            if created and len(unchecked) == len(created):  # nothing could be checked so far: the user looks first
                break
        total, not_sent = len(p["plan"]), len(p["plan"]) - len(wrote)
        matched = len(created) - len(differ) - len(unchecked)
        status = f"{len(created)} of {total} dimensions created; {matched} checked and right"
        status += "".join(f", {n} {text}" for n, text in (
            (len(differ), "WRONG"), (len(unchecked), "NOT CHECKED"), (len(failed), "refused by Archicad"),
            (not_sent, "not sent")) if n)
        note = f"{status}. {undo_note(wrote, WRITE_BATCH, 'dimensions')}"
        if differ:
            note += (f" {len(differ)} dimension(s) are not as previewed, see value_mismatch. They are in the model; nothing "
                     "was deleted." + (f" Writing stopped there, {not_sent} dimension(s) were not sent." if not_sent else "")
                     + " Show them to the user and do not apply again before the user decided.")
        if unchecked:
            note += (f" {len(unchecked)} dimension(s) are in the model but could not be checked, see value_not_checked: ask "
                     "the user to check them by hand in Archicad."
                     + (f" Writing stopped there, {not_sent} dimension(s) were not sent." if not_sent and not differ else ""))
        verification = "mismatch" if differ else "checked" if matched == total else "unverified"
        if created and verification != "checked":
            note += f" Undo steps so far: {undo_steps(wrote, WRITE_BATCH)}."
        return with_preview_result({
            "status": status, "story": p["story"], "face": p["face"], "attempted": total, "created": created,
            "write_failed": failed, "not_sent": not_sent, "values_matched": matched, **_shown("value_mismatch", differ),
            **_shown("value_not_checked", unchecked), "value_tolerance_m": DIMENSION_TOL,
            **_listed("skipped", p["skipped"]), "verification": verification, "success": verification == "checked",
            "note": note})


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_room_clear_dimensions(port: int, story: str, face: str | None = None,
                                      finish_layers: list[str] | None = None, zone_guids: list[str] | None = None,
                                      measure_points: dict[str, list[dict[str, float]]] | None = None,
                                      favorite_name: str | None = None) -> dict:
        """Preview associative clear dimensions of the rooms (Zones) of one story, or only zone_guids: from the middle of
        each Zone to the first wall or column face on both sides, in its two directions. face is required, ask the user:
        "finish" dimensions the first face, "structure" skips the thin finish walls (plaster, tiles) on finish_layers.
        finish_layers are whole layer names given by the user, never guessed: required for "structure", [] when the project
        has no such walls. A wall counts only when it is shown to belong to the room. measure_points gives
        {zone_guid: [{x, y}]} for L-shaped rooms, which are skipped otherwise. Curved, slanted, composite and non-parallel
        ends and open sides are skipped with the reason. Tell the user the values, warnings, exceptions and skipped Zones
        before asking for confirmation. Offline-tested only. Nothing changes."""
        return preview_room_clear_dimensions_impl(gateway_provider(), port, story, face, finish_layers, zone_guids,
                                                  measure_points, favorite_name)

    def apply_room_clear_dimensions(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_room_clear_dimensions using its single-use plan_token and the same port.
        Call only after the user confirmed that preview. Reads every new dimension back: value, elements and faces.
        success is true only when all were created and are right. A wrong one stops the batches after it
        (value_mismatch, not_sent); value_not_checked lists those that could not be read. Nothing is deleted."""
        return apply_room_clear_dimensions_impl(gateway_provider(), port, plan_token)

    names = add_tools(server, [
        (preview_room_clear_dimensions, "Preview Room Clear Dimensions"),
        (apply_room_clear_dimensions, "Apply Room Clear Dimensions"),
    ])
    # A missing face is answered with what to ask the user, so only the published schema calls it required.
    server._tool_manager.get_tool("preview_room_clear_dimensions").parameters["required"].append("face")
    return names
