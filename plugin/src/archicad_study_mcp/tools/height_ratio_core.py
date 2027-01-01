"""Height ratio geometry (建築技術規則建築設計施工編第 14、16、164 條；地方土管的建築物高度比). Pure Python, no Archicad.

Method and the readings chosen: domain/height-ratio-archicad.md. Everything here is plane geometry in metres, in
coordinates near the origin; the tool moves map coordinates before calling. Nothing here decides what a road, a legal
width or a building height is: those come from the user.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from archicad_study_mcp.tools import planar as pl
from archicad_study_mcp.tools.planar import Point, Ring

EPS = 1e-6
WIDTH_TOLERANCE_M = 0.01
SLOPE = 3.6               # 第 164 條
GAP_M = 0.3               # own value: a road fill this close to a site edge adjoins it
CHAMFER_MAX_M = 10.0      # own value: a corner cut is at most this long
CHAMFER_TURN_DEG = 30.0   # own value: the two roads at a corner cut differ at least this much in direction
SAME_DIRECTION_DEG = 5.0  # own value: two edges within this run the same way
CURVE_TURN_DEG = 20.0     # own value: pieces that turn no more than this one after another are a curve
MAIN_M = 3.0              # own value: a boundary line keeps its direction from pieces at least this long
EQUAL_WIDTH_M = 0.001     # own value: widths this close are equal
SAGITTA_M = 0.001         # chords stay this close to an arc


class HeightRatioError(ValueError):
    """The input cannot be used as it is; the message says what to give instead."""


def _unit(a: Point, b: Point) -> tuple[float, float, float]:
    length = math.dist(a, b)
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length, length) if length else (0.0, 0.0, 0.0)


def _angle(u: tuple, v: tuple) -> float:
    """Angle between two directions in degrees, 0..180."""
    return math.degrees(math.atan2(abs(u[0] * v[1] - u[1] * v[0]), u[0] * v[0] + u[1] * v[1]))


def line_length(line: list[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def clean_line(points) -> list[Point]:
    """An open line without repeated points and without points on a straight run."""
    line: list[Point] = []
    for p in points:
        p = (float(p[0]), float(p[1]))
        if not line or math.dist(p, line[-1]) > pl.TOL:
            line.append(p)
    n = 1
    while n < len(line) - 1:
        u, v = _unit(line[n - 1], line[n]), _unit(line[n], line[n + 1])
        if abs(u[0] * v[1] - u[1] * v[0]) <= 1e-12 and u[0] * v[0] + u[1] * v[1] > 0:
            del line[n]
        else:
            n += 1
    return line


def extend(line: list[Point], reach: float) -> list[Point]:
    """The line with its first and last piece run on by `reach`: a boundary line does not end at the site corner."""
    a, b = _unit(line[0], line[1]), _unit(line[-2], line[-1])
    return [(line[0][0] - a[0] * reach, line[0][1] - a[1] * reach), *line[1:-1],
            (line[-1][0] + b[0] * reach, line[-1][1] + b[1] * reach)]


def distance(p: Point, lines: list[list[Point]]) -> tuple[float, Point]:
    """Shortest distance from p to the lines, and the nearest point on them."""
    best, foot = math.inf, p
    for line in lines:
        for a, b in zip(line, line[1:]):
            d, t = pl.point_segment(p, a, b)
            if d < best:
                best, foot = d, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return best, foot


def nearest_points(ring: Ring, lines: list[list[Point]]) -> list[Point]:
    """The corners of a ring, and on every edge the point nearest to the lines when that is not a corner: where the
    lines bend toward the ring or cross it, the least distance lies between two corners."""
    out = list(ring)
    for a, b in _edges(ring):
        ux, uy, length = _unit(a, b)
        best, where = min(distance(a, lines)[0], distance(b, lines)[0]) - EPS, None
        for line in lines:
            for c, d in zip(line, line[1:]):
                spots = [(c[0] - a[0]) * ux + (c[1] - a[1]) * uy]
                v = _unit(c, d)
                den = ux * v[1] - uy * v[0]
                if abs(den) > 1e-12:
                    spots.append(((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / den)
                for s in spots:
                    if 0 < s < length:
                        p = (a[0] + ux * s, a[1] + uy * s)
                        away = pl.point_segment(p, c, d)[0]
                        if away < best:
                            best, where = away, p
        if where is not None:
            out.append(where)
    return out


def strip(line: list[Point], width: float, side: int, sagitta: float = SAGITTA_M) -> list[list[Ring]]:
    """Everything within `width` of the line on one side (1 left, -1 right), as pieces that may overlap. Where the
    line bends away from that side the gap is filled with a round corner."""
    pieces: list[list[Ring]] = []
    if width <= EPS:
        return pieces
    normals = []
    for a, b in zip(line, line[1:]):
        ux, uy, _ = _unit(a, b)
        n = (-uy * side * width, ux * side * width)
        normals.append(n)
        pieces.append([[a, b, (b[0] + n[0], b[1] + n[1]), (a[0] + n[0], a[1] + n[1])]])
    for v, a, b, n1, n2 in zip(line[1:], line, line[2:], normals, normals[1:]):
        u1, u2 = _unit(a, v), _unit(v, b)
        cross, dot = u1[0] * u2[1] - u1[1] * u2[0], u1[0] * u2[0] + u1[1] * u2[1]
        if cross * side < -1e-12:
            arc = pl.arc_points((v[0] + n1[0], v[1] + n1[1]), (v[0] + n2[0], v[1] + n2[1]), math.atan2(cross, dot),
                                sagitta)
            pieces.append([[v, *arc]])
    return pieces


def band(lines: list[list[Point]], width: float, sagitta: float = SAGITTA_M) -> list[list[Ring]]:
    return [piece for line in lines for side in (1, -1) for piece in strip(line, width, side, sagitta)]


def _rings_of(pieces: list[list[Ring]]) -> list[Ring]:
    return [ring for piece in pieces for ring in piece]


# ---------------------------------------------------------------- which part of the site outline is on which road

def _normal(a: Point, b: Point) -> tuple[float, float]:
    """Unit normal to the right of a-b. Every site-side line runs counter-clockwise round the site, so this points
    away from the site, toward the road."""
    ux, uy, _ = _unit(a, b)
    return uy, -ux


def _oriented(rings: list[Ring]) -> list[Ring]:
    """Outlines counter-clockwise and holes clockwise, so the area lies to the left of every edge."""
    out = []
    for n, ring in enumerate(rings):
        inside = sum(pl.in_rings(ring[0], [other]) for m, other in enumerate(rings) if m != n) % 2
        out.append(ring if (pl.ring_area(ring) > 0) != bool(inside) else ring[::-1])
    return out


def _edges(ring: Ring) -> list[tuple[Point, Point]]:
    return list(zip(ring, ring[1:] + ring[:1]))


@dataclass
class Stretch:
    """A stretch lo..hi of one site edge that lies along one road."""
    lo: float
    hi: float
    drift_lo: bool = False   # it ends because the road edge runs away from the site, not because it ends
    drift_hi: bool = False
    turn: float = 0.0        # angle between the site edge and the road edge, degrees
    off: float = 0.0         # greatest distance between the two


def _along(a: Point, b: Point, segments: list[tuple[Point, Point]], gap: float, either_way: bool) -> list[Stretch]:
    """Where segments run along a-b: within SAME_DIRECTION_DEG of its direction and within `gap` of it. A fill edge
    counts only when the fill lies on the far side of it from the site; a line counts whichever way it is drawn."""
    ux, uy, length = _unit(a, b)
    nx, ny = _normal(a, b)
    found = []
    for c, d in segments:
        v = _unit(c, d)
        turn = _angle((-ux, -uy), v)
        if either_way:
            turn = min(turn, 180 - turn)
        if not v[2] or turn > SAME_DIRECTION_DEG:
            continue
        ends = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy, (p[0] - a[0]) * nx + (p[1] - a[1]) * ny)
                      for p in (c, d))
        (s1, o1), (s2, o2) = ends
        slope = (o2 - o1) / (s2 - s1)
        lo, hi, drift = max(0.0, s1), min(length, s2), [False, False]
        if abs(slope) > 1e-12:
            t1, t2 = sorted(s1 + (limit - o1) / slope for limit in (gap + EPS, -gap - EPS))
            if t1 > lo:
                lo, drift[0] = t1, True
            if t2 < hi:
                hi, drift[1] = t2, True
        elif abs(o1) > gap + EPS:
            continue
        if hi - lo > EPS:
            found.append(Stretch(lo, hi, *drift, turn, max(abs(o1 + slope * (s - s1)) for s in (lo, hi))))
    out: list[Stretch] = []
    for s in sorted(found, key=lambda s: s.lo):
        if out and s.lo <= out[-1].hi + gap + EPS:   # the same stretch, or a break the tolerance covers
            last = out[-1]
            if s.hi > last.hi:
                last.hi, last.drift_hi = s.hi, s.drift_hi
            last.turn, last.off = min(last.turn, s.turn), max(last.off, s.off)
        else:
            out.append(s)
    for s in out:                                    # drawing error at the site corners
        near = s.off + 1e-3
        if s.lo <= near:
            s.lo, s.drift_lo = 0.0, False
        if s.hi >= length - near:
            s.hi, s.drift_hi = length, False
    return out


@dataclass
class Piece:
    """One stretch in the order of the site outline."""
    edge: int
    a: Point
    b: Point
    at_start: bool   # it begins at a corner of the site outline
    at_end: bool
    stretch: Stretch

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


def _chains(edges: list[tuple[Point, Point]], on: list[list[Stretch]]) -> list[list[Piece]]:
    """Stretches that follow on from one another round the outline."""
    pieces = []
    for k, ((a, b), row) in enumerate(zip(edges, on)):
        ux, uy, length = _unit(a, b)
        for s in row:
            pieces.append(Piece(k, (a[0] + ux * s.lo, a[1] + uy * s.lo) if s.lo else a,
                                (a[0] + ux * s.hi, a[1] + uy * s.hi) if s.hi < length else b,
                                s.lo == 0, s.hi == length, s))
    chains: list[list[Piece]] = []
    for p in pieces:
        last = chains[-1][-1] if chains else None
        if last and last.at_end and p.at_start and p.edge == last.edge + 1:
            chains[-1].append(p)
        else:
            chains.append([p])
    if chains and chains[-1][-1].at_end and chains[-1][-1].edge == len(edges) - 1 and chains[0][0].at_start \
            and chains[0][0].edge == 0:
        if len(chains) == 1:
            raise HeightRatioError("A road fill adjoins the whole site outline. Draw one fill for each road.")
        chains[0] = chains.pop() + chains[0]
    return chains


def _trim(chain: list[Piece], gap: float) -> tuple[list[Piece], list[Piece]]:
    """Take short end pieces off a boundary line. The line is run on beyond its ends, so a short piece that turns
    away would swing the whole line: a piece no longer than the tolerance, or the first chords of a rounded corner
    along which the road edge goes straight on."""
    main = [k for k, p in enumerate(chain) if p.length >= MAIN_M]
    if not main:
        return chain, []
    dropped = []
    for back in (False, True):
        tail = chain[:main[0]] if not back else chain[main[-1] + 1:]
        own = chain[main[-1] if back else main[0]].stretch.turn
        total = sum(p.length for p in tail)
        if tail and (total <= gap + EPS or total <= MAIN_M and all(p.stretch.turn > own + 0.01 for p in tail)):
            dropped += tail
    return [p for p in chain if not any(p is d for d in dropped)], dropped


def _metres(p: Piece) -> str:
    return f"{p.length:.3f} m"


def front_lines(site_outer: Ring, specs: list[dict], gap: float, chamfer_max: float,
                world: Callable) -> tuple[list[dict], list[dict]]:
    """The site-side boundary line of every road, always as stretches of the site outline itself: where an edge of
    the road fill, or the line the user gives, runs along a site edge within `gap`. So a fill drawn a little into or
    off the site gives the same line as one drawn exactly. What is not clear is refused, not guessed."""
    edges = _edges(site_outer)
    rows: list[dict] = []

    def at(p: Point) -> str:
        x, y = world(p)
        return f"({x:.3f}, {y:.3f})"

    for spec in specs:
        name, fill = spec["name"], not spec.get("frontage")
        if fill:
            segments = [s for ring in spec["polygon"] for s in _edges(ring)]
        else:
            segments = [s for line in spec["frontage"] for s in zip(line, line[1:])]
        on = [_along(a, b, segments, gap, not fill) for a, b in edges]
        chains, dropped, warnings = _chains(edges, on), [], []
        kept = []
        for chain in chains:
            chain, off = _trim(chain, gap)
            dropped += off
            kept.append(chain)
        long = [c for c in kept if sum(p.length for p in c) > gap + EPS]
        dropped += [p for c in kept if c not in long for p in c]
        chains = long
        if not chains:
            what = "this fill" if fill else "the line given (frontage)"
            raise HeightRatioError(
                f"Road {name!r}: no site edge lies within {gap:g} m of {what}, so it does not adjoin the site"
                + ("" if fill else " outline") + ". Check it, raise gap_m, or give the boundary line on the site edge.")
        for chain in chains:
            for p in chain:
                if p.stretch.drift_lo or p.stretch.drift_hi:
                    raise HeightRatioError(
                        f"Road {name!r}: its near side runs away from the site edge {at(edges[p.edge][0])} to "
                        f"{at(edges[p.edge][1])}; only {p.length:.3f} m of it lie within gap_m = {gap:g} m. Ask the user "
                        "how long the frontage is, then redraw the fill along the site edge or give frontage.")
        gaps = []
        for one, two in zip(chains, chains[1:] + chains[:1]):
            if one is two:
                break
            a, b = one[-1], two[0]
            between = [(a.b, edges[a.edge][1])] if a.edge != b.edge or a.stretch.lo >= b.stretch.hi else [(a.b, b.a)]
            if len(between) == 1 and between[0][1] is not b.a:
                k = (a.edge + 1) % len(edges)
                while k != b.edge:
                    between.append(edges[k])
                    k = (k + 1) % len(edges)
                between.append((edges[b.edge][0], b.a))
            between = [s for s in between if math.dist(*s) > EPS]
            run = [(a.a, a.b), *between, (b.a, b.b)]
            if fill and all(_angle(_unit(*s), _unit(*t)) <= SAME_DIRECTION_DEG for s, t in zip(run, run[1:])):
                missing = sum(math.dist(*s) for s in between)
                raise HeightRatioError(
                    f"Road {name!r}: {missing:.3f} m in the middle of its site side, from {at(a.b)} to {at(b.a)}, have "
                    f"no road along them, more than gap_m = {gap:g}. Ask the user whether the road runs through there: "
                    "then close the fill or add the missing one, otherwise give the separate boundary lines in "
                    "frontage.")
            gaps.append(sum(math.dist(*s) for s in between))
        if gaps:
            warnings.append(f"The site side of this road is in {len(chains)} separate lines with other site edges "
                            "between them. Each is run on beyond its ends for the depths; confirm them.")
        for chain in chains:
            for p, whole, where in ((chain[0], chain[0].at_start, "start"), (chain[-1], chain[-1].at_end, "end")):
                if not whole:
                    edge = math.dist(*edges[p.edge])
                    warnings.append(f"The road lies along only {p.length:.3f} m of the site edge {at(edges[p.edge][0])} "
                                    f"to {at(edges[p.edge][1])} ({edge:.3f} m). Confirm that it stops there.")
                    if len(chain) == 1:
                        break
        if dropped:
            warnings.append("Short pieces at the ends were left out of the boundary line: "
                            + ", ".join(f"{_metres(p)} at {at(p.a)}" for p in dropped) + ".")
        if not fill:
            given = sum(line_length(line) for line in spec["frontage"])
            kept_length = sum(p.length for c in chains for p in c)
            if given > kept_length + 0.01:
                warnings.append(f"The line given is {given:.3f} m long; only the {kept_length:.3f} m on the site outline "
                                "count as frontage.")
        off = max(p.stretch.off for c in chains for p in c)
        if off > 0.001:
            warnings.append(f"The {'fill' if fill else 'line given'} lies up to {off:.3f} m off the site edge. The site "
                            "edge is used as the boundary.")
        rows.append({"name": name, "fill": fill, "chains": chains, "dropped": dropped, "warnings": warnings,
                     "off": off})
    for n, one in enumerate(rows):
        for two in rows[n + 1:]:
            shared = [(max(p.stretch.lo, q.stretch.lo), min(p.stretch.hi, q.stretch.hi), p.edge)
                      for c in one["chains"] for p in c for e in two["chains"] for q in e if p.edge == q.edge]
            total = sum(hi - lo for lo, hi, _ in shared if hi > lo)
            if total > gap + EPS:
                raise HeightRatioError(
                    f"Roads {one['name']!r} and {two['name']!r} both lie along the same {total:.3f} m of the site "
                    "outline. Ask the user which road is there: one road must be given once (several fills of one road "
                    "go in `fills`).")
    chamfers = _corner_cuts(edges, rows, chamfer_max, gap, at) if chamfer_max > 0 else []
    for row in rows:
        row["lines"] = [[c[0].a, *(p.b for p in c)] for c in row["chains"]]
    return rows, chamfers


def _corner_cuts(edges: list[tuple[Point, Point]], rows: list[dict], longest: float, gap: float,
                 at: Callable) -> list[dict]:
    """Corner cuts: short edges between the site sides of two roads that clearly run in different directions, where
    the two sides run on to meet outside the cut and near it. The cut is taken out of both roads, drawn as fills or
    given as lines. A corner in the line the user gives is that road's own, and is only said."""
    count = len(edges)
    ends, starts = {}, {}
    cover: dict[int, list[dict]] = {}
    for row in rows:
        for chain in row["chains"]:
            for p in chain:
                cover.setdefault(p.edge, []).append(row)
                if p.at_end:
                    ends[p.edge] = (row, p)
                if p.at_start:
                    starts[p.edge] = (row, p)
    found = []
    own: dict[tuple[str, str], tuple] = {}   # corners the user gives to a road
    for i, (row, before) in sorted(ends.items(), key=lambda item: item[0]):
        cut: list[int] = []
        for step in range(1, count - 1):
            cut.append((i + step) % count)
            total = sum(math.dist(*edges[k]) for k in cut)
            if total > longest + EPS:
                break
            j = (i + step + 1) % count
            other, after = starts.get(j, (None, None))
            if other is None or other is row:
                continue
            u, v, across = _unit(*edges[i]), _unit(*edges[j]), _unit(edges[cut[0]][0], edges[cut[-1]][1])
            turn = _angle(u, v)
            den = u[0] * v[1] - u[1] * v[0]
            if not CHAMFER_TURN_DEG <= turn <= 180 - CHAMFER_TURN_DEG or den <= 0 or min(
                    _angle(across, u), _angle(across, v)) <= SAME_DIRECTION_DEG:
                continue
            p, q = edges[i][1], edges[j][0]
            t = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / den    # from the cut forward along the first side
            s = ((q[1] - p[1]) * u[0] - (q[0] - p[0]) * u[1]) / den    # from the cut backward along the second
            if min(t, s) <= EPS or max(t, s) > 2 * total:
                continue
            owners = [r for k in cut for r in cover.get(k, [])]
            given = [r for r in owners if not r["fill"]]
            if given:
                key = (row["name"], other["name"])
                own[key] = max(own.get(key, (0.0,)), (total, at(p), at(q), given[0]["name"]))
                break
            if owners:
                # a boundary that curves or bends gently into the cut on one side only is the road's own line
                run = [i, *cut, j]
                sharp = [_angle(_unit(*edges[x]), _unit(*edges[y])) > SAME_DIRECTION_DEG for x, y in zip(run, run[1:])]
                if any(sharp) and ((row in owners and not any(sharp[:-1])) or (other in owners and not any(sharp[1:]))):
                    continue
                raise HeightRatioError(
                    f"The {total:.3f} m of the site outline from {at(p)} to {at(q)} could be a corner cut between roads "
                    f"{row['name']!r} and {other['name']!r}, but the fill of {owners[0]['name']!r} also runs along it. Ask "
                    "the user: for a corner cut, draw the fills along the two straight sides only; for a bend of the "
                    "road, give that road's frontage line.")
            found.append({"points": [p, *(edges[k][1] for k in cut)], "length": total,
                          "meet": (p[0] + u[0] * t, p[1] + u[1] * t), "before": row["name"], "after": other["name"],
                          "before_end": p, "after_start": q})
            for r in (row, other):
                r["warnings"].append(f"The {total:.3f} m of the site outline from {at(p)} to {at(q)} are taken as a corner "
                                     "cut: this road is run on to where the two roads meet. Confirm it.")
            break
    for names, (total, p, q, name) in own.items():
        for r in rows:
            if r["name"] in names:
                r["warnings"].append(f"The {total:.3f} m of the site outline from {p} to {q} are in the line given for "
                                     f"road {name!r}, so they are its frontage and not taken as a corner cut.")
    return found


