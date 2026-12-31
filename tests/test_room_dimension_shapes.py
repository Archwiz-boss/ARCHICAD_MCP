"""Random rooms with a known answer: 240 plans of 16 kinds, turned, with every reference line and direction of the walls.

Each wall is placed by its two faces, so the right ends and the clear size are known without the tool. The generator is
from the independent review of the tool."""

import math
from random import Random

import pytest

from archicad_study_mcp.tools import room_dimensions as rooms
from fake_archicad import FakeArchicad, g

BASE, FINISH = 1, 2


def pt(x, y):
    return {"x": x, "y": y}


def touches(body, x0, x1, y0, y1):
    near = 1e-9
    return body[0] <= x1 + near and body[1] >= x0 - near and body[2] <= y1 + near and body[3] >= y0 - near


def generate(seed, kind, listed):
    rnd = Random(seed)
    w, h = rnd.uniform(3, 7), rnd.uniform(2.7, 5)
    if kind == "corridor":
        w, h = rnd.uniform(.65, 1.5), rnd.uniform(8, 20)
    a = rnd.uniform(-math.pi, math.pi) if seed % 4 else 0
    c, s = math.cos(a), math.sin(a)
    ox, oy = rnd.uniform(-100, 100), rnd.uniform(-100, 100)

    def xy(x, y):
        return ox + x*c - y*s, oy + x*s + y*c

    m = FakeArchicad()
    m.boxes3d = {}
    m.add_story(0, "Ground")
    m.add_story(1, "Above", 3)
    m.add_story(-1, "Below", -3)
    m.layers = [{"attributeId": {"guid": g(500+i)}, "index": i, "name": name, "isHidden": False}
                for i, name in ((1, "Base"), (2, "Synthetic finish"))]
    m.attributes = {"Layer": [{k: row[k] for k in ("attributeId", "index")} for row in m.layers]}
    oracle, corners_of = {}, {}
    inputs = {}

    def box(n, vertices):
        x, y = zip(*(xy(*p) for p in vertices))
        m.boxes3d[g(n)] = {"xMin": min(x), "xMax": max(x), "yMin": min(y), "yMax": max(y)}

    def wall(n, x0, x1, y0, y1, layer=BASE, floor=0, height=3):
        vertical = x1-x0 < y1-y0
        t = x1-x0 if vertical else y1-y0
        lo, hi = (x0, x1) if vertical else (y0, y1)
        swap = rnd.choice([False, True])
        flip = rnd.choice([False, True])
        ref = rnd.choice(["Outside", "Center", "Inside"])
        left_is_low = vertical != swap
        outside_is_low = left_is_low != flip
        exterior, interior = (lo, hi) if outside_is_low else (hi, lo)
        pos = {"Outside": exterior, "Inside": interior, "Center": (lo+hi)/2}[ref]
        p, q = ((pos, y0), (pos, y1)) if vertical else ((x0, pos), (x1, pos))
        if swap:
            p, q = q, p
        m.add_element(g(n), "Wall", floor, dict(
            begCoordinate=pt(*xy(*p)), endCoordinate=pt(*xy(*q)), begThickness=t, endThickness=t,
            referenceLineLocation=ref, flipped=flip, height=height, bottomOffset=0), eid=str(n))
        m.elements[g(n)]["layer"] = layer
        box(n, [(x0,y0), (x1,y0), (x1,y1), (x0,y1)])
        oracle[n] = {10: exterior, 20: interior}
        inputs[n] = [x0,x1,y0,y1,ref,swap,flip,layer,floor,height]

    def column(n, x0, x1, y0, y1):
        corners = [(x0,y0), (x1,y0), (x1,y1), (x0,y1)]
        m.add_element(g(n), "Column", 0, dict(height=3, bottomOffset=0), eid=str(n))
        m.elements[g(n)]["snaps"] = [xy(*p) for p in corners]
        box(n, corners)
        inputs[n] = corners

    def zone(n, corners):
        corners_of[n] = corners
        m.add_element(g(n), "Zone", 0, dict(height=3, numberStr=str(n),
                      polygonOutline=[pt(*xy(*p)) for p in corners]))

    t, f = rnd.uniform(.15,.35), rnd.uniform(.012,.035)
    face = "structure" if kind.startswith("structure") else "finish"
    polygon = [(0,0), (w,0), (w,h), (0,h)]
    if kind == "corner":
        polygon = [(.3,0), (w,0), (w,h), (0,h), (0,.3), (.3,.3)]
        column(30, -.1, .3, -.1, .3)
    zone(1, polygon)
    west, east, south, north = (11,0), (12,w), (13,0), (14,h)
    wall(11,-t,0,0,h)
    wall(13,0,w,-t,0)
    wall(14,0,w,h,h+t)
    if kind in {"opening", "far_side", "near_other", "structure_missing"}:
        if kind == "opening":
            wall(12,w,w+t,0,h/2-.3)
            wall(15,w,w+t,h/2+.3,h)
        if kind in {"far_side", "near_other"}:
            gap = .07 if kind == "near_other" else .3
            wall(16,w+gap,w+gap+t,0,h)
            zone(2, [(w+gap+t,0),(w+gap+2,0),(w+gap+2,h),(w+gap+t,h)])
        east = None
    else:
        gap = .07 if kind == "structure_gap" else 0
        wall(12,w+gap,w+gap+t,0,h)
        if gap:
            east = None
    if kind in {"one_finish","two_finish","short_finish","structure_gap","structure_missing","structure_short"}:
        short = kind in {"short_finish", "structure_short"}
        wall(22,w-f,w,0,h*.3 if short else h,layer=FINISH)
        if face == "finish" and not short:
            east = (22,w-f)
    if kind == "two_finish":
        wall(21,0,f,0,h,layer=FINISH)
        west = (21,f)
    if kind == "column_on_wall":
        column(30,w-.3,w+.1,h/2-.3,h/2+.3)
        east = (30,w-.3)
    if kind == "shared":
        ww = w+2+t
        zone(2, [(w+t,0),(ww,0),(ww,h),(w+t,h)])
        wall(41,ww,ww+t,0,h)
        wall(42,w+t,ww,-t,0)
        wall(43,w+t,ww,h,h+t)
    if kind in {"above","below"}:
        wall(31,w-.4,w-.2,0,h,floor=1 if kind == "above" else -1,
             height=3 if kind == "above" else 5)
        if kind == "below":
            east = None
    expected = {(1,"x"): (west,east) if east else None, (1,"y"): (south,north)}
    if kind == "shared":
        expected |= {(2,"x"): ((12,w+t),(41,ww)), (2,"y"): ((42,0),(43,h))}
    if listed:  # the walls that touch the Zone, as Archicad is expected to list them
        for n in (1, 2) if g(2) in m.elements else (1,):
            xs, ys = zip(*corners_of[n])
            m.relations[g(n)] = {"zoneRelations": {"wallParts": [
                {"elementId": {"guid": g(i)}} for i, body in inputs.items()
                if len(body) == 10 and body[8] == 0 and touches(body, min(xs), max(xs), min(ys), max(ys))]}}
    zones = [g(1), g(2)] if kind == "shared" else [g(1)]
    plan = rooms.build_room_dimension_plan(m, 1, "Ground", face, ["Synthetic finish"], zones)
    actual = {}
    for row in plan["plan"]:
        d = row["direction"]
        along_x = abs(d["x"]*c+d["y"]*s) > .9
        pos = d["x"]*c+d["y"]*s if along_x else -d["x"]*s+d["y"]*c
        points = list(row["witness_points"])
        if pos < 0:
            points.reverse()
        key = (1 if row["zone_guid"] == g(1) else 2, "x" if along_x else "y")
        ends = []
        for point in points:
            n = int(point["elementId"]["guid"].split("-")[-1], 16)
            ends.append((n, oracle[n][point["inIndex"]] if point["line"] else w-.3))
        actual[key] = (ends, row["clear_m"], row["remarks"])

    mismatches, omissions = [], []
    for key, expect in expected.items():
        got = actual.get(key)
        should_mark = expect is not None
        if should_mark and got is None:
            omissions.append(key)
        if got is not None and (not should_mark or any(
            n != m or abs(p-q) > 1e-7 for (n,p),(m,q) in zip(got[0],expect)
        ) or abs(got[1] - (expect[1][1]-expect[0][1])) > 1e-6):
            mismatches.append({"direction": key, "expected": expect, "actual": got})
    return sum(v is not None for v in expected.values()), mismatches, omissions


KINDS = ("rectangle", "corridor", "one_finish", "two_finish", "short_finish", "column_on_wall", "corner", "shared",
         "opening", "far_side", "near_other", "above", "below", "structure_gap", "structure_missing", "structure_short")


@pytest.mark.parametrize("listed", [False, True], ids=["contact-only", "boundary-list"])
def test_no_wrong_wall_and_no_missing_dimension(listed):
    wrong, missing, expected = [], [], 0
    for seed, kind in enumerate(KINDS * 15, 72000):
        count, mismatches, omissions = generate(seed, kind, listed)
        expected += count
        wrong += [(seed, kind, m) for m in mismatches]
        missing += [(seed, kind, o) for o in omissions]
    assert (expected, wrong, missing) == (420, [], [])
