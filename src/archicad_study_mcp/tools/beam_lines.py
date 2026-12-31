"""Beams drawn as two parallel lines, and the beam marks written next to them. Plain geometry in metres, no DXF and no
Archicad. Method: domain/dxf-column-beam-import-archicad.md.

The pairing takes this from the upstream audit reader (pair_beam_lines in dwg_audit_worker.py): two lines are one beam
when no other line lies between them and each is the other's nearest partner. The domain file lists the differences. What stays open is listed, never guessed."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

# Values recorded by the upstream method (to be checked by the user), in metres and degrees.
MIN_WIDTH_M, MAX_WIDTH_M = 0.1, 2.5
MIN_OVERLAP_M = 0.3
PARALLEL_DEG = 0.5
JOIN_M = 0.001  # touching pieces of one line, and equal distances
AXIS_DEG = 15.0  # a beam within this of the X or Y axis is an X or Y beam
COLUMN_MAX_M = 3.0  # the largest column side: a closed rectangle up to this may be a column
CORNER_COS = 0.05
MARK_REACH_M = 1.5  # X and Y beams: mark to axis
MARK_REFERENCES = 3  # so many of the nearest beams are shown for a mark whose place is not known
MARK_REACH_DIAGONAL_M = 0.5  # other beams: the same, plus half the width
UNSURE_RATIO = 2.0  # a beam up to this many times as far as the nearest may be meant too
AREA_STEP_M = 0.01  # how finely the place of a text is told apart; what is closer stays open
WIDTH_TOL_M = 0.005  # set by the project owner; upstream uses 6 mm
EPS = 1e-6

COLUMN_OUTLINE = "suspected column outline"
SMALL_RECTANGLE = "touches a small closed rectangle (column or opening)"
WALL_CORNER = "suspected wall: the double line turns a corner"
SEVERAL_PARTNERS = "could pair with more than one line"
UNPAIRED = "no partner"
END_CAP = "end cap"
SHORT = "too short"
NOT_PARALLEL = "the two sides are not parallel"


def is_finite(value) -> bool:
    """Whether this is a number a float can hold: no NaN, no infinity, no whole number beyond its range."""
    try:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:
        return False


def _angle_gap(a: float, b: float) -> float:
    """Degrees between two undirected directions."""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def angle_of(p, q) -> float:
    return math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180.0


def direction_of(angle: float) -> str:
    if _angle_gap(angle, 0.0) <= AXIS_DEG + EPS:
        return "x"
    return "y" if _angle_gap(angle, 90.0) <= AXIS_DEG + EPS else "diagonal"


def _point_to_segment(pt, a, b) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    ll = vx * vx + vy * vy
    s = 0.0 if ll == 0 else max(0.0, min(1.0, ((pt[0] - a[0]) * vx + (pt[1] - a[1]) * vy) / ll))
    return math.dist(pt, (a[0] + s * vx, a[1] + s * vy))


class _Groups:
    def __init__(self, n):
        self.up = list(range(n))

    def find(self, i):
        while self.up[i] != i:
            self.up[i] = self.up[self.up[i]]
            i = self.up[i]
        return i

    def join(self, i, j):
        self.up[self.find(i)] = self.find(j)

    def sets(self):
        out = defaultdict(list)
        for i in range(len(self.up)):
            out[self.find(i)].append(i)
        return list(out.values())


class _Ends:
    """Finds the lines that end at a point (within JOIN_M)."""

    def __init__(self, lines):
        self.cells = defaultdict(list)
        for i, l in enumerate(lines):
            for pt in (l["p"], l["q"]):
                self.cells[self._cell(pt)].append((i, pt))

    @staticmethod
    def _cell(pt):
        return math.floor(pt[0] / JOIN_M), math.floor(pt[1] / JOIN_M)

    def at(self, pt) -> set[int]:
        cx, cy = self._cell(pt)
        return {i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i, at in self.cells.get((cx + dx, cy + dy), ())
                if math.dist(at, pt) <= JOIN_M + EPS}


def _far_end(line, pt):
    return line["q"] if math.dist(line["p"], pt) <= math.dist(line["q"], pt) else line["p"]


def _square(a, b) -> bool:
    va, vb = [(l["q"][0] - l["p"][0], l["q"][1] - l["p"][1]) for l in (a, b)]
    return abs(va[0] * vb[0] + va[1] * vb[1]) <= CORNER_COS * math.hypot(*va) * math.hypot(*vb)


def _small_rectangles(lines) -> list[tuple[int, ...]]:
    """Four lines that close a rectangle with no side above COLUMN_MAX_M."""
    ends, found = _Ends(lines), {}
    small = [math.dist(l["p"], l["q"]) <= COLUMN_MAX_M + EPS for l in lines]

    def next_to(i, pt):
        return [k for k in ends.at(pt) if k != i and small[k] and _square(lines[i], lines[k])]

    for i, first in enumerate(lines):
        if not small[i]:
            continue
        for j in next_to(i, first["q"]):
            corner = _far_end(lines[j], first["q"])
            for k in next_to(j, corner):
                last = _far_end(lines[k], corner)
                if k == i:
                    continue
                for m in next_to(k, last):
                    if m not in (i, j) and math.dist(_far_end(lines[m], last), first["p"]) <= JOIN_M + EPS:
                        found.setdefault(frozenset((i, j, k, m)), (i, j, k, m))
    return list(found.values())


def _direction_groups(lines, tolerance) -> list[list[int]]:
    order = sorted(range(len(lines)), key=lambda i: angle_of(lines[i]["p"], lines[i]["q"]))
    angles = [angle_of(lines[i]["p"], lines[i]["q"]) for i in order]
    groups = []
    for i, a in zip(order, angles):
        if groups and a - groups[-1][-1][1] <= tolerance:
            groups[-1].append((i, a))
        else:
            groups.append([(i, a)])
    if len(groups) > 1 and groups[0][0][1] + 180.0 - groups[-1][-1][1] <= tolerance:
        groups[0] = groups.pop() + groups[0]
    return [[i for i, _ in g] for g in groups]


class _Frame:
    """One direction: u runs along the lines, c across them."""

    def __init__(self, lines, members):
        longest = max(members, key=lambda i: math.dist(lines[i]["p"], lines[i]["q"]))
        self.o, q = lines[longest]["p"], lines[longest]["q"]
        size = math.dist(self.o, q)
        self.d = ((q[0] - self.o[0]) / size, (q[1] - self.o[1]) / size)
        self.at = {}
        for i in members:
            a, b = sorted((self.uc(lines[i]["p"]), self.uc(lines[i]["q"])))
            self.at[i] = (*a, *b)

    def uc(self, p):
        x, y = p[0] - self.o[0], p[1] - self.o[1]
        return x * self.d[0] + y * self.d[1], y * self.d[0] - x * self.d[1]

    def xy(self, u, c):
        return self.o[0] + u * self.d[0] - c * self.d[1], self.o[1] + u * self.d[1] + c * self.d[0]

    def across(self, i, u):
        u0, c0, u1, c1 = self.at[i]
        return c0 + (c1 - c0) * (u - u0) / (u1 - u0)

    def slope(self, i):
        u0, c0, u1, c1 = self.at[i]
        return math.atan2(c1 - c0, u1 - u0)

    def neighbours(self, reach):
        """Every two members whose distance across can be at most reach."""
        span = {i: (min(r[1], r[3]), max(r[1], r[3])) for i, r in self.at.items()}
        order = sorted(span, key=lambda i: span[i][0])
        for n, i in enumerate(order):
            for j in order[n + 1:]:
                if span[j][0] > span[i][1] + reach:
                    break
                yield i, j


def _merge(lines, loop_of, tolerance) -> list[dict]:
    """Join touching or overlapping pieces of one straight line; a line drawn twice becomes one."""
    out = []
    for members in _direction_groups(lines, tolerance):
        f, groups = _Frame(lines, members), _Groups(len(lines))
        for i, j in f.neighbours(JOIN_M * 1.01):
            if loop_of.get(i) != loop_of.get(j) or abs(f.slope(i) - f.slope(j)) > math.radians(tolerance):
                continue
            lo, hi = max(f.at[i][0], f.at[j][0]), min(f.at[i][2], f.at[j][2])
            if lo - hi <= JOIN_M + EPS and abs(f.across(i, (lo + hi) / 2) - f.across(j, (lo + hi) / 2)) <= JOIN_M + EPS:
                groups.join(i, j)
        for g in groups.sets():
            g = [i for i in g if i in f.at]
            if not g:
                continue
            ends = sorted(e for i in g for e in (f.at[i][:2], f.at[i][2:]))
            a, b = f.xy(*ends[0]), f.xy(*ends[-1])
            straight = all(_point_to_segment(f.xy(*e), a, b) <= JOIN_M + EPS for e in ends)
            for part in ([g] if straight else [[i] for i in g]):
                p, q = (a, b) if straight and len(g) > 1 else (lines[part[0]]["p"], lines[part[0]]["q"])
                out.append({"p": p, "q": q, "ids": [x for i in part for x in lines[i]["ids"]], "loop": loop_of.get(part[0])})
    return out


def _candidates(lines, frames, ignored, min_width, max_width, min_overlap, tolerance):
    """Pairs with a beam's width and enough overlap: those with nothing between them, and the lines of the others."""
    found, blocked = [], set()
    for fi, f in enumerate(frames):
        near = defaultdict(list)
        for i, j in f.neighbours(max_width * 1.01):
            if i in ignored or j in ignored:
                continue
            near[i].append(j)
            near[j].append(i)
        for i in near:
            for j in near[i]:
                if j <= i:
                    continue
                lo, hi = max(f.at[i][0], f.at[j][0]), min(f.at[i][2], f.at[j][2])
                if hi - lo <= min_overlap / 2 or abs(f.slope(i) - f.slope(j)) > math.radians(tolerance) + 1e-12:
                    continue
                mid, turn = (lo + hi) / 2, math.cos((f.slope(i) + f.slope(j)) / 2)
                ci, cj = f.across(i, mid), f.across(j, mid)
                gap, overlap = abs(cj - ci) * turn, (hi - lo) / turn
                if not (min_width - EPS <= gap <= max_width + EPS and overlap > min_overlap + EPS and overlap >= gap - EPS):
                    continue
                between = any(min(ci, cj) + JOIN_M < f.across(k, max(f.at[k][0], min(mid, f.at[k][2]))) < max(ci, cj) - JOIN_M
                              and min(f.at[k][2], hi) - max(f.at[k][0], lo) > JOIN_M for k in near[i] if k != j)
                if between:
                    blocked |= {i, j}
                else:
                    low, high = (i, j) if ci < cj else (j, i)
                    found.append({"frame": fi, "low": low, "high": high, "gap": gap, "lo": lo, "hi": hi})
    return found, blocked