# ---------------------------------------------------------------- the road fill against the site and its far side

def overlap_with_site(site: list[Ring], fill: list[Ring], gap: float, name: str) -> float:
    """Area of the fill inside the site. Refused when it goes in deeper than the tolerance."""
    both = pl.overlay(site + fill, lambda p: 1 if pl.in_rings(p, site) and pl.in_rings(p, fill) else None).get(1)
    if not both or both.area <= 1e-6:
        return 0.0
    closed = [r + r[:1] for r in site]
    deepest = max(distance(p, closed)[0] for ring in both.rings for p in ring)
    for ring in both.rings:   # a fill over a whole strip of the site has its corners on the outline
        deepest = max(deepest, abs(pl.ring_area(ring)) / (line_length(ring + ring[:1]) / 2))
    if deepest > gap + 1e-4:
        raise HeightRatioError(f"Road {name!r}: its fill covers {both.area:.2f} m2 of the site and goes {deepest:.3f} m or "
                               f"more into it, more than gap_m = {gap:g}. Ask the user which outline is right and redraw it.")
    return both.area


def _first_hit(q: Point, n: tuple, segments: list[tuple[Point, Point]], beyond: float) -> tuple[float, int] | None:
    best = None
    for k, (c, d) in enumerate(segments):
        ex, ey = d[0] - c[0], d[1] - c[1]
        den = n[0] * ey - n[1] * ex
        if abs(den) < 1e-12:
            continue
        t = ((c[0] - q[0]) * ey - (c[1] - q[1]) * ex) / den
        along = ((c[0] - q[0]) * n[1] - (c[1] - q[1]) * n[0]) / den
        if -1e-9 <= along <= 1 + 1e-9 and t > beyond and (best is None or t < best[0]):
            best = (t, k)
    return best


