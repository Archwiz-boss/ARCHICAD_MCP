"""Elements that already are where a create tool wants to build, and rows of one batch at the same place.
Method: domain/write-preview-archicad.md, section 同位置的重複元件.

A tool describes its rows and the elements it read as Shape objects. compare() decides which rows are built, listing()
gives what the preview says about it. A row at an occupied place is only built with its approval_id, which the user can
only have from a preview that showed the row together with everything it collides with."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.tools.edits import plan_token

SHOWN_ROWS = 60  # rows a list shows, as in the plans of the create tools
SHOWN_ELEMENTS = 5  # existing elements shown per row, nearest first
SAME_SIZE_M = 0.001
CELL_M = 2.0  # samples of a shape are at most this far apart; only shapes in neighbouring cells are compared


@dataclass(frozen=True)
class Shape:
    """points: one point, or the two ends of a line, in metres. size: what tells two elements at one place apart.
    place: where it is in the project, when points do not say so. outline: points and size only give the box around another
    form, so it can be somewhere else inside that box."""
    points: tuple[tuple[float, ...], ...]
    size: tuple[float, ...] = ()
    guid: str | None = None
    place: tuple | str = ()
    outline: bool = False

    def geometry(self) -> list:
        """What changes whenever the element is moved or resized."""
        return [_rounded(self.points), _rounded(self.size), _rounded(self.place), self.outline]


def _rounded(value):
    """Micrometres, so that a value that is only calculated in another way stays the same."""
    if isinstance(value, (tuple, list)):
        return [_rounded(v) for v in value]
    return round(value, 6) + 0.0 if isinstance(value, float) else value


def distance(a: Shape, b: Shape) -> float:
    """Metres between two points, or between the ends of two lines that are farther apart. A line drawn the other way
    round is the same line."""
    if len(a.points) == 1:
        return math.dist(a.points[0], b.points[0])
    (p, q), (r, s) = a.points, b.points
    return min(max(math.dist(p, r), math.dist(q, s)), max(math.dist(p, s), math.dist(q, r)))


def line_samples(shape: Shape) -> Iterator[tuple[float, float]]:
    """Points along the shape, both ends included, no more than one cell apart."""
    p, q = shape.points[0], shape.points[-1]
    n = math.ceil(math.dist(p[:2], q[:2]) / CELL_M) or 1
    for i in range(n + 1):
        yield p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n


def line_overlap(a: Shape, b: Shape, tolerance: float) -> bool:
    """Whether two lines run on top of each other for more than the tolerance. Lines that only meet or cross do not."""
    if math.dist(*a.points) < math.dist(*b.points):
        a, b = b, a
    p, q = a.points
    length = math.dist(p, q)
    if length <= tolerance:
        return False
    along = tuple((y - x) / length for x, y in zip(p, q))
    (t0, r), (t1, s) = sorted((sum((c - o) * d for c, o, d in zip(point, p, along)), point) for point in b.points)
    lo, hi = max(t0, 0.0), min(t1, length)
    if hi - lo <= tolerance:
        return False
    for t in (lo, hi):  # the distance between the lines where the common part begins and ends
        f = (t - t0) / (t1 - t0)
        if math.dist([o + t * d for o, d in zip(p, along)], [x + f * (y - x) for x, y in zip(r, s)]) > tolerance:
            return False
    return True


def compare(rows: list[Shape], existing: list[Shape], tolerance: float, approved: Iterable[str] | None, scope: tuple,
            samples: Callable[[Shape], Iterable[tuple[float, float]]] = line_samples,
            overlap: Callable[[Shape, Shape, float], bool] = line_overlap,
            distance: Callable[[Shape, Shape], float] = distance) -> dict:
    """Which rows are built. build: their indexes. duplicates: the rows at an occupied place, built only if approved.
    overlaps: rows that are built and partly cover something; by_outline names the elements of which only the outline does,
    and those never keep a row from being built. nearby: the geometry of every existing element that shares
    the place of a row or partly covers it, built or not. existing must hold only elements of the same kind and
    story; scope (the tool, the story) and all geometry become part of the approval_id. The result belongs in the plan, so that an
    apply is refused when something else is there by then. distance: how far two shapes are apart, for a tool that has
    more to go by than their points; it may give infinity for a pair that is never the same."""
    # Two shapes that touch have samples half a step along and the tolerance across from each other, so cells of this size
    # miss nothing, whatever the tolerance.
    cell_m = max(CELL_M, tolerance + CELL_M / 2)
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    shapes = existing + rows
    first = len(existing)

    def cells_of(shape: Shape) -> set[tuple[int, int]]:
        return {(math.floor(x / cell_m), math.floor(y / cell_m)) for x, y in samples(shape)}

    for i, shape in enumerate(existing):
        for cell in cells_of(shape):
            cells[cell].append(i)
    approved, known = set(approved or ()), set()
    build: list[int] = []
    built: set[int] = set()
    duplicates, overlaps = [], []
    nearby: set[int] = set()
    for n, row in enumerate(rows):
        own = cells_of(row)
        around = {(x + dx, y + dy) for x, y in own for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        same, partly = [], []
        for i in {i for cell in around for i in cells.get(cell, ())}:
            other = shapes[i]
            if (d := distance(row, other)) <= tolerance + 1e-9 and not other.outline:
                same.append((round(d, 6), other.guid or "", i))
            elif overlap(row, other, tolerance):
                partly.append((other.guid or "", i))
        same.sort()
        nearby.update(i for *_, i in same + partly if i < first)
        found = [{"guid": guid, "distance_m": d, "same_size": _same_size(row, shapes[i])}
                 for d, guid, i in same if i < first]
        twins = [{"row": i - first, "distance_m": d, "same_size": _same_size(row, shapes[i])}
                 for d, _, i in same if i >= first]
        wanted = True
        if found or any(t["row"] in built for t in twins):
            approval = plan_token("duplicate", scope, row.geometry(),
                                  sorted((guid, shapes[i].geometry()) for _, guid, i in same if i < first),
                                  sorted((t["row"], rows[t["row"]].geometry()) for t in twins))
            known.add(approval)
            wanted = approval in approved
            duplicates.append({
                "row": n, "kind": "same place and size" if any(h["same_size"] for h in found + twins)
                else "same place, other size", "create": wanted, "approval_id": approval, "existing": found,
                "same_batch": twins})
        if wanted:
            guids = sorted(guid for guid, i in partly if i < first)
            batch = sorted(i - first for _, i in partly if i - first in built)
            if guids or batch:
                overlaps.append({"row": n, "existing": guids, "same_batch": batch, "by_outline": sorted(
                    guid for guid, i in partly if i < first and existing[i].outline)})
            build.append(n)
            built.add(n)
        for cell in own:
            cells[cell].append(first + n)
    if unknown := approved - known:
        raise ac.ArchicadDataError(
            f"approved_duplicates has ids that no duplicate has now: {', '.join(sorted(unknown))}. The settings or the model "
            "changed since the user saw them. Nothing was written. Preview again without them and ask the user again.")
    return {"build": build, "duplicates": duplicates, "overlaps": overlaps,
            "nearby": sorted([existing[i].guid, existing[i].geometry()] for i in nearby)}


def _same_size(a: Shape, b: Shape) -> bool:
    return all(abs(x - y) <= SAME_SIZE_M + 1e-9 for x, y in zip(a.size, b.size))


def changed(before: dict, now: dict) -> None:
    """Refuse an apply when the elements at the planned places are not those of the preview, or not where they were."""
    if before != now:
        raise ac.ArchicadDataError("The existing elements at or near the planned places changed since the preview. "
                                   "Nothing was written. Preview again and ask for confirmation.")


def reply_rows(gw, port, command: str, parameters: dict, key: str, count: int | None = None) -> list[dict]:
    """The list in an answer of Archicad. An answer that is cut short or has another form is an error: it must not look
    like a model without elements."""
    reply = gw.tapir(port, command, parameters)
    rows = reply.get(key) if isinstance(reply, dict) else None
    if not isinstance(rows, list) or reply.get("cancelled") or "error" in reply or (
            count is not None and len(rows) != count) or not all(isinstance(r, dict) for r in rows):
        raise ac.ArchicadDataError(f"{command} was cancelled or gave an incomplete answer, so the existing elements are not "
                                   "known and duplicates cannot be ruled out. Nothing was written.")
    return rows


def rows_of(gw, port, command: str, guids: list[str], key: str, **parameters) -> list[dict]:
    """One row of an answer per element, in the same order."""
    return [row for part in ac.chunks(guids) for row in
            reply_rows(gw, port, command, {"elements": [ac.eid(x) for x in part]} | parameters, key, len(part))]


def guid_in(row: dict) -> str | None:
    """The GUID of a listed element, None if the row has none or is an error."""
    guid = row["elementId"].get("guid") if isinstance(row.get("elementId"), dict) and "error" not in row else None
    return guid if isinstance(guid, str) and ac.GUID_RE.match(guid) else None


def elements_of_type(gw, port, element_type: str, *filters: str) -> tuple[list[str], int]:
    """GUIDs of one element type in the model, and the number of listed elements without a usable GUID."""
    ac.require_model_window(gw, port)
    rows = reply_rows(gw, port, "GetElementsByType", {"elementType": element_type} | (
        {"filters": list(filters)} if filters else {}), "elements")
    guids = [guid for row in rows if (guid := guid_in(row))]
    first: dict[str, str] = {}  # one element listed again in other letter case is still one element
    for guid in guids:
        first.setdefault(guid.lower(), guid)
    return list(first.values()), len(rows) - len(guids)


def finite(*values: Any) -> bool:
    """Whether all values are numbers. A text is none, even if it looks like one: coordinates never come as text."""
    return all(type(v) in (int, float) and math.isfinite(v) for v in values)


def _element_names(gw, port, element_type: str, guids: list[str]) -> dict[str, dict]:
    """The Element ID of each element, and on_hidden_layer for those the user cannot see now."""
    if not guids:
        return {}
    listed = {x.lower() for x in elements_of_type(gw, port, element_type)[0]}
    visible = {x.lower() for x in elements_of_type(gw, port, element_type, "IsVisibleByLayer")[0]}
    return {guid: {"id": row.get("id") or None} |
            ({"on_hidden_layer": True} if guid.lower() in listed - visible else {})
            for guid, row in zip(guids, rows_of(gw, port, "GetDetailsOfElements", guids, "detailsOfElements", fields=["id"]))}


def listing(gw, port, found: dict, rows: list[dict], element_type: str, unreadable: int,
            ) -> tuple[dict, str, str]:
    """What the preview says: counts, the first rows of each list, what the note has to begin with, and the other
    sentences for it. rows describes each row of the batch as the user knows it."""
    # still to be decided first, then by kind
    duplicates = sorted(found["duplicates"], key=lambda d: (d["create"], d["kind"], d["row"]))
    shown, partly = duplicates[:SHOWN_ROWS], found["overlaps"][:SHOWN_ROWS]
    names = _element_names(gw, port, element_type, list(dict.fromkeys(
        [h["guid"] for d in shown for h in d["existing"][:SHOWN_ELEMENTS]] +
        [guid for o in partly for guid in o["existing"][:SHOWN_ELEMENTS]])))

    def describe(entry: dict, hits: list[dict]) -> dict:
        more = len(entry["existing"]) - SHOWN_ELEMENTS
        return rows[entry["row"]] | {k: v for k, v in entry.items() if k != "row"} | {
            "existing": [h | names[h["guid"]] for h in hits[:SHOWN_ELEMENTS]],
            "same_batch": [rows[t["row"]] | {k: v for k, v in t.items() if k != "row"} if isinstance(t, dict) else rows[t]
                           for t in entry["same_batch"][:SHOWN_ELEMENTS]],
        } | ({"existing_not_shown": more} if more > 0 else {})

    skipped = len(rows) - len(found["build"])
    out = {"to_create": len(found["build"]), "not_created": skipped,
           "duplicates": [describe(d, d["existing"]) for d in shown],
           "duplicates_not_shown": len(duplicates) - len(shown),
           "overlaps": [describe({k: v for k, v in o.items() if k != "by_outline"}, [
               {"guid": guid} | ({"by_outline": True} if guid in o["by_outline"] else {}) for guid in o["existing"]])
               for o in partly],
           "overlaps_not_shown": len(found["overlaps"]) - len(partly), "unreadable_existing": unreadable}
    note = ""
    if skipped:
        note += (f" {skipped} of {len(rows)} are not created: something is already at the same place (duplicates). Show them "
                 "to the user. Only if the user names rows to create anyway, preview again with their approval_id in "
                 "approved_duplicates; never decide this for the user.")
    if found["overlaps"]:
        note += f" {len(found['overlaps'])} partly overlap something (overlaps) and are created; tell the user."
    if any(o["by_outline"] for o in found["overlaps"]):
        note += (" by_outline marks elements that are no box in line with the wall: only the box around them was compared, so "
                 "they may not really touch; say so.")
    first = (f"WARNING: {unreadable} existing elements could not be read, so more duplicates are possible. Tell the user "
             "this first, before asking for confirmation. ") if unreadable else ""
    if not found["build"]:
        note += " Nothing is left to create, so there is no plan_token."
    return out, first, note
