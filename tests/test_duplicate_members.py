"""Columns and beams already at the place where new ones are to be built. Offline tests only."""

import math
import random
import time

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import duplicates, dxf
from fake_archicad import g
from test_undo_notes import model

REFUSED = "changed since the preview.*Nothing was written"
RANDOM_CASES = 200


@pytest.fixture
def gw():
    gw = model()
    gw.add_story(1, "2F", 3.0)
    return gw


def written(gw, command):
    return [item for w in gw.writes if command in w for item in next(iter(w[command].values()))]


# ---- columns ------------------------------------------------------------------

def col(x, y=0.0, width=0.4, depth=0.6, **more):
    return {"x": x, "y": y, "width": width, "depth": depth} | more


def add_column(gw, guid, x, y=0.0, width=0.4, depth=0.6, height=3.0, floor=0, eid="", round_=False, **details):
    gw.add_element(guid, "Column", floor, {"origin": {"x": x, "y": y}, "height": height, "segments": [
        {"structureType": "Basic", "width": width, "depth": depth, "circleBased": round_}]} | details, eid=eid)


def columns(gw, rows=None, **args):
    return dxf.preview_create_columns_impl(gw, 1, "1F", rows or [col(0.0), col(6.0), col(12.0)],
                                           **{"height_m": 3.0, "building_material": "RC"} | args)


def apply_columns(gw, p):
    return dxf.apply_create_columns_impl(gw, 1, p["plan_token"])


def xs(p):
    return [c["x"] for c in p["plan"]]


@pytest.mark.parametrize("at, distance", [((6.0, 0.0), 0.0), ((6.03, 0.04), 0.05), ((5.95, 0.0), 0.05)],
                         ids=["same", "50 mm diagonal", "50 mm"])
def test_a_column_that_is_there_is_listed_and_not_created(gw, at, distance):
    add_column(gw, g(50), *at, eid="C2")
    p = columns(gw)
    assert xs(p) == [0.0, 12.0] and (p["to_create"], p["not_created"], p["count"], p["plan_total"]) == (2, 1, 2, 2)
    [d] = p["duplicates"]
    assert (d["item"], d["x"], d["create"], d["kind"]) == (2, 6.0, False, "same place and size")
    assert d["existing"] == [{"guid": g(50), "id": "C2", "distance_m": pytest.approx(distance, abs=1e-6), "same_size": True}]
    assert "1 of 3 are not created" in p["note"] and "never decide this for the user" in p["note"]
    out = apply_columns(gw, p)
    assert out["success"] and [c["coordinates"]["x"] for c in written(gw, "CreateColumns")] == [0.0, 12.0]


def test_columns_of_another_story_or_farther_away_are_no_duplicates(gw):
    add_column(gw, g(50), 6.0, floor=1)
    add_column(gw, g(51), 6.051)
    add_column(gw, g(52), 0.04, 0.04)  # 56.6 mm
    p = columns(gw)
    assert xs(p) == [0.0, 6.0, 12.0] and p["duplicates"] == p["overlaps"] == [] and p["not_created"] == 0
    assert apply_columns(gw, p)["created"] == 3


@pytest.mark.parametrize("other", [{"width": 0.5}, {"depth": 0.5}, {"height": 3.6}, {"round_": True},
                                   {"segments": []}, {"segments": [{"width": "0.4", "depth": 0.6}]}], ids=str)
def test_another_size_at_the_same_place_is_listed_apart(gw, other):
    add_column(gw, g(50), 6.0, **other)
    p = columns(gw)
    [d] = p["duplicates"]
    assert d["kind"] == "same place, other size" and d["create"] is False and xs(p) == [0.0, 12.0]


def test_columns_of_one_batch_at_the_same_place(gw):
    p = columns(gw, [col(0.0, id="A"), col(0.03, id="B"), col(6.0), col(0.0, width=0.8, id="C")])
    assert xs(p) == [0.0, 6.0] and p["not_created"] == 2
    kinds = {d["id"]: (d["kind"], d["same_batch"][0]["id"], d["existing"]) for d in p["duplicates"]}
    assert kinds == {"B": ("same place and size", "A", []), "C": ("same place, other size", "A", [])}


def test_the_user_names_the_columns_to_create_anyway(gw):
    add_column(gw, g(50), 0.0)
    add_column(gw, g(51), 6.0)
    p = columns(gw)
    ids = {d["x"]: d["approval_id"] for d in p["duplicates"]}
    assert set(ids) == {0.0, 6.0} and len(set(ids.values())) == 2 and xs(p) == [12.0]
    q = columns(gw, approved_duplicates=[ids[6.0]])
    assert xs(q) == [6.0, 12.0] and [(d["x"], d["create"]) for d in q["duplicates"]] == [(0.0, False), (6.0, True)]
    assert apply_columns(gw, q)["created"] == 2


def test_an_approval_holds_only_for_what_the_user_saw(gw):
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        columns(gw, approved_duplicates=["yes"])
    add_column(gw, g(50), 6.0)
    seen = columns(gw)["duplicates"][0]["approval_id"]
    assert columns(gw, approved_duplicates=[seen])["to_create"] == 3
    for change in (lambda: gw.elements[g(50)]["details"]["origin"].update(x=6.001),
                   lambda: gw.elements[g(50)]["details"]["segments"][0].update(width=0.45),
                   lambda: add_column(gw, g(51), 6.0)):
        change()
        with pytest.raises(ArchicadDataError, match="ask the user again"):
            columns(gw, approved_duplicates=[seen])
        seen = columns(gw)["duplicates"][0]["approval_id"]
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):  # the same batch at another height
        columns(gw, approved_duplicates=[seen], height_m=3.3)
    assert not gw.writes


@pytest.mark.parametrize("approve", [False, True])
def test_a_column_added_after_the_preview_stops_the_apply(gw, approve):
    add_column(gw, g(50), 0.0)
    p = columns(gw, approved_duplicates=[columns(gw)["duplicates"][0]["approval_id"]] if approve else None)
    add_column(gw, g(51), 12.02)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_columns(gw, p)
    with pytest.raises(ArchicadDataError, match="plan_token"):  # used up
        apply_columns(gw, p)
    assert not gw.writes


