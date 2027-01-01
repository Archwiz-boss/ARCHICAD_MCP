"""Shadow plan and slope sections of a height ratio review, drawn into a new worksheet after a confirmed preview.

Method: domain/height-ratio-archicad.md. Every figure comes from one run of check_height_ratio; nothing is calculated
here a second time. The write itself is the one of the table worksheet (layers.draw_worksheet).
"""

from __future__ import annotations

import math
from typing import Callable, Iterable

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.connection import ArchicadGateway
from archicad_study_mcp.tools import height_ratio as check
from archicad_study_mcp.tools import height_ratio_core as core
from archicad_study_mcp.tools import planar as pl
from archicad_study_mcp.tools.base import add_tools
from archicad_study_mcp.tools.layers import (
    TABLE_TEXT_STYLE, build_table_plan, draw_worksheet, misplaced_fills, misplaced_lines, worksheet_target,
)
from archicad_study_mcp.tools.write_previews import (
    SINGLE_USE_NOTE, apply_preview, issue_preview, project_identity, with_preview_result,
)

TOOL = "height_ratio_drawings"
Point = tuple[float, float]
Edge = tuple[Point, Point]

ROLES = {"site": "基地外框", "boundary": "境界線", "opposite": "對側境界線", "road": "道路範圍", "zone": "分區線",
         "building": "建築量體", "shadow": "陰影範圍", "slope": "斜線與高度限制", "note": "標註與表格"}
# How each kind of line looks unless the user says otherwise: colour, width in mm, line type. The pen is the nearest one in
# the pens of the project and the line type the one with a usual name; neither is ever guessed by its index.
RED, BLUE, GREY, BLACK = (0.9, 0.1, 0.1), (0.1, 0.3, 0.8), (0.5, 0.5, 0.5), (0.0, 0.0, 0.0)
LOOKS = {"site": ("黑色粗實線", BLACK, 0.35, "solid"), "boundary": ("紅色一點鏈線", RED, 0.25, "chain"),
         "opposite": ("紅色一點鏈線", RED, 0.25, "chain"), "road": ("灰色虛線", GREY, 0.13, "dashed"),
         "zone": ("藍色虛線", BLUE, 0.13, "dashed"), "building": ("黑色粗實線", BLACK, 0.35, "solid"),
         "shadow": ("灰色細實線", GREY, 0.13, "solid"), "slope": ("紅色細實線", RED, 0.18, "solid"),
         "note": ("黑色細實線", BLACK, 0.13, "solid")}
CLOSE_COLOUR = 0.4   # further than this, the nearest pen is not the colour that was looked for
# Usual names in the order they are looked for, and what a name must not say when it only contains one of them
LINE_NAMES = {"solid": (("實線", "連續線", "solid line", "solid", "continuous"), ()),
              "dashed": (("虛線", "dashed", "dashed line", "hidden line"),
                         ("點", "鏈", "dot", "chain", "center", "centre")),
              "chain": (("一點鏈線", "單點鏈線", "點鏈線", "中心線", "一點虛線", "點虛線", "center line", "centre line",
                         "dash dot", "dot dash", "dotted dashed", "dashed dotted", "chain line"),
                        ("二點", "兩點", "雙點", "double", "two"))}
FILL_NAMES = (("45度", "45°", "45 deg", "斜線", "diagonal"), ("135", "磚", "brick", "交叉", "雙", "cross"))
RULES = {"art164": "3.6", "art14": "第 14 條", "opposite_ratio": "對側倍數"}
REFERENCE = "（供參考）"
PENDING = "檢討資料，待建築師判斷"
START_APART = 0.01   # a slope that starts closer than this to the opposite boundary starts there, to the eye
ON_LINE = 1e-3       # lines closer than this are drawn as one, and points equally bad to this are equally bad
EXACT = 1e-6         # what the section cuts is decided by true intersection; this only takes up rounding in the sums
MOST_MOVED = 0.01    # a section is moved along the road by no more than this to get off a wall that is out of square
WORTH_MOVING = 100   # metres more of the cut for each metre moved: below this the wall leans, it is not just out of square
ROAD_OUTLINE = ("有法定路寬：只畫計入 L×Sw 的那一塊；沒有：畫整塊道路填充（陰影照它計算），可能比 L 長")
TOLERANCES = (2e-4, 0.005, 0.01, 0.02, 0.05)  # the first one only drops points that lie on a line
CURVE_TURN = math.radians(15)  # a curve drawn with short edges turns less than this at each of its points


# ---------------------------------------------------------------- lines

def _near(p: Point, lines: list[list[Point]], off: float = ON_LINE) -> bool:
    return bool(lines) and core.distance(p, lines)[0] <= off


def _along(edge: Edge, lines: list[list[Point]], off: float = ON_LINE) -> bool:
    a, b = edge
    return all(_near(p, lines, off) for p in (a, b, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)))


def _edges(rings: Iterable[list[Point]]) -> list[Edge]:
    return [(a, b) for ring in rings for a, b in zip(ring, ring[1:] + ring[:1]) if a != b]


def _split(edges: list[Edge], points: Iterable[Point]) -> list[Edge]:
    """The edges cut at every given point that lies on them."""
    points, out = list(points), []
    for a, b in edges:
        on = {}
        for p in points:
            away, t = pl.point_segment(p, a, b)
            if away <= ON_LINE and math.dist(p, a) > ON_LINE and math.dist(p, b) > ON_LINE:
                on[t] = p
        stops = [a, *(on[t] for t in sorted(on)), b]
        out += list(zip(stops, stops[1:]))
    return out


def _chain(edges: list[Edge]) -> list[list[Point]]:
    """Edges joined end to end into lines; a closed one repeats its first point."""
    at: dict[Point, list[int]] = {}
    for n, edge in enumerate(edges):
        for p in edge:
            at.setdefault(p, []).append(n)
    used: set[int] = set()
    out = []
    for p in [p for p, on in at.items() if len(on) != 2] + list(at):
        for first in at[p]:
            line, n = [p], first
            while n is not None and n not in used:
                used.add(n)
                a, b = edges[n]
                line.append(b if line[-1] == a else a)
                n = next((m for m in at[line[-1]] if m not in used), None) if len(at[line[-1]]) == 2 else None
            if len(line) > 1:
                out.append(line)
    return out


def _simplify(line: list[Point], off: float, bulge: float = 0.05) -> list[Point]:
    """The line with fewer points. Points on a straight run go; of the others only those on a curve, which is three or more
    points in a row that turn the same way a little and lie within `bulge` of the chord beside them. None left out is
    further than `off` from the line, nor than 1/20 of its size, so that a small circle stays one."""
    closed = line[0] == line[-1] and len(line) > 3
    ring = line[:-1] if closed else line
    count = len(ring)

    def turn(n: int) -> int:
        """1 or -1 where the point can belong to a curve that turns left or right, 0 where it is a corner."""
        if not closed and n in (0, count - 1):
            return 0
        a, b, c = ring[n - 1], ring[n], ring[(n + 1) % count]
        x1, y1, x2, y2 = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
        angle = math.atan2(x1 * y2 - y1 * x2, x1 * x2 + y1 * y2)
        near = pl.point_segment(b, a, c)[0]
        return (1 if angle > 0 else -1) if near > TOLERANCES[0] and abs(angle) <= CURVE_TURN and near <= bulge else 0

    def straight(n: int) -> bool:
        return (closed or 0 < n < count - 1) and pl.point_segment(ring[n], ring[n - 1], ring[(n + 1) % count])[0] <= TOLERANCES[0]
    turns = [turn(n) for n in range(count)]
    at = [n for n in range(count) if not straight(n)]
    runs: list[list[int]] = []
    for n in at:
        if turns[n] and runs and turns[runs[-1][-1]] == turns[n]:
            runs[-1].append(n)
        else:
            runs.append([n])
    if closed and len(runs) > 1 and turns[runs[0][0]] and turns[runs[0][0]] == turns[runs[-1][-1]]:
        runs[0] = runs.pop() + runs[0]
    curve = {n for run in runs if len(run) >= 3 for n in run}
    fixed = [n for n in range(count) if n not in curve and not straight(n)]
    if not fixed:                                    # a closed curve: keep two points far from each other
        fixed = sorted({0, max(range(count), key=lambda n: math.dist(ring[0], ring[n]))})
    size = max(max(p[k] for p in ring) - min(p[k] for p in ring) for k in (0, 1))
    most = max(TOLERANCES[0], min(off, size / 20))
    order = [n % count for n in range(fixed[0], fixed[0] + count + 1)] if closed else list(range(count))
    keep, stops = {0, len(order) - 1}, [k for k, n in enumerate(order) if n in set(fixed)]
    keep |= set(stops)
    todo = list(zip(sorted(keep), sorted(keep)[1:]))
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        p, q = ring[order[a]], ring[order[b]]
        far = max(range(a + 1, b), key=lambda n: pl.point_segment(ring[order[n]], p, q)[0])
        if pl.point_segment(ring[order[far]], p, q)[0] > most:
            keep.add(far)
            todo += [(a, far), (far, b)]
    return [ring[order[n]] for n in sorted(keep)]


