"""check_height_ratio: front roads, slope lines and road shadow of a site (read-only).

Method: domain/height-ratio-archicad.md. Geometry: height_ratio_core.py. Shapes come from Archicad elements (fill,
zone, slab, polyline, line) or from coordinates, in any mix; with coordinates only, no Archicad is needed.
"""

from __future__ import annotations

import math
from typing import Any, Callable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools import height_ratio_core as core
from archicad_study_mcp.tools import planar as pl
from archicad_study_mcp.tools.base import add_tools

AREA_TYPES = "a fill, a zone, a slab or a closed polyline"
AREA_ELEMENTS = ("Hatch", "Zone", "Slab", "PolyLine")   # as Tapir names them
LINE_ELEMENTS = ("Line", "PolyLine")


def _xy(p: Any, what: str) -> tuple[float, float]:
    try:
        x, y = (p["x"], p["y"]) if isinstance(p, dict) else (p[0], p[1])
        x, y = float(x), float(y)
    except (KeyError, IndexError, TypeError, ValueError):
        raise core.HeightRatioError(f"{what}: a point is [x, y] in metres.") from None
    if not (math.isfinite(x) and math.isfinite(y)):
        raise core.HeightRatioError(f"{what}: a coordinate is not a finite number.")
    return x, y


def _flat(points: list, arcs: list | None, what: str, sagitta: float) -> list[tuple[float, float]]:
    """Points of an outline with its arcs replaced by chords. Tapir repeats the first point at the end of some
    outlines, and an arc on the last edge then ends at the repeated point."""
    pts = [_xy(p, what) for p in points or []]
    turn = {}
    for arc in arcs or []:
        turn[int(arc["begIndex"]), int(arc["endIndex"])] = float(arc["arcAngle"])
        turn[int(arc["endIndex"]), int(arc["begIndex"])] = -float(arc["arcAngle"])
    out = []
    for n, p in enumerate(pts[:-1]):
        out += pl.arc_points(p, pts[n + 1], turn.get((n, n + 1), 0.0), sagitta)[:-1]
    if pts:
        out.append(pts[-1])
        if len(pts) > 2 and pts[0] != pts[-1] and (len(pts) - 1, 0) in turn:
            out += pl.arc_points(pts[-1], pts[0], turn[len(pts) - 1, 0], sagitta)[1:-1]
    return out


def _area_rings(shape: dict, what: str, sagitta: float) -> list[list]:
    rings = []
    for ring in [shape, *(shape.get("holes") or [])]:
        points = ring.get("polygonOutline") or ring.get("coordinates") or ring.get("polygonCoordinates") or \
            ring.get("points") if isinstance(ring, dict) else ring
        arcs = (ring.get("polygonArcs") or ring.get("arcs")) if isinstance(ring, dict) else None
        flat = _flat(points, arcs, what, sagitta)
        if shape.get("_open_type") and (len(flat) < 4 or math.dist(flat[0], flat[-1]) > 1e-4):
            raise core.HeightRatioError(f"{what}: the {shape['_open_type']} is not closed (its first and last point "
                                        f"are apart), so it has no area. Use {AREA_TYPES}, or give points.")
        clean = pl.clean_ring(flat)
        if len(clean) < 3 or abs(pl.ring_area(clean)) < 1e-6:
            raise core.HeightRatioError(f"{what}: an outline needs at least three points that are not in one line.")
        rings.append(clean)
    return _checked(rings, what)


def _cross(one: list, other: list) -> bool:
    """Whether an edge of one ring runs across an edge of the other. Touching is not crossing."""
    def side(a, b, p):
        d = math.dist(a, b)
        away = ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / d if d else 0.0
        return 0 if abs(away) <= 1e-6 else (1 if away > 0 else -1)

    for a, b in zip(one, one[1:] + one[:1]):
        x1, x2, y1, y2 = min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1])
        for c, d in zip(other, other[1:] + other[:1]):
            if (max(c[0], d[0]) < x1 or min(c[0], d[0]) > x2 or max(c[1], d[1]) < y1 or min(c[1], d[1]) > y2):
                continue
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                return True
    return False