def _overlap(a, b) -> bool:
    return min(a["hi"], b["hi"]) - max(a["lo"], b["lo"]) > JOIN_M


def _choose(pairs) -> tuple[list[dict], set[int]]:
    """The pairs that are beams, and the lines that stay open.

    Pairs compete when they use both sides of one line over the same stretch. In a run of competing pairs the nearest
    partner wins; the run counts only when every line ends up in a pair, otherwise all of it stays open."""
    rivals, groups, on = defaultdict(set), _Groups(len(pairs)), defaultdict(lambda: ([], []))
    for n, p in enumerate(pairs):
        on[p["low"]][0].append(n)
        on[p["high"]][1].append(n)
    for above, below in on.values():
        for a in above:
            for b in below:
                if _overlap(pairs[a], pairs[b]):
                    rivals[a].add(b)
                    rivals[b].add(a)
                    groups.join(a, b)
    chosen, unclear = [], set()
    for run in groups.sets():
        wins = [n for n in run if all(pairs[r]["gap"] > pairs[n]["gap"] + JOIN_M for r in rivals[n])]
        settled = all(any(line in (pairs[w]["low"], pairs[w]["high"]) and _overlap(pairs[w], pairs[n]) for w in wins)
                      for n in run for line in (pairs[n]["low"], pairs[n]["high"]))
        if settled:
            chosen += [pairs[n] | {"near_others": len(run) > 1} for n in wins]
        else:
            unclear |= {line for n in run for line in (pairs[n]["low"], pairs[n]["high"])}
    return chosen, unclear