def _between_roads(zones: list[dict]) -> list[Edge]:
    """Where the land of one road meets the land of another: the outline edges that two different roads share."""
    rings = [(z["road"], ring) for z in zones for p in z["polygons"] for ring in [p["outline"], *p["holes"]]]
    corners = {p for _, ring in rings for p in ring}
    owners: dict[frozenset, set] = {}
    for road, ring in rings:
        for edge in _split(_edges([ring]), corners):
            owners.setdefault(frozenset(edge), set()).add(road)
    return [tuple(sorted(edge)) for edge, roads in owners.items() if len(roads) > 1]


def _covered(rings: list[list[Point]], origin: Point, u: Point, edges: bool = True) -> list[tuple[float, float]]:
    """Where a line from origin along u lies in an area, as intervals of the distance from origin. Where it runs along an
    edge of the area it counts as in it only with edges. A line that touches the area at one point gives none."""
    def across(p: Point) -> float:
        return (p[0] - origin[0]) * -u[1] + (p[1] - origin[1]) * u[0]

    def along(p: Point) -> float:
        return (p[0] - origin[0]) * u[0] + (p[1] - origin[1]) * u[1]
    stops, beside = [], []
    for a, b in _edges(rings):
        sa, sb = across(a), across(b)
        stops += [along(p) for p, s in ((a, sa), (b, sb)) if abs(s) <= EXACT]
        if abs(sa) <= EXACT and abs(sb) <= EXACT:
            beside.append(sorted((along(a), along(b))))
        elif (sa > 0) != (sb > 0):
            t = sa / (sa - sb)
            stops.append(along((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))))
    stops.sort()
    out: list[tuple[float, float]] = []
    for a, b in zip(stops, stops[1:]):
        m = (a + b) / 2
        if b - a > 1e-9 and (edges if any(c <= m <= d for c, d in beside)
                             else pl.in_rings((origin[0] + m * u[0], origin[1] + m * u[1]), rings)):
            out[-1:] = [(out[-1][0], b)] if out and a - out[-1][1] <= EXACT else [*out[-1:], (a, b)]
    return [(a, b) for a, b in out if b - a > EXACT]


def _first_met(lines: list[list[Point]], origin: Point, u: Point) -> float | None:
    """How far from origin along u the nearest of the lines is met."""
    met = []
    for line in lines:
        for a, b in zip(line, line[1:]):
            sa, sb = ((p[0] - origin[0]) * -u[1] + (p[1] - origin[1]) * u[0] for p in (a, b))
            if sa != sb and min(sa, sb) <= EXACT and max(sa, sb) >= -EXACT:
                t = max(0.0, min(1.0, sa / (sa - sb)))
                met.append((a[0] + t * (b[0] - a[0]) - origin[0]) * u[0] + (a[1] + t * (b[1] - a[1]) - origin[1]) * u[1])
    return min((m for m in met if m > EXACT), default=None)


# ---------------------------------------------------------------- a drawing: fills, lines and texts that keep clear of each other

def _text_width(text: str, h: float) -> float:
    return h * sum(1.0 if ord(c) > 0x2E7F else 0.6 for c in text)


def _box(text: str, x: float, y: float, anchor: str, h: float) -> tuple[float, float, float, float]:
    w = _text_width(text, h)
    left = x - w * {"Left": 0, "Middle": 0.5, "Right": 1}[next(k for k in ("Left", "Middle", "Right")
                                                                if anchor.startswith(k))]
    low = y - h * (0 if anchor.endswith("Bottom") else 1 if anchor.endswith("Top") else 0.5)
    return left, low, left + w, low + h


def _hits(box: tuple, a: Point, b: Point) -> bool:
    """Whether a line runs through a box."""
    t0, t1 = 0.0, 1.0
    for n in (0, 1):
        d = b[n] - a[n]
        if abs(d) < 1e-12:
            if not box[n] < a[n] < box[n + 2]:
                return False
            continue
        lo, hi = sorted(((box[n] - a[n]) / d, (box[n + 2] - a[n]) / d))
        t0, t1 = max(t0, lo), min(t1, hi)
    return t1 - t0 > 1e-9


class _Drawing:
    def __init__(self, h: float):
        self.h = h
        self.lines: list[tuple[str, Point, Point]] = []
        self.fills: list[tuple[str, list[list[Point]]]] = []   # the road, and an outline with its holes
        self.texts: list[dict] = []
        self.boxes: list[tuple] = []

    def line(self, role: str, *points: Point) -> None:
        self.lines += [(role, a, b) for a, b in zip(points, points[1:]) if math.dist(a, b) > ON_LINE]

    def text(self, text: str, *spots: tuple[float, float, str], inside: list | None = None,
             off: Iterable[list] = ()) -> None:
        """The text at the spot (x, y, anchor) where it meets the fewest texts and lines; the first one wins a tie.
        inside: the area it names. off: areas it would seem to name instead."""
        def cost(spot):
            box = _box(text, *spot, self.h)
            corners = [(x, y) for x in box[::2] for y in box[1::2]]
            wide, high = 0.5 * self.h, 0.3 * self.h
            return (20 * sum(box[0] - wide < o[2] and o[0] < box[2] + wide and box[1] - high < o[3] and
                             o[1] < box[3] + high for o in self.boxes)
                    + 2 * sum(pl.in_rings(c, rings) for rings in off for c in corners)
                    + sum(_hits(box, a, b) for _, a, b in self.lines)
                    + 2 * sum(any(pl.in_rings(c, rings) for c in corners) for _, rings in self.fills)
                    + (2 * sum(not pl.in_rings(c, inside) for c in corners) if inside else 0))
        x, y, anchor = min(spots, key=cost)
        self.boxes.append(_box(text, x, y, anchor, self.h))
        self.texts.append({"text": text, "x": x, "y": y, "anchor": anchor})

    def within(self, rings: list[list[Point]]) -> list[tuple[float, float, str]]:
        """Places for a text in an area, the middle ones first."""
        xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
        mid = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        spots = [(min(xs) + (max(xs) - min(xs)) * i / 16, min(ys) + (max(ys) - min(ys)) * j / 16)
                 for i in range(1, 16) for j in range(1, 16)]
        spots = [p for p in spots if pl.in_rings(p, rings)] or [mid]
        return [(x, y, "MiddleMiddle") for x, y in sorted(spots, key=lambda p: (math.dist(p, mid), p))]

    def bounds(self) -> tuple[float, float, float, float]:
        xs = [p[0] for _, a, b in self.lines for p in (a, b)] + [v for box in self.boxes for v in box[::2]]
        ys = [p[1] for _, a, b in self.lines for p in (a, b)] + [v for box in self.boxes for v in box[1::2]]
        return min(xs), min(ys), max(xs), max(ys)

    def add(self, other: "_Drawing", dx: float, dy: float) -> None:
        self.lines += [(role, (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)) for role, a, b in other.lines]
        self.fills += [(road, [[(x + dx, y + dy) for x, y in ring] for ring in rings]) for road, rings in other.fills]
        self.texts += [t | {"x": t["x"] + dx, "y": t["y"] + dy} for t in other.texts]
        self.boxes += [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in other.boxes]