def _checked(rings: list[list], what: str) -> list[list]:
    """An outline that crosses itself, or a hole that is not inside it, has no clear area."""
    ox, oy = rings[0][0]
    near = [[(x - ox, y - oy) for x, y in ring] for ring in rings]
    for n, ring in enumerate(near):
        if _cross(ring, ring):
            raise core.HeightRatioError(f"{what}: {'the outline' if n == 0 else f'hole {n}'} crosses itself. Redraw it.")
    closed = [near[0] + near[0][:1]]
    for n, hole in enumerate(near[1:], 1):
        if _cross(hole, near[0]) or not all(pl.in_rings(p, near[:1]) or core.distance(p, closed)[0] <= 1e-6
                                            for p in hole):
            raise core.HeightRatioError(f"{what}: hole {n} does not lie inside the outline. Check the outline and holes.")
    return rings


class _Reader:
    """Reads shapes from Archicad on first use, so a call with coordinates only never touches a connection."""

    def __init__(self, gw: ArchicadGateway | None, port: int | None, sagitta: float):
        self.gw, self.port, self.sagitta = gw, port, sagitta
        self.read: list[dict] = []

    def details(self, guid: Any, what: str, accepted: tuple[str, ...], use: str) -> tuple[str, dict]:
        if not isinstance(guid, str) or not guid.strip():
            raise core.HeightRatioError(f"{what}: guid must be an element GUID.")
        if self.port is None or self.gw is None:
            raise core.HeightRatioError(f"{what} is given by GUID, which needs a connected Archicad: pass port, or "
                                        "give its points instead.")
        row = ac.details_of(self.gw, self.port, [guid], ["type", "details"])[0]   # Tapir gives only what is asked for
        if "error" in row or not isinstance(row.get("details"), dict):
            raise ArchicadDataError(f"{what}: element {guid} could not be read ({ac.error_text(row) or 'no details'}). "
                                    "It is not treated as absent: fix the GUID or give its points.")
        if row.get("type") not in accepted:
            raise ArchicadDataError(f"{what}: element {guid} is a {row.get('type') or 'type Archicad did not report'}, which "
                                    f"this check does not read. Use {use}, or give points.")
        self.read.append({"used_for": what, "guid": guid, "type": row.get("type")})
        return str(row.get("type")), row["details"]

    def area(self, spec: Any, what: str) -> list[list]:
        if not isinstance(spec, dict):
            raise core.HeightRatioError(f"{what}: give {{'guid': ...}} or {{'points': [[x, y], ...]}}.")
        if spec.get("guid") is not None:
            etype, d = self.details(spec["guid"], what, AREA_ELEMENTS, AREA_TYPES)
            if not (d.get("polygonOutline") or d.get("coordinates") or d.get("polygonCoordinates")):
                raise ArchicadDataError(f"{what}: element {spec['guid']} is a {etype} and gave no outline. Use "
                                        f"{AREA_TYPES}, or give points.")
            return _area_rings(d | ({"_open_type": etype} if etype == "PolyLine" else {}), what,
                               self.sagitta)
        if not spec.get("points"):
            raise core.HeightRatioError(f"{what}: give a guid or points.")
        return _area_rings({"points": spec["points"], "holes": spec.get("holes"), "arcs": spec.get("arcs")}, what,
                           self.sagitta)

    def line(self, value: Any, what: str) -> list[list]:
        """One or more open lines from points, a list of lines, or the GUID of a line or polyline."""
        if isinstance(value, dict) and value.get("guid") is not None:
            etype, d = self.details(value["guid"], what, LINE_ELEMENTS, "a line or a polyline")
            if d.get("begCoordinate") and d.get("endCoordinate"):
                return [[_xy(d["begCoordinate"], what), _xy(d["endCoordinate"], what)]]
            points = d.get("coordinates") or d.get("polygonOutline")
            if not points:
                raise ArchicadDataError(f"{what}: element {value['guid']} is a {etype} and gave no line. Use a line "
                                        "or a polyline, or give points.")
            return [core.clean_line(_flat(points, d.get("arcs") or d.get("polygonArcs"), what, self.sagitta))]
        if isinstance(value, dict):
            value = value.get("points")
        if not value:
            raise core.HeightRatioError(f"{what}: give points or a guid.")
        lines = value if isinstance(value[0][0], (list, tuple, dict)) else [value]
        return [core.clean_line(_xy(p, what) for p in line) for line in lines]