@pytest.mark.parametrize("change", [
    lambda gw: gw.elements[g(50)]["details"]["origin"].update(x=6.01),
    lambda gw: gw.elements[g(50)]["details"].update(height=4.0), lambda gw: gw.elements.pop(g(50))],
    ids=["moved", "resized", "gone"])
def test_a_changed_duplicate_stops_the_apply(gw, change):
    add_column(gw, g(50), 6.0)
    p = columns(gw)
    change(gw)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_columns(gw, p)
    assert not gw.writes


def test_columns_that_change_far_away_do_not_stop_the_apply(gw):
    add_column(gw, g(50), 60.0)
    p = columns(gw)
    add_column(gw, g(51), 6.06)  # 60 mm from a planned column
    add_column(gw, g(52), 6.0, floor=1)
    gw.elements[g(50)]["details"]["origin"]["x"] = 61.0
    assert apply_columns(gw, p)["created"] == 3


def test_no_columns_left_to_create_gives_no_token(gw):
    assert apply_columns(gw, columns(gw))["success"]
    p = columns(gw)
    assert p["plan"] == [] and p["plan_token"] is None and (p["to_create"], p["not_created"]) == (0, 3)
    assert "no plan_token" in p["note"] and "single-use plan_token" not in p["note"]


@pytest.mark.parametrize("broken", [{"origin": None}, {"origin": {"x": "6", "y": 0}}, {"origin": {"x": math.nan, "y": 0}},
                                    {"origin": [6, 0]}], ids=str)
def test_unreadable_columns_are_counted(gw, broken):
    add_column(gw, g(50), 6.0, **broken)
    p = columns(gw)
    assert p["unreadable_existing"] == 1 and p["note"].startswith("WARNING: 1 existing elements could not be read")
    assert p["plan_token"] and p["to_create"] == 3
    assert apply_columns(gw, p)["success"]


@pytest.mark.parametrize("row", [{"error": {"code": -1}}, {"floorIndex": None}, {"floorIndex": 0.5}, {"type": "Beam"},
                                 {"details": None}], ids=str)
def test_a_column_whose_row_cannot_be_used_is_counted(gw, row):
    add_column(gw, g(50), 6.0)
    details = gw._t_GetDetailsOfElements
    gw._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [
        r | row if r.get("type") == "Column" else r for r in details(p)["detailsOfElements"]]}
    p = columns(gw)
    assert (p["unreadable_existing"], p["not_created"]) == (1, 0) and p["note"].startswith("WARNING: 1 ")


def test_columns_without_a_guid_are_counted(gw):
    listed = gw._t_GetElementsByType
    gw._t_GetElementsByType = lambda p: {"elements": [{}, {"elementId": {"guid": ""}}]} if p["elementType"] == "Column" \
        else listed(p)
    p = columns(gw)
    assert p["unreadable_existing"] == 2 and p["plan_token"] and p["note"].startswith("WARNING: 2 ")


@pytest.mark.parametrize("fail", [
    lambda gw: gw.failing.add("GetElementsByType"), lambda gw: gw.failing.add("GetDetailsOfElements"),
    lambda gw: setattr(gw, "_t_GetElementsByType", lambda p: {"elements": [], "cancelled": True}),
    lambda gw: setattr(gw, "_t_GetDetailsOfElements", lambda p: {"detailsOfElements": []}),
    lambda gw: setattr(gw, "_t_GetDetailsOfElements", lambda p: {}),
    lambda gw: setattr(gw, "window", "Layout")],
    ids=["list fails", "details fail", "list cancelled", "details cut short", "no details", "layout in front"])
def test_no_token_when_the_columns_cannot_be_read(gw, fail):
    add_column(gw, g(50), 60.0)
    p = columns(gw)
    fail(gw)
    with pytest.raises(Exception):
        columns(gw)
    with pytest.raises(Exception):
        apply_columns(gw, p)
    assert not gw.writes


def test_a_duplicate_column_on_a_hidden_layer_is_found_and_marked(gw):
    add_column(gw, g(50), 6.0)
    gw.hidden.add(g(50))
    assert columns(gw)["duplicates"][0]["existing"][0]["on_hidden_layer"] is True


def test_the_column_list_stops_at_60_rows_and_says_so(gw):
    for i in range(71):
        add_column(gw, g(100 + i), float(i * 3), eid=f"C{i}")
    p = columns(gw, [col(float(i * 3)) for i in range(75)])
    assert len(p["duplicates"]) == duplicates.SHOWN_ROWS and p["duplicates_not_shown"] == 11
    assert (p["to_create"], p["not_created"]) == (4, 71) and "71 of 75 are not created" in p["note"]


def old_columns_request(rows, story_index, level, height, dx, dy, favorite, material):
    """What apply sent before duplicates were looked for."""
    out = []
    for c in rows:
        it = {"coordinates": {"x": round(c["x"] + dx, 6), "y": round(c["y"] + dy, 6), "z": level}, "floorIndex": story_index,
              "height": height, "width": c["width"], "depth": c["depth"], "axisRotationAngle": c.get("angle", 0.0),
              "circleBased": bool(c.get("round"))}
        if c.get("label") or c.get("id"):
            it["id"] = str(c.get("label") or c.get("id"))
        if favorite:
            it["favoriteName"] = favorite
        if material:
            it["buildingMaterialId"] = {"guid": material}
        out.append(it)
    return out