def _caps(lines, ends, pairs) -> set[int]:
    """Lines that join the ends of the two sides of a pair."""
    out = set()
    for p in pairs:
        low, high = lines[p["low"]], lines[p["high"]]
        for a in (low["p"], low["q"]):
            for b in (high["p"], high["q"]):
                out |= (ends.at(a) & ends.at(b)) - {p["low"], p["high"]}
    return out


def _beam_from(lines, ends, pt, f, outward) -> bool:
    """Whether a line starts at this point and runs away from the beam: the side of a beam that joins it."""
    c = f.uc(pt)[1]
    return any(lines[k]["loop"] is None and (f.uc(_far_end(lines[k], pt))[1] - c) * outward > MIN_WIDTH_M
               for k in ends.at(pt))


def _end_widths(f, p) -> list[float]:
    """How wide a pair is where it begins and where it ends."""
    turn = math.cos((f.slope(p["low"]) + f.slope(p["high"])) / 2)
    return [turn * abs(f.across(p["high"], u) - f.across(p["low"], u)) for u in (p["lo"], p["hi"])]


def _join_pieces(lines, ends, frames, pairs):
    """One beam from pieces that share an unbroken side, where a joining beam explains the break in the other side
    and the width is the same at both ends of both pieces.

    Returns the beams as lists of pieces, and the breaks on one side where the pieces stay apart, with the four widths if these differ."""
    groups, unexplained = _Groups(len(pairs)), []
    for side, other, outward in (("low", "high", 1), ("high", "low", -1)):
        sharing = defaultdict(list)
        for n, p in enumerate(pairs):
            sharing[p[side]].append(n)
        for members in sharing.values():
            members.sort(key=lambda n: pairs[n]["lo"])
            for a, b in zip(members, members[1:]):
                pa, pb = pairs[a], pairs[b]
                if pb["lo"] - pa["hi"] > MAX_WIDTH_M + EPS:
                    continue
                f = frames[pa["frame"]]
                widths = _end_widths(f, pa) + _end_widths(f, pb)
                same = max(widths) - min(widths) <= WIDTH_TOL_M + EPS
                p0, p1 = (f.xy(u, f.across(p[other], u)) for p, u in ((pa, pa["hi"]), (pb, pb["lo"])))
                if same and all(_beam_from(lines, ends, pt, f, outward) for pt in (p0, p1)):
                    groups.join(a, b)
                else:
                    unexplained.append(_xy(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2))
                                       | {"length_m": round(math.dist(p0, p1), 6)}
                                       | ({} if same else {"widths": [round(w, 6) for w in widths]}))
    return [sorted((pairs[n] for n in g), key=lambda p: p["lo"]) for g in groups.sets()], unexplained


