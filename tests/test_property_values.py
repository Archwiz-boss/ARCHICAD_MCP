"""Undefined property values, property references and paging, as found on a live Archicad 28 with Tapir 3.0.0:
an undefined value comes back as the text <Undefined>, and only the typed command tells it from text a user typed."""

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch, checks, consistency, openings, query, review, stories, takeoff, visual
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


def test_batch_preview_distinguishes_undefined_from_its_literal_spelling(model):
    cmd = {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": B}, "propertyId": {"guid": TEXT}, "propertyValue": {"value": "x"}}]}}
    p = batch.preview_command_batch_impl(model, 1, [cmd])
    assert p["property_changes"][0]["old"] == {"value": None, "undefined": True}
    cmd["parameters"]["elementPropertyValues"][0]["elementId"]["guid"] = D
    p = batch.preview_command_batch_impl(model, 1, [cmd])
    assert p["property_changes"][0]["old"] == {"value": "<Undefined>"}


def test_typed_read_that_fails_costs_only_the_doubtful_cells(model):
    model.failing.add("GetTypedPropertyValuesOfElements")
    rows = query.get_element_table_impl(model, 1, [A, B, C, D], [TEXT])["rows"]
    assert rows[0][TEXT] == "north" and rows[2][TEXT] == ""
    assert all("GetTypedPropertyValuesOfElements failed" in rows[i][TEXT]["error"] for i in (1, 3))


def test_typed_answer_of_another_length_costs_only_the_doubtful_cells(model):
    model._t_GetTypedPropertyValuesOfElements = lambda p: {"propertyValuesForElements": []}
    rows = query.get_element_table_impl(model, 1, [A, B], [TEXT])["rows"]
    assert rows[0][TEXT] == "north" and "error" in rows[1][TEXT]


def test_status_lands_in_the_right_column(model):
    """Only some columns need the status, and they are not the first ones."""
    cols = [g(9100 + i) for i in range(5)]
    for i, c in enumerate(cols):
        model.add_property(c, "Test", f"C{i}")
    model.elements[A]["props"] = dict(zip(cols, ["a", None, "<Undefined>", "d", None]))
    model.elements[B]["props"] = dict(zip(cols, ["a", "<Undefined>", None, "d", "<Undefined>"]))
    model.elements[C]["props"] = dict(zip(cols, ["a", "b", "c", "d", "e"]))
    u = {"undefined": True}
    rows = query.get_element_table_impl(model, 1, [A, C, B], cols)["rows"]
    assert [[r[c] for c in cols] for r in rows] == [
        ["a", u, "<Undefined>", "d", u], ["a", "b", "c", "d", "e"], ["a", "<Undefined>", u, "d", "<Undefined>"]]


def test_status_lands_on_the_right_element_past_the_first_batch(model):
    ids = [g(20_000 + i) for i in range(1203)]
    want = {}
    for i, guid in enumerate(ids):
        value = None if i % 7 == 3 else "<Undefined>" if i % 11 == 5 else f"v{i}"
        model.add_element(guid, "Slab", props={TEXT: value})
        want[guid] = {"undefined": True} if value is None else value
    got = ac.property_values(model, 1, ids, [TEXT])
    assert len(got) == len(ids)
    assert {i: {"undefined": True} if c[0].get("undefined") else c[0]["value"] for i, c in zip(ids, got)} == want


# ---- a value that cannot be read is neither empty nor a value ----

@pytest.fixture
def unreadable(model):
    """Per type one filled, one undefined and one element without the property."""
    zone = {"numberStr": "1", "name": "Hall"}
    model.add_element(g(100), "Zone", details=zone)
    wall = {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 1, "y": 0}, "height": 3.0}
    for i, props in enumerate(({TEXT: "x"}, {TEXT: None}, {})):
        model.add_element(g(110 + i), "Door", details={"width": 0.9}, props=dict(props))
        model.relations[g(110 + i)] = {"openingRelations": {"fromRoom": {"guid": g(100)}}}
        model.add_element(g(120 + i), "Object", props=dict(props),
                          details={"libPart": {"name": "parking"}, "dimensions": {"x": 2.5, "y": 5.5}})
        model.add_element(g(130 + i), "Wall", floor=1, details=wall, props=dict(props))
    model.add_story(1, "2F")
    return model


def test_openings_keep_unreadable_apart_from_empty(unreadable):
    out = openings.count_openings_by_zone_impl(unreadable, 1, 0, group_by=TEXT)
    assert {k: v["count"] for k, v in out["groups"].items()} == {"x": 1, "(empty)": 1, "(unreadable)": 1}
    assert out["unreadable"]["group_property"] == 1 and any("could not be read" in w for w in out["warnings"])