# ---------------------------------------------------------------- what the check gave, in coordinates near zero

def _num(value: float) -> str:
    return f"{value + 0.0:.2f}".replace("-0.00", "0.00")


def _line_to_corner(road: dict) -> list[list[Point]]:
    """The boundary line as its length counts: run on to where it meets the next road past a corner cut."""
    lines = [list(line) for line in road["lines"]]
    if road["L"] - road["length_actual"] > ON_LINE:
        for cut in road["chamfers"]:
            for line in lines:
                if math.dist(line[-1], cut["points"][0]) <= ON_LINE:
                    line[-1] = cut["meet"]
                elif math.dist(line[0], cut["points"][-1]) <= ON_LINE:
                    line[0] = cut["meet"]
    return lines


def _road_shape(road: dict, spec: dict, region: tuple) -> dict:
    """The boundary line, the opposite one and the rest of the outline of the area in which the check counted the shadow as
    lying on this road (its core.road_region), not of the fill as it was drawn."""
    lines = _line_to_corner(road)
    own_shape = road["estimated_from_shapes"] and not spec.get("straighten") and not spec.get("other_side_width")
    opposite = road["measured"]["opposite"] if own_shape else []
    pieces, without, _ = region
    shape = pl.overlay([r for piece in pieces + without for r in piece],
                       lambda p: 1 if pl.in_any(p, pieces) and not pl.in_any(p, without) else None)[1]
    edges = [e for e in _split(_edges(shape.rings), [p for line in lines + opposite for p in line])
             if not _along(e, lines) and not _along(e, opposite)]

    def across(edge: Edge) -> bool:
        return not opposite and all(abs(core.distance(p, lines)[0] - road["width"]) <= 2 * ON_LINE for p in edge)
    return {"lines": lines, "opposite": opposite + _chain([e for e in edges if across(e)]),
            "edges": [e for e in edges if not across(e)], "rings": shape.rings}


def _worst_points(result: dict) -> tuple[dict, list[dict]]:
    """Per road, the point each rule is worst at. A rule equally bad at the point of 第 164 條 is shown there; among
    points equally bad to 1 mm the one nearest to the middle of the building is taken, however the site is turned."""
    every = [row["point"] for part in result["parts"] for piece in part["pieces"] for row in piece["points"]]
    middle = tuple(math.fsum(p[n] for p in every) / max(len(every), 1) for n in (0, 1))
    roads: dict[str, dict] = {}
    points: list[dict] = []
    for name in result["ranking"]:
        rows = [row | {"part": part["name"], "at": (i, j, k)} for i, part in enumerate(result["parts"])
                for j, piece in enumerate(part["pieces"]) if piece["road"] == name for k, row in enumerate(piece["points"])]
        rules = [r for r in RULES if r == "art164" or r in result]
        mine: dict[str, dict] = {}
        for rule in rules if rows else []:
            least = min(r[rule]["margin"] for r in rows)
            worst = min((r for r in rows if r[rule]["margin"] - least <= ON_LINE),
                        key=lambda r: round(math.dist(r["point"], middle), 2))
            if "art164" in mine and mine["art164"]["row"][rule]["margin"] - least <= ON_LINE:
                worst = mine["art164"]["row"]
            hit = next((p for p in mine.values() if math.dist(p["row"]["point"], worst["point"]) <= EXACT
                        and p["row"]["part"] == worst["part"]), None)
            if hit is None:
                hit = {"id": f"P{len(points) + 1}", "road": name, "row": worst, "rules": []}
                points.append(hit)
            hit["rules"].append(rule)
            mine[rule] = hit
        if mine:
            roads[name] = mine
    return roads, points


# ---------------------------------------------------------------- the plan

def _sections_axis(road: dict, row: dict) -> tuple[Point, Point]:
    """The foot of the worst point on the boundary line, and the direction from the road into the site."""
    lines = [core.extend(line, 1e4) for line in road["lines"]]
    p, d = row["point"], row["D"]
    away, foot = core.distance(p, lines)
    if away > 0.01:
        u = (p[0] - foot[0]) / away, (p[1] - foot[1]) / away
    else:
        _, a, b = min((pl.point_segment(p, a, b)[0], a, b) for line in lines for a, b in zip(line, line[1:]))
        n = core._normal(a, b)
        u = -n[0], -n[1]
    return (p[0] - u[0] * d, p[1] - u[1] * d), u


def _cutting_line(road: dict, row: dict, part: list[list[Point]], zone: list[list[list[Point]]]) -> tuple[Point, Point, float]:
    """Where the section is taken: the foot, the direction into the site, and how far it was moved along the road.
    It goes through the worst point. That is mostly a corner, and where the wall behind it is a millimetre out of square the
    line only touches the part there or soon leaves it. It is then moved by the least that cuts the part (rings) all the way,
    and as far as that allows, the zone of the road (the rings of its pieces) too. D and the heights stay those of the point."""
    foot, u = _sections_axis(road, row)

    def moved(s: float) -> Point:
        return foot[0] - u[1] * s, foot[1] + u[0] * s

    def length(areas: list[list[list[Point]]], s: float) -> float:
        return math.fsum(b - a for rings in areas for a, b in _covered(rings, moved(s), u))
    # between two corners the length changes evenly with the move, so that it is greatest at a corner or at the limit
    aside = {(p[0] - foot[0]) * -u[1] + (p[1] - foot[1]) * u[0] for rings in (part, *zone) for ring in rings for p in ring}
    moves = [0.0, -MOST_MOVED, MOST_MOVED, *(s for s in aside if EXACT < abs(s) < MOST_MOVED)]
    best = 0.0
    for areas in [part], zone:
        gain = {s: length(areas, s) - WORTH_MOVING * abs(s) for s in moves}
        top = max(moves, key=lambda s: (gain[s], -abs(s), s))
        if gain[top] - gain[best] > ON_LINE:
            best = top
        kept = length(areas, best)
        moves = [s for s in moves if length(areas, s) >= kept - ON_LINE]
    return moved(best), u, abs(best)


