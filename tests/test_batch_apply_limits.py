"""The lists of an apply result have at most 100 entries with totals next to them, and the result is judged from all."""
import pytest
from fake_archicad import FakeArchicad, g

from archicad_study_mcp.tools import batch
from test_batch_new_element_story import cmd, preview
from test_batch_wall_elevation import STORIES, model, wall, walls

UNKNOWN = {"zCoordinate": "0.5"}  # no height the preview can work out, so the wall is never compared
PROP = g(90)


def shown(out, name):
    return len(out[name]), out[f"{name}_total"], out[f"{name}_omitted"]


def run(gw, commands, after=None, listed=None, monkeypatch=None, **kw):
    """Preview and apply. after(answer) runs between the write and the read-back; listed replaces the limit then."""
    token, real = preview(gw, commands)["plan_token"], gw._t_ExecuteCommands

    def execute(p):
        out = real(p)
        if after:
            after(out)
        return out

    gw._t_ExecuteCommands = execute
    if listed is not None:
        monkeypatch.setattr(batch, "SHOWN", listed)
    return batch.apply_command_batch_impl(gw, 1, token, **kw)


def off_by_one(gw):
    """Archicad puts the walls with height 9 one metre too high."""
    real = gw._t_CreateWalls

    def create(p):
        out = real(p)
        for row, item in zip(out["elements"], p["wallsData"]):
            if item.get("height") == 9:
                gw.elements[row["elementId"]["guid"]]["details"]["bottomOffset"] += 1.0
        return out

    gw._t_CreateWalls = create
    return gw


def off(count):
    return [wall(1, height=9)] * count


# -- Walls: not checked, different, and both --

def test_more_than_100_walls_that_were_not_checked():
    out = run(model(), [walls(*[wall(1, **UNKNOWN)] * 130)])
    assert not out["success"] and out["written"] is True and out["verification"] == "unverified"
    for name in ("wall_elevation_unverified", "read_back_errors", "created"):
        assert shown(out, name) == (100, 130, 30)
        assert f"30 from {name}" in out["note"]
    assert shown(out, "wall_elevation_mismatch") == (0, 0, 0) and "from wall_elevation_mismatch" not in out["note"]
    assert "at most 100 entries" in out["note"] and "tell the user the totals" in out["note"]


def test_more_than_100_walls_at_another_height():
    out = run(off_by_one(model()), [walls(*off(130))])
    assert not out["success"] and out["written"] is True and out["verification"] == "mismatch"
    assert shown(out, "wall_elevation_mismatch") == (100, 130, 30)
    assert "30 from wall_elevation_mismatch" in out["note"]
    assert shown(out, "read_back_errors") == shown(out, "wall_elevation_unverified") == (0, 0, 0)


def test_walls_that_were_not_checked_do_not_push_out_the_different_ones():
    out = run(off_by_one(model()), [walls(*[wall(1, **UNKNOWN)] * 120, *off(115), wall(1))])
    assert not out["success"] and out["wall_elevations_checked"] == 1
    assert shown(out, "wall_elevation_unverified") == (100, 120, 20)
    assert shown(out, "wall_elevation_mismatch") == (100, 115, 15)
    assert [row["item"] for row in out["wall_elevation_mismatch"]] == list(range(120, 220))
    assert "20 from wall_elevation_unverified" in out["note"] and "15 from wall_elevation_mismatch" in out["note"]


@pytest.mark.parametrize("last, verification, name", [
    (off(1), "mismatch", "wall_elevation_mismatch"),
    ([wall(1, **UNKNOWN)], "unverified", "wall_elevation_unverified")])
def test_one_bad_wall_after_100_good_ones_is_found(last, verification, name):
    out = run(off_by_one(model()), [walls(*[wall(1)] * 120, *last)])
    assert not out["success"] and out["verification"] == verification and out["wall_elevations_checked"] == 120
    assert shown(out, name) == (1, 1, 0) and out[name][0]["item"] == 120


@pytest.mark.parametrize("items, name", [([wall(1, **UNKNOWN)], "wall_elevation_unverified"),
                                         (off(1), "wall_elevation_mismatch")])
def test_exactly_100_entries_leave_nothing_out(items, name):
    out = run(off_by_one(model()), [walls(*items * 100)])
    assert not out["success"] and shown(out, name) == shown(out, "created") == (100, 100, 0)
    assert not [key for key, count in out.items() if key.endswith("_omitted") and count]
    assert "mitted" not in out["note"]


# -- The other lists --

def on_the_wrong_story(gw):
    def change(_):
        for guid, element in gw.elements.items():
            if element["type"] == "Wall":
                element |= {"floorIndex": 0}
                element["details"]["bottomOffset"] = STORIES[1][1]  # the same absolute height
    return change


def many_zones(count=130):
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    zones = [g(1000 + n) for n in range(count)]
    for zone in zones:
        gw.add_element(zone, "Zone", details={"height": 3.0}, props={PROP: "a"})
    return gw, zones


def set_property(zones):
    return cmd("SetPropertyValuesOfElements", *[
        {"elementId": {"guid": zone}, "propertyId": {"guid": PROP}, "propertyValue": {"value": "b"}} for zone in zones],
        key="elementPropertyValues")


