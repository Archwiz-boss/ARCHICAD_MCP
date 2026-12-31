"""Placing views keeps the fixed grid and skips the cells that drawings already on the layout block."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import sheets
from fake_archicad import FakeArchicad, g

LAYOUT, OTHER = g(500), g(501)


@pytest.fixture
def m():
    """An open floor plan and a layout that is not in front: its drawings give details only when asked for."""
    m = FakeArchicad()
    m.header_only_elsewhere = True
    m.add_story(0, "1F")
    lay = m.add_nav("LayoutBook", "LayoutItem", "平面圖", "A-1")
    m.databases[lay["navigatorItemId"]["guid"]] = LAYOUT
    m.views = {n: m.add_nav("PublicViewMap", "StoryItem", f"{n}F", str(n))["navigatorItemId"]["guid"] for n in (1, 2, 3)}
    return m


def draw(m, n, x0, y0, x1, y1, database=LAYOUT, **details):
    m.add_element(g(n), "Drawing", 0, {"bounds": {"xMin": x0, "yMin": y0, "xMax": x1, "yMax": y1}} | details)
    m.elements[g(n)]["database"] = database


def preview(m, views=("1", "2"), **kw):
    """Cells of 0.3 x 0.2 with the lower-left corner of the grid at (0, 0), two columns."""
    kw = {"origin_x_m": 0.0, "origin_y_m": 0.0, "rows": 2} | kw
    return sheets.preview_place_views_impl(m, 1, "A-1", list(views), **kw)


def apply(m, p):
    return sheets.apply_place_views_impl(m, 1, p["plan_token"])


def cells(p):
    return {r["view"]: r["cell"] for r in p["plan"]}


def test_a_blocked_cell_is_skipped_and_named(m):
    draw(m, 600, 0.05, 0.25, 0.2, 0.35, customName="索引圖")  # inside the first cell, upper left
    p = preview(m)
    assert cells(p) == {"1 1F": [0, 1], "2 2F": [1, 0]} and p["unplaced"] == []
    (skip,) = p["skipped_cells"]
    assert skip["cell"] == [0, 0] and skip["position_m"] == {"x": 0.0, "y": 0.2}
    assert skip["blocked_by"] == [{"drawing_guid": g(600), "name": "索引圖", "bounds_m": {
        "xMin": 0.05, "yMin": 0.25, "xMax": 0.2, "yMax": 0.35}}]
    assert p["drawings_already_on_layout"] == 1 and not m.writes and m.window == "FloorPlan"
    out = apply(m, p)
    assert out["success"] and out["overlaps"] == []
    sent = m.writes[0]["CreateDrawings"]["drawingsData"]
    assert [d["position"] for d in sent] == [{"x": 0.3, "y": 0.2}, {"x": 0.0, "y": 0.0}]


def test_an_empty_layout_keeps_the_grid(m):
    draw(m, 600, 0, 0, 1, 1, database=OTHER)  # another layout
    p = preview(m, ("1", "2", "3"), rows=None)
    assert cells(p) == {"1 1F": [0, 0], "2 2F": [0, 1], "3 3F": [1, 0]} and p["grid"]["rows"] == 2
    assert p["skipped_cells"] == p["unplaced"] == p["already_on_layout"] == p["warnings"] == []


@pytest.mark.parametrize("dx, dy, blocked", [
    (0.009, 0.0, True), (0.010, 0.0, False),     # beside the grid: 10 mm between columns
    (0.0, 0.014, True), (0.0, 0.015, False),     # above the grid: 15 mm between rows
    (0.009, 0.014, True), (0.009, 0.015, False), (0.010, 0.014, False),  # off the corner: one gap is enough
])
def test_the_upstream_gaps_are_kept(m, dx, dy, blocked):
    x0 = 0.3 + dx if dx else 0.1
    y0 = 0.2 + dy if dy else 0.05
    draw(m, 600, x0, y0, x0 + 0.1, y0 + 0.1)
    p = preview(m, ("1",), columns=1, rows=1)
    assert bool(p["skipped_cells"]) is blocked and bool(p["plan"]) is not blocked


def test_the_gaps_can_be_set(m):
    draw(m, 600, 0.305, 0.0, 0.4, 0.1)
    one = {"columns": 1, "rows": 1}
    assert preview(m, ("1",), **one)["plan"] == []
    assert preview(m, ("1",), column_gap_m=0.005, **one)["plan"]
    assert preview(m, ("1",), column_gap_m=0, row_gap_m=0, **one)["grid"]["gaps_m"] == {"row": 0, "column": 0}


def test_views_without_a_free_cell_are_listed_and_not_stacked(m):
    draw(m, 600, 0.05, 0.05, 0.2, 0.1)
    p = preview(m, ("1", "2"), rows=None)  # one row of two cells, the first one blocked
    assert cells(p) == {"1 1F": [0, 1]}
    assert p["unplaced"] == [{"view": "2 2F", "navigator_guid": m.views[2], "reason": "no free cell left"}]
    assert "no free cell" in p["warnings"][0]
    out = apply(m, p)
    assert [c["view"] for c in out["created"]] == ["1 1F"] and out["unplaced"] == p["unplaced"]
    assert "not placed" in out["summary"] and len(m.writes) == 1


def test_nothing_is_written_when_every_cell_is_blocked(m):
    draw(m, 600, 0, 0, 1, 1)
    p = preview(m)
    assert p["plan"] == [] and len(p["skipped_cells"]) == 4 and len(p["unplaced"]) == 2
    with pytest.raises(ArchicadDataError, match="plan is empty"):
        apply(m, p)
    assert not m.writes


def unopened(m):
    m.unopened = {LAYOUT}


def no_confirmation(m):
    real = m._t_GetElementsByType
    m._t_GetElementsByType = lambda p: {k: v for k, v in real(p).items() if k != "executionResultForDatabases"}


def no_bounds(m):
    del m.elements[g(600)]["details"]["bounds"]


def not_a_number(m):
    m.elements[g(600)]["details"]["bounds"]["xMax"] = float("nan")


def read_error(m):
    m._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [{"error": {"code": -1, "message": "x"}} for _ in p["elements"]]}


UNREADABLE = [unopened, no_confirmation, no_bounds, not_a_number, read_error]


@pytest.mark.parametrize("change", UNREADABLE)
def test_unreadable_drawings_give_no_token(m, change):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    change(m)
    with pytest.raises(ArchicadDataError, match="free cells are unknown.*Open the layout"):
        preview(m)


@pytest.mark.parametrize("change", UNREADABLE)
def test_drawings_that_became_unreadable_are_refused(m, change):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    p = preview(m)
    change(m)
    with pytest.raises(ArchicadDataError, match="free cells are unknown"):
        apply(m, p)
    assert not m.writes


def test_a_drawing_added_in_a_cell_after_the_preview_is_refused(m):
    p = preview(m)
    draw(m, 600, 0.35, 0.25, 0.4, 0.3)
    for match in ("drawings on the layout changed", "plan_token"):
        with pytest.raises(ArchicadDataError, match=match):
            apply(m, p)
    assert not m.writes


def test_a_drawing_added_outside_the_cells_does_not_matter(m):
    p = preview(m)
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    out = apply(m, p)
    assert out["success"] and out["drawings_already_on_layout"] == 1


def test_a_view_already_on_the_layout_is_pointed_out(m):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1, sourceNavigatorItemId={"guid": m.views[2].upper()})
    draw(m, 601, 3.0, 2.0, 3.1, 2.1)
    p = preview(m)
    assert p["already_on_layout"] == [{"view": "2 2F", "drawing_guids": [g(600)]}]
    assert "already on this layout" in p["warnings"][0] and "which view 1 of the drawings" in p["warnings"][1]


def test_the_same_view_added_after_the_preview_is_refused(m):
    p = preview(m)
    draw(m, 600, 2.0, 2.0, 2.1, 2.1, sourceNavigatorItemId={"guid": m.views[1]})
    with pytest.raises(ArchicadDataError, match="plan_token"):
        apply(m, p)
    assert not m.writes


def test_a_blocking_drawing_without_a_name_gets_the_one_of_its_view(m):
    draw(m, 600, 0.05, 0.25, 0.2, 0.35, sourceNavigatorItemId={"guid": m.views[3]})
    assert preview(m)["skipped_cells"][0]["blocked_by"][0]["name"] == "3 3F"


@pytest.mark.parametrize("bad", [{"rows": 0}, {"row_gap_m": -0.01}, {"column_gap_m": float("nan")}, {"rows": 501}])
def test_bad_grid_settings_are_refused(m, bad):
    with pytest.raises(ArchicadDataError, match="rows|gap"):
        preview(m, **bad)


# ---- one judgement for the cells and for the check after the write

def test_any_real_overlap_blocks_a_cell_or_is_reported(m):
    """0.05 mm of overlap with no gap set, first against the cell, then against a drawing wider than its cell."""
    one = {"columns": 1, "rows": 1, "column_gap_m": 0, "row_gap_m": 0}
    draw(m, 600, 0.24995, 0.0, 0.4, 0.1)
    assert preview(m, ("1",), cell_width_m=0.25, **one)["plan"] == []
    p = preview(m, ("1",), cell_width_m=0.2, **one)  # the new drawing is 0.25 wide
    assert apply(m, p)["overlaps"] == [["1 1F", f"already on the layout: {g(600)}"]]


def test_a_gap_a_little_too_small_blocks_a_cell_or_is_reported(m):
    draw(m, 600, 0.25995, 0.0, 0.4, 0.1)  # 9.95 mm beside a drawing or cell that ends at 0.25
    assert preview(m, ("1",), columns=1, rows=1, cell_width_m=0.25)["plan"] == []
    out = apply(m, preview(m, ("1",), columns=1, rows=1, cell_width_m=0.2))
    assert out["overlaps"] == [] and out["too_close"] == [["1 1F", f"already on the layout: {g(600)}"]]


def test_exact_gaps_and_touching_new_drawings_are_no_finding(m):
    draw(m, 600, 0.51, 0.0, 0.6, 0.1)  # exactly 10 mm beside the second new drawing
    out = apply(m, preview(m, rows=1, cell_width_m=0.25))
    assert out["overlaps"] == out["too_close"] == []


# ---- the list of drawings

@pytest.mark.parametrize("entry", [{"elementId": {}}, {}, {"elementId": {"guid": ""}}, None])
def test_a_listed_drawing_without_a_guid_gives_no_token(m, entry):
    real = m._t_GetElementsByType
    m._t_GetElementsByType = lambda p: (lambda r: r | {"elements": r["elements"] + [entry]})(real(p))
    with pytest.raises(ArchicadDataError, match="1 of 1 listed drawings has no GUID.*free cells are unknown"):
        preview(m)


def test_a_confirmed_layout_without_a_list_gives_no_token(m):
    m._t_GetElementsByType = lambda p: {"executionResultForDatabases": [{"success": True}]}
    with pytest.raises(ArchicadDataError, match="no list of drawings.*free cells are unknown"):
        preview(m)


# ---- drawings that arrive while the views are being placed

def when(m, command, hook):
    """Run hook once, just before Archicad answers this command."""
    real, done = getattr(m, "_t_" + command), []

    def answer(p):
        if not done:
            done.append(1)
            hook()
        return real(p)

    setattr(m, "_t_" + command, answer)


@pytest.mark.parametrize("command", ["GetStories", "CreateDrawings"])
def test_a_drawing_added_during_the_apply_is_checked_too(m, command):
    p = preview(m, ("1",))
    when(m, command, lambda: draw(m, 600, 0.05, 0.25, 0.2, 0.35))
    out = apply(m, p)
    assert out["added_during_apply"] == [g(600)] and out["drawings_already_on_layout"] == 0
    assert out["overlaps"] == [["1 1F", f"added during the apply: {g(600)}"]]


def test_a_drawing_removed_during_the_apply_is_no_finding(m):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    p = preview(m, ("1",))
    when(m, "CreateDrawings", lambda: m.elements.pop(g(600)))
    out = apply(m, p)
    assert out["overlaps"] == out["size_unreadable"] == [] and out["success"]


def test_a_new_drawing_on_another_layout_is_a_mismatch(m):
    p, real = preview(m, ("1",)), m._t_CreateDrawings

    def elsewhere(params):
        out = real(params)
        m.elements[out["elements"][0]["elementId"]["guid"]]["database"] = OTHER
        return out

    m._t_CreateDrawings = elsewhere
    out = apply(m, p)
    assert out["read_back_mismatch"][0]["read_back"] == "not on the layout" and not out["success"]


def test_a_layout_that_cannot_be_listed_after_the_write_is_reported(m):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    p, real = preview(m, ("1",)), m._t_CreateDrawings

    def close(params):
        out = real(params)
        m._t_GetElementsByType = lambda q: {"elements": [], "executionResultForDatabases": [{"success": False}]}
        return out

    m._t_CreateDrawings = close
    out = apply(m, p)
    assert len(out["created"]) == 1 and out["layout_not_reread"] and not out["success"]


# ---- what success means

def after_create(m, change):
    """Change the details of the new drawings before they are read back."""
    real = m._t_CreateDrawings

    def create(p):
        out = real(p)
        for e in out["elements"]:
            change(m.elements[e["elementId"]["guid"]]["details"])
        return out

    m._t_CreateDrawings = create


def test_success_when_every_planned_drawing_is_placed_and_checked(m):
    out = apply(m, preview(m))
    assert next(iter(out)) == "summary" and out["summary"] == "Placed 2 of 2 views."
    assert out["success"] and out["needs_review"] == []


def test_views_without_a_free_cell_are_no_failure_but_are_said_first(m):
    draw(m, 600, 0.05, 0.05, 0.2, 0.1)
    out = apply(m, preview(m, rows=None))
    assert out["success"] and next(iter(out)) == "summary"
    assert out["summary"] == "Placed 1 of 2 views; 1 not placed: no free cell, as the preview showed."


@pytest.mark.parametrize("change, reason", [
    (lambda d: d.pop("bounds"), "extent could not be read"),
    (lambda d: d.update(sourceNavigatorItemId={"guid": g(9999)}), "shows another view"),
    (lambda d: d["bounds"].update(xMax=5.0), "overlaps"),
])
def test_a_new_drawing_that_needs_a_look_is_no_success(m, change, reason):
    draw(m, 600, 4.0, 0.0, 4.5, 1.0)
    p = preview(m, ("1",))
    after_create(m, change)
    out = apply(m, p)
    (row,) = out["needs_review"]
    assert not out["success"] and [row["drawing_guid"]] == [c["drawing_guid"] for c in out["created"]]
    assert row["view"] == "1 1F" and reason in row["reasons"][0] and "1 drawings need a look" in out["summary"]


def test_a_new_drawing_too_close_to_another_one_is_no_success(m):
    draw(m, 600, 0.255, 0.0, 0.4, 0.1)
    out = apply(m, preview(m, ("1",), columns=1, rows=1, cell_width_m=0.2))
    assert not out["success"] and "closer than the gaps" in out["needs_review"][0]["reasons"][0]


def test_an_older_drawing_that_cannot_be_read_afterwards_is_no_success(m):
    draw(m, 600, 2.0, 2.0, 2.1, 2.1)
    p = preview(m, ("1",))
    when(m, "CreateDrawings", lambda: m.elements[g(600)]["details"].pop("bounds"))
    out = apply(m, p)
    assert not out["success"] and [r["drawing_guid"] for r in out["needs_review"]] == [g(600)]


def test_a_source_that_is_not_reported_is_said_but_is_no_failure(m):
    p = preview(m, ("1",))
    after_create(m, lambda d: d.pop("sourceNavigatorItemId"))
    out = apply(m, p)
    assert out["success"] and out["source_not_reported"] == ["1 1F"]


def test_refused_and_missing_drawings_are_counted_as_not_placed(m):
    p, real = preview(m, ("1", "2", "3")), m._t_CreateDrawings

    def create(params):
        out = real(params)
        del m.elements[out["elements"][0]["elementId"]["guid"]]
        gone = out["elements"][1]["elementId"]["guid"]
        del m.elements[gone]
        out["elements"][1] = {"error": {"code": -1, "message": "x"}}
        return out

    m._t_CreateDrawings = create
    out = apply(m, p)
    assert not out["success"] and out["summary"].startswith(
        "Placed 1 of 3 views; 1 not placed: refused by Archicad; 1 answered as placed but not found on the layout")


# ---- which changes of the older drawings matter

def shift(m, dx):
    for k in ("xMin", "xMax"):
        m.elements[g(600)]["details"]["bounds"][k] += dx


def test_an_older_drawing_moved_within_its_blocked_cell_does_not_matter(m):
    draw(m, 600, 0.05, 0.25, 0.2, 0.35, customName="索引圖")
    p = preview(m)
    shift(m, 0.001)
    m.elements[g(600)]["details"]["customName"] = "改名"
    out = apply(m, p)
    assert out["success"] and [d["position"] for d in m.writes[0]["CreateDrawings"]["drawingsData"]] == [
        r["position_m"] for r in p["plan"]]


@pytest.mark.parametrize("change", [
    lambda m: shift(m, 0.1),  # now reaches into the next cell, which is to be used
    lambda m: shift(m, 0.095),  # closer to that cell than the gap
    lambda m: shift(m, 5.0),  # its cell is free again
    lambda m: draw(m, 601, 0.05, 0.25, 0.1, 0.3),  # a second drawing in the blocked cell
])
def test_a_change_that_may_matter_is_still_refused(m, change):
    draw(m, 600, 0.05, 0.25, 0.2, 0.35)
    p = preview(m)
    change(m)
    with pytest.raises(ArchicadDataError, match="drawings on the layout changed"):
        apply(m, p)
    assert not m.writes


def test_a_drawing_that_shows_another_view_is_not_counted_as_placed(m):
    p, real = preview(m), m._t_CreateDrawings

    def create(params):
        out = real(params)
        first = out["elements"][0]["elementId"]["guid"]
        m.elements[first]["details"]["sourceNavigatorItemId"] = {"guid": m.views[3]}
        return out

    m._t_CreateDrawings = create
    out = apply(m, p)
    assert out["summary"].startswith("Placed 1 of 2 views; 1 shows another view") and not out["success"]
    assert len(out["created"]) == 2


def test_nothing_is_called_placed_when_the_layout_cannot_be_read_again(m):
    p, real = preview(m, ("1",)), m._t_CreateDrawings

    def create(params):
        out = real(params)
        m.elements[out["elements"][0]["elementId"]["guid"]]["database"] = OTHER
        m._t_GetElementsByType = lambda q: {"elements": [], "executionResultForDatabases": [{"success": False}]}
        return out

    m._t_CreateDrawings = create
    out = apply(m, p)
    assert out["summary"].startswith(
        "Archicad reported 1 of 1 views as created, but the layout could not be read again to check them")
    assert "Placed" not in out["summary"] and len(out["created"]) == 1 and not out["success"]