def _wall_corners(ends, frames, beams) -> set[int]:
    """Beams whose two sides both go on around a corner into the two sides of another one of the same width."""
    sides = defaultdict(set)
    for n, pieces in enumerate(beams):
        for p in pieces:
            for side in ("low", "high"):
                sides[p[side]].add((n, side))
    out = set()
    for n, pieces in enumerate(beams):
        for piece, end in ((pieces[0], slice(0, 2)), (pieces[-1], slice(2, 4))):
            f = frames[piece["frame"]]
            low, high = ({b for k in ends.at(f.xy(*f.at[piece[side]][end])) for b in sides.get(k, ())
                          if b[0] != n and beams[b[0]][0]["frame"] != piece["frame"]} for side in ("low", "high"))
            for m, side in low:
                if any(k == m and s != side for k, s in high) and abs(beams[m][0]["gap"] - piece["gap"]) <= WIDTH_TOL_M:
                    out |= {n, m}
    return out


def _xy(p) -> dict:
    return {"x": round(p[0], 6), "y": round(p[1], 6)}


def _row(line) -> dict:
    return {"start": _xy(line["p"]), "end": _xy(line["q"]), "lines": line["ids"]}


def find_double_lines(segments, min_width=MIN_WIDTH_M, max_width=MAX_WIDTH_M, min_overlap=MIN_OVERLAP_M,
                      tolerance=PARALLEL_DEG, min_length=0.3) -> dict:
    """Beams of a layer's straight segments, given as (start, end, id) in metres.

    Returns beams (axis, width, the lines of both sides), not_built {reason: rows} and one_sided_breaks."""
    once = {}
    for p, q, name in segments:
        if math.dist(p, q) > JOIN_M:  # the same line drawn twice is one line
            key = frozenset((round(x, 4), round(y, 4)) for x, y in (p, q))
            once.setdefault(key, {"p": p, "q": q, "ids": []})["ids"].append(name)
    raw = list(once.values())
    loop_of = {}
    for n, members in enumerate(_small_rectangles(raw)):
        for i in members:
            loop_of.setdefault(i, n)
    lines = _merge(raw, loop_of, tolerance)
    ends = _Ends(lines)
    loops = _small_rectangles(lines)
    for i, l in enumerate(lines):
        l["loop"] = None
    for n, members in enumerate(loops):
        for i in members:
            lines[i]["loop"] = n
    frames = [_Frame(lines, g) for g in _direction_groups(lines, tolerance)]
    limits = (min_width, max_width, min_overlap, tolerance)

    # A small rectangle with a beam face next to it may be an opening between beams; one without is a column.
    pairs, _ = _candidates(lines, frames, set(), *limits)
    beside = set()
    for p in pairs:
        a, b = lines[p["low"]]["loop"], lines[p["high"]]["loop"]
        for own, line, partner in ((a, p["low"], p["high"]), (b, p["high"], p["low"])):
            if own is None or a == b:
                continue
            f, u = frames[p["frame"]], (p["lo"] + p["hi"]) / 2
            inside = [f.uc(lines[k]["p"])[1] for k in loops[own]] + [f.uc(lines[k]["q"])[1] for k in loops[own]]
            if not min(inside) - EPS <= f.across(partner, u) <= max(inside) + EPS:
                beside.add(own)
    columns = {i for n, members in enumerate(loops) if n not in beside for i in members}
    reported = set(range(len(loops))) - beside

    pairs, blocked = _candidates(lines, frames, columns, *limits)
    chosen, unclear = _choose(pairs)
    caps = _caps(lines, ends, chosen)
    if caps:  # the end caps of two beams that face each other across a column are no beam
        chosen, unclear = _choose([p for p in pairs if p["low"] not in caps and p["high"] not in caps])

    not_built = defaultdict(list)
    kept, own_sides = [], set()
    for p in chosen:
        a, b = lines[p["low"]]["loop"], lines[p["high"]]["loop"]
        if a is not None and a == b:
            reported.add(a)
            own_sides |= {p["low"], p["high"]}
        else:
            kept.append(p)
    beams, breaks = _join_pieces(lines, ends, frames, kept)
    walls = _wall_corners(ends, frames, beams)

    used, built = set(own_sides), []
    for n, pieces in enumerate(beams):
        f = frames[pieces[0]["frame"]]
        lo, hi = pieces[0]["lo"], pieces[-1]["hi"]
        side_ids = []
        for side in ("low", "high"):
            members = {p[side] for p in pieces}
            at = f.across(pieces[0][side], pieces[0]["hi"])
            members |= {k for k in f.at if len(pieces) > 1 and k not in columns and lo - JOIN_M <= f.at[k][0]
                        and f.at[k][2] <= hi + JOIN_M and abs(f.across(k, f.at[k][0]) - at) <= JOIN_M}
            used |= members
            side_ids.append(sorted(x for k in members for x in lines[k]["ids"]))
        ends_at = [f.xy(u, (f.across(p["low"], u) + f.across(p["high"], u)) / 2)
                   for u, p in ((lo, pieces[0]), (hi, pieces[-1]))]
        widths = [w for p in pieces for w in _end_widths(f, p)]
        width = pieces[0]["gap"] if len(pieces) == 1 else (min(widths) + max(widths)) / 2
        if [round(v, 6) for v in ends_at[0]] > [round(v, 6) for v in ends_at[1]]:
            ends_at.reverse()
            widths.reverse()
        row = {"start": _xy(ends_at[0]), "end": _xy(ends_at[1]), "width": round(width, 6),
               "direction": direction_of(angle_of(*ends_at)), "lines": side_ids}
        if any(p["near_others"] for p in pieces):
            row["nearest_of_several"] = True
        if len(pieces) > 1:
            row["joined_over"] = [_xy(f.xy((a["hi"] + b["lo"]) / 2, (f.across(a["low"], a["hi"]) + f.across(a["high"], a["hi"])) / 2))
                                  for a, b in zip(pieces, pieces[1:])]
        if any(lines[p[side]]["loop"] is not None for p in pieces for side in ("low", "high")):
            not_built[SMALL_RECTANGLE].append(row)
        elif n in walls:
            not_built[WALL_CORNER].append(row)
        elif math.dist(*ends_at) < min_length - EPS:
            not_built[SHORT].append(row)
        elif max(widths) - min(widths) > WIDTH_TOL_M + EPS:
            del row["width"]  # it has none; the user has to give one
            not_built[NOT_PARALLEL].append(row | {"drawn_widths": [round(w, 6) for w in widths]})
        else:
            built.append(row)
    for n in sorted(reported):
        used |= set(loops[n])
        a, b = lines[loops[n][0]], lines[loops[n][1]]
        corners = [pt for i in loops[n] for pt in (lines[i]["p"], lines[i]["q"])]
        not_built[COLUMN_OUTLINE].append({
            "x": round(sum(c[0] for c in corners) / 8, 6), "y": round(sum(c[1] for c in corners) / 8, 6),
            "width": round(math.dist(a["p"], a["q"]), 6), "depth": round(math.dist(b["p"], b["q"]), 6),
            "lines": sorted(x for i in loops[n] for x in lines[i]["ids"])})
    for i, l in enumerate(lines):
        if i in used:
            continue
        reason = (END_CAP if i in caps else SEVERAL_PARTNERS if i in unclear or i in blocked
                  else SHORT if math.dist(l["p"], l["q"]) < min_length - EPS else UNPAIRED)
        not_built[reason].append(_row(l))
    built.sort(key=lambda r: (r["direction"], r["start"]["y"], r["start"]["x"]))
    return {"beams": built, "not_built": dict(not_built), "one_sided_breaks": breaks}