def _plan(data: dict, off: float, h: float) -> _Drawing:
    out = _Drawing(h)
    result, shapes = data["result"], data["shapes"]

    def draw(role: str, edges: list[Edge]) -> None:
        for line in _chain(edges):
            out.line(role, *_simplify(line, off, data["bulge"]))

    fronts = [line for s in shapes.values() for line in s["lines"]]
    draw("site", [e for e in _split(_edges(data["site"]), [p for line in fronts for p in line]) if not _along(e, fronts)])
    for name, shape in shapes.items():
        draw("road", shape["edges"])
        for role in ("boundary", "opposite"):
            draw(role, [e for line in shape["lines" if role == "boundary" else "opposite"] for e in zip(line, line[1:])])
    draw("zone", _between_roads(result["zones"]))
    for part in data["parts"]:
        draw("building", _edges(part["rings"]))
    known = [line for s in shapes.values() for line in s["lines"] + s["opposite"]]
    for row in result["art164"]["shadow"]:
        for polygon in row["polygons"]:
            rings = [polygon["outline"], *polygon["holes"]]
            draw("shadow", [e for e in _split(_edges(rings), [p for line in known for p in line]) if not _along(e, known)])
            out.fills.append((row["road"], rings))     # never simplified: its area is the calculated one

    marks = []
    for n, (name, (foot, u, _)) in enumerate(data["cuts"].items(), 1):   # only the two ends of the cutting line
        near, far = -data["roads"][name]["width"] - 2 * h, _covered(data["site"], foot, u)
        far = max([b for _, b in far] or [data["worst"][name]["art164"]["row"]["D"]]) + h
        for s, step in ((near, -2 * h), (far, 2 * h)):
            a, b = ((foot[0] + u[0] * t, foot[1] + u[1] * t) for t in (s, s + step))
            out.line("note", a, b)
            marks.append((f"剖面 {n}", b))
    for point in data["points"]:
        x, y = point["row"]["point"]
        out.line("note", (x - 0.5 * h, y - 0.5 * h), (x + 0.5 * h, y + 0.5 * h))
        out.line("note", (x - 0.5 * h, y + 0.5 * h), (x + 0.5 * h, y - 0.5 * h))

    def around(x: float, y: float, r: float = 0.8) -> list[tuple[float, float, str]]:
        g = r * h
        return [(x + g, y + g, "LeftBottom"), (x - g, y + g, "RightBottom"), (x + g, y - g, "LeftTop"),
                (x - g, y - g, "RightTop"), (x, y + g, "MiddleBottom"), (x, y - g, "MiddleTop"),
                (x + g, y, "LeftMiddle"), (x - g, y, "RightMiddle")]

    for text, (x, y) in marks:
        out.text(text, *around(x, y, 0.4))
    for point in data["points"]:
        rule = point["rules"][0]                   # the other rules at this point are on the section
        x, y = point["row"]["point"]
        out.text(f"{point['id']} {RULES[rule]} 允許 {_num(point['row'][rule]['allowed'])}"
                 + (REFERENCE if rule == "art164" and not data["volume_control"] else ""), *around(x, y), *around(x, y, 2))
    for part in data["parts"]:
        out.text(f"{part['name']} H {_num(part['height'])}", *out.within(part["rings"]), inside=part["rings"],
                 off=[o["rings"] for o in data["parts"] if abs(pl.ring_area(o["rings"][0])) < abs(pl.ring_area(part["rings"][0]))])
    for name, shape in shapes.items():
        road = data["roads"][name]
        label = f"{name} Sw {_num(road['width'])}" + ("（圖形估算）" if road["estimated_from_shapes"] else "") + \
            ("（不列入）" if road["excluded"] else "")
        out.text(label, *out.within(shape["rings"]), inside=shape["rings"])
        for role, text, side in (("lines", "境界線", 1), ("opposite", "對側境界線", -1)):
            spots = []
            for line in shape[role]:
                for a, b in zip(line, line[1:]):
                    (nx, ny), length = core._normal(a, b), math.dist(a, b)
                    for t in (0.5, 0.25, 0.75, 0.1, 0.9) if length > h else ():
                        x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
                        gap = 0.4 * h + abs(nx) * _text_width(text, h) / 2 + abs(ny) * h / 2
                        spots += [(x + nx * gap * k, y + ny * gap * k, "MiddleMiddle") for k in (side, -side)]
            if spots:
                out.text(text, *spots[:60])
    if len(result["ranking"]) > 1:
        for name in result["ranking"]:
            pieces = [[p["outline"], *p["holes"]] for z in result["zones"] if z["road"] == name for p in z["polygons"]]
            if pieces:
                largest = max(pieces, key=lambda rings: abs(pl.ring_area(rings[0])))
                out.text(f"{name} 範圍", *out.within(largest), inside=largest,
                         off=[part["rings"] for part in data["parts"]])
    return out


def _shadow_table(data: dict, h: float) -> _Drawing:
    result = data["result"]
    rows = [["道路", "Sw", "L", "陰影 As" + ("" if data["volume_control"] else REFERENCE), "上限 L×Sw÷2", "差額"]]
    for row in result["art164"]["shadow"]:
        rows.append([row["road"], _num(row["Sw"]), _num(row["L"]), _num(row["As"]),
                     _num(row["limit"]) + ("（加倍）" if row["open_space_opposite_doubled"] else ""), _num(row["margin"])])
    widths = [max(_text_width(row[c], h) for row in rows) + 1.2 * h for c in range(len(rows[0]))]
    table = build_table_plan(rows, widths, 2 * h, padding_m=0.5 * h)
    out = _Drawing(h)
    for line in table["lines"]:
        out.line("note", *((line[k]["x"], line[k]["y"]) for k in ("start", "end")))
    for cell in table["texts"]:
        out.text(cell["text"], (cell["x"], cell["y"], "LeftBottom"))
    return out


# ---------------------------------------------------------------- one section

def _profile(cuts: list[tuple[float, float, float]]) -> list[list[Point]]:
    """The outline of everything cut, as (from, to, height) blocks that stand on the ground."""
    stops = sorted({s for a, b, _ in cuts for s in (a, b)})
    line: list[Point] = [(stops[0], 0.0)] if stops else []
    out, height = [], 0.0
    for a, b in zip(stops, stops[1:]):
        top = max((z for c, d, z in cuts if c <= a and b <= d), default=0.0)
        if top != height:
            line = line or [(a, 0.0)]
            line.append((a, height))
            line.append((a, top))
            if top == 0.0:
                out.append(line)
                line = []
        height = top
    if line:
        out.append([*line, (stops[-1], height), (stops[-1], 0.0)])
    return out