def _tidy(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: _tidy(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_tidy(v) for v in value]
    return value


QUESTIONS = {
    "volume_control": "Is the site in a volume-controlled district (實施容積管制地區)? 第 166 條 then leaves 第 14 條第 1 "
                      "項 out. Pass volume_control true or false.",
    "method_15": "Which 1.5 rule applies: 'article14' (H <= 1.5 W + 6), 'opposite_ratio' (height / least distance to "
                 "the opposite road boundary <= ratio, as in a local ordinance), 'both' or 'none'? Pass method_15.",
    "ratio": "What is the ratio for the opposite-boundary rule (臺北市住宅區 1.5, 商業區 2, 工業區 1.8)? Pass ratio.",
    "ground_level_m": "What is the site ground level (基地地面, 第 1 條第 8 款) as an elevation in metres? It is needed "
                      "for parts given by top_elevation_m. Pass ground_level_m.",
    "roads_confirmed": "Are the roads below right: which fills are front roads, their site-side lines, opposite "
                       "boundaries, widths and lengths, and the corner cuts? Give legal_width for each road. Then call "
                       "again with roads_confirmed true.",
}


def _width_question(roads: list[dict]) -> str | None:
    rows = []
    labels = {"least": "least (narrowest)", "mean": "mean (frontage average)",
              "whole_mean": "whole_mean (whole fill average)", "widest": "widest (reference only)"}
    for road in roads:
        if not (choices := road.get("width_choices")):
            continue
        fields = {label: choices[key] for key, label in labels.items() if key in choices}
        if abs(choices["least"] - choices["narrowest"]) > 1e-9:
            fields.pop(labels["least"])
            fields = {"narrowest measured": choices["narrowest"], "least (straightened width)": choices["least"]} | fields
        widths = ", ".join(f"{label}: {round(width, 4):g} m" for label, width in fields.items())
        rows.append(f"- {road['name']}: {widths}")
    if rows:
        return "\n".join(["Which width should be used for each road below? Pass its width_basis or give legal_width.",
                          *rows])
    return None


class _Lazy:
    """The gateway, fetched only when a shape is read by GUID."""

    def __init__(self, provider: Callable[[], ArchicadGateway]):
        self._provider = provider

    def tapir(self, port: int, command: str, parameters: dict | None = None) -> dict:
        return self._provider().tapir(port, command, parameters)

    def official(self, port: int, command: str, parameters: dict | None = None) -> dict:
        return self._provider().official(port, command, parameters)


def _road_specs(reader: _Reader, roads: list[dict], local: Callable) -> list[dict]:
    """The roads as the calculation takes them, their shapes read and moved near zero."""
    specs = []
    for n, road in enumerate(roads):
        if not isinstance(road, dict) or not road.get("name"):
            raise core.HeightRatioError(f"Road {n + 1} needs a name.")
        what = f"Road {road['name']!r}"
        spec = {k: road.get(k) for k in ("name", "legal_width", "width_basis", "straighten", "other_side_width",
                                         "open_space_opposite", "extra_width", "exclude")}
        if road.get("fills"):
            if road.get("guid") is not None or road.get("points") or not isinstance(road["fills"], list):
                raise core.HeightRatioError(f"{what}: give either one fill (guid or points) or a list of fills.")
            spec["polygons"] = [local(reader.area(fill, f"{what} fill {k + 1}")) for k, fill in enumerate(road["fills"])]
        elif road.get("guid") is not None or road.get("points"):
            spec["polygon"] = local(reader.area(road, what))
        for key in ("frontage", "opposite"):
            if road.get(key):
                spec[key] = local(reader.line(road[key], f"{what} {key}"))
        specs.append(spec)
    return specs


def check_height_ratio_impl(gw: ArchicadGateway | None, port: int | None, site: dict, roads: list[dict],
                            parts: list[dict] | None = None,
                            volume_control: bool | None = None, method_15: str | None = None,
                            ratio: float | None = None, ground_level_m: float | None = None,
                            roads_confirmed: bool = False, centre_depth_m: float = 10.0,
                            centre_band_scope: str = "any", road_order: list[str] | None = None,
                            length_basis: str = "extended", gap_m: float = core.GAP_M,
                            chamfer_max_m: float = core.CHAMFER_MAX_M, arc_sagitta_m: float = core.SAGITTA_M,
                            geometry: dict | None = None) -> dict:
    """geometry: see core.review; "origin" is added. It is not an argument of the tool and changes nothing in the answer."""
    if not roads:
        raise core.HeightRatioError("Give at least one road: a fill drawn over each front road, or its boundary line "
                                    "and width.")
    for name, value in (("centre_depth_m", centre_depth_m), ("gap_m", gap_m), ("arc_sagitta_m", arc_sagitta_m)):
        if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
            raise core.HeightRatioError(f"{name} must be a positive number of metres.")
    reader = _Reader(gw, port, arc_sagitta_m)
    site_rings = reader.area(site, "The site")
    ox, oy = site_rings[0][0]

    def local(rings: list[list]) -> list[list]:
        return [[(x - ox, y - oy) for x, y in ring] for ring in rings]

    def world(p) -> list[float]:
        return [round(p[0] + ox, 4), round(p[1] + oy, 4)]

    specs = _road_specs(reader, roads, local)
    questions = [QUESTIONS[k] for k, missing in (
        ("volume_control", volume_control is None), ("method_15", method_15 is None),
        ("ratio", method_15 in ("opposite_ratio", "both") and ratio is None),
        ("ground_level_m", ground_level_m is None and any(isinstance(p, dict) and p.get("top_elevation_m") is not None
                                                          for p in parts or []))) if missing]
    rows = []
    for n, part in enumerate(parts or []):
        if not isinstance(part, dict) or not part.get("name"):
            raise core.HeightRatioError(f"Part {n + 1} needs a name.")
        what = f"Part {part['name']!r}"
        height, top = part.get("height_m"), part.get("top_elevation_m")
        if height is None and top is None:
            raise core.HeightRatioError(f"{what}: give height_m (above the site ground level) or top_elevation_m. "
                                        "The tool does not take a height from the model.")
        if top is not None and ground_level_m is not None:
            above = float(top) - float(ground_level_m)
            if height is not None and abs(float(height) - above) > 0.001:
                raise core.HeightRatioError(f"{what}: height_m {height:g} and top_elevation_m {top:g} do not agree (the "
                                            f"elevation gives {above:g} m above the ground level). Ask the user which is right.")
            height = above if height is None else height
        rows.append({"name": part["name"], "rings": local(reader.area(part, what)), "height": height})
    common = {"gap": gap_m, "chamfer_max": chamfer_max_m, "length_basis": length_basis, "sagitta": arc_sagitta_m,
              "road_order": road_order, "world": world}
    awaiting_confirmation = bool(questions) or not roads_confirmed
    if awaiting_confirmation:
        out = core.review(local(site_rings), specs, [], volume_control=True, method_15="none", roads_only=True,
                          **common)
    else:
        out = core.review(local(site_rings), specs, rows, volume_control=volume_control, method_15=method_15,
                          ratio=ratio, centre_depth=centre_depth_m, scope=centre_band_scope, ask_width_choice=True,
                          geometry=geometry, **common)
    if width_question := _width_question(out["roads"]):
        questions.append(width_question)
    if questions or awaiting_confirmation:
        out |= {"status": "needs_input" if questions else "confirm_roads",
                "questions": questions + ([] if roads_confirmed else [QUESTIONS["roads_confirmed"]]),
                "checked": False,
                "note": "Nothing was checked yet. The roads are read from the shapes for the user to confirm or "
                        "correct; a width measured from shapes is not the legal road width."}
    else:
        out |= {"status": "checked", "checked": True, "ground_level_m": ground_level_m,
                "height_reminder": "Heights are measured from the site ground level (第 1 條第 8 款) to the top of each "
                                   "part; what does not count toward building height (第 1 條第 9 款) is for the user "
                                   "to leave out. The tool does not judge either."}
    out["settings"] = {"centre_depth_m": centre_depth_m, "centre_band_scope": centre_band_scope, "gap_m": gap_m,
                       "chamfer_max_m": chamfer_max_m, "arc_sagitta_m": arc_sagitta_m,
                       "own_values": "gap_m, chamfer_max_m and the corner-cut angles (30 and 5 degrees) are this "
                                     "tool's own values, not from the code."}
    out["read_from_archicad"] = reader.read
    out["model_changed"] = False
    if geometry is not None:
        geometry["origin"] = (ox, oy)
    return _tidy(out)


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def check_height_ratio(site: dict, roads: list[dict], parts: list[dict] | None = None, port: int | None = None,
                           volume_control: bool | None = None, method_15: str | None = None,
                           ratio: float | None = None, ground_level_m: float | None = None,
                           roads_confirmed: bool = False, centre_depth_m: float = 10.0,
                           centre_band_scope: str = "any", road_order: list[str] | None = None,
                           length_basis: str = "extended", gap_m: float = 0.3, chamfer_max_m: float = 10.0,
                           arc_sagitta_m: float = 0.001) -> dict:
        """Height ratio review data for a site in Taiwan: which front road governs which part of the site (建築技術
        規則建築設計施工編第 16 條), the slope lines H <= 3.6 (Sw + D) and the road shadow area As <= L x Sw / 2 (第 164
        條), and the 1.5 rule the user picks: 第 14 條 H <= 1.5 W + 6, or height / least distance to the opposite road
        boundary <= ratio (a local ordinance). Read-only; for the architect's judgement, not a ruling.

        site: {"guid"} of a fill, zone, slab or closed polyline, or {"points": [[x, y], ...], "holes": [...]}.
        roads: one per front road: {"name", and "guid" or "points" of a fill drawn over the road (or "fills": a list
        of such shapes when one road is drawn as several fills; they are joined when they meet or lie within gap_m,
        and the call is refused with the fills named when they do not), or "frontage"
        (site-side boundary line: points or {"guid"} of a line or polyline) with optional "opposite"; "legal_width";
        optional "width_basis" (least | mean | whole_mean, when no legal width), "straighten", "other_side_width"
        (第 14 條第 1 項第 5 款), "open_space_opposite", "extra_width", "exclude"}.
        parts: building parts, each {"name", "guid" or "points", and "height_m" or "top_elevation_m"}.
        Without port only coordinates can be used. The first call returns the roads read from the shapes for the user
        to confirm (status confirm_roads or needs_input with questions); it checks nothing until roads_confirmed is
        true and volume_control and method_15 are given. Do not guess those answers: ask the user.
        Ask for legal_width or width_basis when the narrowest and widest widths along the frontage differ by more than
        1 cm. Use the straightened frontage when requested. The whole fill average is a choice if available.
        Provisional widths still need an answer when roads_confirmed is true.
        centre_depth_m is 10 in 第 16 條; 臺北市土管第 13 條 uses 11 (site up to 500 m2) or 12.
        """
        return check_height_ratio_impl(_Lazy(gateway_provider), port, site, roads, parts, volume_control, method_15, ratio,
                                       ground_level_m, roads_confirmed, centre_depth_m, centre_band_scope, road_order,
                                       length_basis, gap_m, chamfer_max_m, arc_sagitta_m)

    return add_tools(server, [(check_height_ratio, "Check Height Ratio")])