def far_side(fill: list[Ring], lines: list[list[Point]], gap: float) -> tuple[list[list[Point]], set]:
    """The edges of the fill that form the opposite road boundary, as whole lines, and the fill edges they consist
    of. Going round the fill from the site side there is an end, the opposite side, and the other end; the near side
    may run on past the site before the end. Where the ends lie is settled by what each edge faces across the road."""
    own = [s for line in lines for s in zip(line, line[1:])]
    segments = [s for ring in fill for s in _edges(ring)]
    start, out, used = 0, [], set()
    near_all = {k for k, s in enumerate(segments) if any(_along(a, b, [s], gap, False) for a, b in own)}

    def faces(k: int) -> int | None:
        """The edge across the road from the middle of edge k, when the two run roughly the same way."""
        c, d = segments[k]
        ux, uy, _ = _unit(c, d)
        hit = _first_hit(((c[0] + d[0]) / 2, (c[1] + d[1]) / 2), (-uy, ux), segments, EPS)
        if hit is None:
            return None
        turn = _angle((ux, uy), _unit(*segments[hit[1]]))
        return hit[1] if min(turn, 180 - turn) <= 45 else None

    seeds = set()
    for a, b in own:
        ux, uy, length = _unit(a, b)
        cuts = {0.0, length}
        for p, _ in segments:
            s = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
            if 1e-6 < s < length - 1e-6:
                cuts.add(s)
        cuts = sorted(cuts)
        for s1, s2 in zip(cuts, cuts[1:]):
            s = (s1 + s2) / 2
            hit = _first_hit((a[0] + ux * s, a[1] + uy * s), _normal(a, b), segments, gap)
            if hit:
                turn = _angle((ux, uy), _unit(*segments[hit[1]]))
                if min(turn, 180 - turn) <= 45:
                    seeds.add(hit[1])
    for ring in fill:
        count = len(ring)
        mine = range(start, start + count)
        start += count
        near = [k for k in mine if k in near_all]
        if pl.ring_area(ring) < 0 or not near:
            hit = [k for k in mine if k in seeds]
            used |= set(hit)
            out += [[segments[k][0], segments[k][1]] for k in hit]
            continue
        # the runs of the ring between near edges
        first = near[0] - mine[0]
        order = [mine[(first + m) % count] for m in range(count)]
        runs: list[list[int]] = [[]]
        for k in order:
            if k in near_all:
                runs.append([])
            else:
                runs[-1].append(k)
        for run in runs:
            hits = [m for m, k in enumerate(run) if k in seeds]
            if not hits:
                continue
            lo, hi = hits[0], hits[-1]

            def end(rest: list[int], seen: list[int]) -> int:
                """How many of the edges after the last seen one still belong to the far side."""
                best = (-1.0, 0)
                size = [math.dist(*segments[k]) for k in rest]
                faced = [faces(k) for k in rest]
                for cap in range(len(rest)):           # edge `cap` is the end of the fill
                    for width in (1, 0):               # or the fill ends in a point before it
                        far = set(rest[:cap]) | set(seen)
                        beyond = near_all | set(rest[cap + width:])
                        score = sum(w for m, (w, f) in enumerate(zip(size, faced))
                                    if (m < cap and f in beyond) or (m >= cap + width and f in far))
                        if score > best[0] + EPS:
                            best = (score, cap)
                return best[1]

            seen = run[lo:hi + 1]
            after = end(run[hi + 1:], seen)
            before = end(run[:lo][::-1], seen)
            far = run[lo - before:hi + 1 + after]
            used |= set(far)
            out.append([segments[far[0]][0], *(segments[k][1] for k in far)])
    return [clean_line(line) for line in out], used