def _section(data: dict, number: int, name: str, h: float) -> _Drawing:
    out = _Drawing(h)
    result, road, worst = data["result"], data["roads"][name], data["worst"][name]
    point, row = worst["art164"], worst["art164"]["row"]
    foot, u, moved = data["cuts"][name]
    d, sw, height = row["D"], road["width"], row["height"]

    def exact(s: float) -> float:
        return d if abs(s - d) <= EXACT else s
    # The rule for a wall that lies exactly on the section: the part the worst point belongs to counts as cut along it, since
    # the section is taken through that part; any other part that the section only follows along an edge is not cut.
    own = row["at"][0]
    cuts = [(exact(a), exact(b), part["height"], part["name"], n == own) for n, part in enumerate(data["parts"])
            for a, b in _covered(part["rings"], foot, u, edges=n == own)]
    depth = max([exact(b) for _, b in _covered(data["site"], foot, u)] + [d])
    until = d                                     # how far into the site this road governs, from the point on
    for a, b in sorted(cut for z in result["zones"] if z["road"] == name for p in z["polygons"]
                       for cut in _covered([p["outline"], *p["holes"]], foot, u)):
        if a <= until + EXACT <= b + 2 * EXACT:
            until = max(until, b)
    opposite = data["shapes"][name]["opposite"]
    back = (-u[0], -u[1])
    met = _first_met(opposite, foot, back) or _first_met([core.extend(line, 1e4) for line in opposite], foot, back)
    far = -sw if met is None or abs(met - sw) <= EXACT else -met       # the opposite boundary on this very line
    rules = [r for r in RULES if r in worst]
    top = 1.15 * max([height, *(row[r]["allowed"] for r in rules), *(c[2] for c in cuts)])

    ratio = result["opposite_ratio"]["ratio"] if "opposite_ratio" in rules else None
    zero_ratio = d - row["opposite_ratio"]["allowed"] / ratio if ratio else -sw
    left = min(-sw, far, zero_ratio) - 2 * h
    out.line("note", (left, 0.0), (depth + 2 * h, 0.0))
    out.line("opposite", (far, -2.6 * h), (far, 5 * h))
    out.line("boundary", (0.0, -2.6 * h), (0.0, 5 * h))
    for line in _profile([c[:3] for c in cuts]):
        out.line("building", *line)
    off = MOST_MOVED if moved else 0.0            # beside the point the wall in front may begin a little nearer or further
    touched = not any(a - off <= d <= b + off for a, b, _, _, mine in cuts if mine)
    if touched:
        out.line("building", (d, 0.0), (d, height))
    if until < depth - 0.01 and len(result["ranking"]) > 1:
        out.line("zone", (until, 0.0), (until, top))

    def slope(factor: float, zero: float) -> Point:
        """A slope line that is at height 0 at `zero`, up to the end of the road's land or the top of the drawing."""
        end = min(until, zero + top / factor)
        out.line("slope", (zero, 0.0), (end, factor * (end - zero)))
        return zero, factor

    labels = []
    zero, factor = slope(core.SLOPE, d - row["art164"]["allowed"] / core.SLOPE)
    labels.append(("3.6:1" + ("" if data["volume_control"] else REFERENCE), zero, factor))
    if ratio:
        zero, factor = slope(ratio, zero_ratio)
        labels.append((f"{ratio:g}:1 對側境界線倍數", zero, factor))
    if "art14" in rules:
        z = row["art14"]["allowed"]
        out.line("slope", (-sw, z), (until, z))
    strips = [entry | {"height": part["height"]} for part in result["parts"] for piece in part["pieces"]
              for entry in (piece.get("art14_para2") or {}).get("roads", []) if entry["road"] == name]
    if strips:
        edge = strips[0]["depth_from_boundary"]
        out.line("slope", (-sw / 2, 9.0), (edge, 9.0), (edge, 0.0))

    marks = []
    for rule in rules:
        allowed = row[rule]["allowed"]
        out.line("note", (d - 0.5 * h, allowed), (d + 0.5 * h, allowed))
        marks.append((allowed, f"{RULES[rule]} 允許 {_num(allowed)} 差額 {_num(row[rule]['margin'])}"))
    levels = [height, *(row[r]["allowed"] for r in rules)]
    out.line("note", (d, min(levels)), (d, max(levels)))
    for s in (-sw, 0.0, d) if d > 0.01 else (-sw, 0.0):
        out.line("note", (s - 0.3 * h, -1.5 * h), (s + 0.3 * h, -0.9 * h))
    out.line("note", (-sw, -1.2 * h), (d, -1.2 * h))

    out.text(f"Sw {_num(sw)}" + ("（圖形估算）" if road["estimated_from_shapes"] else ""),
             (-sw / 2, -1.5 * h, "MiddleTop"))
    out.text(f"D {_num(d)}", (d / 2, -1.5 * h, "MiddleTop"), (max(d, 0.0) + 0.5 * h, -1.5 * h, "LeftTop"))
    below = [(y * h, anchor) for y in (-2.9, -4.2, -5.5, -6.8) for anchor in ("MiddleTop", "RightTop", "LeftTop")]
    starts = []                                   # slopes that do not start at the opposite boundary of this section
    if abs(far + sw) > START_APART:
        starts.append((-sw, f"採用 Sw 起點 {_num(sw)}"))
    if ratio and abs(zero_ratio - far) > START_APART:
        extra = data["extra_width"][name]
        starts.append((zero_ratio, f"{ratio:g}:1 起點 {_num(-zero_ratio)}" + (f"（含加寬 {_num(extra)}）" if extra else "")))
    out.text("對側境界線" + (f" {_num(-far)}" if starts else ""), *((far, y, anchor) for y, anchor in below))
    out.text("境界線", *((0.0, y, anchor) for y, anchor in below))
    for s, text in starts:
        out.line("note", (s, -0.6 * h), (s, 0.6 * h))
        out.text(text, *((s, y, anchor) for y, anchor in below))
    for z, text in sorted(marks):
        out.text(text, *((d + side * 0.8 * h, z + up * h, anchor) for up in (-0.3, 0.3, -1.6, 1.6, -3, 3, -4.5, 4.5)
                         for side, anchor in ((1, "LeftTop" if up < 0 else "LeftBottom"),
                                              (-1, "RightTop" if up < 0 else "RightBottom"))))
    for a, b, z, part, _ in cuts:
        x = (a + b) / 2
        out.text(f"{part} H {_num(z)}", *((x + t * (b - a), z + y * h, "MiddleBottom" if y > 0 else "MiddleTop")
                                          for y in (0.4, -0.4, 1.8, -1.8, -3.2) for t in (0, 0.25, -0.25)))
    if touched:
        out.text(f"{row['part']} H {_num(height)}（剖線只碰到角點）",
                 *((d + side * 0.4 * h, height + y * h, anchor) for y in (0.4, 1.8, -1.8)
                   for side, anchor in ((1, "LeftBottom"), (-1, "RightBottom"))))
    for text, zero, factor in labels:
        end = min(until, zero + top / factor) - zero
        out.text(text, *((zero + end * t + side * 0.5 * h, factor * end * t, anchor)
                         for side, anchor in ((-1, "RightBottom"), (1, "LeftTop")) for t in (0.5, 0.4, 0.3, 0.6, 0.7, 0.2)))
    if "art14" in rules:
        out.text(f"第 14 條 1.5Sw＋6＝{_num(row['art14']['allowed'])}" + (REFERENCE if data["volume_control"] else ""),
                 *((x, row["art14"]["allowed"] + 0.3 * h, anchor) for x, anchor in
                   ((-sw, "LeftBottom"), (-sw, "RightBottom"), (until, "RightBottom"), (until, "LeftBottom"))))
    if strips:
        reached = [e["height"] for e in strips if e["part_reaches_it"]]
        out.text("9 m 限制（路心 3.5 m 內）" + (f"建築 {_num(max(reached))}" if reached else ""),
                 *((-sw / 2, 9.0 + y * h, anchor) for y, anchor in ((0.3, "RightBottom"), (-0.3, "RightTop"),
                                                                     (0.3, "LeftBottom"))))
    if until < depth - 0.01 and len(result["ranking"]) > 1:
        out.text("分區線", *((until + 0.4 * h, top * t, "LeftMiddle") for t in (0.95, 0.8, 0.6)))

    heads = [f"剖面 {number} {name}（{point['id']}）"]
    heads += [f"{RULES[r]}最不利在 {worst[r]['id']}（見平面）：允許 {_num(worst[r]['row'][r]['allowed'])} "
              f"差額 {_num(worst[r]['row'][r]['margin'])}" for r in rules if worst[r] is not point]
    heads.append(f"{PENDING}。單位：公尺")
    high = out.bounds()[3] + 1.5 * h
    for n, text in enumerate(reversed(heads)):
        out.text(text, (left, high + 1.5 * h * n, "LeftBottom"))
    return out


# ---------------------------------------------------------------- the whole sheet

