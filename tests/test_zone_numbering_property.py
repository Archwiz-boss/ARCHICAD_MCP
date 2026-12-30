"""Zone numbering into a property the user chose: old numbers and conflicts come from that property."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import zones
from fake_archicad import FakeArchicad, g

NUM, ROOM = g(9001), g(9002)
REF = "Custom/Room No"


def square(x, y, s=4.0):
    return [{"x": x, "y": y}, {"x": x + s, "y": y}, {"x": x + s, "y": y + s}, {"x": x, "y": y + s}]


@pytest.fixture
def model():
    """Two zones to number on 1F, one zone on 2F. The built-in numbers and the custom ones differ everywhere."""
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.0)
    m.add_property(NUM, "Zone", "Zone Number", builtin="Zone_ZoneNumber")
    m.add_property(ROOM, "Custom", "Room No")
    m.add_element(g(1), "Zone", 0, {"name": "A", "polygonOutline": square(0, 0)}, {"num": "x1", ROOM: "old1"})
    m.add_element(g(2), "Zone", 0, {"name": "B", "polygonOutline": square(10, 0)}, {"num": "x2", ROOM: "old2"})
    m.add_element(g(5), "Zone", 1, {"name": "Up", "polygonOutline": square(0, 0)}, {"num": "x5", ROOM: "old5"})
    return m


def preview(m, start="101", prop=REF):
    return zones.preview_zone_numbering_impl(m, 1, "1F", start, number_property=prop)


def test_old_numbers_come_from_the_property_that_is_written(model):
    out = preview(model)
    assert [r["old_number"] for r in out["plan"]] == ["old1", "old2"]


def test_a_zone_whose_built_in_number_equals_the_new_one_is_still_written(model):
    model.elements[g(1)]["props"]["num"] = "101"
    out = preview(model)
    assert (out["will_change"], out["unchanged"]) == (2, 0)
    done = zones.apply_zone_numbering_impl(model, 1, out["plan_token"])
    assert done["success"] and model.elements[g(1)]["props"][ROOM] == "101"


def test_a_zone_that_holds_the_new_number_already_is_unchanged(model):
    model.elements[g(1)]["props"][ROOM] = "101"
    out = preview(model)
    assert (out["will_change"], out["unchanged"]) == (1, 1)


def test_a_number_used_on_another_story_is_a_conflict(model):
    model.elements[g(5)]["props"][ROOM] = "102"
    out = preview(model)
    assert out["conflicts"] == [{"new_number": "102", "guid": g(2), "already_used_by": [g(5)]}]
    with pytest.raises(ArchicadDataError, match="conflicts"):
        zones.apply_zone_numbering_impl(model, 1, out["plan_token"])
    assert model.writes == []


def test_the_built_in_number_of_another_story_is_no_conflict_for_a_custom_property(model):
    model.elements[g(5)]["props"]["num"] = "102"
    assert preview(model)["conflicts"] == []


@pytest.mark.parametrize("prop, key", [(REF, ROOM), (zones.DEFAULT_NUMBER_PROPERTY, "num")])
def test_every_skipped_zone_with_the_same_number_is_listed(model, prop, key):
    for n in (6, 7):
        model.add_element(g(n), "Zone", 0, {"name": "Locked", "polygonOutline": square(0, 20 + n)}, {key: "101"},
                          editable=False)
    model.add_element(g(8), "Zone", 0, {"name": "Nowhere"}, {key: "101"})  # skipped: no position
    out = preview(model, prop=prop)
    assert out["conflicts"] == [{"new_number": "101", "guid": g(1), "already_used_by": [g(6), g(7), g(8)]}]
    assert {s["number"] for s in out["skipped"]} == {"101"}


def test_an_undefined_number_is_empty_and_reported(model):
    model.elements[g(1)]["props"][ROOM] = None
    model.elements[g(5)]["props"][ROOM] = None
    out = preview(model)
    assert out["plan"][0]["old_number"] is None and out["plan"][0]["old_number_state"] == "undefined"
    assert out["number_read"] == {"undefined": 2, "not_available": 0, "read_failed": 0}
    assert out["conflicts"] == [] and out["plan_token"]
    assert zones.apply_zone_numbering_impl(model, 1, out["plan_token"])["success"]


def test_the_text_undefined_typed_by_a_user_is_a_value(model):
    model.elements[g(1)]["props"][ROOM] = "<Undefined>"
    out = preview(model)
    assert out["plan"][0]["old_number"] == "<Undefined>" and "old_number_state" not in out["plan"][0]
    assert out["number_read"]["undefined"] == 0


@pytest.mark.parametrize("zone", [g(1), g(5)])
def test_a_failed_read_gives_no_token(model, zone):
    """On another story the number could be one of the new ones, so it does not count as no conflict."""
    model.read_errors.add((zone, ROOM))
    out = preview(model)
    assert out["plan_token"] is None and out["number_unreadable_total"] == 1
    assert out["number_unreadable"][0]["guid"] == zone and out["number_unreadable"][0]["reason"] == "read_failed"
    assert "could not be read" in out["next"] and model.writes == []


def test_an_answer_without_value_and_error_is_a_failed_read(model, monkeypatch):
    real = model._t_GetPropertyValuesOfElements

    def hollow(p):
        out = real(p)
        out["propertyValuesForElements"][-1]["propertyValues"][0] = {"propertyValue": {}}
        return out

    monkeypatch.setattr(model, "_t_GetPropertyValuesOfElements", hollow)
    out = preview(model)
    assert out["plan_token"] is None and [u["guid"] for u in out["number_unreadable"]] == [g(5)]


def test_undefined_text_whose_status_cannot_be_read_gives_no_token(model):
    model.elements[g(5)]["props"][ROOM] = None
    model.typed_unreadable.add(ROOM)
    out = preview(model)
    assert out["plan_token"] is None and out["number_read"]["read_failed"] == 1


def test_a_property_that_does_not_exist_for_a_zone(model):
    del model.elements[g(5)]["props"][ROOM]  # another story: it cannot hold a number there
    out = preview(model)
    assert out["number_read"]["not_available"] == 1 and out["plan_token"] and out["number_unreadable"] == []
    del model.elements[g(1)]["props"][ROOM]  # in the plan: it cannot be written
    out = preview(model)
    assert out["plan_token"] is None
    assert [(u["guid"], u["reason"]) for u in out["number_unreadable"]] == [(g(1), "not_available")]


def test_a_zone_without_details_still_takes_part_in_the_conflict_check(model, monkeypatch):
    model.elements[g(5)]["props"][ROOM] = "101"
    real = model._t_GetDetailsOfElements

    def broken(p):
        rows = real(p)["detailsOfElements"]
        return {"detailsOfElements": [{"error": {"code": -1, "message": "x"}} if i["elementId"]["guid"] == g(5) else r
                                      for i, r in zip(p["elements"], rows)]}

    monkeypatch.setattr(model, "_t_GetDetailsOfElements", broken)
    assert preview(model)["conflicts"] == [{"new_number": "101", "guid": g(1), "already_used_by": [g(5)]}]


@pytest.mark.parametrize("change", [
    lambda m: m.elements[g(5)]["props"].update({ROOM: "102"}),
    lambda m: m.elements[g(1)]["props"].update({ROOM: "other"}),
    lambda m: m.read_errors.add((g(5), ROOM)),
])
def test_a_change_of_the_property_after_the_preview_is_refused(model, change):
    token = preview(model)["plan_token"]
    change(model)
    with pytest.raises(ArchicadDataError):
        zones.apply_zone_numbering_impl(model, 1, token)
    assert model.writes == []


def test_a_new_failure_to_read_elsewhere_is_part_of_the_plan(model):
    """A zone that loses the property between preview and apply is another plan, though no number changes."""
    token = preview(model)["plan_token"]
    model.elements[g(5)]["props"][ROOM] = None
    with pytest.raises(ArchicadDataError):
        zones.apply_zone_numbering_impl(model, 1, token)
    assert model.writes == []


def test_the_built_in_number_gives_the_same_plan_as_before(model):
    model.elements[g(5)]["props"]["num"] = "102"
    out = preview(model, prop=zones.DEFAULT_NUMBER_PROPERTY)
    assert out["plan"] == [{"guid": g(1), "name": "A", "old_number": "x1", "x": 2.0, "y": 2.0, "new_number": "101"},
                           {"guid": g(2), "name": "B", "old_number": "x2", "x": 12.0, "y": 2.0, "new_number": "102"}]
    assert out["conflicts"] == [{"new_number": "102", "guid": g(2), "already_used_by": [g(5)]}]
    assert out["skipped"] == [] and (out["will_change"], out["unchanged"]) == (2, 0)
