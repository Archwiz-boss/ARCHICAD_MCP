"""Undefined property values, property references and paging, as found on a live Archicad 28 with Tapir 3.0.0:
an undefined value comes back as the text <Undefined>, and only the typed command tells it from text a user typed."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch, checks, consistency, query, stories, takeoff, visual
from archicad_study_mcp.tools import greenmaterial as gm
from fake_archicad import FakeArchicad, g

MARK, TEXT = g(9001), g(9002)
A, B, C, D, E = (g(i) for i in range(1, 6))


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.add_property(MARK, "ID", "Element ID", builtin="General_ElementID")
    m.add_property(TEXT, "Test", "Text")
    for guid, value in ((A, "north"), (B, None), (C, ""), (D, "<Undefined>")):
        m.add_element(guid, "Wall", props={TEXT: value})
    m.add_element(E, "Wall")  # the property is not available on this one
    return m


def test_table_tells_undefined_from_empty_text_and_error(model):
    rows = query.get_element_table_impl(model, 1, [A, B, C, D, E], [TEXT])["rows"]
    assert [r[TEXT] for r in rows[:4]] == ["north", {"undefined": True}, "", "<Undefined>"]
    assert "error" in rows[4][TEXT]


def test_marker_that_cannot_be_confirmed_is_an_error_not_a_guess(model):
    model.typed_unreadable.add(TEXT)
    rows = query.get_element_table_impl(model, 1, [A, B], [TEXT])["rows"]
    assert rows[0][TEXT] == "north" and "undefined" in rows[1][TEXT]["error"]


def test_typed_values_are_read_only_when_needed(model):
    query.get_element_table_impl(model, 1, [A, C], [TEXT])
    assert not hasattr(model, "typed_calls")


def test_highlight_puts_undefined_in_the_deep_purple_empty_group(model):
    out = visual.highlight_elements_by_value_impl(model, 1, [A, B, C, D, E], TEXT)
    assert out["groups"] == 2 and {r["value"]: r["count"] for r in out["legend"]} == {
        "north": 1, "<Undefined>": 1, "(empty)": 2, "(unreadable)": 1}
    call = model.highlight_calls[-1]
    colour = dict(zip((e["elementId"]["guid"] for e in call["elements"]), call["highlightedColors"]))
    assert colour[B] == colour[C] == [85, 0, 119, 255]
    assert colour[E] == [0, 0, 0, 255] and [85, 0, 119, 255] not in visual.PALETTE


def test_undefined_marks_are_not_duplicates(model):
    for i, mark in enumerate((None, None, "D1", "D1")):
        model.add_element(g(20 + i), "Door", props={MARK: mark})
    door = consistency.check_duplicate_marks_impl(model, 1)["by_type"]["Door"]
    assert door["empty_mark"] == [g(20), g(21)]
    assert door["duplicates"] == [{"mark": "D1", "count": 2, "elements": [g(22), g(23)]}]


def test_undefined_finish_code_is_missing_not_malformed(model):
    model.add_element(g(30), "Zone", details={"name": "Lobby", "numberStr": "1"}, props={TEXT: None})
    out = checks.check_finish_codes_impl(model, 1, [TEXT])
    assert len(out["missing"]) == 1 and out["malformed"] == []


def test_undefined_green_material_slot_holds_no_data(model):
    names = [gm.PREFIX + "Certified"] + [f"{gm.PREFIX}{s}_{f}" for s in gm.SLOTS for f in gm.SUMMARY_FIELDS]
    for i, name in enumerate(names):
        model.add_property(g(5000 + i), "GM", name)
        model.elements[A]["props"][g(5000 + i)] = None
    out = gm.get_green_material_info_impl(model, 1, [A])
    assert out["without_data"] == 1 and out["certificates"] == []


def test_undefined_group_value_reads_as_empty_in_takeoff(model):
    for guid in (A, B):
        model.elements[guid]["details"] = {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0},
                                           "endCoordinate": {"x": 1, "y": 0}, "height": 3.0}
    out = takeoff.get_wall_takeoff_impl(model, 1, 0, filter_property=TEXT, include_keywords=["undefined"])
    assert [w["guid"] for w in out["walls"]] == [D]  # typed by a user, so it is text


def test_batch_preview_keeps_the_raw_text_it_always_had(model):
    cmd = {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": B}, "propertyId": {"guid": TEXT}, "propertyValue": {"value": "x"}}]}}
    p = batch.preview_command_batch_impl(model, 1, [cmd])
    assert p["property_changes"][0]["old"] == {"value": "<Undefined>"}


# ---- references ----

def test_group_name_with_a_slash_resolves_from_the_listed_ref(model):
    model.add_property(g(40), "Window/Door", "Width/Height ")  # built-in names with a trailing space exist
    model.elements[A]["props"][g(40)] = "7"
    ref = query.list_properties_impl(model, 1, search="Window")["properties"][0]["ref"]
    assert query.get_element_table_impl(model, 1, [A], [ref])["rows"][0][ref] == "7"


@pytest.mark.parametrize("second", [("Same", "Name/X"), ("Same/Name", "X")])
def test_ambiguous_ref_is_refused_and_names_the_guids(model, second):
    model.add_property(g(41), "Same", "Name/X")
    model.add_property(g(42), *second)
    with pytest.raises(ArchicadDataError, match="ambiguous") as e:
        query.get_element_table_impl(model, 1, [A], ["Same/Name/X"])
    assert g(41) in str(e.value) and g(42) in str(e.value) and "GUID" in str(e.value)


# ---- paging ----

@pytest.mark.parametrize("call", [
    lambda m, **k: query.list_properties_impl(m, 1, **k), lambda m, **k: query.find_elements_impl(m, 1, "Wall", **k)])
def test_negative_offset_starts_at_the_first_item(model, call):
    assert call(model, offset=-5, limit=1) == call(model, offset=0, limit=1)
    assert call(model, offset=-5, limit=1)["next_offset"] == 1


# ---- story numbers ----

def test_story_number_shown_in_archicad(model):
    model.add_story(-1, "B1F")
    model.add_story(1, "2F")
    shown = lambda: [(r["name"], r["index"], r["shown_number"]) for r in stories.get_stories_impl(model, 1)["stories"]]
    assert shown() == [("B1F", -1, -1), ("1F", 0, 0), ("2F", 1, 1)]
    model.skip_null_floor = True
    assert shown() == [("B1F", -1, -1), ("1F", 0, 1), ("2F", 1, 2)]
    assert stories.resolve_story(model, 1, 1)["name"] == "2F"  # tools still take the index


# ---- legend ----

def test_legend_hides_float_tails_without_merging_groups(model):
    for guid, value in ((A, "1.2344999999999999"), (B, "1.2349000000000001"), (C, "29.999999999999996"), (D, "16.00")):
        model.elements[guid]["props"][TEXT] = value
    out = visual.highlight_elements_by_value_impl(model, 1, [A, B, C, D], TEXT)
    assert out["groups"] == 4
    assert {(r["value"], r.get("exact_value")) for r in out["legend"]} == {
        ("1.2345", "1.2344999999999999"), ("1.2349", "1.2349000000000001"), ("30", "29.999999999999996"),
        ("16.00", None)}


def test_legend_keeps_the_exact_text_when_two_groups_would_look_the_same(model):
    model.elements[A]["props"][TEXT], model.elements[B]["props"][TEXT] = "1.2344999999999999", "1.2345"
    out = visual.highlight_elements_by_value_impl(model, 1, [A, B], TEXT)
    assert {r["value"] for r in out["legend"]} == {"1.2344999999999999", "1.2345"}