def test_parking_keeps_unreadable_apart_from_empty(unreadable):
    out = review.check_parking_spaces_impl(unreadable, 1, 0, group_property=TEXT)
    assert out["groups"] == {"x": 1, "(empty)": 1, "(unreadable)": 1}
    assert out["unreadable_group_property"] == 1 and any("could not be read" in w for w in out["warnings"])


def test_wall_takeoff_keeps_unreadable_apart_from_empty(unreadable):
    out = takeoff.get_wall_takeoff_impl(unreadable, 1, 1, group_property=TEXT)
    assert {k: v["walls"] for k, v in out["groups"].items()} == {"x": 1, "(empty)": 1, "(unreadable)": 1}
    assert out["unreadable"]["property_values"] == {TEXT: 1} and "could not be read" in out["warnings"][0]


def test_wall_takeoff_filter_says_which_walls_it_could_not_judge(unreadable):
    out = takeoff.get_wall_takeoff_impl(unreadable, 1, 1, filter_property=TEXT, include_keywords=["x"])
    reason = {s["guid"]: s["reason"] for s in out["skipped"]}
    assert "could not be read" in reason[g(132)] and "matches no include" in reason[g(131)] and out["warnings"]
    out = takeoff.get_wall_takeoff_impl(unreadable, 1, 1, filter_property=TEXT, exclude_keywords=["x"])
    rows = {w["guid"]: w for w in out["walls"]}
    assert set(rows) == {g(131), g(132)}  # nothing says it should go, but the row says so
    assert "error" in rows[g(132)]["filter_value"] and rows[g(132)]["warnings"] and not rows[g(131)]["warnings"]


def test_tall_walls_list_what_the_keyword_could_not_judge(unreadable):
    out = checks.find_tall_walls_impl(unreadable, 1, 1, 2.0, wall_keywords=["x"], wall_property=TEXT)
    assert [w["guid"] for w in out["walls"]] == [g(130)] and out["filtered_out"] == 1
    assert out["property_unreadable"] == [g(132)] and any("could not be read" in w for w in out["warnings"])
    out = checks.find_tall_walls_impl(unreadable, 1, 1, 2.0, wall_property=TEXT)
    value = {w["guid"]: w["value"] for w in out["walls"]}
    assert value[g(130)] == "x" and value[g(131)] is None and "error" in value[g(132)]


def test_remap_lists_zones_it_could_not_read(model):
    model.add_element(g(140), "Zone", details={"name": "A", "numberStr": "1"}, props={TEXT: "F03"})
    model.add_element(g(141), "Zone", details={"name": "B", "numberStr": "2"})
    p = checks.preview_finish_code_remap_impl(model, 1, [TEXT], {"F03": "F02"})
    assert [r["guid"] for r in p["plan"]] == [g(140)]
    assert [(r["guid"], "not available" in r["error"]) for r in p["unreadable"]] == [(g(141), True)]
    out = checks.apply_finish_code_remap_impl(model, 1, [TEXT], {"F03": "F02"}, p["plan_token"])
    assert out["success"] and len(out["unreadable"]) == 1


def _green(model):
    names = [gm.PREFIX + "Certified"] + [f"{gm.PREFIX}{s}_{f}" for s in gm.SLOTS for f in gm.SUMMARY_FIELDS]
    ids = {n: g(5000 + i) for i, n in enumerate(names)}
    for n, guid in ids.items():
        model.add_property(guid, "GM", n)
    return lambda **k: {ids[n]: k.get(n.removeprefix(gm.PREFIX)) for n in names}, ids


def test_green_material_unreadable_fields_are_not_missing_data(model):
    props, ids = _green(model)
    full = dict(Mat1_Name="N", Mat1_CertNo="C-1", Mat1_Category="K", Mat1_ValidUntil="2099-01-01")
    model.elements[A]["props"] = props()                       # nothing filled in
    model.elements[B]["props"] = props()                       # number and name cannot be read
    model.elements[C]["props"] = props(**full)                 # date cannot be read
    model.elements[D]["props"] = props(Mat1_Name="N", Mat1_ValidUntil="2099-01-01")          # number cannot be read
    model.elements[E]["props"] = {}                            # none can
    p = gm.PREFIX + "Mat1_"
    for guid, fields in ((B, ("Name", "CertNo")), (C, ("ValidUntil",)), (D, ("CertNo",))):
        for f in fields:
            del model.elements[guid]["props"][ids[p + f]]
    out = gm.get_green_material_info_impl(model, 1, [A, B, C, D, E])
    assert (out["with_data"], out["without_data"], out["data_unknown"], out["properties_unavailable"]) == (2, 1, 1, 1)
    rows = {r["guid"]: r for r in out["elements"]}
    assert "unreadable_fields" not in rows[A] and rows[B]["unreadable_fields"] == [p + "Name", p + "CertNo"]
    assert rows[C]["slots"][0]["licence"] == "unreadable" and out["unparsed_validity"] == []
    assert [c["cert_no"] for c in out["certificates"]] == ["(unreadable number) N", "C-1"]
    assert out["partly_unreadable"] == 3 and any("could not be read" in w for w in out["warnings"])