def test_without_duplicates_the_same_columns_are_written_as_before():
    rng = random.Random(76)
    for _ in range(RANDOM_CASES):
        gw = model()
        gw.add_story(1, "2F", 3.0)
        story = rng.choice([0, 1])
        places = rng.sample([(x * 0.5, y * 0.5) for x in range(40) for y in range(40)], rng.randint(2, 40))
        split = rng.randint(1, len(places) - 1)
        rows = [col(x, y, rng.choice([0.4, 0.5, 0.8]), rng.choice([0.4, 0.6]), round=rng.random() < 0.2,
                    angle=rng.choice([0.0, 0.5])) | rng.choice([{}, {"label": "C1"}, {"id": 7}]) for x, y in places[:split]]
        dx, dy, height = rng.choice([0.0, 0.25, -3.0]), rng.choice([0.0, 0.25]), rng.choice([3.0, 4.2])
        for n, (x, y) in enumerate(places[split:]):  # other places of this story, and the same places on the other one
            add_column(gw, g(100 + n), x + dx, y + dy, floor=story)
        for n, (x, y) in enumerate(places[:split]):
            add_column(gw, g(500 + n), x + dx, y + dy, floor=1 - story)
        favorite, material = rng.choice([(None, "RC"), ("Fav", None), ("Fav", "RC")])
        p = dxf.preview_create_columns_impl(gw, 1, ["1F", "2F"][story], rows, height, dx, dy, favorite, material)
        assert (p["not_created"], p["duplicates"], p["unreadable_existing"]) == (0, [], 0)
        assert dxf.apply_create_columns_impl(gw, 1, p["plan_token"])["success"]
        assert written(gw, "CreateColumns") == old_columns_request(
            rows, story, [0.0, 3.0][story], height, dx, dy, favorite, g(10) if material else None)