def _sheet(data: dict, off: float, h: float) -> tuple[_Drawing, dict]:
    sheet, gap = _Drawing(h), 6 * h
    plan = _plan(data, off, h)
    x1, y1, x2, y2 = plan.bounds()
    plan.text(f"{PENDING}。單位：公尺、㎡", (x1, y2 + 1.5 * h, "LeftBottom"))
    plan.text("高度比檢討 平面陰影圖", (x1, y2 + 3 * h, "LeftBottom"))
    sheet.add(plan, -x1, -y1)
    table = _shadow_table(data, h)
    sheet.add(table, 0.0, -3 * h)
    low = -3 * h + table.bounds()[1]
    notes = []
    if not data["volume_control"]:
        notes.append("第 164 條（3.6 斜線、陰影面積 As 與上限）供參考：使用者答覆基地不是容積管制地區")
    if any(r["estimated_from_shapes"] for r in data["roads"].values()):
        notes.append("標「圖形估算」的路寬由圖形量得，不是法定路寬")
    for name in data["result"]["ranking"]:
        if name not in data["worst"]:
            notes.append(f"{name}：範圍內沒有建築量體，沒有剖面")
            reached = [p["height"] for p in data["result"]["parts"] for piece in p["pieces"]
                       for e in (piece.get("art14_para2") or {}).get("roads", []) if e["road"] == name and e["part_reaches_it"]]
            if reached:
                notes.append(f"{name}：路心 3.5 m 內建築高 {_num(max(reached))}，限 9.00")
    if off > TOLERANCES[0]:
        notes.append("弧線的線條有簡化；陰影填充與面積是未簡化的計算值")
    for n, text in enumerate(notes):
        sheet.text(text, (0.0, low - (1 + 1.5 * n) * h, "LeftTop"))
    x = max(x2 - x1, table.bounds()[2]) + gap
    places = {}
    for n, name in enumerate(data["worst"], 1):
        section = _section(data, n, name, h)
        a, _, b, _ = section.bounds()
        places[name] = (x - a, 0.0)
        sheet.add(section, x - a, 0.0)
        x += b - a + gap
    return sheet, {"plan_offset": (-x1, -y1), "sections": places}


def _plain(name) -> str:
    return "".join(c for c in str(name or "").lower() if c.isalnum() or c == "°")


def _by_name(rows: list[dict], names: tuple[str, ...], never: tuple[str, ...]) -> dict | None:
    """The attribute with one of the names, else the one with the shortest name that contains one."""
    rows = sorted((r for r in rows if (r.get("attributeId") or {}).get("guid")),
                  key=lambda r: (len(str(r.get("name"))), r.get("index") or 0))
    for name in names:
        if hit := next((r for r in rows if _plain(r.get("name")) == _plain(name)), None):
            return hit
    for name in names:
        if hit := next((r for r in rows if _plain(name) in _plain(r.get("name"))
                        and not any(word in _plain(r.get("name")) for word in never)), None):
            return hit
    return None


def _named(rows: list[dict], name: str, what: str) -> dict:
    found = [r for r in rows if r.get("name") == name]
    if len(found) != 1:
        raise ac.ArchicadDataError(f"{what} {name!r}: {len(found)} found in the project. Names: "
                                   f"{sorted(str(r.get('name')) for r in rows)[:60]}")
    return found[0]


def _pens(gw, port) -> dict[int, tuple[tuple[float, float, float], float]]:
    """Colour and width of the pens in effect in the window in front; empty when they cannot be read. GetPens needs
    Archicad 27; before that the current pen table is read, which is not always an attribute."""
    def rows_of() -> list:
        try:
            if rows := gw.tapir(port, "GetPens", {}).get("pens"):
                return rows
        except Exception:  # noqa: BLE001 - the pens are a convenience; without them the preview says so
            pass
        try:
            table = gw.tapir(port, "GetCurrentPenTable", {}).get("attributeId")
            tables = gw.tapir(port, "GetPenTables", {"attributeIds": [{"attributeId": table}]}) if table else {}
            return ((tables.get("penTables") or [{}])[0]).get("pens") or []
        except Exception:  # noqa: BLE001
            return []
    out = {}
    for row in rows_of():
        try:
            out[int(row["index"])] = tuple(float(row["color"][k]) for k in ("red", "green", "blue")), float(row["width"])
        except (TypeError, KeyError, ValueError):
            continue
    return out


def _styles(gw, port, pens: dict | None, line_types: dict | None, shadow_fill: str | None) -> dict:
    """What each kind of line and the shadow fill are sent with besides their place, and what the preview says about it.
    What cannot be found in the project is not sent, so that the setting of the Line or Fill tool applies."""
    for given in (pens or {}), (line_types or {}):
        if unknown := sorted(set(given) - set(ROLES)):
            raise core.HeightRatioError(f"Unknown line role {unknown}; the roles are {ROLES}.")
    for role, pen in (pens or {}).items():
        if isinstance(pen, bool) or not isinstance(pen, int) or not 1 <= pen <= 255:
            raise core.HeightRatioError(f"Pen for {role!r} must be an index from 1 to 255.")

    def attributes(kind: str) -> list[dict]:
        return gw.tapir(port, "GetAttributesByType", {"attributeType": kind}).get("attributes") or []
    table, types = _pens(gw, port), attributes("Line")
    sent: dict[str, dict] = {}
    shown: dict[str, dict] = {}
    for role, (look, colour, width, kind) in LOOKS.items():
        pen, far = (pens or {}).get(role), False
        if pen is None and table:
            pen = min(table, key=lambda n: (round(math.dist(table[n][0], colour) + 0.6 * abs(table[n][1] - width), 6), n))
            far = math.dist(table[pen][0], colour) > CLOSE_COLOUR
        name = (line_types or {}).get(role)
        row = _named(types, name, f"Line type for {role!r}:") if name else _by_name(types, *LINE_NAMES[kind])
        sent[role] = ({} if pen is None else {"linePenIndex": pen}) | (
            {"lineTypeId": {"guid": row["attributeId"]["guid"]}} if row else {})
        shown[role] = {"line": ROLES[role], "wanted": look, "pen": pen, "line_type": row.get("name") if row else None,
                       "pen_color": "#" + "".join(f"{round(255 * v):02x}" for v in table[pen][0]) if pen in table else None,
                       "pen_width_mm": table[pen][1] if pen in table else None, "colour_is_far": far}
    fills = attributes("Fill")
    fill = _named(fills, shadow_fill, "Fill") if shadow_fill else _by_name(fills, *FILL_NAMES)
    pen = sent["shadow"].get("linePenIndex")
    # no contour: the outline is drawn as lines; a transparent background keeps what lies under the fill readable; no area
    # text of Archicad's own, which the Fill tool may be set to add
    fill_style = ({"contourPenIndex": 0, "fillBackgroundPenIndex": 0, "showArea": False}
                  | ({} if pen is None else {"fillPenIndex": pen})
                  | ({"fillId": {"guid": fill["attributeId"]["guid"]}} if fill else {}))
    return {"lines": sent, "fill": fill_style, "shown": shown,
            "fill_shown": {"fill": fill.get("name") if fill else None, "pen": pen, "background": "transparent"}}


def _style_notes(styles: dict, used: Iterable[str], filled: bool) -> list[str]:
    """What was not found in the project, for the lines that are on this drawing."""
    shown = [styles["shown"][role] for role in ROLES if role in used]
    notes = []
    if bare := [s["line"] for s in shown if s["pen"] is None]:
        notes.append(f"讀不到筆組：{'、'.join(bare)}用線工具目前的筆，顏色要自己指定（pens）。")
    if far := [f"{s['line']}（筆 {s['pen']}，{s['pen_color']}）" for s in shown if s["colour_is_far"]]:
        notes.append(f"筆組裡沒有接近的顏色，用了最接近的筆：{'、'.join(far)}。")
    if missing := [f"{s['line']}（{s['wanted']}）" for s in shown if s["line_type"] is None]:
        notes.append(f"找不到線型，用線工具目前的線型：{'、'.join(missing)}。可用 line_types 指定名稱。")
    if filled and styles["fill_shown"]["fill"] is None:
        notes.append("找不到 45 度斜線的填充樣式，陰影用填充工具目前的樣式。可用 shadow_fill 指定名稱。")
    if filled and styles["fill_shown"]["pen"] is None:
        notes.append("陰影填充用填充工具目前的筆，顏色要自己指定（pens 的 shadow）。")
    return notes