# ---------------------------------------------------------------- marks and the size table

_CODE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*$")
_REST = re.compile(r"^其餘\s*(\S+?)\s*開頭$")
_CODE_END = re.compile(r"[\s(（\[【]")

NO_MARK = "no mark"
UNKNOWN = "unknown"  # position of a mark whose text format is not understood
UNSURE_MARK = "mark may belong to another beam"
TWO_MARKS = "two different marks"
NOT_IN_TABLE = "mark not in the size table"
WIDTH_DIFFERS = "width differs from the size table"


def read_size_table(rows) -> dict:
    """{mark: (width, height)} and the rules for the rest, or a ValueError that names every bad row."""
    exact, rest, errors = {}, {}, []
    for n, row in enumerate(rows, start=1):
        mark = str(row.get("mark") or "").strip()
        size = (row.get("width_m"), row.get("height_m"))
        if not mark:
            errors.append(f"row {n}: no mark")
            continue
        if not all(is_finite(v) and v > 0 for v in size):
            errors.append(f"row {n} ({mark}): width_m and height_m must be numbers above 0, in metres")
            continue
        rule = _REST.match(mark)
        table, key = (rest, rule.group(1)) if rule else (exact, mark)
        if table.setdefault(key, size) != size:
            errors.append(f"row {n} ({mark}): another row gives this mark a different size")
    if errors:
        raise ValueError("The size table has errors: " + "; ".join(errors))
    return {"exact": exact, "rest": rest}