def test_500_columns_against_5000_are_quick(gw):
    """The whole preview and apply with a gateway that answers at once: what this server adds to Archicad's own time."""
    for i in range(5000):
        add_column(gw, g(1000 + i), (i % 100) * 6.0, (i // 100) * 6.0)
    rows = [col((i % 50) * 12.0 + (3.0 if i % 2 else 0.0), (i // 50) * 6.0) for i in range(500)]
    start = time.perf_counter()
    p = columns(gw, rows)
    preview = time.perf_counter() - start
    assert (p["to_create"], p["not_created"]) == (250, 250)
    start = time.perf_counter()
    assert apply_columns(gw, p)["created"] == 250
    print(f"\ncolumns 500 against 5000: preview {preview:.2f} s, apply {time.perf_counter() - start:.2f} s")
    assert preview < 20  # about 0.3 s; the limit is for slow machines


# ---- beams --------------------------------------------------------------------

def beam(y, x0=0.0, x1=6.0, **more):
    return {"start": {"x": x0, "y": y}, "end": {"x": x1, "y": y}} | more


def add_beam(gw, guid, start, end, z=3.0, width=0.3, height=0.6, floor=0, eid="", **details):
    gw.add_element(guid, "Beam", floor, {
        "begCoordinate": {"x": start[0], "y": start[1]}, "endCoordinate": {"x": end[0], "y": end[1]}, "zCoordinate": z,
        "segments": [{"geometry": {"structureType": "Basic", "width": width, "height": height}}]} | details, eid=eid)


def beams(gw, rows=None, **args):
    args = {"level_m": 3.0, "width_m": 0.3, "height_m": 0.6, "building_material": "RC"} | args
    return dxf.preview_create_beams_impl(gw, 1, "1F", rows or [beam(0.0), beam(4.0), beam(8.0)], **args)


def apply_beams(gw, p):
    return dxf.apply_create_beams_impl(gw, 1, p["plan_token"])


def ys(p):
    return [b["start"]["y"] for b in p["plan"]]


@pytest.mark.parametrize("start, end, z, distance", [
    ((0, 4), (6, 4), 3.0, 0.0), ((6, 4), (0, 4), 3.0, 0.0), ((0.03, 4.04), (6, 4), 3.0, 0.05), ((0, 4), (6, 4), 2.95, 0.0),
    ((6, 4.03), (0, 4), 3.04, 0.03)], ids=["same", "other way round", "50 mm in plan", "50 mm lower", "30 mm and higher"])
def test_a_beam_that_is_there_is_listed_and_not_created(gw, start, end, z, distance):
    add_beam(gw, g(50), start, end, z, eid="G2")
    p = beams(gw)
    assert ys(p) == [0.0, 8.0] and (p["to_create"], p["not_created"], p["count"], p["plan_total"]) == (2, 1, 2, 2)
    [d] = p["duplicates"]
    assert (d["item"], d["start"], d["create"], d["kind"]) == (2, {"x": 0.0, "y": 4.0}, False, "same place and size")
    assert d["existing"] == [{"guid": g(50), "id": "G2", "distance_m": pytest.approx(distance, abs=1e-6), "same_size": True,
                              "level_difference_m": pytest.approx(z - 3.0)}]
    assert "1 of 3 are not created" in p["note"] and p["overlaps"] == [] and p["other_level_not_created"] == 0
    assert apply_beams(gw, p)["success"]
    assert [b["begCoordinate"]["y"] for b in written(gw, "CreateBeams")] == [0.0, 8.0]


def test_beams_of_another_story_or_farther_away_are_no_duplicates(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), floor=1)
    add_beam(gw, g(51), (0, 4.051), (6, 4.051))  # beside it, more than 50 mm
    add_beam(gw, g(52), (6, 0), (6, 8))  # crosses
    add_beam(gw, g(53), (6, 8), (12, 8))  # goes on from an end
    p = beams(gw)
    assert ys(p) == [0.0, 4.0, 8.0] and p["duplicates"] == p["overlaps"] == [] and p["same_place_other_level"] == 0
    assert apply_beams(gw, p)["created"] == 3


@pytest.mark.parametrize("z, more", [(2.4, {}), (3.6, {}), (1.0, {}), (3.3, {"anchorPoint": "BottomCenter"}),
                                     (3.3, {"anchorPoint": "Center", "segments": [{"geometry": {"width": 0.3, "height": 0.4}}]}),
                                     (2.7, {"segments": []}), (3.3, {"segments": 1})], ids=str)
def test_a_beam_above_or_below_another_is_a_reminder_and_is_created(gw, z, more):
    """An upper and a lower beam at one place in plan are two beams. The new one hangs below its reference line (3.0 to
    2.4); the existing one lies where its anchor says, and one whose depth is not known cannot be said to cross."""
    add_beam(gw, g(50), (6, 4), (0, 4), z, eid="LOW", **more)
    p = beams(gw)
    assert ys(p) == [0.0, 4.0, 8.0] and p["duplicates"] == [] and p["not_created"] == 0
    [o] = p["overlaps"]
    assert o["item"] == 2 and o["existing"] == [
        {"guid": g(50), "id": "LOW", "level_difference_m": pytest.approx(z - 3.0), "same_place_in_plan": True}]
    assert p["same_place_other_level"] == 1 and "may be an upper and a lower beam" in p["note"]
    assert apply_beams(gw, p)["created"] == 3


@pytest.mark.parametrize("z, more", [(2.7, {}), (3.3, {}), (2.949, {}), (3.59, {}), (2.41, {}),
                                     (2.2, {"anchorPoint": "BottomCenter"}), (2.5, {"anchorPoint": "MiddleLeft"}),
                                     (3.3, {"width": 0.5})], ids=str)
def test_a_beam_at_another_level_that_shares_height_is_not_created(gw, z, more):
    """Most likely the same beam at another level: listed, and created only when the user names it."""
    add_beam(gw, g(50), (6, 4.02), (0, 4), z, eid="SAME", **more)
    p = beams(gw)
    assert ys(p) == [0.0, 8.0] and p["overlaps"] == [] and (p["not_created"], p["other_level_not_created"]) == (1, 1)
    [d] = p["duplicates"]
    assert d["item"] == 2 and d["create"] is False and d["kind"] == (
        "same place, other size" if "width" in more else "same place and size")
    assert d["existing"] == [{"guid": g(50), "id": "SAME", "distance_m": pytest.approx(0.02, abs=1e-6),
                              "same_size": "width" not in more, "level_difference_m": pytest.approx(z - 3.0),
                              "crosses_in_height": True}]
    assert "would share some height" in p["note"]
    q = beams(gw, approved_duplicates=[d["approval_id"]])
    assert ys(q) == [0.0, 4.0, 8.0] and apply_beams(gw, q)["created"] == 3
    assert {b["zCoordinate"] for b in written(gw, "CreateBeams")} == {3.0}  # at its own level, not that of the other


def test_the_approval_of_a_beam_that_shares_height_ends_with_its_level(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), 2.7)
    seen = beams(gw)["duplicates"][0]["approval_id"]
    for other in ({"level_m": 3.1}, {"height_m": 0.65}):
        assert beams(gw, **other)["not_created"] == 1
        with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
            beams(gw, approved_duplicates=[seen], **other)
    gw.elements[g(50)]["details"]["anchorPoint"] = "Center"  # its body moves up, still crossing
    with pytest.raises(ArchicadDataError, match="ask the user again"):
        beams(gw, approved_duplicates=[seen])


@pytest.mark.parametrize("bent, name", [({"arcAngle": 1.0}, "curved in plan"), ({"beamShape": "HorizontallyCurved"}, "curved in plan"),
                                        ({"isSlanted": True}, "slanted or curved in height"),
                                        ({"slantAngle": 0.2}, "slanted or curved in height"),
                                        ({"verticalCurveHeight": 0.3}, "slanted or curved in height"),
                                        ({"beamShape": "VerticallyCurved"}, "slanted or curved in height"),
                                        ({"arcAngle": "1"}, "curved in plan")], ids=str)
@pytest.mark.parametrize("z", [3.0, 2.7])
def test_the_ends_of_a_curved_or_slanted_beam_are_a_reminder_only(gw, bent, name, z):
    add_beam(gw, g(50), (0, 4), (6, 4), z, eid="ARC", **bent)
    p = beams(gw)
    assert ys(p) == [0.0, 4.0, 8.0] and p["duplicates"] == [] and p["not_created"] == 0
    [o] = p["overlaps"]
    assert o["existing"] == [{"guid": g(50), "id": "ARC", "level_difference_m": pytest.approx(z - 3.0),
                              "same_place_in_plan": True, "curved_or_slanted": name}]
    assert (p["curved_or_slanted"], p["same_place_other_level"]) == (1, 0) and "Only its two ends were compared" in p["note"]
    gw.elements[g(50)]["details"]["zCoordinate"] = z + 0.01  # still what the preview stands on
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_beams(gw, p)


def test_a_straight_beam_with_explicit_zeros_is_still_a_duplicate(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), arcAngle=0.0, isSlanted=False, slantAngle=0.0, verticalCurveHeight=0,
             beamShape="Straight", anchorPoint="TopCenter")
    assert beams(gw)["not_created"] == 1


# ---- short beams ---------------------------------------------------------------

def short(x0, y0, x1, y1, **more):
    return {"start": {"x": x0, "y": y0}, "end": {"x": x1, "y": y1}} | more


@pytest.mark.parametrize("other, same", [
    ((0, 0, 0.04, 0), True), ((0.04, 0, 0, 0), True), ((0.005, 0.004, 0.045, 0.004), True),
    ((0, 0, -0.04, 0), False), ((0, 0, 0, 0.02), False), ((0, 0, 0.03, 0.03), False), ((0.011, 0, 0.051, 0), False),
    ((0, 0, 0.04, 0.012), False)],
    ids=["same", "other way round", "6 mm off", "opposite from one point", "at a right angle", "45 degrees",
         "11 mm along", "12 mm at one end"])
def test_short_beams_are_one_beam_within_a_quarter_of_their_length(gw, other, same):
    """40 mm beams, as from a drawing read in the wrong unit: the ends may be 10 mm apart, not 50."""
    p = beams(gw, [short(0, 0, 0.04, 0), short(*other)])
    assert (p["not_created"], len(p["duplicates"])) == (int(same),) * 2
    add_beam(gw, g(50), other[:2], other[2:])
    q = beams(gw, [short(0, 0, 0.04, 0)])
    assert q["not_created"] == int(same) and q["same_place_other_level"] == 0
    if not same:  # nothing says that they are at different levels
        assert not any(h.get("same_place_in_plan") for o in q["overlaps"] for h in o["existing"])


@pytest.mark.parametrize("a, b, same", [(0.0999, 0.1001, True), (0.1999, 0.2001, True), (0.2, 0.26, False), (0.2, 0.25, True),
                                        (0.1, 0.13, False), (0.1, 0.124, True)])
def test_the_tolerance_grows_with_the_length_up_to_50_mm(gw, a, b, same):
    """Two beams from one point along one line: the far ends are as far apart as the lengths differ."""
    add_beam(gw, g(50), (0, 0), (b, 0))
    p = beams(gw, [short(0, 0, a, 0)])
    assert p["not_created"] == int(same)
    assert beams(gw, [short(b, 0, 0, 0), short(0, 0, a, 0)], dx_m=50)["not_created"] == int(same)


# ---- every beam that is in the way is named, and the approval is for all of them -------------------

def test_a_second_beam_in_the_way_ends_the_approval(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), 3.2)
    seen = beams(gw)["duplicates"][0]["approval_id"]
    add_beam(gw, g(51), (0, 4), (6, 4), 3.4)
    p = beams(gw)
    assert [h["guid"] for h in p["duplicates"][0]["existing"]] == [g(50), g(51)]
    assert all(h["crosses_in_height"] for h in p["duplicates"][0]["existing"])
    with pytest.raises(ArchicadDataError, match="ask the user again"):
        beams(gw, approved_duplicates=[seen])
    del gw.elements[g(50)]  # one less is another set as well
    with pytest.raises(ArchicadDataError, match="ask the user again"):
        beams(gw, approved_duplicates=[p["duplicates"][0]["approval_id"]])
    assert not gw.writes


def test_a_beam_that_shares_no_height_is_not_named_among_those_that_do(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), 3.2)
    add_beam(gw, g(51), (0, 4), (6, 4), 3.24, anchorPoint="BottomCenter")  # from 3.24 up to 3.84
    p = beams(gw)
    assert [h["guid"] for h in p["duplicates"][0]["existing"]] == [g(50)] and p["overlaps"] == []
    del gw.elements[g(50)]
    p = beams(gw)
    assert p["duplicates"] == [] and p["overlaps"][0]["existing"][0]["guid"] == g(51) and p["same_place_other_level"] == 1