def _summary(result: dict, points: list[dict]) -> dict:
    """The figures on the drawing, as the check gave them."""
    return {
        "roads": [{k: r[k] for k in ("name", "width", "width_basis", "L", "estimated_from_shapes", "excluded", "rank",
                                     "warnings")} for r in result["roads"]],
        "worst_points": [{"id": p["id"], "road": p["road"], "rules": p["rules"]} | p["row"] for p in points],
        "shadow": [{k: v for k, v in row.items() if k != "polygons"} for row in result["art164"]["shadow"]],
        "warnings": result["warnings"], "applies": {k: result[k]["applies"] for k in ("art164", "art14") if k in result},
        "para2": [e | {"part": part["name"], "height": part["height"]} for part in result["parts"]
                  for piece in part["pieces"] for e in (piece.get("art14_para2") or {}).get("roads", [])],
        "not_checked": result["not_checked"], "note": result["note"]}


def _corners(ring: list[Point]) -> list[dict]:
    """An outline as Archicad takes it, without a point that repeats the one before it."""
    points = [(round(x, 6), round(y, 6)) for x, y in ring]
    return [{"x": x, "y": y} for n, (x, y) in enumerate(points) if (x, y) != points[n - 1]]


def fill_area(fill: dict) -> float:
    """The area of a fill as it is sent, its holes taken off."""
    outline, *holes = (abs(pl.ring_area([(c["x"], c["y"]) for c in ring])) for ring in (fill["coordinates"], *fill["holes"]))
    return outline - math.fsum(holes)


