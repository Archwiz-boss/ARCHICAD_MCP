"""A slow, independent answer for the repeated distance in a rectangle with two stair doors on its east side, worked
out in the continuous plane without the grid: routes are shortest paths that turn at wall ends, and every few
centimetres of one route is checked for a point of the other within reach and in sight. A wall with a thickness is
given as the outline of its body: faces and jambs."""

import heapq
import math
import random

EPS, STEP, SEPARATION = 0.002, 0.03, 2.0


def _off(point, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.dist(point, (a[0] + dx * t, a[1] + dy * t))


def _crosses(p, q, a, b) -> bool:
    def side(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    return side(a, b, p) * side(a, b, q) < -1e-12 and side(p, q, a) * side(p, q, b) < -1e-12


class Room:
    def __init__(self, width, height, walls, doors):
        """walls: pairs of end points; doors: (x, y0, y1) of the openings."""
        self.doors, self.long, ends = doors, [], []
        for a, b in walls:
            d = math.dist(a, b)
            ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            a2, b2 = (a[0] - ux * EPS, a[1] - uy * EPS), (b[0] + ux * EPS, b[1] + uy * EPS)
            self.long.append((a2, b2))
            ends += [(a2[0] - ux * EPS, a2[1] - uy * EPS), (b2[0] + ux * EPS, b2[1] + uy * EPS)]
        # An end on another wall is a joint, not a place to go round.
        self.ends = [e for e in ends if 0 < e[0] < width and 0 < e[1] < height
                     and all(_off(e, a, b) > 1e-6 for a, b in self.long)]

    def sees(self, p, q) -> bool:
        return not any(_crosses(p, q, a, b) for a, b in self.long)

    def _to_door(self, p, door):
        x, y0, y1 = door
        ys = [min(max(p[1], y0), y1), y0, y1] + [y0 + (y1 - y0) * i / 8 for i in range(9)]
        found = [(math.dist(p, (x, y)), (x, y)) for y in ys if self.sees(p, (x, y))]
        return min(found) if found else None

    def _from_ends(self, door) -> dict:
        best, heap = {}, []
        for e in self.ends:
            direct = self._to_door(e, door)
            if direct:
                heapq.heappush(heap, (direct[0], e, [e, direct[1]]))
        while heap:
            d, u, path = heapq.heappop(heap)
            if u in best:
                continue
            best[u] = (d, path)
            for v in self.ends:
                if v not in best and self.sees(u, v):
                    heapq.heappush(heap, (d + math.dist(u, v), v, [v] + path))
        return best

    def route(self, start, door, ends):
        direct = self._to_door(start, door)
        found = [(direct[0], [start, direct[1]])] if direct else []
        found += [(math.dist(start, e) + d, [start] + path) for e, (d, path) in ends.items() if self.sees(start, e)]
        return min(found) if found else None

    def _near(self, p, other) -> bool:
        for a, b in zip(other, other[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            square = dx * dx + dy * dy
            if not square:
                continue
            t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / square))
            d = math.dist(p, (a[0] + dx * t, a[1] + dy * t))
            if d > SEPARATION:
                continue
            spread = math.sqrt((SEPARATION * SEPARATION - d * d) / square)
            low, high = max(0, t - spread), min(1, t + spread)
            if any(self.sees(p, (a[0] + dx * s, a[1] + dy * s))
                   for s in [t] + [low + (high - low) * i / 6 for i in range(7)]):
                return True
        return False

    def covered(self, route, other) -> float:
        total = 0.0
        for a, b in zip(route, route[1:]):
            d = math.dist(a, b)
            n = max(int(math.ceil(d / STEP)), 1)
            total += d / n * sum(self._near((a[0] + (b[0] - a[0]) * (i + 0.5) / n,
                                             a[1] + (b[1] - a[1]) * (i + 0.5) / n), other) for i in range(n))
        return total

    def repeated(self, starts) -> float:
        """The longest repeated length over the start points."""
        ends = [self._from_ends(d) for d in self.doors]
        worst = 0.0
        for s in starts:
            a, b = self.route(s, self.doors[0], ends[0]), self.route(s, self.doors[1], ends[1])
            if a and b and max(a[0], b[0]) > worst:
                worst = max(worst, self.covered(a[1], b[1]), self.covered(b[1], a[1]))
        return worst


def random_case(seed: int):
    """Width, height, walls and the two door centres of a small room."""
    rng = random.Random(seed)
    w, h = rng.choice([6, 8, 10]), rng.choice([5, 6, 8])
    walls = []
    for _ in range(rng.choice([0, 1, 1, 2, 3])):
        x, y = rng.randrange(4, 4 * w - 8) / 4 + 0.01, rng.randrange(4, 4 * h - 4) / 4 + 0.01
        length = rng.randrange(4, 13) / 4
        if rng.random() < 0.5:
            walls.append(((x, y), (min(x + length, w - 1.01), y)))
        else:
            walls.append(((x, y), (x, min(y + length, h - 0.99))))
    walls = [wall for wall in walls if math.dist(*wall) >= 0.5]
    first = rng.randrange(3, 4 * h // 2 - 3) / 4
    second = rng.randrange(4 * h // 2 + 3, 4 * h - 3) / 4
    return w, h, walls, (first, second)


def corridor_case(seed: int) -> dict:
    """A room over a corridor with an inner door between them, a slanted wall in the corridor and the two stair doors
    at its east end. No size is a multiple of the cell."""
    rng = random.Random(seed)

    def size(low: float, high: float) -> float:
        return round(rng.uniform(low, high), 2)

    width, split, top = size(8, 12), size(2.9, 3.8), size(2.2, 3.4)
    door_width = size(0.8, 1.2)
    door = size(1.0, width * 0.45)
    first = size(0.65, split / 2 - 0.6)
    second = size(split / 2 + 0.6, split - 0.75)
    x, y = size(width * 0.5, width - 2.0), size(0.6, split - 1.2)
    angle, length = rng.uniform(0.25, 1.3) * rng.choice([1, -1]), size(0.8, 2.0)
    end = (round(x + length * math.cos(angle), 2), round(min(max(y + length * math.sin(angle), 0.45), split - 0.45), 2))
    return {"width": width, "split": split, "height": round(split + 0.2 + top, 2), "door": door,
            "door_width": door_width, "exits": (first, second), "slant": ((x, y), end)}


def corridor_room(case: dict) -> Room:
    width, split, height = case["width"], case["split"], case["height"]
    left, right = case["door"] - case["door_width"] / 2, case["door"] + case["door_width"] / 2
    walls = [case["slant"]]
    for face in (split, split + 0.2):  # the inner wall: its two faces
        walls += [((0, face), (left, face)), ((right, face), (width, face))]
    walls += [((left, split), (left, split + 0.2)), ((right, split), (right, split + 0.2))]  # jambs of the inner door
    openings = [(c - 0.45, c + 0.45) for c in case["exits"]]
    done = 0.0
    for low, high in openings:  # the inner face of the east wall and the jambs of the exit doors
        walls += [((width, done), (width, low)), ((width, low), (width + 0.1, low)), ((width, high), (width + 0.1, high))]
        done = high
    walls.append(((width, done), (width, height)))  # up to the top: the strip beyond it is only for the doors
    return Room(width + 0.1, height, walls, [(width + 0.1, low, high) for low, high in openings])