def test_naming_one_beam_does_not_let_its_twin_of_the_batch_through(gw):
    add_beam(gw, g(50), (0, -0.025), (6, -0.025), 3.2)
    rows = [beam(0.0, id="A"), beam(0.04, id="B")]
    p = beams(gw, rows)
    assert [(d["id"], d["create"]) for d in p["duplicates"]] == [("A", False)] and [b["id"] for b in p["plan"]] == ["B"]
    q = beams(gw, rows, approved_duplicates=[p["duplicates"][0]["approval_id"]])
    assert [b["id"] for b in q["plan"]] == ["A"]
    twin = next(d for d in q["duplicates"] if d["id"] == "B")
    assert twin["create"] is False and twin["same_batch"][0]["id"] == "A" and twin["existing"] == []
    assert apply_beams(gw, q)["created"] == 1


def test_only_beams_that_are_still_left_out_are_counted_as_such(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), 3.2)
    p = beams(gw)
    assert (p["not_created"], p["other_level_not_created"]) == (1, 1)
    q = beams(gw, approved_duplicates=[p["duplicates"][0]["approval_id"]])
    assert (q["to_create"], q["not_created"], q["other_level_not_created"]) == (3, 0, 0)
    assert q["duplicates"][0]["existing"][0]["crosses_in_height"] is True and "would share some height" not in q["note"]


@pytest.mark.parametrize("change", [{"arcAngle": 0.8}, {"arcAngle": 0.0}], ids=str)
def test_a_curve_that_changes_after_the_preview_stops_the_apply(gw, change):
    add_beam(gw, g(50), (0, 4), (6, 4), arcAngle=0.4)
    p = beams(gw)
    assert p["curved_or_slanted"] == 1
    gw.elements[g(50)]["details"].update(change)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_beams(gw, p)
    assert not gw.writes


def test_a_slope_that_changes_after_the_preview_stops_the_apply(gw):
    add_beam(gw, g(50), (0, 4), (6, 4), isSlanted=True, slantAngle=0.1)
    p = beams(gw)
    gw.elements[g(50)]["details"]["slantAngle"] = 0.2
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_beams(gw, p)


ANCHORS = {None: 0.0, "TopCenter": 0.0, "Center": 0.5, "MiddleLeft": 0.5, "BottomCenter": 1.0}


def in_the_way(y, z, depth, anchor, bent):
    """Whether an existing beam y mm beside and z mm above a new one (top at 0, 600 deep) is the same beam; all in
    whole millimetres, worked out apart from the tool."""
    if bent or abs(y) > 50:
        return False
    if math.hypot(y, z) <= 50:
        return True
    top = z + (depth or 0) * ANCHORS[anchor]
    return depth is not None and min(0, top) > max(-600, top - depth)


def test_every_beam_in_the_way_is_named_and_no_other():
    rng = random.Random(7181081)
    blocked = 0
    for trial in range(320):
        gw = model()
        expected = set()
        for i in range(1 if trial < 200 else rng.randint(2, 5)):
            y, z = rng.randint(-80, 80), rng.randint(-850, 850)
            depth, anchor = rng.choice([None, 200, 400, 600, 800]), rng.choice(list(ANCHORS))
            bent = rng.random() < 0.12
            more = ({} if anchor is None else {"anchorPoint": anchor}) | ({"segments": []} if depth is None else {}) | (
                {"isSlanted": True} if bent else {})
            ends = [(0, y / 1000), (6, y / 1000)][::rng.choice([1, -1])]
            add_beam(gw, g(100 + i), *ends, 3 + z / 1000, height=(depth or 600) / 1000, **more)
            if in_the_way(y, z, depth, anchor, bent):
                expected.add(g(100 + i))
        p = beams(gw, [beam(0.0)])
        assert {h["guid"] for d in p["duplicates"] for h in d["existing"]} == expected, trial
        assert p["not_created"] == bool(expected)
        blocked += bool(expected)
    assert 40 < blocked < 280


# ---- an approval is for the row the user saw -----------------------------------------

def test_a_column_approval_ends_when_the_row_is_another_one(gw):
    add_column(gw, g(50), 0.0)
    row = col(0.0, id="C1", angle=0.5)
    seen = columns(gw, [row, col(6.0)])["duplicates"][0]["approval_id"]
    # the same rows in another order, and the mark given as label
    q = columns(gw, [col(9.0), col(6.0), col(0.0, label="C1", angle=0.5)], approved_duplicates=[seen])
    assert [c["id"] for c in q["plan"]] == [None, None, "C1"]
    for other in ({"id": "C2"}, {"id": None}, {"angle": 1.57}, {"angle": 0.0}, {"width": 0.5}, {"round": True}, {"x": 0.01}):
        with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
            columns(gw, [col(6.0), row | other], approved_duplicates=[seen])
    assert not gw.writes