# ---------------------------------------------------------------- road width between two boundary lines

def measure_width(lines: list[list[Point]], segments: list[tuple[Point, Point]], counts: set | None,
                  gap: float = GAP_M) -> dict:
    """Width across the road, square to each piece of the site-side line, to the first edge beyond `gap`. An edge
    that is not in `counts` (the end of a fill) is no opposite boundary. Width changes linearly between the stations,
    so least, greatest and mean are exact for straight edges."""
    least = greatest = None
    area = covered = uncovered = 0.0
    opposite: list[list[Point]] = []
    for line in lines:
        hits: list[Point] = []
        for a, b in zip(line, line[1:]):
            n = _normal(a, b)
            ux, uy, length = _unit(a, b)
            if length <= 2e-6:
                continue
            marks = {1e-7, length - 1e-7}
            for seg in segments:
                for q in seg:
                    s = (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
                    if 2e-7 < s < length - 2e-7:
                        marks |= {s - 1e-7, s + 1e-7}
            before = None
            for s in sorted(marks):
                q = (a[0] + ux * s, a[1] + uy * s)
                found = _first_hit(q, n, segments, gap)
                width = found[0] if found and (counts is None or found[1] in counts) else None
                if width is not None:
                    hit = (q[0] + n[0] * width, q[1] + n[1] * width)
                    hits.append(hit)
                    if least is None or width < least[0] - 1e-9:
                        least = (width, q, hit)
                    if greatest is None or width > greatest[0] + 1e-9:
                        greatest = (width, q, hit)
                if before is not None:
                    if width is not None and before[1] is not None:
                        area += (width + before[1]) / 2 * (s - before[0])
                        covered += s - before[0]
                    else:
                        uncovered += s - before[0]
                before = (s, width)
        if hits:
            opposite.append(clean_line(hits))
    return {"least": least, "greatest": greatest, "mean": area / covered if covered > EPS else None,
            "measured_length": covered, "no_opposite_length": uncovered if uncovered > 1e-5 else 0.0,
            "hits": [line for line in opposite if len(line) >= 2]}


def whole_fill_mean(rings: list[Ring]) -> float | None:
    """Mean width of a long fill as area / length, with the length of the rectangle of the same area and perimeter.
    Exact for a rectangle; an estimate for anything else."""
    area = abs(sum(pl.ring_area(r) for r in rings))
    around = sum(math.dist(a, b) for a, b in zip(rings[0], rings[0][1:] + rings[0][:1]))
    root = around * around - 16 * area
    if area <= EPS or root < 0:
        return None
    return area / ((around + math.sqrt(root)) / 4)


# ---------------------------------------------------------------- one road drawn as several fills

def _apart(a: list[Ring], b: list[Ring]) -> float:
    """Least distance between two fills; 0 when they touch or overlap."""
    if any(pl.in_rings(p, b) for p in a[0]) or any(pl.in_rings(p, a) for p in b[0]):
        return 0.0
    best = math.inf
    for one, other in ((a, b), (b, a)):
        closed = [r + r[:1] for r in other]
        for ring in one:
            for p in ring:
                best = min(best, distance(p, closed)[0])
    return best


def merge_fills(pieces: list[list[Ring]], gap: float = GAP_M, name: str = "") -> tuple[list[Ring], dict]:
    """One road area from several fills (a road is often several parcels). Fills that touch, overlap or lie within
    `gap` of each other are joined, the gap between facing edges filled. Fills further apart are not left out: the
    call is refused and names them, so the user can confirm."""
    count = len(pieces)
    group = list(range(count))
    apart = {(i, j): _apart(pieces[i], pieces[j]) for i in range(count) for j in range(i + 1, count)}
    for (i, j), d in apart.items():
        if d <= gap + EPS:
            group = [group[i] if g == group[j] else g for g in group]
    if len(set(group)) > 1:
        rest = [(d, i, j) for (i, j), d in apart.items() if group[i] != group[j]]
        d, i, j = min(rest)
        groups = [[n + 1 for n in range(count) if group[n] == g] for g in sorted(set(group))]
        raise HeightRatioError(
            f"Road {name!r}: its {count} fills do not join into one area. Groups of fills that join (numbered in the "
            f"order given): {groups}. The nearest two groups are {d:.3f} m apart (fills {i + 1} and {j + 1}), more "
            f"than gap_m = {gap:g}. Nothing was left out or guessed: ask the user whether these are one road (then "
            "redraw the fills to meet, or raise gap_m) or separate roads (then give each its own name).")
    bridges: list[list[Ring]] = []
    widest = 0.0
    for (i, j), d in apart.items():
        if d > gap + EPS:
            continue
        for ring_a in pieces[i]:
            for a1, a2 in zip(ring_a, ring_a[1:] + ring_a[:1]):
                ux, uy, length = _unit(a1, a2)
                for ring_b in pieces[j]:
                    for b1, b2 in zip(ring_b, ring_b[1:] + ring_b[:1]):
                        s1 = (b1[0] - a1[0]) * ux + (b1[1] - a1[1]) * uy
                        s2 = (b2[0] - a1[0]) * ux + (b2[1] - a1[1]) * uy
                        lo, hi = max(0.0, min(s1, s2)), min(length, max(s1, s2))
                        if hi - lo <= EPS or abs(s2 - s1) <= EPS:
                            continue
                        on_a = [(a1[0] + ux * s, a1[1] + uy * s) for s in (lo, hi)]
                        on_b = [(b1[0] + (b2[0] - b1[0]) * (s - s1) / (s2 - s1),
                                 b1[1] + (b2[1] - b1[1]) * (s - s1) / (s2 - s1)) for s in (lo, hi)]
                        gaps = [math.dist(p, q) for p, q in zip(on_a, on_b)]
                        if max(gaps) <= gap + EPS and max(gaps) > pl.TOL:
                            bridges.append([[on_a[0], on_a[1], on_b[1], on_b[0]]])
                            widest = max(widest, max(gaps))
    everything = pieces + bridges
    shape = pl.overlay(_rings_of(everything), lambda p: 1 if pl.in_any(p, everything) else None)[1]
    info = {"fills": count, "joined_into_one_area": True, "widest_gap_closed": widest,
            "area": shape.area, "outlines": sum(pl.ring_area(r) > 0 for r in shape.rings)}
    return shape.rings, info


# ---------------------------------------------------------------- roads

@dataclass
class Road:
    name: str
    lines: list[list[Point]]                  # site-side boundary (building line), as used for the check
    width: float                              # adopted W / Sw
    length: float                             # adopted L
    normals: list[list[tuple]]                # outward unit normal of every piece of every line
    opposite: list[list[Point]] | None = None  # opposite boundary line when its shape is used
    offset: float = 0.0                       # the fill lies at most this far off the site edge
    gap: float = GAP_M                        # the tolerance the boundary line was read with
    polygon: list[Ring] | None = None         # road area when a fill gives it and the adopted width follows the fill
    shadow_lines: list[list[Point]] = field(default_factory=list)  # boundary run on to the corner meets, for the strip
    open_space_opposite: bool = False
    extra_width: float = 0.0
    excluded: bool = False
    info: dict = field(default_factory=dict)


def survey_roads(site: list[Ring], specs: list[dict], gap: float = GAP_M, chamfer_max: float = CHAMFER_MAX_M,
                 length_basis: str = "extended", world: Callable = lambda p: [p[0], p[1]]) -> list[Road]:
    """Read every road from its fill or from the lines given, measure it, and settle the values the check uses.
    spec: name, polygon (rings) or frontage (lines) with optional opposite (lines), legal_width, width_basis
    (least | mean | whole_mean), polygons (several fills of one road, joined here), straighten, other_side_width, open_space_opposite, extra_width, exclude."""
    if length_basis not in ("extended", "actual"):
        raise HeightRatioError("length_basis is 'extended' (to where the two road lines meet) or 'actual'.")
    names = [s.get("name") for s in specs]
    if len(set(names)) != len(names) or not all(names):
        raise HeightRatioError("Every road needs its own name.")
    merged: dict[str, dict] = {}
    specs = [dict(s) for s in specs]
    for spec in specs:
        pieces = spec.pop("polygons", None)
        if pieces and len(pieces) > 1:
            spec["polygon"], merged[spec["name"]] = merge_fills(pieces, gap, spec["name"])
        elif pieces:
            spec["polygon"] = pieces[0]
    for spec in specs:
        name = spec["name"]
        if spec.get("frontage"):
            spec["frontage"] = [clean_line(line) for line in spec["frontage"]]
            if any(len(line) < 2 for line in spec["frontage"]):
                raise HeightRatioError(f"Road {name!r}: a boundary line needs at least two different points.")
        elif not spec.get("polygon"):
            raise HeightRatioError(f"Road {name!r} needs a fill (polygon) or a site-side boundary line (frontage).")
        if spec.get("polygon"):
            spec["polygon"] = _oriented(spec["polygon"])
            spec["overlap"] = overlap_with_site(site, spec["polygon"], gap, name)
    fronts, chamfers = front_lines(site[0], specs, gap, chamfer_max, world)
    roads = []
    for spec, front in zip(specs, fronts):
        name, warnings = spec["name"], list(front["warnings"])
        polygon = spec.get("polygon")
        info: dict = {"name": name, "source": "fill" if polygon else "lines"}
        if name in merged:
            info["merged_fills"] = merged[name]
            if merged[name]["widest_gap_closed"] > 0:
                warnings.append(f"This road is drawn as {merged[name]['fills']} fills with gaps up to "
                                f"{merged[name]['widest_gap_closed']:.3f} m between them; the gaps were closed and "
                                "the fills taken as one road. Confirm that they are one road.")
            if merged[name]["outlines"] > 1:
                warnings.append("The joined fills still form more than one outline (they meet only near a corner); "
                                "check the fills.")
        if spec.get("frontage"):
            info["source"] = "lines"
        lines = [clean_line(line) for line in front["lines"]]
        if spec.get("overlap", 0) > 0.01:
            warnings.append(f"The fill covers {spec['overlap']:.2f} m2 of the site, within the tolerance. Nothing inside the "
                            "site counts as road.")
        mine = [c for c in chamfers if name in (c["before"], c["after"])]
        actual = sum(line_length(line) for line in lines)
        longer, shadow_lines = actual, [list(line) for line in lines]
        for c in mine:
            for line in shadow_lines:
                if name == c["before"] and math.dist(line[-1], c["before_end"]) <= pl.TOL:
                    longer += math.dist(line[-1], c["meet"])
                    line[-1] = c["meet"]
                if name == c["after"] and math.dist(line[0], c["after_start"]) <= pl.TOL:
                    longer += math.dist(line[0], c["meet"])
                    line[0] = c["meet"]
        targets: list[tuple[Point, Point]] = []
        opposite: list[list[Point]] = []
        counts, beyond = None, EPS
        if spec.get("opposite"):
            opposite = [clean_line(line) for line in spec["opposite"]]
            targets = [s for line in opposite for s in zip(line, line[1:])]
        elif polygon:
            targets = [s for ring in polygon for s in _edges(ring)]
            opposite, counts = far_side(polygon, lines, gap)
            beyond = gap
        straight = None
        if len(lines) == 1 and len(lines[0]) > 2:
            chord = [lines[0][0], lines[0][-1]]
            straight = {"line": chord, "length": line_length(chord),
                        "largest_offset": max(distance(p, [extend(chord, 1e4)])[0] for p in lines[0])}
        measured = None
        straight_measured = None
        if targets:
            measured = measure_width(lines, targets, counts, beyond)
            if measured["least"] is None:
                raise HeightRatioError(f"Road {name!r}: no opposite boundary was found square to its site-side line. "
                                       "Give the opposite boundary line or the width.")
            if straight:
                straight_measured = measure_width([straight["line"]],
                                                  [(line[0], line[-1]) for line in measured["hits"]], None, EPS)
                straight["width"] = straight_measured["mean"]
        if spec.get("straighten"):
            if not straight:
                raise HeightRatioError(f"Road {name!r}: its site-side line is already straight, or it is in several "
                                       "pieces; straighten does not apply.")
            lines = shadow_lines = [straight["line"]]
            actual = longer = straight["length"]
        requested_basis = spec.get("width_basis")
        basis = requested_basis or "least"
        values = {"least": measured["least"][0] if measured else None, "mean": measured["mean"] if measured else None,
                  "whole_mean": whole_fill_mean(polygon) if polygon else None}
        width_measurement = straight_measured if spec.get("straighten") else measured
        if spec.get("straighten") and straight["width"] is not None:
            values = {"least": straight["width"], "mean": straight["width"], "whole_mean": values["whole_mean"]}
        if basis not in values:
            raise HeightRatioError("width_basis is one of: least, mean, whole_mean.")
        legal = spec.get("legal_width")
        if legal is not None:
            if not (isinstance(legal, (int, float)) and math.isfinite(legal) and legal > 0):
                raise HeightRatioError(f"Road {name!r}: legal_width must be a positive number of metres.")
            width, basis_text = float(legal), "given by the user"
            if measured and not (values["least"] - WIDTH_TOLERANCE_M <= width
                                 <= measured["greatest"][0] + WIDTH_TOLERANCE_M):
                warnings.append(f"The given width {width:g} m is outside what the shapes measure "
                                f"({values['least']:.3f} to {measured['greatest'][0]:.3f} m). The given width is used.")
        elif values[basis] is not None:
            width, basis_text = values[basis], f"estimated from the shapes ({basis}); not the legal width"
            if not requested_basis and not spec.get("exclude") and width_measurement and width_measurement["least"]:
                narrowest = width_measurement["least"][0]
                widest = width_measurement["greatest"][0]
                if widest - narrowest > WIDTH_TOLERANCE_M + 1e-9:
                    choices = {key: value for key, value in values.items() if value is not None}
                    info["width_choices"] = choices | {"narrowest": narrowest, "widest": widest}
                    basis_text += "; provisional pending the user's width choice"
            if "width_choices" in info:
                warnings.append("The road list shows a provisional width from the shapes. Choose width_basis or give "
                                "legal_width before the review.")
            else:
                warnings.append("No legal width was given. The width measured from the shapes is used, which is not the "
                                "legal road width (building line designation, planned road, setback of an existing lane, "
                                "wall line). Results for this road are estimates from the shapes.")
        else:
            raise HeightRatioError(f"Road {name!r}: give legal_width, an opposite boundary line, or a fill.")
        other = spec.get("other_side_width")
        if other:
            info["article_14_item_5"] = {"near_side_width": width, "other_side_width": other,
                                         "sum": width + other, "cap_twice_near": 2 * width}
            width = min(width + other, 2 * width)
        if measured:
            if measured["no_opposite_length"]:
                warnings.append(f"Along {measured['no_opposite_length']:.2f} m of the site-side line no opposite "
                                "boundary was found (a junction or open land may face it); that stretch is left out "
                                "of the measured widths.")
            if measured["greatest"][0] > 1.5 * measured["least"][0]:
                warnings.append("The measured width varies by more than half. The fill may include a junction or "
                                "another road, or the road tapers: check which width applies.")
        if any(0 < _angle(_unit(a, b), _unit(b, c)) <= CURVE_TURN_DEG and _angle(_unit(b, c), _unit(c, d)) <= CURVE_TURN_DEG
               for line in lines for a, b, c, d in zip(line, line[1:], line[2:], line[3:])):
            warnings.append("The frontage curves. Its shadow is cast in a limited number of directions, so As comes out a "
                            "little low: near the limit, run again with a smaller arc_sagitta_m or check it by hand.")
        use_shape = legal is None and not spec.get("straighten") and not other
        normals = [[_normal(a, b) for a, b in zip(line, line[1:])] for line in lines]
        info |= {"lines": lines, "length_actual": actual, "length_to_corner_meet": longer,
                 "left_out": [{"points": [p.a, p.b], "length": p.length} for p in front["dropped"]],
                 "overlap_with_site": spec.get("overlap", 0.0),
                 "chamfers": [{"points": c["points"], "length": c["length"], "meet": c["meet"]} for c in mine],
                 "measured": measured and {**{k: {"width": measured[k][0], "at": measured[k][1],
                                                  "opposite_at": measured[k][2]} for k in ("least", "greatest")},
                                           "mean_along_site": measured["mean"], "whole_fill_mean": values["whole_mean"],
                                           "no_opposite_length": measured["no_opposite_length"],
                                           "opposite": opposite},
                 "straightened": straight, "width": width, "width_basis": basis_text,
                 "estimated_from_shapes": legal is None, "warnings": warnings}
        roads.append(Road(name=name, lines=lines, width=width, length=longer if length_basis == "extended" else actual,
                          normals=normals, opposite=opposite if measured and use_shape else None,
                          polygon=polygon if use_shape and polygon else None, offset=front["off"], gap=gap,
                          shadow_lines=shadow_lines
                          if length_basis == "extended" else lines, open_space_opposite=bool(spec.get("open_space_opposite")),
                          extra_width=float(spec.get("extra_width") or 0.0), excluded=bool(spec.get("exclude")),
                          info=info))
    return roads


# ---------------------------------------------------------------- 第 16 條: which road governs which part of the site

def rank_roads(roads: list[Road], order: list[str] | None = None) -> tuple[list[Road], list[str]]:
    """Widest first. Roads of one width keep the order given, with a warning, unless `order` names them all."""
    used = [r for r in roads if not r.excluded]
    if not used:
        raise HeightRatioError("Every road is excluded; at least one road must remain.")
    if order:
        by_name = {r.name: r for r in used}
        if sorted(order) != sorted(by_name):
            raise HeightRatioError("road_order must name every road that is not excluded, once.")
        return [by_name[n] for n in order], []
    ranked: list[Road] = []
    ties = []
    rest = list(used)
    while rest:   # widths that differ only by drawing or rounding error are equal, and the order given decides
        widest = max(r.width for r in rest)
        same = [r for r in rest if r.width >= widest - EQUAL_WIDTH_M]
        ties += [f"{a.name} and {b.name} are both {round(a.width, 3):g} m wide" for a, b in zip(same, same[1:])]
        ranked += same
        rest = [r for r in rest if r not in same]
    return ranked, ([f"Roads of equal width: {'; '.join(ties)}. 第 16 條 does not say which comes first; they are "
                     "taken in the order given. Pass road_order to choose."] if ties else [])


@dataclass
class Zoning:
    site: list[Ring]
    roads: list[Road]
    reach: float
    bands: list[list[list[Ring]]]
    centres: list[list[list[Ring]]]
    scope: str
    rings: list[Ring]

    def label(self, p: Point):
        if not pl.in_rings(p, self.site):
            return None
        if len(self.roads) == 1:
            return 0, "only_road"
        if pl.in_any(p, self.bands[0]):
            return 0, "within_widest"
        near = [pl.in_any(p, c) for c in self.centres]
        if not any(near[1:]):
            return 0, "beyond_all"
        for n in range(1, len(self.roads)):
            if pl.in_any(p, self.bands[n]) and (self.scope == "any" or near[n]):
                return n, "within_next"
        return 0, "left_in_centre_bands"


def zoning(site: list[Ring], ranked: list[Road], centre_depth: float = 10.0, factor: float = 2.0,
           max_depth: float = 30.0, scope: str = "any", sagitta: float = SAGITTA_M) -> Zoning:
    if scope not in ("any", "own"):
        raise HeightRatioError("centre_band_scope is 'any' (as in 圖 16-(1)) or 'own'.")
    xs, ys = [p[0] for r in site for p in r], [p[1] for r in site for p in r]
    reach = 4 * (max(xs) - min(xs) + max(ys) - min(ys)) + 4 * max_depth + 100
    bands, centres = [], []
    for road in ranked:
        lines = [extend(line, reach) for line in road.lines]
        bands.append(band(lines, min(factor * road.width, max_depth), sagitta))
        centres.append(band(lines, centre_depth - road.width / 2, sagitta))
    rings = list(site)
    if len(ranked) > 1:
        rings += [r for pieces in bands + centres[1:] for r in _rings_of(pieces)]
    return Zoning(site, ranked, reach, bands, centres, scope, rings)


def zone_shapes(z: Zoning) -> dict:
    return pl.overlay(z.rings, z.label)


# ---------------------------------------------------------------- building parts against the slope lines

def _polygons(shape: pl.Shape, world: Callable) -> list[dict]:
    return [{"outline": [world(p) for p in poly["outline"]], "holes": [[world(p) for p in h] for h in poly["holes"]]}
            for poly in shape.polygons()]


def part_pieces(z: Zoning, part: list[Ring]) -> dict:
    """The part cut by the zones: {(road rank, kind): Shape}, and under None what lies outside the site."""
    return pl.overlay(z.rings + part, lambda p: (z.label(p) or "outside") if pl.in_rings(p, part) else None)


def check_points(z: Zoning, rank: int, rings: list[Ring], height: float, ratio: float | None,
                 world: Callable) -> list[dict]:
    """One piece of a part against the road that governs it: at every corner, and where an edge comes nearest to
    the boundary line or to the opposite one between two corners."""
    road = z.roads[rank]
    lines = [extend(line, z.reach) for line in road.lines]
    opposite = [extend(line, z.reach) for line in road.opposite] if road.opposite else None
    points = {}
    for ring in rings:
        for p in nearest_points(ring, lines) + (nearest_points(ring, opposite) if opposite and ratio is not None else []):
            points.setdefault((round(p[0], 7), round(p[1], 7)), p)
    out = []
    for p in points.values():
        d = distance(p, lines)[0]
        row = {"point": world(p), "height": height, "road": road.name, "D": d,
               "art164": {"allowed": SLOPE * (road.width + d), "margin": SLOPE * (road.width + d) - height},
               "art14": {"allowed": 1.5 * road.width + 6, "margin": 1.5 * road.width + 6 - height}}
        if ratio is not None:
            across = (distance(p, opposite)[0] if opposite else d + road.width) + road.extra_width
            row["opposite_ratio"] = {"distance": across, "allowed": ratio * across, "margin": ratio * across - height}
        out.append(row)
    return out


def near_centre_line(z: Zoning, rank: int, kind: str, rings: list[Ring], height: float) -> dict | None:
    """第 14 條第 2 項: at most 9 m within 3.5 m of the centre line of a road under 7 m. 圖 16-(2) draws that strip along
    every such road through the whole land of the other roads, also where another road governs; inside the depth of
    the widest road it draws none but the widest road's own."""
    own_only = kind in ("only_road", "within_widest")
    rows = []
    for n, road in enumerate(z.roads):
        depth = 3.5 - road.width / 2
        if road.width >= 7 - 1e-9 or (own_only and n != rank):
            continue
        lines = [extend(line, z.reach) for line in road.lines]
        away = min(distance(p, lines)[0] for ring in rings for p in nearest_points(ring, lines))
        reached = away < depth - EPS
        rows.append({"road": road.name, "depth_from_boundary": depth, "D": away, "part_reaches_it": reached,
                     "allowed": 9.0, "within_limit": (height <= 9 + EPS) if reached else None})
    if not rows:
        return None
    own = z.roads[rank].name
    first = min(rows, key=lambda r: (not r["part_reaches_it"], r["road"] != own))
    return first | {"roads": rows}


# ---------------------------------------------------------------- 第 164 條: shadow on the road

def sweep(rings: list[Ring], vector: tuple[float, float]) -> list[list[Ring]]:
    """Everything a shape passes over when moved along a vector, as pieces that may overlap."""
    vx, vy = vector
    moved = [[(x + vx, y + vy) for x, y in ring] for ring in rings]
    pieces = [rings, moved]
    for ring in rings:
        for a, b in zip(ring, ring[1:] + ring[:1]):
            pieces.append([[a, b, (b[0] + vx, b[1] + vy), (a[0] + vx, a[1] + vy)]])
    return pieces


def beyond_ends(road: Road) -> tuple[list[list[Ring]], list[list[Ring]]]:
    """Past the ends of the boundary line, the slivers between the line run on and the near side of the fill: those
    on the road side and those on the site side. Only as long as the fill is drawn, and at most `offset` wide; the
    near side of the site itself is followed to its own end, where a slight turn takes it a little further off."""
    short, over = [], []
    reach = max(math.dist(p, line[0]) + line_length(line) for line in road.lines for ring in road.polygon for p in ring)
    for line in road.lines:
        longer = extend(line, reach)
        for a, b, own in ((longer[0], line[0], line[:2]), (line[-1], longer[-1], line[-2:])):
            (ux, uy, _), (nx, ny) = _unit(a, b), _normal(a, b)
            for segment in (s for ring in road.polygon for s in _edges(ring)):
                limit = road.gap if _along(*own, [segment], road.gap, False) else road.offset
                for s in _along(a, b, [segment], limit, False):
                    quad = []
                    for at in (s.lo, s.hi):
                        p = (a[0] + ux * at, a[1] + uy * at)
                        hit = _first_hit((p[0] - nx, p[1] - ny), (nx, ny), [segment], 0.0)
                        away = hit[0] - 1 if hit else 0.0
                        quad.append((p, (p[0] + nx * away, p[1] + ny * away), away))
                    (p, p2, d1), (q, q2, d2) = quad
                    if max(abs(d1), abs(d2)) > EPS:
                        (short if d1 + d2 > 0 else over).append([[p, q, q2, p2]])
    return short, over


def road_region(road: Road, site: list[Ring], sagitta: float = SAGITTA_M) -> tuple[list[list[Ring]], list[list[Ring]], str]:
    """Where a shadow counts as lying on this road, and what is taken out of it: the fill as drawn, with the sliver
    between the boundary line and a near side drawn a little short of it or past it put right. Nothing else of the
    fill changes, so islands and notches stay open."""
    if road.polygon:
        pieces, without = [road.polygon], [site]
        if road.offset > EPS:
            pieces += [piece for line in road.lines for piece in strip(line, road.offset, -1, sagitta)]
            short, over = beyond_ends(road)
            pieces += short
            without += over
        return pieces, without, "the road fill outside the site"
    pieces = [piece for line in road.shadow_lines for piece in strip(line, road.width, -1, sagitta)]
    return pieces, [], "a strip of the adopted width along the site-side line"


def shadow(road: Road, casters: list[tuple[list[Ring], float]], reach: float, world: Callable,
           counted: tuple[list[list[Ring]], list[list[Ring]], str]) -> dict:
    """Shadow area on one road. casters: (rings, height) of every part, or piece of a part, that casts on it. counted: the
    road_region of this road."""
    region, without, source = counted
    lines = [extend(line, reach) for line in road.lines]
    directions: list[tuple] = []
    for n in (n for line in road.normals for n in line):
        if not any(abs(n[0] - m[0]) + abs(n[1] - m[1]) < 1e-9 for m in directions):
            directions.append(n)
    pieces: list[list[Ring]] = []
    deepest = None
    for rings, height in casters:
        nearest = math.inf
        for p in (p for ring in rings for p in nearest_points(ring, lines)):
            away = distance(p, lines)[0]
            nearest = min(nearest, away)
            if deepest is None or height / SLOPE - away > deepest[0]:
                deepest = (height / SLOPE - away, p, height)
        if height / SLOPE - nearest > EPS:
            for n in directions:
                pieces += sweep(rings, (n[0] * height / SLOPE, n[1] * height / SLOPE))
    shape = None
    if pieces:
        shape = pl.overlay(_rings_of(region) + _rings_of(pieces) + _rings_of(without),
                           lambda p: "shadow" if pl.in_any(p, region) and not pl.in_any(p, without)
                           and pl.in_any(p, pieces) else None).get("shadow")
    area = shape.area if shape else 0.0
    limit = road.length * road.width / 2 * (2 if road.open_space_opposite else 1)
    out = {"road": road.name, "As": area, "L": road.length, "Sw": road.width, "limit": limit,
           "limit_formula": "L x Sw" if road.open_space_opposite else "L x Sw / 2",
           "open_space_opposite_doubled": road.open_space_opposite, "margin": limit - area,
           "within_limit": limit - area >= -EPS, "counted_on": source, "directions": len(directions),
           "polygons": _polygons(shape, world) if shape else []}
    if deepest:
        out["deepest"] = {"depth_beyond_building_line": deepest[0], "point": world(deepest[1]), "height": deepest[2],
                          "beyond_opposite_boundary": deepest[0] > road.width + EPS,
                          "over_by": max(0.0, deepest[0] - road.width)}
    return out


# ---------------------------------------------------------------- the whole review

NOT_CHECKED = [
    "第 15 條 (permanent open space beside or across the road) is not calculated. It matters when the site adjoins or "
    "faces a park, square, river, green belt or similar land; 第 166 條 leaves it out in volume-controlled districts.",
    "第 19 條 (site at the end of a road) is not calculated. Say so if a road ends at the site.",
    "第 23 條 (residential districts: 21 m and 7 storeys) and 第 24 條 (36 m and 12 storeys where volume is not "
    "controlled) are not calculated. 第 166 條 leaves 第 23 條 out in volume-controlled districts.",
    "第 14 條第 1 項各款 (wall line, roundabout, private access way, green belt or river in the road) and 第 8 條 "
    "(existing lanes) are applied only as the user states them: through legal_width, other_side_width and exclude.",
    "Building height and what counts toward it (第 1 條第 9 款: roof structures, parapets up to 1.5 m, pitched roofs) "
    "and the site ground level (第 1 條第 8 款) are the user's figures; the tool does not judge them.",
    "Urban plan documents and local ordinances can set other limits; they are not read.",
]


def _out(value, world: Callable):
    if isinstance(value, tuple) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value):
        return world(value)
    if isinstance(value, dict):
        return {k: _out(v, world) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_out(v, world) for v in value]
    return value


