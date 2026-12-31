"""The figures domain/walking-distance-archicad.md gives for the repeated distance. Offline, not a test.

    uv run --with pytest python tests/measure_repeated_distance.py [reference|turned|speed ...]
"""

import os
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "src")]

from test_egress_repeated import Plan, inner_door_room, moved, open_plan, pair, random_room  # noqa: E402

CASES = {"rooms with short walls": (random_room, 600), "inner door, corridor, slanted wall": (inner_door_room, 200)}


def _difference(job: tuple) -> float:
    kind, seed = job
    plan, room, starts = CASES[kind][0](seed)
    return pair(plan.run(), "房間")["max_repeated_m"] - room.repeated(starts)


def reference() -> None:
    """Tool value (with its one cell diagonal) minus an independent answer in the continuous plane."""
    with Pool() as pool:
        for kind, (_, cases) in CASES.items():
            found = sorted(pool.map(_difference, [(kind, s) for s in range(cases)], chunksize=4))
            print(f"{kind}: {cases} cases, shorter than the reference {sum(d < -0.05 for d in found)}, difference "
                  f"{found[0]:+.2f} to {found[-1]:+.2f} m, median {found[cases // 2]:+.2f}, "
                  f"95 % within {found[int(cases * 0.95)]:+.2f}")


def _turned(at: tuple) -> float:
    return pair(moved(open_plan(True), *at).run(), "大辦公室")["max_repeated_m"]


def turned() -> None:
    """The open 20 x 10 m room with both stair doors in one wall, turned and shifted."""
    at = [(a, 0, 0) for a in range(0, 90, 3)] + [(a, 0.13, 0.07) for a in range(1, 90, 7)]
    with Pool() as pool:
        found = pool.map(_turned, at)
    print(f"open room turned and shifted: {len(at)} cases, {min(found):.2f} to {max(found):.2f} m")


def rooms_floor(doors: int = 1) -> Plan:
    """40 x 30 m: 20 rooms on both sides of a corridor, stairs at its ends. With two doors to each room every room can be
    walked through or past, so there are very many ways."""
    p = Plan()
    p.zone("走廊", 0, 13.9, 40, 16.1)
    p.zone("西梯間", -3, 13.9, -0.2, 16.1)
    p.zone("東梯間", 40.2, 13.9, 43, 16.1)
    p.door("D-W", p.wall(-0.1, 13.9, -0.1, 16.1), 1.1, "走廊", "西梯間")
    p.door("D-E", p.wall(40.1, 13.9, 40.1, 16.1), 1.1, "走廊", "東梯間")
    south, north = p.wall(0, 13.8, 40, 13.8), p.wall(0, 16.2, 40, 16.2)
    for i in range(10):
        for name, box, wall in ((f"S{i}", (4 * i + 0.1, 0, 4 * i + 3.9, 13.7), south),
                                (f"N{i}", (4 * i + 0.1, 16.3, 4 * i + 3.9, 30), north)):
            p.zone(name, *box)
            for k, at in enumerate((2.0,) if doors == 1 else (0.7, 3.3)):
                p.door(f"D-{name}-{k}", wall, 4 * i + at, name, "走廊")
        p.wall(4 * i + 4, 0, 4 * i + 4, 13.7)
        p.wall(4 * i + 4, 16.3, 4 * i + 4, 30)
    return p


def open_floor(stairs: int) -> Plan:
    """40 x 30 m open office, the worst case: almost every start cell parts from its own place."""
    p = Plan()
    p.zone("大辦公室", 0, 0, 40, 30)
    places = [("西梯間", (-3, 13, -0.2, 17), (-0.1, 0, -0.1, 30), 15.0),
              ("東梯間", (40.2, 13, 43, 17), (40.1, 0, 40.1, 30), 15.0),
              ("北梯間", (18, 30.2, 22, 33), (0, 30.1, 40, 30.1), 20.0)]
    for name, box, wall, offset in places[:stairs]:
        p.zone(name, *box)
        p.door(f"D-{name}", p.wall(*wall), offset, "大辦公室", name)
    return p


def speed() -> None:
    """Seconds for one call on the fake model, best and worst of two."""
    for label, make in (("open floor, two stairs", lambda: open_floor(2)),
                        ("open floor, three stairs", lambda: open_floor(3)),
                        ("20 rooms and a corridor, two stairs", rooms_floor),
                        ("20 rooms with two doors each, two stairs", lambda: rooms_floor(2))):
        for cell in (0.25, 0.5):
            took = {}
            for flag in (True, False):
                for _ in range(2):
                    plan = make()
                    start = time.perf_counter()
                    plan.run(repeated_distance=flag, cell_m=cell)
                    took.setdefault(flag, []).append(time.perf_counter() - start)
            print(f"{label}, cell_m {cell}: {min(took[True]):.1f} to {max(took[True]):.1f} s (without the repeated "
                  f"distance {max(took[False]):.1f} s)", flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["reference", "turned", "speed"]:
        {"reference": reference, "turned": turned, "speed": speed}[name]()