def test_a_beam_approval_ends_when_the_row_is_another_one(gw):
    add_beam(gw, g(50), (0, 0), (6, 0))
    row = beam(0.0, id="B1")
    seen = beams(gw, [row, beam(4.0)])["duplicates"][0]["approval_id"]
    q = beams(gw, [beam(9.0), beam(4.0), row], approved_duplicates=[seen])
    assert [b["id"] for b in q["plan"]] == [None, None, "B1"]
    for other in ({"id": "B2"}, {"id": None}, {"width": 0.4}, {"height": 0.7}, {"end": {"x": 6.01, "y": 0.0}}):
        with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
            beams(gw, [beam(4.0), row | other], approved_duplicates=[seen])
    assert not gw.writes


# ---- Archicad answers with the fields that were asked for, and with forms that are not expected ---------

@pytest.mark.parametrize("kind", ["Column", "Beam"])
def test_the_story_of_existing_elements_is_asked_for(gw, kind):
    """Tapir gives only the fields that are named, so the story has to be one of them."""
    asked = []
    details = gw._t_GetDetailsOfElements
    gw._t_GetDetailsOfElements = lambda p: asked.append(p.get("fields")) or details(p)
    if kind == "Column":
        add_column(gw, g(50), 6.0)
        p = columns(gw)
    else:
        add_beam(gw, g(50), (0, 4), (6, 4))
        p = beams(gw)
    assert (p["not_created"], p["unreadable_existing"]) == (1, 0)
    assert {"type", "floorIndex", "details"} <= set(asked[0])


def test_the_fake_gives_only_the_fields_asked_for(gw):
    add_column(gw, g(50), 6.0, eid="C")
    ask = lambda fields: gw.tapir(1, "GetDetailsOfElements", {  # noqa: E731
        "elements": [{"elementId": {"guid": g(50)}}]} | ({"fields": fields} if fields else {}))["detailsOfElements"][0]
    assert set(ask(["details"])) == {"details"} and set(ask(["id"])) == {"id"}
    assert set(ask(["type", "floorIndex"])) == {"type", "floorIndex"}


@pytest.mark.parametrize("segments", [1, {"0": {}}, "x", [1], [None], [[]], None], ids=str)
def test_details_in_another_form_keep_the_place_and_lose_the_size(gw, segments):
    add_column(gw, g(50), 6.0, segments=segments)
    add_beam(gw, g(51), (0, 4), (6, 4), segments=segments)
    for p in (columns(gw), beams(gw)):
        [d] = p["duplicates"]
        assert d["kind"] == "same place, other size" and p["unreadable_existing"] == 0


@pytest.mark.parametrize("broken", [{"begCoordinate": 1}, {"endCoordinate": "x"}, {"zCoordinate": [3.0]},
                                    {"begCoordinate": {"x": [0], "y": 4}}], ids=str)
def test_a_beam_whose_place_is_in_another_form_is_counted(gw, broken):
    add_beam(gw, g(50), (0, 4), (6, 4), **broken)
    p = beams(gw)
    assert (p["unreadable_existing"], p["not_created"]) == (1, 0) and p["plan_token"]


def test_a_beam_moved_in_plan_and_in_height_is_told_by_the_distance_of_its_ends(gw):
    """40 mm in plan and 40 mm in height are 56.6 mm: more than 50, so no duplicate by the ends. The two share height,
    so it is not created all the same."""
    add_beam(gw, g(50), (0, 4.04), (6, 4.04), 3.04)
    p = beams(gw)
    [d] = p["duplicates"]
    assert d["existing"][0]["distance_m"] == pytest.approx(0.04) and d["existing"][0]["level_difference_m"] == 0.04
    assert d["existing"][0]["crosses_in_height"] is True and p["other_level_not_created"] == 1


@pytest.mark.parametrize("other", [{"width": 0.4}, {"height": 0.7}, {"segments": []},
                                   {"segments": [{"geometry": {"width": None, "height": 0.6}}]}], ids=str)
def test_a_beam_of_another_size_at_the_same_place_is_listed_apart(gw, other):
    add_beam(gw, g(50), (0, 4), (6, 4), **other)
    p = beams(gw)
    [d] = p["duplicates"]
    assert d["kind"] == "same place, other size" and d["create"] is False and ys(p) == [0.0, 8.0]


def test_each_beam_is_compared_with_the_section_it_will_get(gw):
    add_beam(gw, g(50), (0, 0), (6, 0), width=0.4, height=0.8)
    add_beam(gw, g(51), (0, 4), (6, 4), width=0.4, height=0.8)
    add_beam(gw, g(52), (0, 8), (6, 8), width=0.4, height=0.6)
    p = beams(gw, [beam(0.0, width=0.4, height=0.8), beam(4.0), beam(8.0, width=0.4)])
    assert {d["item"]: (d["kind"], d["width"], d["height"]) for d in p["duplicates"]} == {
        1: ("same place and size", 0.4, 0.8), 2: ("same place, other size", 0.3, 0.6), 3: ("same place and size", 0.4, 0.6)}
    assert p["plan"] == [] and p["plan_token"] is None


@pytest.mark.parametrize("start, end, z", [((0, 4), (3, 4), 3.0), ((2, 4), (9, 4), 3.0), ((-3, 4.02), (20, 4.02), 3.0),
                                           ((1, 4), (5, 4), 2.0)], ids=["shorter", "shifted", "longer", "shorter, lower"])
def test_a_beam_on_the_same_line_with_another_length_is_a_reminder(gw, start, end, z):
    add_beam(gw, g(50), start, end, z, eid="B")
    p = beams(gw)
    assert ys(p) == [0.0, 4.0, 8.0] and p["duplicates"] == [] and p["same_place_other_level"] == 0
    [o] = p["overlaps"]
    assert o["item"] == 2 and o["existing"] == [{"guid": g(50), "id": "B", "level_difference_m": pytest.approx(z - 3.0)}
                                                 | ({"crosses_in_height": True} if z == 3.0 else {})]
    assert "1 partly overlap" in p["note"]
    assert apply_beams(gw, p)["created"] == 3