def _worst(rows: list[dict], key: str) -> dict | None:
    rows = [r for r in rows if key in r]
    if not rows:
        return None
    r = min(rows, key=lambda r: r[key]["margin"])
    return {"point": r["point"], "road": r["road"], "D": r["D"], "height": r["height"], **r[key],
            "within_limit": r[key]["margin"] >= -EPS}


def review(site: list[Ring], road_specs: list[dict], parts: list[dict], *, volume_control: bool, method_15: str,
           ratio: float | None = None, centre_depth: float = 10.0, max_depth: float = 30.0, factor: float = 2.0,
           scope: str = "any", road_order: list[str] | None = None, gap: float = GAP_M,
           chamfer_max: float = CHAMFER_MAX_M, length_basis: str = "extended", sagitta: float = SAGITTA_M,
           world: Callable = lambda p: [p[0], p[1]], roads_only: bool = False, ask_width_choice: bool = False,
           geometry: dict | None = None) -> dict:
    """parts: [{"name", "rings", "height"}]. Returns plain data; nothing in it is a ruling on the code.

    geometry is for the drawing tool only: a dict that is filled with what this calculation was made with, near the origin
    and before world() rounds it: "review" (the same data as returned), "site", "parts" and "regions" (road_region by road)."""
    if method_15 not in ("article14", "opposite_ratio", "both", "none"):
        raise HeightRatioError("method_15 is one of: article14, opposite_ratio, both, none.")
    use_ratio = method_15 in ("opposite_ratio", "both")
    if use_ratio and not (isinstance(ratio, (int, float)) and math.isfinite(ratio) and ratio > 0):
        raise HeightRatioError("The opposite-boundary method needs ratio (for example 1.5 for 臺北市住宅區).")
    site = _oriented(site)
    roads = survey_roads(site, road_specs, gap, chamfer_max, length_basis, world)
    ranked, warnings = rank_roads(roads, road_order)
    out: dict = {"roads": [r.info | {"excluded": r.excluded, "L": r.length,
                                                  "rank": ranked.index(r) + 1 if r in ranked else None}
                           for r in roads],
                 "ranking": [r.name for r in ranked], "warnings": warnings, "length_basis": length_basis}
    if roads_only or (ask_width_choice and any("width_choices" in r.info for r in roads)):
        return _out(out, world)

    def here(p: Point) -> Point:                  # points stay as calculated; world() is applied once, to the whole answer
        return p[0], p[1]
    regions = {r.name: road_region(r, site, sagitta) for r in roads if r in ranked or geometry is not None}
    z = zoning(site, ranked, centre_depth, factor, max_depth, scope, sagitta)
    shapes = zone_shapes(z)
    out["site_area"] = sum(s.area for s in shapes.values())
    out["zones"] = [{"road": ranked[rank].name, "rank": rank + 1, "kind": kind, "area": shape.area,
                     "polygons": _polygons(shape, here)} for (rank, kind), shape in sorted(shapes.items())]
    left = shapes.get((0, "left_in_centre_bands"))
    if left:
        out["differs_from_knowledge_base"] = {
            "area": left.area, "given_to": ranked[0].name, "knowledge_base_gives_to": ranked[-1].name,
            "why": "This land lies within the centre-line depth of another road but beyond twice the width of every "
                   "such road. 第 16 條第 3 款 gives land outside the first two items to the widest road, which is "
                   "what is done here; the knowledge base gives what is left to the last road."}
    part_rows, by_zone = [], {n: [] for n in range(len(ranked))}
    for part in parts:
        height = part["height"]
        if not (isinstance(height, (int, float)) and math.isfinite(height) and height > 0):
            raise HeightRatioError(f"Part {part['name']!r}: height must be a positive number of metres above the "
                                   "site ground level.")
        pieces = part_pieces(z, part["rings"])
        row = {"name": part["name"], "height": height, "pieces": [],
               "area_outside_site": pieces["outside"].area if "outside" in pieces else 0.0}
        if row["area_outside_site"] > 1e-4:
            warnings.append(f"Part {part['name']!r} lies partly outside the site ({row['area_outside_site']:.2f} m2); "
                            "that area is not checked.")
        every = []
        for key, shape in sorted((k, s) for k, s in pieces.items() if k != "outside"):
            rank, kind = key
            road = ranked[rank]
            points = check_points(z, rank, shape.rings, height, ratio if use_ratio else None, here)
            every += points
            by_zone[rank].append((shape.rings, height))
            piece = {"road": road.name, "zone": kind, "area": shape.area, "points": points,
                     "art164": _worst(points, "art164")}
            if method_15 in ("article14", "both"):
                piece["art14"] = _worst(points, "art14")
                limit = near_centre_line(z, rank, kind, shape.rings, height)
                if limit:
                    piece["art14_para2"] = limit
            if use_ratio:
                piece["opposite_ratio"] = _worst(points, "opposite_ratio")
            row["pieces"].append(piece)
        for key in ("art164", "art14", "opposite_ratio"):
            if any(key in p for p in every):
                row[key] = _worst(every, key)
        part_rows.append(row)
    out["parts"] = part_rows
    whole = [(p["rings"], p["height"]) for p in parts]
    checked = any(r["pieces"] for r in part_rows)
    if not checked:
        out["nothing_to_check"] = ("No building part was given." if not parts else
                                   "No building part lies on the site.") + " No height or shadow was checked."
        warnings.append(out["nothing_to_check"])

    def every_one(values) -> bool | None:
        return all(values) if checked else None

    out["art164"] = {
        "applies": "第九章 applies in volume-controlled districts (第 160 條)." if volume_control else
                   "The user says this is not a volume-controlled district; 第 164 條 is in 第九章, which applies to "
                   "volume-controlled districts (第 160 條). The figures are given for reference.",
        "formula": "H <= 3.6 (Sw + D); As <= L x Sw / 2",
        "slope_within_limit": every_one(r["art164"]["within_limit"] for r in part_rows if "art164" in r),
        "shadow": [shadow(ranked[n], by_zone[n], z.reach, here, regions[ranked[n].name]) for n in range(len(ranked))],
        "shadow_whole_building": [shadow(ranked[n], whole, z.reach, here, regions[ranked[n].name]) for n in range(len(ranked))]
        if len(ranked) > 1 else None,
        "shadow_basis": "Each road takes the shadow of the building parts in its own 第 16 條 zone. "
                        "shadow_whole_building casts every part on every road, which is stricter; the code does not "
                        "say which applies."}
    if not checked:
        for row in out["art164"]["shadow"]:
            row["within_limit"] = None
    if method_15 in ("article14", "both"):
        out["art14"] = {
            "applies": ("第 166 條 leaves 第 14 條第 1 項 (the 1.5 W + 6 limit) out in volume-controlled districts. It "
                        "names only 第 1 項; whether 第 2 項 (9 m within 3.5 m of the centre line of a road under 7 m) "
                        "still applies is for the architect to judge. Both are given for reference.")
            if volume_control else "The user says this is not a volume-controlled district; 第 14 條 applies.",
            "formula": "H <= 1.5 W + 6; where W < 7 m, H <= 9 m within 3.5 m of the road centre line (圖 16-(2): along every such road, "
                       "except inside the depth of the widest road)",
            "within_limit": every_one(r["art14"]["within_limit"] for r in part_rows if "art14" in r),
            "para2_within_limit": every_one(p["art14_para2"]["within_limit"] is not False
                                      for r in part_rows for p in r["pieces"] if "art14_para2" in p)}
    if use_ratio:
        out["opposite_ratio"] = {
            "ratio": ratio, "formula": "H <= ratio x least horizontal distance to the opposite road boundary",
            "within_limit": every_one(r["opposite_ratio"]["within_limit"] for r in part_rows if "opposite_ratio" in r),
            "note": "The ratio and whether this rule applies come from the local ordinance, as the user states them. "
                    "Where the opposite boundary is read from a fill the least distance to that line is used; where "
                    "a width is given the distance is D + width."}
    out["not_checked"] = NOT_CHECKED
    out["note"] = ("For the architect's judgement only; not a ruling on the code. Widths, heights, ground level and "
                   "which roads count are the user's figures or estimates from the shapes as marked.")
    if geometry is not None:
        geometry |= {"review": out, "site": site, "parts": parts, "regions": regions}
    return _out(out, world)