def build_drawings(gw, port, review: dict, scale: float, text_height_mm: float, max_lines: int) -> dict:
    """The review of check_height_ratio and, when it checked something, the fills, lines and texts that show it."""
    for name, value in (("scale", scale), ("text_height_mm", text_height_mm), ("max_lines", max_lines)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            raise core.HeightRatioError(f"{name} must be a positive number.")
    checked: dict = {}                            # what the check worked with: nothing of it is calculated or read again
    result = check.check_height_ratio_impl(gw, port, **review, geometry=checked)
    if result["status"] != "checked" or "nothing_to_check" in result:
        return {"result": result, "drawn": None}
    near, origin, sagitta = checked["review"], checked["origin"], result["settings"]["arc_sagitta_m"]
    specs = {spec["name"]: spec for spec in review["roads"]}
    roads = {r["name"]: r for r in near["roads"]}
    worst, points = _worst_points(near)
    data = {"result": near, "roads": roads, "worst": worst, "points": points, "volume_control": review["volume_control"],
            "site": checked["site"],
            "bulge": max(0.05, 5 * sagitta), "extra_width": {name: float(specs[name].get("extra_width") or 0.0) for name in roads},
            "shapes": {name: _road_shape(road, specs[name], checked["regions"][name]) for name, road in roads.items()},
            "parts": checked["parts"]}
    data["cuts"] = {name: _cutting_line(roads[name], row, checked["parts"][row["at"][0]]["rings"],
                                        [[p["outline"], *p["holes"]] for z in near["zones"] if z["road"] == name
                                         for p in z["polygons"]])
                    for name, mine in worst.items() for row in [mine["art164"]["row"]]}
    h = text_height_mm * scale / 1000
    before = None
    for off in TOLERANCES:
        sheet, places = _sheet(data, off, h)
        before = before or len(sheet.lines)
        if len(sheet.lines) <= max_lines:
            break
    else:
        raise core.HeightRatioError(f"The drawing needs {len(sheet.lines)} lines with its curves simplified to "
                                    f"{TOLERANCES[-1]} m, and {before} without; max_lines is {max_lines}. Corners are never "
                                    "left out. Ask the user whether to raise max_lines or to give simpler outlines.")
    _, _, x2, y2 = sheet.bounds()
    dx, dy = places["plan_offset"]
    for p in points:   # the same rows as the check gives them, with the coordinates of the project
        i, j, k = p["row"]["at"]
        p["row"] = result["parts"][i]["pieces"][j]["points"][k] | {"part": p["row"]["part"]}
    return {"result": result, "points": points, "drawn": {
        "lines": [{"start": {"x": round(a[0], 6), "y": round(a[1], 6)}, "end": {"x": round(b[0], 6), "y": round(b[1], 6)},
                   "role": role} for role, a, b in sheet.lines],
        "fills": [{"road": road, "coordinates": rings[0], "holes": rings[1:]} for road, rings in
                  ((road, [_corners(ring) for ring in rings]) for road, rings in sheet.fills)],
        "texts": [t | {"x": round(t["x"], 6), "y": round(t["y"], 6)} for t in sheet.texts],
        "size_m": [round(x2 - sheet.bounds()[0], 3), round(y2 - sheet.bounds()[1], 3)],
        "plan_at": {"worksheet": [0.0, 0.0], "project": [round(origin[0] - dx, 4), round(origin[1] - dy, 4)]},
        "sections": [{"number": n, "road": name, "through": worst[name]["art164"]["id"],
                      "boundary_at": [round(v, 4) for v in places["sections"][name]]}
                     | ({"moved_mm": round(1000 * data["cuts"][name][2], 3)} if data["cuts"][name][2] else {})
                     for n, name in enumerate(worst, 1)],
        "simplified": {"tolerance_m": off, "lines_before": before, "lines_after": len(sheet.lines),
                       "note": "The lines of curved outlines are drawn with fewer points. The shadow fills are not "
                               "simplified, and every area and height is the one calculated without this."} if off > TOLERANCES[0] else None}}


def _drawing_plan(gw, port, name, reference_id, review, scale, text_height_mm, layer_index, pens, line_types,
                  shadow_fill, max_lines) -> dict:
    if not str(name or "").strip() or not str(reference_id or "").strip():
        raise core.HeightRatioError("Give the new worksheet a name and a reference_id.")
    styles = _styles(gw, port, pens, line_types, shadow_fill)
    built = build_drawings(gw, port, review, scale, text_height_mm, max_lines)
    if built["drawn"] is None:
        return built
    drawn = built["drawn"]
    lines = [{"start": line["start"], "end": line["end"], "role": line["role"], "style": styles["lines"][line["role"]]}
             for line in drawn["lines"]]
    fills = [fill | {"style": styles["fill"]} for fill in drawn["fills"]]
    return built | {"lines": lines, "fills": fills, "styles": styles, "texts": drawn["texts"], "text_height_mm": text_height_mm,
                    "text_style": dict(TABLE_TEXT_STYLE)} | worksheet_target(gw, port, name, reference_id, layer_index)


def preview_height_ratio_drawings_impl(gw, port, name, reference_id, scale=200.0, text_height_mm=2.5, layer_index=None,
                                       pens=None, line_types=None, shadow_fill=None, max_lines=1500,
                                       **review) -> dict:
    """review: the arguments of check_height_ratio."""
    project = project_identity(gw, port)
    inputs = (name, reference_id, review, scale, text_height_mm, layer_index, pens, line_types, shadow_fill,
              max_lines)
    p = _drawing_plan(gw, port, *inputs)
    if p["drawn"] is None:
        why = p["result"].get("nothing_to_check") or ("The check was not made: answer the questions and confirm the "
                                                      "roads first.")
        return p["result"] | {"plan_token": None, "preview_only": True, "drawings_note": f"No drawing. {why}"}
    drawn = p["drawn"]
    counts: dict[str, int] = {}
    for line in p["lines"]:
        counts[line["role"]] = counts.get(line["role"], 0) + 1
    shadow = [{"road": row["road"], "fills": len(mine), "holes": sum(len(f["holes"]) for f in mine),
               "area": round(math.fsum(map(fill_area, mine)), 2), "As": row["As"]}
              for row in p["result"]["art164"]["shadow"] for mine in [[f for f in p["fills"] if f["road"] == row["road"]]]]
    drawn_roads = {s["road"] for s in drawn["sections"]}
    return {"status": "checked", "worksheet": p["worksheet"], "name_conflicts": p["name_conflicts"], "layer": p["layer"],
            "lines": len(p["lines"]), "lines_by_role": counts, "fills": len(p["fills"]),
            "shadow_fills": shadow, "styles": {role: p["styles"]["shown"][role] for role in counts},
            "shadow_fill_style": p["styles"]["fill_shown"] if p["fills"] else None,
            "style_notes": _style_notes(p["styles"], counts, bool(p["fills"])), "texts": len(p["texts"]),
            "texts_on_drawing": [t["text"] for t in p["texts"]], "size_m": drawn["size_m"], "scale": scale,
            "text_height_mm": text_height_mm, "plan_at": drawn["plan_at"], "sections": drawn["sections"],
            "road_outline": ROAD_OUTLINE,
            "roads_without_section": [n for n in p["result"]["ranking"] if n not in drawn_roads],
            "simplified": drawn["simplified"], "review": _summary(p["result"], p["points"]), "line_roles": ROLES,
            "plan_token": issue_preview(gw, port, project, TOOL, inputs, p), "preview_only": True,
            "note": "Nothing changed. A new worksheet gets one shadow plan, its table and one section per road with a "
                    f"building part in its zone, in model metres, spaced for 1:{scale:g}. The tool cannot set the scale "
                    f"of a worksheet: set it to 1:{scale:g} in Archicad, or the texts come out too large or too small "
                    "for their places. styles lists the pen and line type of every kind of line and style_notes what was "
                    "not found in the project: show both to the user. Pens are the ones in effect in the window in "
                    "front; the worksheet may be shown with others. Without "
                    "layer_index the default layers of the Line, Text and Fill tools are used, which may be hidden in a "
                    "worksheet. Undo takes back what an apply drew but leaves the empty worksheet. For the "
                    "architect's judgement only; not a ruling on the code." + SINGLE_USE_NOTE}


def apply_height_ratio_drawings_impl(gw, port, plan_token: str) -> dict:
    with apply_preview(gw, port, plan_token, TOOL) as run:
        p = _drawing_plan(gw, port, *run.inputs)
        if p["drawn"] is None:
            raise ac.ArchicadDataError("The check no longer gives a result to draw.")
        result, answers, filled = draw_worksheet(run, gw, port, p, "drawing", "beside what they name")
        misplaced = misplaced_lines(gw, port, p["lines"], answers)
        if misplaced:
            result["success"] = False
            result["warnings"].append(f"{len(misplaced)} lines did not read back as the preview planned them (see "
                                      "misplaced_lines). Look at the worksheet before using it.")
        wrong = misplaced_fills(gw, port, p["fills"], filled)
        if wrong:
            result["success"] = False
            result["warnings"].append(f"{len(wrong)} shadow fills did not read back as the preview planned them (see "
                                      "misplaced_fills). Look at the worksheet before using it.")
        styles = p["styles"]
        open_ = [f"{what} 的{kind}" for what, kind, sent in (
            ("線", "筆號", all("linePenIndex" in s["style"] for s in p["lines"])),
            ("線", "線型", all("lineTypeId" in s["style"] for s in p["lines"])),
            ("陰影填充", "筆號", not p["fills"] or "fillPenIndex" in styles["fill"]),
            ("陰影填充", "樣式", not p["fills"] or "fillId" in styles["fill"])) if not sent]
        return with_preview_result(result | {
            "misplaced_lines": misplaced[:20], "misplaced_fills": wrong[:20],
            "read_back": {"lines": "每條線的兩端，以及預覽有指定的筆號與線型", "texts": "內容、錨點、座標、角度",
                          "fills": "數量、所在工作圖、外框與每個洞的頂點，以及預覽有指定的筆號、樣式、背景、輪廓與不顯示面積文字",
                          "not_compared": [f"{x}（有一部分沒有指定，照工具目前的設定）" for x in open_] +
                          ["文字的字型、高度與筆號", "圖層（只看有沒有被隱藏）", "Archicad 自己算的填充面積"]}})


def register(server, gateway_provider: Callable[[], ArchicadGateway]) -> list[str]:
    def preview_height_ratio_drawings(port: int, name: str, reference_id: str, site: dict, roads: list[dict],
                                      parts: list[dict] | None = None, volume_control: bool | None = None,
                                      method_15: str | None = None, ratio: float | None = None,
                                      ground_level_m: float | None = None, roads_confirmed: bool = False,
                                      centre_depth_m: float = 10.0, centre_band_scope: str = "any",
                                      road_order: list[str] | None = None, length_basis: str = "extended",
                                      gap_m: float = 0.3, chamfer_max_m: float = 10.0, arc_sagitta_m: float = 0.001,
                                      scale: float = 200.0, text_height_mm: float = 2.5, layer_index: int | None = None,
                                      pens: dict[str, int] | None = None, line_types: dict[str, str] | None = None,
                                      shadow_fill: str | None = None, max_lines: int = 1500) -> dict:
        """Preview drawing the review of check_height_ratio into one new worksheet (name, reference_id): a shadow plan
        with a small table of As, L x Sw / 2 and the margin, and one section per road through its worst point with the
        3.6 slope, the chosen 1.5 rule and the 9 m limit. Nothing changes; returns a plan_token.

        site to arc_sagitta_m are exactly the arguments of check_height_ratio, which is run here: the figures on the
        drawing are its figures. While it still asks (roads not confirmed, answers missing) its questions come back and
        there is no plan_token; do not answer them for the user.
        The shadow on the road is a Fill per piece, holes kept, with the area As. scale is the scale the layout is spaced
        for; text_height_mm is on paper. Each kind of line gets the nearest pen of the project and a line type found by
        its name; styles and style_notes say which, and what was not found. pens (index) and line_types (name) override
        that per line role: site, boundary, opposite, road, zone, building, shadow (also the fill), slope, note;
        shadow_fill is the name of a fill. Above max_lines the lines of curved outlines are simplified and the result
        says so; fills and areas keep their calculated values.
        """
        review = {"site": site, "roads": roads, "parts": parts, "volume_control": volume_control, "method_15": method_15,
                  "ratio": ratio, "ground_level_m": ground_level_m, "roads_confirmed": roads_confirmed,
                  "centre_depth_m": centre_depth_m, "centre_band_scope": centre_band_scope, "road_order": road_order,
                  "length_basis": length_basis, "gap_m": gap_m, "chamfer_max_m": chamfer_max_m,
                  "arc_sagitta_m": arc_sagitta_m}
        return preview_height_ratio_drawings_impl(gateway_provider(), port, name, reference_id, scale, text_height_mm,
                                                  layer_index, pens, line_types, shadow_fill, max_lines, **review)

    def apply_height_ratio_drawings(port: int, plan_token: str) -> dict:
        """Apply the preview from preview_height_ratio_drawings using its single-use plan_token and the same port. Call
        only after the user confirmed that preview. Creates the worksheet, draws the shadow fills, lines and texts, and
        reads each one back; success is false and misplaced_fills, misplaced_lines or misplaced_texts list those that
        differ; unconfirmed and not_in_worksheet count what Archicad did not confirm or put elsewhere. read_back says what
        was compared and what was not. Do not switch the project meanwhile: an empty worksheet could be made in the
        other one, which the user has to delete by hand."""
        return apply_height_ratio_drawings_impl(gateway_provider(), port, plan_token)

    return add_tools(server, [
        (preview_height_ratio_drawings, "Preview Height Ratio Drawings"),
        (apply_height_ratio_drawings, "Apply Height Ratio Drawings"),
    ])