def test_beams_of_one_batch_at_the_same_place(gw):
    p = beams(gw, [beam(0.0, id="A"), beam(0.0, 6.0, 0.0, id="B"), beam(0.0, width=0.5, id="C"), beam(0.0, 0.0, 3.0, id="D")])
    assert [b["id"] for b in p["plan"]] == ["A", "D"]
    assert {d["id"]: (d["kind"], d["same_batch"][0]["id"]) for d in p["duplicates"]} == {
        "B": ("same place and size", "A"), "C": ("same place, other size", "A")}
    assert [(o["id"], o["same_batch"][0]["id"]) for o in p["overlaps"]] == [("D", "A")]


def test_the_user_names_the_beams_to_create_anyway(gw):
    add_beam(gw, g(50), (0, 0), (6, 0))
    add_beam(gw, g(51), (0, 4), (6, 4))
    p = beams(gw)
    ids = {d["start"]["y"]: d["approval_id"] for d in p["duplicates"]}
    assert set(ids) == {0.0, 4.0} and len(set(ids.values())) == 2 and ys(p) == [8.0]
    q = beams(gw, approved_duplicates=[ids[4.0]])
    assert ys(q) == [4.0, 8.0] and [(d["start"]["y"], d["create"]) for d in q["duplicates"]] == [(0.0, False), (4.0, True)]
    assert apply_beams(gw, q)["created"] == 2


def test_a_beam_approval_holds_only_for_what_the_user_saw(gw):
    with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
        beams(gw, approved_duplicates=["yes"])
    add_beam(gw, g(50), (0, 4), (6, 4))
    seen = beams(gw)["duplicates"][0]["approval_id"]
    assert beams(gw, approved_duplicates=[seen])["to_create"] == 3
    for change in (lambda: gw.elements[g(50)]["details"]["endCoordinate"].update(x=6.001),
                   lambda: gw.elements[g(50)]["details"].update(zCoordinate=3.01),
                   lambda: gw.elements[g(50)]["details"]["segments"][0]["geometry"].update(height=0.65),
                   lambda: add_beam(gw, g(51), (6, 4), (0, 4))):
        change()
        with pytest.raises(ArchicadDataError, match="ask the user again"):
            beams(gw, approved_duplicates=[seen])
        seen = beams(gw)["duplicates"][0]["approval_id"]
    for other in ({"level_m": 3.02}, {"height_m": 0.65}):  # the same batch at another level or with another section
        with pytest.raises(ArchicadDataError, match="ids that no duplicate has now"):
            beams(gw, approved_duplicates=[seen], **other)
    assert not gw.writes


@pytest.mark.parametrize("added", [((0, 8), (6, 8), 3.0), ((6, 8.02), (0, 8), 3.0), ((0, 8), (6, 8), 2.2), ((2, 8), (4, 8), 3.0)],
                         ids=["same", "other way round", "other level", "shorter"])
def test_a_beam_added_after_the_preview_stops_the_apply(gw, added):
    p = beams(gw)
    add_beam(gw, g(51), *added)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_beams(gw, p)
    with pytest.raises(ArchicadDataError, match="plan_token"):  # used up
        apply_beams(gw, p)
    assert not gw.writes


@pytest.mark.parametrize("change", [
    lambda gw: gw.elements[g(50)]["details"]["begCoordinate"].update(x=0.01),
    lambda gw: gw.elements[g(50)]["details"].update(zCoordinate=2.0),
    lambda gw: gw.elements[g(50)]["details"]["segments"][0]["geometry"].update(width=0.5),
    lambda gw: gw.elements.pop(g(50))], ids=["moved", "lowered", "resized", "gone"])
@pytest.mark.parametrize("z", [3.0, 2.3], ids=["duplicate", "other level"])
def test_a_changed_beam_at_a_planned_place_stops_the_apply(gw, change, z):
    add_beam(gw, g(50), (0, 4), (6, 4), z)
    p = beams(gw)
    change(gw)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply_beams(gw, p)
    assert not gw.writes


def test_beams_that_change_far_away_do_not_stop_the_apply(gw):
    add_beam(gw, g(50), (60, 0), (66, 0))
    p = beams(gw)
    add_beam(gw, g(51), (0, 4.06), (6, 4.06))  # 60 mm beside a planned beam
    add_beam(gw, g(52), (0, 4), (6, 4), floor=1)
    add_beam(gw, g(53), (3, -5), (3, 20))  # crosses all of them
    gw.elements[g(50)]["details"]["zCoordinate"] = 5.0
    assert apply_beams(gw, p)["created"] == 3


def test_no_beams_left_to_create_gives_no_token(gw):
    assert apply_beams(gw, beams(gw))["success"]
    p = beams(gw)
    assert p["plan"] == [] and p["plan_token"] is None and (p["to_create"], p["not_created"]) == (0, 3)
    assert "no plan_token" in p["note"] and "single-use plan_token" not in p["note"] and "marks" not in p


def test_the_warning_about_beams_left_out_before_counts_only_those_created(gw):
    add_beam(gw, g(50), (0, 0), (6, 0))
    p = beams(gw, [beam(0.0, not_built="no partner"), beam(4.0, not_built="no partner"), beam(8.0)])
    assert p["warning"].startswith("Tell the user first: 1 of these 2 beams were not built")


@pytest.mark.parametrize("broken", [{"zCoordinate": None}, {"zCoordinate": "3"}, {"begCoordinate": None},
                                    {"endCoordinate": {"x": math.inf, "y": 4}}, {"begCoordinate": [0, 4]}], ids=str)
def test_unreadable_beams_are_counted(gw, broken):
    add_beam(gw, g(50), (0, 4), (6, 4), **broken)
    p = beams(gw)
    assert p["unreadable_existing"] == 1 and p["note"].startswith("WARNING: 1 existing elements could not be read")
    assert p["plan_token"] and p["to_create"] == 3
    assert apply_beams(gw, p)["success"]