def test_story_mismatches_are_limited():
    gw = model()
    out = run(gw, [walls(*[wall(1)] * 130)], on_the_wrong_story(gw))
    assert not out["success"] and out["verification"] == "mismatch" and out["wall_elevations_checked"] == 130
    assert shown(out, "story_mismatch") == (100, 130, 30) and "30 from story_mismatch" in out["note"]


def test_new_elements_without_a_guid_in_the_answer_are_limited():
    out = run(model(), [walls(*[wall(1)] * 130)], lambda out: out["results"][0]["response"]["elements"].pop())
    assert not out["success"] and shown(out, "story_unreadable") == (100, 130, 30)
    assert shown(out, "read_back_errors") == (100, 260, 160)  # each wall: its story and its bottom


def test_missing_new_elements_are_limited():
    gw = model()
    known = set(gw.elements)
    out = run(gw, [walls(*[wall(1)] * 130)], lambda _: [gw.elements.pop(x) for x in list(gw.elements) if x not in known])
    assert not out["success"] and shown(out, "created_but_missing") == (100, 130, 30)


def test_elements_that_are_unchanged_or_lost_are_limited():
    gw, zones = many_zones()
    gw._t_MoveElements = lambda p: {"executionResults": [{"success": True}] * len(zones)}
    move = cmd("MoveElements", *[{"elementId": {"guid": zone}, "moveVector": {"x": 1, "y": 0, "z": 0}} for zone in zones],
               key="elementsWithMoveVectors")
    out = run(gw, [move])
    assert out["success"] and shown(out, "no_visible_change") == (100, 130, 30)  # a cut list is no failure by itself
    assert "30 from no_visible_change" in out["note"]
    out = run(gw, [move], lambda _: gw.elements.clear())
    assert not out["success"] and shown(out, "unexpectedly_missing") == (100, 130, 30)


def test_elements_that_were_not_deleted_are_limited():
    gw, zones = many_zones()
    kept = dict(gw.elements)
    delete = {"command": "DeleteElements", "parameters": {"elements": [{"elementId": {"guid": z}} for z in zones]}}
    out = run(gw, [delete], lambda _: gw.elements.update(kept), allow_delete=True)
    assert not out["success"] and shown(out, "deleted_but_present") == (100, 130, 30)


def test_property_values_that_differ_are_listed_before_those_that_could_not_be_read():
    gw, zones = many_zones(230)

    def change(_):
        gw.read_errors |= {(zone.lower(), key) for zone in zones[:115] for key in (PROP, PROP.lower())}
        for zone in zones[115:]:
            gw.elements[zone]["props"][PROP] = "c"

    out = run(gw, [set_property(zones)], change)
    assert not out["success"] and shown(out, "property_mismatch") == (100, 230, 130)
    assert {row["read_back"]["value"] for row in out["property_mismatch"]} == {"c"}
    assert shown(out, "read_back_errors") == (100, 115, 15)


def test_the_sources_of_copies_are_limited():
    gw, zones = many_zones()
    gw._t_MoveElements = lambda p: {"executionResults": [{"success": True}] * len(zones)}
    out = run(gw, [cmd("MoveElements", *[{"elementId": {"guid": zone}, "copy": True} for zone in zones],
                       key="elementsWithMoveVectors")])
    copies = out["copies_not_checked"]
    assert not out["success"] and copies["requested"] == 130 and shown(copies, "sources") == (100, 130, 30)
    assert "30 sources are omitted" in copies["note"] and "30 sources are omitted" in out["note"]


def test_a_read_back_that_fails_altogether_has_its_total_too():
    gw = model()
    out = run(gw, [walls(wall(1))], lambda _: gw.failing.add("GetDetailsOfElements"))
    assert not out["success"] and shown(out, "read_back_errors") == (1, 1, 0) and "created" not in out


# -- The result is judged from the full lists --

def wrong_property(gw, zones):
    return lambda _: [gw.elements[zone]["props"].update({PROP: "c"}) for zone in zones]


def test_what_is_listed_does_not_decide_the_result(monkeypatch):
    """With nothing listed at all, a result judged from the returned lists would read as success."""
    gw = off_by_one(model())
    out = run(gw, [walls(*off(2))], listed=0, monkeypatch=monkeypatch)
    assert shown(out, "wall_elevation_mismatch") == (0, 2, 2)
    assert not out["success"] and out["verification"] == "mismatch"


def test_unverified_walls_that_are_not_listed_are_still_no_success(monkeypatch):
    out = run(model(), [walls(wall(1, **UNKNOWN))], listed=0, monkeypatch=monkeypatch)
    assert shown(out, "wall_elevation_unverified") == shown(out, "read_back_errors") == (0, 1, 1)
    assert not out["success"] and out["verification"] == "unverified"


def test_story_and_property_differences_that_are_not_listed_are_still_no_success(monkeypatch):
    gw = model()
    out = run(gw, [walls(wall(1))], on_the_wrong_story(gw), listed=0, monkeypatch=monkeypatch)
    assert shown(out, "story_mismatch") == (0, 1, 1) and out["verification"] == "mismatch" and not out["success"]
    monkeypatch.undo()
    gw, zones = many_zones(1)
    out = run(gw, [set_property(zones)], wrong_property(gw, zones), listed=0, monkeypatch=monkeypatch)
    assert shown(out, "property_mismatch") == (0, 1, 1) and out["verification"] == "mismatch" and not out["success"]