def look_up(table, mark):
    """Size of a mark: the exact mark first (case-sensitive), then the longest rule for the rest."""
    if mark in table["exact"]:
        return table["exact"][mark]
    prefixes = [p for p in table["rest"] if mark.startswith(p)]
    return table["rest"][max(prefixes, key=len)] if prefixes else None


def _mark_of(text, table) -> str | None:
    text = (text or "").strip()
    if table and text in table["exact"]:
        return text
    code = _CODE_END.split(text, maxsplit=1)[0]
    return code if _CODE.match(code) or (table and code in table["exact"]) else None


class _Near:
    """Which beams a mark can mean, for a text whose centre lies somewhere in an area.

    No points are picked and trusted. The distance to a beam changes by at most r when the point moves by r. So at() with
    slack r, taken in the middle of a piece of the area, names every beam that any point of that piece can mean, when r
    reaches to its corners. Pieces that this leaves open are halved down to AREA_STEP_M; there every beam it names stays."""

    def __init__(self, axes, kinds, reaches, text, fits):
        """fits holds, for every beam, whether the mark is written for its direction."""
        self.axes, self.reaches, (o, a, _, b) = axes, reaches, text["area"]
        self.middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        self.sides = (((a[0] - o[0]) / 2, (a[1] - o[1]) / 2), ((b[0] - o[0]) / 2, (b[1] - o[1]) / 2))
        far = max(reaches, default=0.0) + sum(math.hypot(*s) for s in self.sides) + JOIN_M
        x, y = self.middle
        local = [n for n, (p, q) in enumerate(axes)
                 if (p[0] >= x - far or q[0] >= x - far) and (p[0] <= x + far or q[0] <= x + far)
                 and (p[1] >= y - far or q[1] >= y - far) and (p[1] <= y + far or q[1] <= y + far)
                 and _point_to_segment(self.middle, p, q) <= far]
        self.fits, self.others = [n for n in local if fits[n]], [n for n in local if not fits[n]]
        self.slanting = [n for n in local if kinds[n] == "diagonal"]
        # Horizontal is also how texts are written that show no direction, so a nearer beam across it leaves it open.
        self.across = text["axes"] == "xy" and any(fits) and _angle_gap(text["angle"], 0.0) <= EPS

    def at(self, pt, r=0.0) -> tuple[set[int], str | None]:
        """The beams that a point within r of this one can mean, and why there may be none."""
        d = {n: _point_to_segment(pt, *self.axes[n]) for n in {*self.fits, *self.others, *self.slanting}}

        def near(among, nearest):
            limit = max(UNSURE_RATIO * nearest, nearest + JOIN_M) + EPS
            return {n for n in among if d[n] - r <= limit and d[n] - r < self.reaches[n]}

        first, none = min((d[n] for n in self.fits), default=math.inf), None
        other = min((d[n] for n in self.others), default=math.inf) if self.across else math.inf
        if other - r < first + r - JOIN_M:
            none = "a beam of another direction is nearer"
            if other + r < first - r - JOIN_M:  # wherever in this piece the point is
                return set(), none
        nearest = [n for n in self.fits if d[n] <= first + 2 * r]
        found = near(self.fits, first + r) if any(d[n] - r < self.reaches[n] for n in nearest) else set()
        if not nearest or any(d[n] + r >= self.reaches[n] for n in nearest):
            # The nearest one may be out of reach: a slanting beam may be meant, or none.
            sure = min((d[n] + r for n in self.slanting if d[n] + r < self.reaches[n]), default=math.inf)
            found |= near(self.slanting, sure)
            if sure == math.inf:
                none = none or "no beam of its direction in reach"
        return found, none

    def beams(self) -> tuple[set[int], str | None]:
        """Every beam the text can mean, and a reason if it can also mean none."""
        found, none = set(), None
        todo = [(self.middle, *self.sides)]
        while todo:
            c, a, b = todo.pop()
            here, nothing = self.at(c)
            found |= here
            none = none or nothing
            r = max(math.hypot(a[0] + b[0], a[1] + b[1]), math.hypot(a[0] - b[0], a[1] - b[1]))
            here, nothing = self.at(c, r)
            if here <= found and (none or not nothing):
                continue
            if r <= AREA_STEP_M:
                found |= here
                none = none or nothing
                continue
            if math.hypot(*a) < math.hypot(*b):
                a, b = b, a
            half = (a[0] / 2, a[1] / 2)
            todo += [((c[0] + s * half[0], c[1] + s * half[1]), half, b) for s in (-1, 1)]
        return found, none