@pytest.mark.parametrize("row", [{"error": {"code": -1}}, {"floorIndex": None}, {"type": "Column"}, {"details": []}], ids=str)
def test_a_beam_whose_row_cannot_be_used_is_counted(gw, row):
    add_beam(gw, g(50), (0, 4), (6, 4))
    details = gw._t_GetDetailsOfElements
    gw._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [
        r | row if r.get("type") == "Beam" else r for r in details(p)["detailsOfElements"]]}
    p = beams(gw)
    assert (p["unreadable_existing"], p["not_created"]) == (1, 0) and p["note"].startswith("WARNING: 1 ")


@pytest.mark.parametrize("fail", [
    lambda gw: gw.failing.add("GetElementsByType"), lambda gw: gw.failing.add("GetDetailsOfElements"),
    lambda gw: setattr(gw, "_t_GetElementsByType", lambda p: {"elements": None}),
    lambda gw: setattr(gw, "_t_GetDetailsOfElements", lambda p: {"detailsOfElements": [None]}),
    lambda gw: setattr(gw, "window", "Layout")],
    ids=["list fails", "details fail", "no list", "details malformed", "layout in front"])
def test_no_token_when_the_beams_cannot_be_read(gw, fail):
    add_beam(gw, g(50), (60, 0), (66, 0))
    p = beams(gw)
    fail(gw)
    with pytest.raises(Exception):
        beams(gw)
    with pytest.raises(Exception):
        apply_beams(gw, p)
    assert not gw.writes


def test_the_beam_list_stops_at_60_rows_and_says_so(gw):
    for i in range(71):
        add_beam(gw, g(100 + i), (0, i), (6, i))
    for i in range(65):
        add_beam(gw, g(300 + i), (0, 100 + i), (6, 100 + i), 2.0)
    p = beams(gw, [beam(float(i)) for i in range(75)] + [beam(100.0 + i) for i in range(65)])
    assert len(p["duplicates"]) == len(p["overlaps"]) == duplicates.SHOWN_ROWS
    assert (p["duplicates_not_shown"], p["overlaps_not_shown"], p["same_place_other_level"]) == (11, 5, 65)
    assert (p["to_create"], p["not_created"]) == (69, 71) and "71 of 140 are not created" in p["note"]


def old_beams_request(rows, story_index, z, width, height, dx, dy, favorite, material):
    """What apply sent before duplicates were looked for."""
    out = []
    for b in rows:
        it = {"begCoordinate": {k: round(b["start"][k] + d, 6) for k, d in (("x", dx), ("y", dy))},
              "endCoordinate": {k: round(b["end"][k] + d, 6) for k, d in (("x", dx), ("y", dy))}, "floorIndex": story_index,
              "zCoordinate": z, "width": b.get("width", width), "height": b.get("height", height)}
        if b.get("id"):
            it["id"] = str(b["id"])
        if favorite:
            it["favoriteName"] = favorite
        if material:
            it["buildingMaterialId"] = {"guid": material}
        out.append(it)
    return out


def test_without_duplicates_the_same_beams_are_written_as_before():
    rng = random.Random(68)
    for _ in range(RANDOM_CASES):
        gw = model()
        gw.add_story(1, "2F", 3.0)
        story = rng.choice([0, 1])
        lines = rng.sample([((x * 7.0, y * 2.0), (x * 7.0 + 6.0, y * 2.0)) for x in range(8) for y in range(20)]
                           + [((100.0 + x * 2.0, y * 7.0), (100.0 + x * 2.0, y * 7.0 + 6.0)) for x in range(20) for y in range(8)],
                           rng.randint(2, 40))
        split = rng.randint(1, len(lines) - 1)
        rows = [{"start": {"x": a[0], "y": a[1]}, "end": {"x": b[0], "y": b[1]}}
                | rng.choice([{}, {"width": 0.4, "height": 0.8}, {"id": "G1"}, {"height": 0.7, "id": "B2"}])
                for a, b in (line[::rng.choice([1, -1])] for line in lines[:split])]
        dx, dy, level = rng.choice([0.0, 0.25, -3.0]), rng.choice([0.0, 0.25]), rng.choice([3.0, -0.5])
        for n, (a, b) in enumerate(lines[split:]):  # other places of this story, and the same places on the other one
            add_beam(gw, g(100 + n), (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy), [0.0, 3.0][story] + level, floor=story)
        for n, (a, b) in enumerate(lines[:split]):
            add_beam(gw, g(500 + n), (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy), [0.0, 3.0][story] + level, floor=1 - story)
        favorite, material = rng.choice([(None, "RC"), ("Fav", None), ("Fav", "RC")])
        p = dxf.preview_create_beams_impl(gw, 1, ["1F", "2F"][story], rows, level, 0.3, 0.6, dx, dy, favorite, material)
        assert (p["not_created"], p["duplicates"], p["overlaps"], p["unreadable_existing"]) == (0, [], [], 0)
        assert dxf.apply_create_beams_impl(gw, 1, p["plan_token"])["success"]
        assert written(gw, "CreateBeams") == old_beams_request(
            rows, story, round([0.0, 3.0][story] + level, 6), 0.3, 0.6, dx, dy, favorite, g(10) if material else None)


def test_500_beams_against_5000_are_quick(gw):
    """The whole preview and apply with a gateway that answers at once: what this server adds to Archicad's own time."""
    for i in range(5000):
        add_beam(gw, g(1000 + i), ((i % 100) * 7.0, (i // 100) * 2.0), ((i % 100) * 7.0 + 6.0, (i // 100) * 2.0))
    rows = [beam((i // 50) * 2.0 + (1.0 if i % 2 else 0.0), (i % 50) * 14.0, (i % 50) * 14.0 + 6.0) for i in range(500)]
    start = time.perf_counter()
    p = beams(gw, rows)
    preview = time.perf_counter() - start
    assert (p["to_create"], p["not_created"]) == (250, 250)
    start = time.perf_counter()
    assert apply_beams(gw, p)["created"] == 250
    print(f"\nbeams 500 against 5000: preview {preview:.2f} s, apply {time.perf_counter() - start:.2f} s")
    assert preview < 20  # about 0.4 s; the limit is for slow machines