def test_green_material_certificate_takes_the_date_another_element_gives(model):
    props, ids = _green(model)
    for guid in (A, B):
        model.elements[guid]["props"] = props(Mat1_Name="N", Mat1_CertNo="C-1", Mat1_ValidUntil="2001-01-01")
    del model.elements[A]["props"][ids[gm.PREFIX + "Mat1_ValidUntil"]]
    out = gm.get_green_material_info_impl(model, 1, [A, B])
    assert out["expired"] == ["C-1"] and out["certificates"][0]["elements"] == 2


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


def test_exact_reference_wins_over_one_that_differs_in_a_trailing_space(model):
    model.add_property(g(43), "Same", "Name ")
    model.add_property(g(44), "Same", "Name")
    model.elements[A]["props"] |= {g(43): "with space", g(44): "without"}
    out = query.get_element_table_impl(model, 1, [A], ["Same/Name", "Same/Name "])["rows"][0]
    assert (out["Same/Name"], out["Same/Name "]) == ("without", "with space")


def test_trailing_space_alone_still_finds_the_only_property(model):
    model.add_property(g(45), "Same", "Only ")
    model.elements[A]["props"][g(45)] = "7"
    assert query.get_element_table_impl(model, 1, [A], ["Same/Only"])["rows"][0]["Same/Only"] == "7"


@pytest.mark.parametrize("names, ref", [(("N ", "N  "), "Same/N"), (("N", "N"), "Same/N")])
def test_several_equally_good_references_are_refused(model, names, ref):
    for i, n in enumerate(names):
        model.add_property(g(46 + i), "Same", n)
    with pytest.raises(ArchicadDataError, match="ambiguous") as e:
        query.get_element_table_impl(model, 1, [A], [ref])
    assert g(46) in str(e.value) and g(47) in str(e.value)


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


def test_story_numbers_are_unknown_when_archicad_does_not_say(model):
    model.add_story(-1, "B1F")
    model.skip_null_floor = None
    out = stories.get_stories_impl(model, 1)
    assert out["archicad_skips_zero"] is None
    assert [(r["index"], r["shown_number"]) for r in out["stories"]] == [(-1, -1), (0, None)]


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


@pytest.mark.parametrize("value, shown", [
    ("29999.999999999996", "30000"),               # the tail is only 12 decimals long
    ("123456.78900000001", "123456.789"),
    ("0.00000012344999999999999", "0.00000012345"),  # small, still a plain decimal
    ("1.2344999999999999e-07", "1.2345e-07"),      # written with an exponent, stays so
    ("-0.30000000000000004", "-0.3"),
    ("0.0000123456789012", None),                  # 16 decimals but only 12 digits: no tail
    ("1.234567890123", None), ("30", None), ("1234567890123456789", None), ("12.5.2026", None)])
def test_legend_shortens_only_rounding_tails(model, value, shown):
    model.elements[A]["props"][TEXT] = value
    row = visual.highlight_elements_by_value_impl(model, 1, [A], TEXT)["legend"][0]
    assert (row["value"], row.get("exact_value")) == ((shown, value) if shown else (value, None))


def test_legend_gives_the_exact_values_merged_into_other(model):
    ids = [g(300 + i) for i in range(10)]
    for i, guid in enumerate(ids):
        model.add_element(guid, "Slab", props={TEXT: f"a{i}"})
    model.elements[ids[8]]["props"][TEXT] = "b"
    model.elements[ids[9]]["props"][TEXT] = "c"
    other = lambda: next(r for r in visual.highlight_elements_by_value_impl(model, 1, ids, TEXT)["legend"] if "values" in r)
    assert other()["values"] == ["a7", "b", "c"] and "exact_values" not in other()
    model.elements[ids[9]]["props"][TEXT] = "1.2344999999999999"
    for guid in ids[:9]:  # seven groups of two take the colours, the number is left for "other"
        n = ids.index(guid)
        model.add_element(g(320 + n), "Slab", props={TEXT: model.elements[guid]["props"][TEXT]})
        ids_all = ids + [g(320 + k) for k in range(n + 1)]
    row = next(r for r in visual.highlight_elements_by_value_impl(model, 1, ids_all, TEXT)["legend"] if "values" in r)
    assert row["values"] == ["a7", "b", "1.2345"] and row["exact_values"] == ["a7", "b", "1.2344999999999999"]