def _written_for(text, angles, kinds) -> list[bool]:
    """For every beam, whether a mark of this layer and direction can be its own."""
    along = [_angle_gap(text["angle"], a) <= AXIS_DEG + EPS for a in angles]
    return along if text["axes"] == "xy" else [k == text["axes"] or (k == "diagonal" and a) for k, a in zip(kinds, along)]


def _nearest(point, axes, fits) -> set[int]:
    """The few beams nearest to a point, for reference: those the mark is written for, or else any."""
    near = sorted((d, n) for n, a in enumerate(axes) if (d := _point_to_segment(point, *a)) < 2 * MARK_REACH_M)
    return {n for _, n in ([r for r in near if fits[r[1]]] or near)[:MARK_REFERENCES]}


def assign_marks(beams, texts, table) -> dict:
    """Give each text to the one beam it can mean, then each beam the size of its one mark. A text that can mean another
    beam too, or none, names no beam.

    texts are {readings, x, y, area, angle, axes}: readings what the text may say, x, y the point the drawing gives, area
    the corners of the parallelogram its centre lies in, or None if that is not known: such a mark always stays open, with
    a few beams near its point for reference; axes is "x" or "y" when the layer holds the marks of one direction, "xy" when it holds both; then
    the text runs along its beam. Returns the ready beams, not_built {reason: rows}, the texts that no beam got and
    those that stay open, each with the beams it can mean."""
    axes = [((b["start"]["x"], b["start"]["y"]), (b["end"]["x"], b["end"]["y"])) for b in beams]
    angles = [angle_of(*a) for a in axes]
    kinds, fits = [direction_of(a) for a in angles], {}
    # To the axis, not to its middle: a mark may stand anywhere along a long beam.
    reaches = [b.get("width", 0.0) / 2 + MARK_REACH_DIAGONAL_M if k == "diagonal" else MARK_REACH_M
               for b, k in zip(beams, kinds)]
    sure, maybe = defaultdict(set), defaultdict(set)
    unused, unsure, ignored = [], [], Counter()
    for t in texts:
        marks = [m for text in t["readings"] if (m := _mark_of(text, table)) is not None]
        mark = next((m for m in marks if table and m in table["exact"]), marks[0] if marks else None)
        if mark is None:
            ignored[t["readings"][0].strip()] += 1
            continue
        way = (t["angle"], t["axes"])
        if way not in fits:
            fits[way] = _written_for(t, angles, kinds)
        place = {"mark": mark, "x": round(t["x"], 6), "y": round(t["y"], 6)}
        if t["area"] is None:
            place["position"] = UNKNOWN
            found, none = _nearest((t["x"], t["y"]), axes, fits[way]), "its place is not known"
        else:
            found, none = _Near(axes, kinds, reaches, t, fits[way]).beams()
        if not found and t["area"]:
            unused.append(place | {"reason": none})
        elif len(found) == 1 and not none:
            sure[found.pop()].add(mark)
        else:
            unsure.append(place | {"beams": [{"beam": n + 1} | {k: beams[n][k] for k in ("start", "end", "width") if k in beams[n]}
                                             for n in sorted(found)]})
            for n in found:
                maybe[n].add(mark)

    ready, not_built = [], defaultdict(list)
    for n, b in enumerate(beams):
        marks = sorted(sure[n] | maybe[n])
        if len(marks) != 1 or not sure[n]:
            reason = TWO_MARKS if len(sure[n]) > 1 else UNSURE_MARK if marks else NO_MARK
            not_built[reason].append(({"beam": n + 1} if maybe[n] else {}) | b | ({"marks": marks} if marks else {}))
            continue
        b = b | {"id": marks[0]}
        if table:
            size = look_up(table, marks[0])
            if size is None:
                not_built[NOT_IN_TABLE].append(b)
                continue
            if "width" in b and abs(b["width"] - size[0]) > WIDTH_TOL_M + EPS:
                drawn = b.pop("width")  # no "width": the user has to choose one before the beam can be created
                not_built[WIDTH_DIFFERS].append(b | {"drawn_width": drawn, "table_width": size[0], "height": size[1]})
                continue
            b = b | {"width": size[0], "height": size[1]}
        ready.append(b)
    return {"beams": ready, "not_built": dict(not_built), "unused_marks": unused, "unsure_marks": unsure,
            "other_texts": dict(ignored)}
