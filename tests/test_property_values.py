"""Undefined property values, property references and paging, as found on a live Archicad 28 with Tapir 3.0.0:
an undefined value comes back as the text <Undefined>, and only the typed command tells it from text a user typed."""

import pytest

from archicad_study_mcp.archicad import common as ac
from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import batch, checks, consistency, library, openings, query, review, stories, takeoff, visual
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
    door = consistency.check_duplicate_marks_impl(model, 1, judgement="elements")["by_type"]["Door"]
    assert door["empty_mark"] == [g(20), g(21)]
    assert [(d["mark"], d["count"], d["elements"]) for d in door["duplicates"]] == [("D1", 2, [g(22), g(23)])]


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
    out = checks.apply_finish_code_remap_impl(model, 1, p["plan_token"])
    assert out["success"] and len(out["unreadable"]) == 1


def _green(model):
    names = [gm.PREFIX + "Certified"] + [f"{gm.PREFIX}{s}_{f}" for s in gm.SLOTS for f in gm.SUMMARY_FIELDS]
    ids = {n: g(5000 + i) for i, n in enumerate(names)}
    for n, guid in ids.items():
        model.add_property(guid, "GM", n)
    return lambda **k: {ids[n]: k.get(n.removeprefix(gm.PREFIX)) for n in names}, ids


def test_green_material_unreadable_fields_are_not_missing_data(model):
    props, ids = _green(model)
    full = dict(Mat1_Name="N", Mat1_CertNo="C-1", Mat1_Category="K", Mat1_ValidUntil="2035-01-01")
    model.elements[A]["props"] = props()                       # nothing filled in
    model.elements[B]["props"] = props()                       # number and name cannot be read
    model.elements[C]["props"] = props(**full)                 # date cannot be read
    model.elements[D]["props"] = props(Mat1_Name="N", Mat1_ValidUntil="2035-01-01")          # number cannot be read
    model.elements[E]["props"] = {}                            # none can
    p = gm.PREFIX + "Mat1_"
    for guid, fields in ((B, ("Name", "CertNo")), (C, ("ValidUntil",)), (D, ("CertNo",))):
        for f in fields:
            model.read_errors.add((guid, ids[p + f]))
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
    model.read_errors.add((A, ids[gm.PREFIX + "Mat1_ValidUntil"]))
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


# ---- the labels for empty and unreadable are not values a user typed ----

LABELS = {"(empty)": 1, "(unreadable)": 1, '"(empty)"': 1, '"(unreadable)"': 1, '""(empty)""': 1, "x": 1}
TYPED = ({TEXT: "x"}, {TEXT: ""}, {}, {TEXT: "(empty)"}, {TEXT: "(unreadable)"}, {TEXT: '"(empty)"'})


@pytest.fixture
def labels(model):
    model.add_story(1, "2F")
    model.add_element(g(100), "Zone", details={"numberStr": "1", "name": "Hall"})
    wall = {"geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 1, "y": 0}, "height": 3.0}
    for i, props in enumerate(TYPED):
        model.add_element(g(210 + i), "Door", details={"width": 0.9}, props=dict(props))
        model.relations[g(210 + i)] = {"openingRelations": {"fromRoom": {"guid": g(100)}}}
        model.add_element(g(220 + i), "Object", props=dict(props), details={"libPart": {"name": "parking"}})
        model.add_element(g(230 + i), "Wall", floor=1, details=wall, props=dict(props))
    return model


def test_openings_keep_typed_labels_apart(labels):
    out = openings.count_openings_by_zone_impl(labels, 1, 0, group_by=TEXT)
    assert {k: v["count"] for k, v in out["groups"].items()} == LABELS and "quotation marks" in out["note"]


def test_parking_keeps_typed_labels_apart(labels):
    out = review.check_parking_spaces_impl(labels, 1, 0, group_property=TEXT)
    assert out["groups"] == LABELS and "quotation marks" in out["note"]
    assert {s["guid"]: s["group"] for s in out["spaces"]}[g(223)] == '"(empty)"'


def test_wall_takeoff_keeps_typed_labels_apart(labels):
    out = takeoff.get_wall_takeoff_impl(labels, 1, 1, group_property=TEXT)
    assert {k: v["walls"] for k, v in out["groups"].items()} == LABELS and "quotation marks" in out["note"]


def test_highlight_keeps_typed_labels_apart(labels):
    ids = [g(230 + i) for i in range(6)]
    out = visual.highlight_elements_by_value_impl(labels, 1, ids, TEXT)
    assert {r["value"]: r["count"] for r in out["legend"]} == LABELS
    assert {r["value"]: r.get("exact_value") for r in out["legend"]} == {
        "x": None, "(empty)": None, "(unreadable)": None, '"(empty)"': "(empty)", '"(unreadable)"': "(unreadable)",
        '""(empty)""': '"(empty)"'}


def test_highlight_keeps_the_merged_row_apart_from_the_same_typed_text(model):
    ids = [g(300 + i) for i in range(12)]
    for i, guid in enumerate(ids):
        model.add_element(guid, "Slab", props={TEXT: "(other: 4 values)" if i < 2 else f"v{i}"})
    legend = visual.highlight_elements_by_value_impl(model, 1, ids, TEXT)["legend"]
    assert legend[0]["value"] == '"(other: 4 values)"' and legend[-1]["value"] == "(other: 4 values)"
    assert len({r["value"] for r in legend}) == len(legend)


@pytest.mark.parametrize("group_by, details, eid, key", [
    ("libpart", {"libPart": {"name": "(no library part)"}}, "", "(no library part)"), ("id", {}, "(no id)", "(no id)")])
def test_openings_without_a_name_stay_apart_from_the_same_typed_text(model, group_by, details, eid, key):
    for i, name in enumerate(("", "(unnamed zone)")):
        model.add_element(g(100 + i), "Zone", details={"numberStr": "", "name": name})
        model.add_element(g(110 + i), "Door", details=details if i else {}, eid=eid if i else "")
        model.relations[g(110 + i)] = {"openingRelations": {"fromRoom": {"guid": g(100 + i)}}}
    out = openings.count_openings_by_zone_impl(model, 1, 0, group_by=group_by)
    assert {k: v["count"] for k, v in out["groups"].items()} == {key: 1, f'"{key}"': 1}
    assert out["per_zone"] == {"(unnamed zone)": 1, '"(unnamed zone)"': 1}


def test_library_part_without_a_name_stays_apart_from_the_same_typed_text(model):
    model.add_element(g(110), "Object")
    model.add_element(g(111), "Object", details={"libPart": {"name": "(unnamed)"}})
    out = library.get_library_part_usage_impl(model, 1, include_unused=False)
    assert {r["libpart"]: r["count"] for r in out["placed"]} == {"(unnamed)": 1, '"(unnamed)"': 1}


# ---- one certificate on several elements ----

FULL = dict(Mat1_Name="N", Mat1_CertNo="C-1", Mat1_Category="K", Mat1_ValidUntil="2035-01-01")


def _certificate(model, *elements, lost=()):
    """The merged certificates of elements with the given Mat1 values; lost: (element number, field) not readable."""
    props, ids = _green(model)
    guids = [A, B, C, D][:len(elements)]
    for guid, values in zip(guids, elements):
        model.elements[guid]["props"] = props(**values)
    for i, f in lost:
        model.read_errors.add((guids[i], ids[f"{gm.PREFIX}Mat1_{f}"]))
    return gm.get_green_material_info_impl(model, 1, guids)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_each_certificate_field_takes_its_own_readable_value(model, order):
    lost = [(order[0], "ValidUntil"), (order[1], "Name"), (order[1], "Category")]
    out = _certificate(model, FULL, FULL, lost=lost)
    assert out["certificates"] == [{"cert_no": "C-1", "name": "N", "category": "K", "valid_until": "2035-01-01",
                                    "licence": "valid", "elements": 2}]
    assert out["conflicting_validity"] == [] and len(out["warnings"]) == 1


def test_contradicting_certificate_values_are_listed_not_chosen(model):
    out = _certificate(model, FULL, FULL | {"Mat1_Name": "M", "Mat1_ValidUntil": "2001-01-01"})
    c = out["certificates"][0]
    assert (c["name"], c["category"], c["valid_until"], c["licence"]) == (None, "K", None, "conflicting")
    assert c["conflicts"] == {"name": ["N", "M"], "valid_until": ["2035-01-01", "2001-01-01"]}
    assert out["conflicting_validity"] == ["C-1"] and out["expired"] == []
    assert len(out["warnings"]) == 1 and "C-1 (name, valid_until)" in out["warnings"][0]


def test_different_dates_with_one_verdict_keep_the_verdict(model):
    out = _certificate(model, FULL | {"Mat1_ValidUntil": "2001-01-01"}, FULL | {"Mat1_ValidUntil": "2002-01-01"})
    assert out["expired"] == ["C-1"] and out["certificates"][0]["valid_until"] is None and out["warnings"]


def test_the_same_date_written_differently_and_an_empty_field_are_no_contradiction(model):
    out = _certificate(model, FULL | {"Mat1_Name": ""}, FULL | {"Mat1_ValidUntil": "124/01/01"})
    c = out["certificates"][0]
    assert (c["name"], c["valid_until"], c["licence"]) == ("N", "2035-01-01", "valid")
    assert "conflicts" not in c and out["warnings"] == []


def test_a_certificate_field_nobody_could_read_says_so(model):
    out = _certificate(model, FULL, lost=[(0, "Name"), (0, "ValidUntil")])
    c = out["certificates"][0]
    assert c["unreadable_fields"] == ["name", "valid_until"] and c["licence"] == "unreadable"


def test_typed_number_that_looks_like_no_number_stays_apart(model):
    out = _certificate(model, {"Mat1_Name": "N"}, {"Mat1_CertNo": "(no number) N"})
    assert [(c["cert_no"], c["elements"]) for c in out["certificates"]] == [('"(no number) N"', 1), ("(no number) N", 1)]


# ---- references that start with BuiltIn: ----

def test_group_name_that_starts_with_builtin_resolves_from_the_listed_ref(model):
    model.add_property(g(46), "BuiltIn:Mine", "Width")
    model.elements[A]["props"][g(46)] = "7"
    ref = query.list_properties_impl(model, 1, search="Mine")["properties"][0]["ref"]
    assert ref == "BuiltIn:Mine/Width"
    assert query.get_element_table_impl(model, 1, [A], [ref])["rows"][0][ref] == "7"
    assert ac.resolve_property(model, 1, "BuiltIn:General_ElementID")["guid"] == MARK
    with pytest.raises(ArchicadDataError, match="not found"):
        ac.resolve_property(model, 1, "BuiltIn:Mine/Height")


# ---- not available on the element, or a failed read ----

def test_table_tells_not_available_from_a_failed_read(model):
    model.read_errors.add((A, TEXT))
    rows = query.get_element_table_impl(model, 1, [A, B, E], [TEXT])["rows"]
    assert "read failed" in rows[0][TEXT]["error"] and "not_available" not in rows[0][TEXT]
    assert rows[1][TEXT] == {"undefined": True}
    assert "error" in rows[2][TEXT] and rows[2][TEXT]["not_available"] is True


def test_warnings_count_not_available_and_failed_reads(unreadable):
    for guid in (g(110), g(120), g(130)):
        unreadable.read_errors.add((guid, TEXT))
    unreadable.add_element(g(150), "Wall", floor=1, details={"height": 3.0})
    want = "1 not available for the element, 1 available but not evaluated, or a read error"
    out = openings.count_openings_by_zone_impl(unreadable, 1, 0, group_by=TEXT)
    assert want in out["warnings"][0] and out["unreadable"]["group_property_not_available"] == 1
    out = review.check_parking_spaces_impl(unreadable, 1, 0, group_property=TEXT)
    assert want in out["warnings"][0] and out["group_property_not_available"] == 1
    out = takeoff.get_wall_takeoff_impl(unreadable, 1, 1, group_property=TEXT)
    assert "2 not available for the element, 1 available but not evaluated, or a read error" in out["warnings"][0]
    assert out["unreadable"]["property_not_available"] == {TEXT: 2}
    out = checks.find_tall_walls_impl(unreadable, 1, 1, 2.0, wall_keywords=["x"], wall_property=TEXT)
    assert "2 not available for the element, 1 available but not evaluated, or a read error" in out["warnings"][0]
    out = visual.highlight_elements_by_value_impl(unreadable, 1, [g(130), g(132)], TEXT)
    assert out["legend"] == [{"value": "(unreadable)", "count": 2, "rgba": visual.ERROR_COLOR, "not_available": 1}]
    out = consistency.check_duplicate_marks_impl(unreadable, 1, ["Door"], TEXT, "elements")["by_type"]["Door"]
    assert out["unreadable"] == [g(110), g(112)] and out["not_available"] == [g(112)]


def test_finish_codes_mark_zones_the_property_does_not_apply_to(model):
    for i in (0, 1):
        model.add_element(g(140 + i), "Zone", details={"name": "AB"[i]}, props={TEXT: "F01"} if i else {})
    model.read_errors.add((g(141), TEXT))
    out = checks.check_finish_codes_impl(model, 1, [TEXT])["unreadable"]
    assert [r.get("not_available") for r in out] == [True, None]


def test_green_material_total_read_failure_is_not_unavailable(model):
    props, ids = _green(model)
    for guid in (A, B):
        model.elements[guid]["props"] = props()
    model.read_errors |= {(A, i) for i in ids.values()}
    model.elements[C]["props"] = {}
    del model.elements[B]["props"][ids[gm.PREFIX + "Mat2_CertNo"]]
    out = gm.get_green_material_info_impl(model, 1, [A, B, C])
    assert (out["data_unknown"], out["without_data"], out["properties_unavailable"]) == (1, 1, 1)
    rows = {r["guid"]: r for r in out["elements"]}
    assert rows[B]["not_available_fields"] == [gm.PREFIX + "Mat2_CertNo"] and "unreadable_fields" not in rows[B]


def test_only_read_tools_ask_for_availability(model):
    """Batch previews, plans and read-backs of write tools send the request they always sent."""
    model.add_element(g(140), "Zone", details={"name": "A"}, props={TEXT: "F03"})
    cmd = {"command": "SetPropertyValuesOfElements", "parameters": {"elementPropertyValues": [
        {"elementId": {"guid": A}, "propertyId": {"guid": TEXT}, "propertyValue": {"value": "x"}}]}}
    batch.preview_command_batch_impl(model, 1, [cmd])
    p = checks.preview_finish_code_remap_impl(model, 1, [TEXT], {"F03": "F02"})
    checks.apply_finish_code_remap_impl(model, 1, p["plan_token"])
    assert model.value_requests and not any("includeAvailability" in r for r in model.value_requests)


# ---- an area property that cannot be read ----

def test_zone_takeoff_warns_when_the_area_property_cannot_be_read(model):
    outline = [{"x": 0, "y": 0}, {"x": 2, "y": 0}, {"x": 2, "y": 3}, {"x": 0, "y": 3}]
    for i, props in enumerate(({TEXT: "6"}, {TEXT: None}, {}, {TEXT: "6"}, {})):
        model.add_element(g(140 + i), "Zone", props=props, details={
            "name": "skip" if i == 4 else f"Z{i}", "height": 3.0,
            "polygonOutline": [{"x": p["x"] + 10 * i, "y": p["y"]} for p in outline]})
    model.read_errors.add((g(143), TEXT))
    out = takeoff.get_zone_takeoff_impl(model, 1, 0, exclude_zone_keywords=["skip"], area_property=TEXT)
    assert (out["unreadable"]["area_property"], out["unreadable"]["area_property_not_available"]) == (2, 1)
    assert "could not be read on 2 zones (1 not available for the element, 1 available but not evaluated, or a read error)" in " ".join(out["warnings"])
    rows = {r["guid"]: r for r in out["zones"]}
    assert rows[g(140)]["area_property"]["value"] == "6" and rows[g(141)]["area_property"]["value"] is None
    assert out["totals"]["polygon_area_m2"] == 24
    assert any("area property" in w for w in rows[g(142)]["warnings"]) and not any("area property" in w for w in rows[g(141)]["warnings"])
    out = takeoff.get_zone_takeoff_impl(model, 1, 0)
    assert out["unreadable"]["area_property"] == 0 and not any("could not be read" in w for w in out["warnings"])


# ---- an opening with the same zone on both sides counts once in that zone ----

@pytest.fixture
def two_sided(model):
    """Doors, windows and skylights: zone 1 on both sides, zones 1 and 2, zone 1 only. Zone 3 has the name of zone 1."""
    for i, name in enumerate(("Hall", "Room", "Hall")):
        model.add_element(g(400 + i), "Zone", details={"numberStr": "2" if i == 1 else "1", "name": name})
    sides = [(400, 400), (400, 401), (400, None), (400, 402)]
    for t, etype in enumerate(("Door", "Window", "Skylight")):
        for i, pair in enumerate(sides):
            guid = g(410 + 10 * t + i)
            model.add_element(guid, etype, eid=f"{etype[0]}{i}", details={"width": 0.9, "libPart": {"name": "Leaf"}})
            model.relations[guid] = {"openingRelations": {
                k: {"guid": g(z)} for k, z in zip(("fromRoom", "toRoom"), pair) if z}}
    return model


@pytest.mark.parametrize("etype, first", [("Door", 410), ("Window", 420), ("Skylight", 430)])
def test_opening_with_one_zone_on_both_sides_counts_once_there(two_sided, etype, first):
    out = openings.count_openings_by_zone_impl(two_sided, 1, 0, opening_types=[etype])
    # zones 1 and 3 share a label: told apart by GUID, never added together
    assert out["per_zone"] == {f"1 Hall [{g(400)}]": 4, "2 Room": 1, f"1 Hall [{g(402)}]": 1}
    same = out["same_zone_both_sides"]
    assert same["count"] == 1 and same["truncated"] is False and "boundary" in same["note"] and "user" in same["note"]
    assert same["openings"] == [{"guid": g(first), "type": etype, "id": f"{etype[0]}0", "libpart": "Leaf",
                                 "zone": {"guid": g(400), "number": "1", "name": "Hall"}}]
    # what does not change
    assert (out["total_openings"], out["included"], out["one_sided"]) == (4, 4, 1)
    assert out["groups"] == {"Leaf": {"count": 4, "opening_width_sum_m": 3.6, "missing_width": 0}}


def test_excluded_opening_is_not_listed_as_same_zone(two_sided):
    out = openings.count_openings_by_zone_impl(two_sided, 1, 0, exclude_zone_keywords=["Hall"])
    assert out["included"] == 0 and len(out["excluded"]) == 4
    assert out["same_zone_both_sides"] == {"count": 0, "openings": [], "truncated": False}


def test_long_same_zone_list_is_cut_but_counted(two_sided, monkeypatch):
    monkeypatch.setattr(openings, "MAX_LIST", 2)
    out = openings.count_openings_by_zone_impl(two_sided, 1, 0, opening_types=["Door", "Window", "Skylight"])
    same = out["same_zone_both_sides"]
    assert (same["count"], len(same["openings"]), same["truncated"]) == (3, 2, True)


# ---- review of the labels, certificates and area definitions ----

@pytest.mark.parametrize("names", [
    ("Hall", "Hall", f"Hall [{g(500)}]"),
    ("Hall", "Hall", f"Hall [{g(500)}]", f"Hall [{g(500)}] [{g(500)}]"),
    (f"Hall [{g(501)}]", "Hall", "Hall")])
def test_every_zone_keeps_its_own_subtotal(model, names):
    want = {}
    for i, name in enumerate(names):
        model.add_element(g(500 + i), "Zone", details={"numberStr": "", "name": name})
        want[g(500 + i)] = i + 1
        for n in range(i + 1):
            door = g(600 + 10 * i + n)
            model.add_element(door, "Door", details={"width": 0.9})
            model.relations[door] = {"openingRelations": {"fromRoom": {"guid": g(500 + i)}}}
    out = openings.count_openings_by_zone_impl(model, 1, 0)["per_zone"]
    assert len(out) == len(names) and sum(out.values()) == sum(want.values())
    # a zone whose name had to be told apart ends with its own GUID
    assert out == {next(k for k in out if k.endswith(f"[{z}]") and out[k] == n): n for z, n in want.items()}


def test_certificate_counts_elements_not_slots(model):
    twice = FULL | {k.replace("Mat1", "Mat2"): v for k, v in FULL.items()}
    c = _certificate(model, twice, FULL)["certificates"][0]
    assert c["cert_no"] == "C-1" and c["elements"] == 2 and c["licence"] == "valid"


def test_area_definitions_tell_not_available_from_a_failed_read(model):
    other = g(9003)
    model.add_property(other, "Test", "Other")
    for i, props in enumerate(({TEXT: "5", other: "5"}, {TEXT: "5"}, {}, {TEXT: "5", other: "5"}, {TEXT: "5", other: None})):
        model.add_element(g(510 + i), "Zone", props=props)
    model.read_errors.add((g(513), TEXT))
    out = consistency.check_zone_area_definitions_impl(model, 1, TEXT, other)
    assert (out["consistent"], out["inconsistent"]) == (1, [])
    rows = {r["guid"]: r for r in out["unreadable"]}
    assert {k: r.get("not_available") for k, r in rows.items()} == {
        g(511): ["b"], g(512): ["a", "b"], g(513): None, g(514): None}
    assert "read failed" in rows[g(513)]["a"] and rows[g(513)]["b"] == "5" and rows[g(514)]["b"] is None
    assert "not_available" in out["note"]


def test_certificate_counts_one_element_given_in_two_letter_cases_once(model):
    upper = "ABCDEF00-0000-0000-0000-00000000000A"
    props, _ = _green(model)
    for guid in (upper, upper.lower()):  # Archicad finds the same element with either spelling
        model.add_element(guid, "Wall", props=props(**FULL))
    out = gm.get_green_material_info_impl(model, 1, [upper, upper.lower()])
    assert out["certificates"][0]["elements"] == 1
    assert [r["guid"] for r in out["elements"]] == [upper, upper.lower()]


def test_finish_codes_count_zones_not_zone_names(model):
    other = g(9003)
    model.add_property(other, "Test", "Other")
    for i, codes in enumerate(("F01, F03", "F01, F03", "F01")):
        model.add_element(g(520 + i), "Zone", details={"numberStr": "3" if i == 2 else "1", "name": "Hall"},
                          props={TEXT: codes, other: "F01"})  # a code in two properties of one zone counts once
    out = checks.check_finish_codes_impl(model, 1, [TEXT, other])
    assert out["by_prefix"] == {"F": {"codes": ["F01", "F03"], "count": 2, "gaps": ["F02"],
                                      "zones_per_code": {"F01": 3, "F03": 2}}}


# ---- the same zone on both sides: exterior openings and zone takeoff ----

ROOM, OTHER, WALL, DOOR, WINDOW = (g(700 + i) for i in range(5))
TOP = g(9050)


@pytest.fixture
def room(model):
    """Room F of the live test: 4.8 x 3.8 m, 2.7 m high, one door and one window in its wall. Both sides are F."""
    rect = [{"x": x, "y": y} for x, y in ((0, 0), (4.8, 0), (4.8, 3.8), (0, 3.8))]
    model.add_element(WALL, "Wall", details={"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 4.8, "y": 0},
                                             "bottomOffset": 0.0})
    model.add_property(TOP, "General", "Top elevation to home story", builtin="General_TopElevationToHomeStory")
    for z, name in ((ROOM, "F"), (OTHER, "G")):
        model.add_element(z, "Zone", props={TOP: "2.7"}, details={
            "numberStr": "1", "name": name, "polygonOutline": rect, "height": 2.7})
    model.relations[ROOM] = {"zoneRelations": {"wallParts": [
        {"elementId": {"guid": WALL}, "begDistance": 0.0, "endDistance": 4.8}]}}
    for guid, etype, w, h, sill in ((DOOR, "Door", 0.9, 2.1, 0.0), (WINDOW, "Window", 1.0, 1.2, 0.9)):
        model.add_element(guid, etype, eid=etype[0], details={
            "width": w, "height": h, "sillHeight": sill, "ownerElementId": {"guid": WALL}, "libPart": {"name": "Leaf"}})
        _sides(model, guid, ROOM, ROOM)
    return model


def _sides(model, opening, a, b=None):
    model.relations[opening] = {"openingRelations": {k: {"guid": z} for k, z in (("fromRoom", a), ("toRoom", b)) if z}}


def _zone(out, guid=ROOM):
    return next(z for z in out["zones"] if z["guid"] == guid)


NO_SAME_ZONE = {"count": 0, "openings": [], "truncated": False}


def test_exterior_openings_count_a_same_zone_opening_once(room):
    out = review.get_exterior_openings_by_zone_impl(room, 1, 0, band_below_top_m=0.8)
    z = _zone(out)
    assert z["opening_area_m2"] == pytest.approx(3.09) and round(z["ratio"], 3) == 0.169
    assert z["band_area_m2"] == pytest.approx(0.9 * 0.2 + 1.0 * 0.2)
    assert sorted(o["guid"] for o in z["openings"]) == [DOOR, WINDOW]
    assert all(o["evidence"].startswith("uncertain") for o in z["openings"])  # judged as before
    same = out["same_zone_both_sides"]
    assert same["count"] == 2 and same["truncated"] is False and "same zone on both sides" in same["note"]
    assert {o["guid"]: o for o in same["openings"]}[DOOR] == {
        "guid": DOOR, "type": "Door", "id": "D", "libpart": "Leaf", "width_m": 0.9, "height_m": 2.1,
        "area_m2": pytest.approx(1.89), "zone": {"guid": ROOM, "number": "1", "name": "F"}, "skipped_as_interior": False}


def _band(model, band=0.8):
    z = _zone(review.get_exterior_openings_by_zone_impl(model, 1, 0, band_below_top_m=band))
    return z, {o["guid"]: o["band_area_m2"] for o in z["openings"]}


@pytest.mark.parametrize("floor, offset, top, door, window", [
    # openings as on the live model: door 0.1-2.2, window 0.9-2.1 above the story
    (0.1, 0.0, "2.8", 0.9 * 0.2, 1.0 * 0.1),   # band 2.0-2.8; zone height alone would put it at 1.9-2.7
    (0.0, 0.0, "2.7", 0.9 * 0.3, 1.0 * 0.2),   # band 1.9-2.7
    (0.1, 0.3, "3.1", 0.0, 0.0),               # band 2.3-3.1, above both openings
    (0.1, -0.5, "2.3", 0.9 * 0.7, 1.0 * 0.6),  # band 1.5-2.3
])
def test_band_hangs_from_the_zone_top_archicad_shows(room, floor, offset, top, door, window):
    room.elements[ROOM]["details"] |= {"floorThickness": floor, "bottomOffset": offset}
    room.elements[ROOM]["props"][TOP] = top
    room.elements[DOOR]["details"]["sillHeight"] = 0.1
    z, areas = _band(room)
    assert z["zone_top_m"] == pytest.approx(float(top)) and z["warnings"] == []
    assert areas == {DOOR: pytest.approx(door), WINDOW: pytest.approx(window)}
    assert z["band_area_m2"] == pytest.approx(door + window)


@pytest.mark.parametrize("broken", ["undefined", "read error", "not available", "not a number", "no such property",
                                    "NaN", "Infinity", "-inf", "1,000", "1 000", "2,8", True, float("nan"), "command fails"])
def test_band_is_left_empty_when_the_zone_top_cannot_be_read(room, broken):
    room.elements[ROOM]["details"]["floorThickness"] = 0.1
    if broken == "read error":
        room.read_errors.add((ROOM, TOP))
    elif broken == "not available":
        del room.elements[ROOM]["props"][TOP]
    elif broken == "no such property":
        room.builtins.clear()
    elif broken == "command fails":
        def fail(p):
            raise ConnectionError("timed out")
        room._t_GetPropertyValuesOfElements = fail
    else:
        room.elements[ROOM]["props"][TOP] = {"undefined": None, "not a number": "high"}.get(broken, broken)
    z, areas = _band(room)
    assert z["zone_top_m"] is None and areas == {DOOR: None, WINDOW: None}
    assert z["band_area_m2"] is None and z["band_ratio"] is None
    assert len([w for w in z["warnings"] if "zone top" in w]) == 1
    assert z["opening_area_m2"] == pytest.approx(3.09)  # the rest of the answer does not need the top


@pytest.mark.parametrize("top", [2.7, "2.7", "2.7000000000000002", 27e-1])
def test_zone_top_may_be_a_json_number(room, top):
    room.elements[ROOM]["props"][TOP] = top
    z, _ = _band(room)
    assert z["zone_top_m"] == pytest.approx(2.7) and z["band_area_m2"] == pytest.approx(0.38)


def _move_wall_down(room, sill=5.3):
    """The wall starts 3 m below the zone's story; the window sits 5.3 m above the wall base, 2.3 m above the story."""
    room.stories.clear()
    room.add_story(-1, "B1F", -3.0)
    room.add_story(0, "1F", 0.0)
    room.elements[WALL]["floorIndex"] = -1
    room.elements[ROOM]["props"][TOP] = "2.8"
    room.elements[WINDOW]["details"] |= {"sillHeight": sill, "height": 0.5}
    del room.elements[DOOR]


def test_band_uses_one_level_base_when_the_wall_has_another_home_story(room):
    _move_wall_down(room)
    z, areas = _band(room)
    window = z["openings"][0]
    assert (window["opening_bottom_m"], window["opening_top_m"]) == (pytest.approx(2.3), pytest.approx(2.8))
    assert areas == {WINDOW: pytest.approx(0.5)} and z["band_area_m2"] == pytest.approx(0.5)


@pytest.mark.parametrize("level", [None, "x", float("nan")])
def test_band_is_unknown_when_a_story_level_is_missing(room, level):
    _move_wall_down(room)
    room.stories[0]["level"] = level
    z, areas = _band(room)
    assert areas == {WINDOW: None} and z["band_area_m2"] is None and z["band_openings_unknown"] == 1
    assert any("story level" in w for w in z["warnings"])


def test_band_total_is_not_zero_when_one_opening_is_unknown(room):
    del room.elements[DOOR]["details"]["sillHeight"]
    z, areas = _band(room)
    assert areas == {DOOR: None, WINDOW: pytest.approx(0.2)}
    assert z["band_area_m2"] is None and z["band_ratio"] is None
    assert z["band_area_known_m2"] == pytest.approx(0.2) and z["band_openings_unknown"] == 1
    del room.elements[WINDOW]["details"]["height"]
    z, _ = _band(room)
    assert z["band_area_m2"] is None and z["band_area_known_m2"] is None and z["band_openings_unknown"] == 2


def test_band_total_is_a_number_when_every_opening_is_known(room):
    z, _ = _band(room, band=0.1)
    assert (z["band_area_m2"], z["band_area_known_m2"], z["band_openings_unknown"]) == (0.0, 0.0, 0)


@pytest.mark.parametrize("tool", [review.get_exterior_openings_by_zone_impl, takeoff.get_zone_takeoff_impl])
def test_openings_with_another_home_story_are_reported(room, tool):
    room.add_story(1, "2F", 3.0)
    assert tool(room, 1, 0)["other_story_openings"]["count"] == 0
    room.elements[WINDOW]["floorIndex"] = 1
    out = tool(room, 1, 0)
    assert out["other_story_openings"]["count"] == 1
    assert out["other_story_openings"]["openings"] == [{"guid": WINDOW, "type": "Window", "id": "W", "floor_index": 1,
                                                        "reason": "related_zone"}]
    assert any("another home story" in w for w in out["warnings"])
    _sides(room, WINDOW, g(999))  # belongs to a zone elsewhere, above the zones of this story
    room.elements[WINDOW]["details"]["sillHeight"] = 3.0
    out = tool(room, 1, 0)
    assert out["other_story_openings"]["count"] == 0 and not any("another home story" in w for w in out["warnings"])


def _window_from_below(room, sill, height):
    """As seen live in Archicad 28: the window's home story is the lower one, and Archicad relates it to no zone."""
    _move_wall_down(room, sill)
    room.elements[WINDOW]["floorIndex"] = -1
    room.elements[WINDOW]["details"]["height"] = height
    room.relations[WINDOW] = {"openingRelations": {}}


@pytest.mark.parametrize("tool", [review.get_exterior_openings_by_zone_impl, takeoff.get_zone_takeoff_impl])
@pytest.mark.parametrize("sill,height,listed", [
    (2.0, 1.3, True),    # -1.0 to 0.3 above this story
    (5.3, 0.5, True),    # 2.3 to 2.8, the zone is 2.7 high
    (1.0, 2.0, False),   # ends at this story's level
    (1.0, 2.005, False), # drawing tolerance
    (5.8, 0.5, False),   # starts above the zone
])
def test_openings_reaching_the_zones_from_another_story_are_reported(room, tool, sill, height, listed):
    _window_from_below(room, sill, height)
    out = tool(room, 1, 0)
    rows = out["other_story_openings"]["openings"]
    assert [(r["guid"], r["reason"]) for r in rows] == ([(WINDOW, "reaches_zone_height")] if listed else [])
    assert any("another home story" in w for w in out["warnings"]) is listed


@pytest.mark.parametrize("tool", [review.get_exterior_openings_by_zone_impl, takeoff.get_zone_takeoff_impl])
@pytest.mark.parametrize("missing", ["sill", "height", "wall base", "level"])
def test_openings_of_another_story_with_unknown_height_are_warned_about(room, tool, missing):
    _window_from_below(room, 2.0, 1.3)
    if missing == "level":
        room.stories[0]["level"] = None
    elif missing == "wall base":
        room.elements[WALL]["details"]["bottomOffset"] = None
    else:
        room.elements[WINDOW]["details"][{"sill": "sillHeight"}.get(missing, missing)] = None
    out = tool(room, 1, 0)
    assert out["other_story_openings"]["count"] == 0 and out["other_story_openings"]["height_unknown"] == 1
    assert any("cannot be placed" in w for w in out["warnings"])


def _window_near_the_top(room, bottom, tall, top="2.8", **zone):
    """The window's home story is the lower one; bottom is above the zones' story. Zone F: 0 to 2.7 plus a 0.1 floor."""
    _window_from_below(room, bottom + 3.0, tall)
    del room.elements[OTHER]
    room.elements[ROOM]["props"][TOP] = top
    room.elements[ROOM]["details"] |= {"bottomOffset": 0.0, "floorThickness": 0.1} | zone


BOTH_TOOLS = pytest.mark.parametrize("tool", [review.get_exterior_openings_by_zone_impl, takeoff.get_zone_takeoff_impl])


def _others(out):
    rows = out["other_story_openings"]
    return [(r["guid"], r["reason"]) for r in rows["openings"]], rows["height_unknown"]


REACHES = [(WINDOW, "reaches_zone_height")]


@BOTH_TOOLS
@pytest.mark.parametrize("bottom,height,top,zone,listed", [
    (2.72, 0.06, "2.8", {}, True),               # above offset + height, below the top Archicad shows
    (2.795, 0.5, "2.8", {}, False),              # drawing tolerance
    (2.85, 0.5, "2.8", {}, False),
    (2.4, 0.2, "2.3", {}, False),                # the top read decides, also when it is lower
    (2.72, 0.06, "2.8", {"height": None}, True), # the top is enough without a height
])
def test_openings_of_another_story_are_compared_with_the_zone_top_archicad_shows(room, tool, bottom, height, top, zone,
                                                                                listed):
    _window_near_the_top(room, bottom, height, top, **zone)
    out = tool(room, 1, 0)
    assert _others(out) == (REACHES if listed else [], 0)
    assert any("another home story" in w for w in out["warnings"]) is listed


@BOTH_TOOLS
@pytest.mark.parametrize("bottom,height,zone,listed,unknown", [
    (2.0, 0.5, {}, True, 0),                         # inside the zone height for certain
    (2.72, 0.06, {}, False, 1),                      # only between the zone height and the next story line
    (2.85, 0.5, {}, False, 0),                       # above the next story line
    (-1.0, 0.9, {}, False, 0),                       # below
    (2.72, 0.06, {"floorThickness": None}, False, 1),
    (3.9, 1.2, {"floorThickness": None}, False, 0),  # an ordinary window one story up
    (2.0, 0.5, {"height": None}, False, 1),
    (-1.0, 0.9, {"height": None}, False, 0),
])
def test_openings_of_another_story_without_a_zone_top(room, tool, bottom, height, zone, listed, unknown):
    _window_near_the_top(room, bottom, height, None, **zone)
    room.add_story(1, "2F", 2.8)  # without the top, the next story line is the highest it is taken to be
    out = tool(room, 1, 0)
    assert _others(out) == (REACHES if listed else [], unknown)
    assert any("cannot be placed" in w and "zone top" in w for w in out["warnings"]) is bool(unknown)


@BOTH_TOOLS
@pytest.mark.parametrize("levels,unknown", [
    ([], 1),             # no story above: no limit
    ([None], 1),
    ([3.6], 1),
    ([None, 3.6], 1),
    ([3.0, 6.0], 0),     # starts above the nearest story line
    ([2.7, 6.0], 1),     # a line at offset + height is not above it
])
def test_zone_top_that_cannot_be_read_is_taken_to_end_at_the_next_story_line(room, tool, levels, unknown):
    """The floor is 0.7 thick, so the zone really ends at 3.4, but neither the top nor the thickness can be read."""
    _window_near_the_top(room, 3.25, 0.5, None, floorThickness=None)
    for s in room.stories:
        s["level"] += 10.0  # the levels are converted to this story
    for i, level in enumerate(levels):
        room.add_story(1 + i, f"{2 + i}F", None if level is None else 10.0 + level)
    out = tool(room, 1, 0)
    assert _others(out) == ([], unknown)
    assert any("top of 1 zones could not be read" in w and "next story line" in w for w in out["warnings"])


def test_openings_of_another_story_do_not_change_the_quantities(room):
    _window_near_the_top(room, 2.72, 0.06)
    with_window = _zone(takeoff.get_zone_takeoff_impl(room, 1, 0))
    del room.elements[WINDOW]
    assert _zone(takeoff.get_zone_takeoff_impl(room, 1, 0)) == with_window


def _fail_when(room, command, condition):
    """The command fails whenever condition(parameters, number of the call) holds. Returns the list of its calls."""
    answer, calls = getattr(room, "_t_" + command), []

    def call(p):
        calls.append(p)
        if condition(p, len(calls)):
            raise ConnectionError("timed out")
        return answer(p)
    setattr(room, "_t_" + command, call)
    return calls


def _asks_for(guid):
    return lambda p, n: any(e["elementId"]["guid"] == guid for e in p["elements"])


@BOTH_TOOLS
def test_story_table_is_read_once(room, tool):
    _window_near_the_top(room, 2.0, 0.5)
    plain = tool(room, 1, 0)
    calls = _fail_when(room, "GetStories", lambda p, n: n > 1)
    assert tool(room, 1, 0) == plain and len(calls) == 1 and _others(plain) == (REACHES, 0)


@BOTH_TOOLS
@pytest.mark.parametrize("command,guid", [("GetRelationsOfElements", WINDOW), ("GetDetailsOfElements", WALL)])
def test_failed_check_of_other_stories_keeps_the_result_and_is_not_zero(room, tool, command, guid):
    _window_near_the_top(room, 2.0, 0.5)
    plain = tool(room, 1, 0)
    _fail_when(room, command, _asks_for(guid))
    out = tool(room, 1, 0)
    assert out["zones"] == plain["zones"] and out.get("totals") == plain.get("totals")
    other = out["other_story_openings"]
    assert (other["count"], other["openings"], other["truncated"], other["height_unknown"]) == (None, None, None, None)
    assert "timed out" in other["not_checked"]
    assert len([w for w in out["warnings"] if "were not checked" in w and "timed out" in w]) == 1


@BOTH_TOOLS
def test_failed_read_of_the_zone_tops_keeps_the_result_and_is_warned_about(room, tool):
    _window_near_the_top(room, 2.72, 0.06)
    plain = tool(room, 1, 0)
    _fail_when(room, "GetPropertyValuesOfElements", lambda p, n: True)
    out = tool(room, 1, 0)
    if tool is takeoff.get_zone_takeoff_impl:
        assert (out["zones"], out["totals"]) == (plain["zones"], plain["totals"])
    else:
        assert _zone(out)["opening_area_m2"] == _zone(plain)["opening_area_m2"] and _zone(out)["zone_top_m"] is None
    assert _others(plain) == (REACHES, 0) and _others(out) == ([], 1)
    assert len([w for w in out["warnings"] if "top of 1 zones could not be read" in w and "timed out" in w]) == 1


@BOTH_TOOLS
def test_failed_check_for_hidden_zone_layers_keeps_the_result(room, tool):
    plain = tool(room, 1, 0)
    _fail_when(room, "GetElementsByType", lambda p, n: "filters" in p)
    out = tool(room, 1, 0)
    assert out["zones"] == plain["zones"]
    assert any("hidden layers was not checked" in w and "timed out" in w for w in out["warnings"])


@BOTH_TOOLS
@pytest.mark.parametrize("command,condition", [
    ("GetStories", lambda p, n: True), ("GetElementsByType", lambda p, n: p["elementType"] == "Window"),
    ("GetRelationsOfElements", _asks_for(ROOM)), ("GetRelationsOfElements", _asks_for(DOOR)),
    ("GetDetailsOfElements", _asks_for(ROOM))])
def test_failed_read_the_result_needs_is_still_an_error(room, tool, command, condition):
    _fail_when(room, command, condition)
    with pytest.raises(ConnectionError):
        tool(room, 1, 0)


@pytest.mark.parametrize("tool", [review.get_exterior_openings_by_zone_impl, takeoff.get_zone_takeoff_impl])
def test_opening_without_zone_in_a_wall_of_another_story_is_reported(room, tool):
    _move_wall_down(room)
    room.relations[WINDOW] = {"openingRelations": {}}  # seen live when the wall shows on its home story only
    out = tool(room, 1, 0)
    assert [(r["guid"], r["floor_index"], r["reason"]) for r in out["other_story_openings"]["openings"]] == [
        (WINDOW, 0, "no_zone_relation")]
    assert any("no zone on either side" in w for w in out["warnings"])
    room.elements[WALL]["floorIndex"] = 0
    assert tool(room, 1, 0)["other_story_openings"]["count"] == 0


@BOTH_TOOLS
@pytest.mark.parametrize("broken", ["wall", "owner", "wall story"])
def test_opening_without_zone_whose_wall_cannot_be_read_is_warned_about(room, tool, broken):
    room.relations[WINDOW] = {"openingRelations": {}}
    other = tool(room, 1, 0)["other_story_openings"]
    assert (other["count"], other["wall_story_unknown"]) == (0, 0)
    if broken == "wall":
        room.elements[WINDOW]["details"]["ownerElementId"] = {"guid": g(798)}  # Archicad gives an error row for it
    elif broken == "owner":
        del room.elements[WINDOW]["details"]["ownerElementId"]
    else:
        answer = room._t_GetDetailsOfElements
        room._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [
            {k: v for k, v in row.items() if k != "floorIndex" or room.elements[e["elementId"]["guid"]]["type"] != "Wall"}
            for e, row in zip(p["elements"], answer(p)["detailsOfElements"])]}
    out = tool(room, 1, 0)
    other = out["other_story_openings"]
    assert (other["count"], other["wall_story_unknown"], other["height_unknown"]) == (0, 1, 0)
    assert len([w for w in out["warnings"] if "1 doors and windows of this story have no zone" in w and "wall" in w]) == 1


NOT_FINITE = pytest.mark.parametrize("bad", [float("nan"), float("inf")])


@NOT_FINITE
def test_zone_takeoff_treats_an_opening_size_that_is_not_finite_as_missing(room, bad):
    room.elements[WINDOW]["details"]["height"] = bad
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    z = _zone(out)
    assert z["wall_finish_m2"] == pytest.approx(17.2 * 2.7 - 1.89) and z["baseboard_m"] == pytest.approx(16.3)
    assert out["totals"]["wall_finish_m2"] == pytest.approx(z["wall_finish_m2"] + _zone(out, OTHER)["wall_finish_m2"])
    assert any("width or height missing" in w for w in z["warnings"])
    row = {o["guid"]: o for o in out["same_zone_both_sides"]["openings"]}[WINDOW]
    assert row["height_m"] is None and row["area_m2"] is None
    room.elements[DOOR]["details"]["width"] = bad
    assert _zone(takeoff.get_zone_takeoff_impl(room, 1, 0))["baseboard_m"] == pytest.approx(17.2)


@NOT_FINITE
def test_zone_takeoff_treats_a_zone_height_that_is_not_finite_as_missing(room, bad):
    room.elements[ROOM]["details"]["height"] = bad
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    z = _zone(out)
    assert (z["height_m"], z["wall_finish_m2"], z["volume_m3"]) == (None, None, None)
    assert "zone height missing" in z["warnings"]
    assert out["totals"]["wall_finish_m2"] == pytest.approx(_zone(out, OTHER)["wall_finish_m2"])


@NOT_FINITE
def test_exterior_openings_list_no_area_for_a_same_zone_size_that_is_not_finite(room, bad):
    room.elements[WINDOW]["details"]["height"] = bad
    out = review.get_exterior_openings_by_zone_impl(room, 1, 0)
    row = {o["guid"]: o for o in out["same_zone_both_sides"]["openings"]}[WINDOW]
    assert row["height_m"] is None and row["area_m2"] is None and row["width_m"] == 1.0


def _unreadable(room, *guids):
    """Archicad answers with an error row for these elements."""
    answer = room._t_GetDetailsOfElements
    room._t_GetDetailsOfElements = lambda p: {"detailsOfElements": [
        {"error": {"code": -4, "message": "read failed"}} if e["elementId"]["guid"] in guids else row
        for e, row in zip(p["elements"], answer(p)["detailsOfElements"])]}


@BOTH_TOOLS
def test_other_stories_are_not_reported_as_checked_when_no_zone_could_be_read(room, tool):
    _window_near_the_top(room, 2.0, 0.5)
    excluded = tool(room, 1, 0, exclude_zone_keywords=["F"])
    assert excluded["other_story_openings"]["count"] == 0 and not any("were not checked" in w for w in excluded["warnings"])
    _unreadable(room, ROOM)
    out = tool(room, 1, 0)
    other = out["other_story_openings"]
    assert out["zones"] == [] and out["unreadable"]["zones"] == 1
    assert (other["count"], other["openings"], other["height_unknown"], other["wall_story_unknown"]) == (None,) * 4
    assert "1 zones could not be read" in other["not_checked"]
    assert len([w for w in out["warnings"] if "were not checked" in w and "1 zones could not be read" in w]) == 1


@BOTH_TOOLS
def test_openings_that_cannot_be_read_are_warned_about(room, tool):
    _window_near_the_top(room, 2.0, 0.5)
    assert not any("could not be read" in w for w in tool(room, 1, 0)["warnings"])
    _unreadable(room, WINDOW)
    out = tool(room, 1, 0)
    assert out["unreadable"]["openings"] == 1 and out["other_story_openings"]["count"] == 0
    assert len([w for w in out["warnings"] if "1 doors and windows could not be read" in w]) == 1


@BOTH_TOOLS
@pytest.mark.parametrize("offset,warned", [(0.0, False), (0.3, False), (None, True), (float("nan"), True)])
def test_zone_without_a_bottom_offset_is_warned_about(room, tool, offset, warned):
    _window_near_the_top(room, 2.0, 0.5, bottomOffset=offset)
    out = tool(room, 1, 0)
    assert _others(out) == (REACHES, 0)  # compared from 0, as before
    assert any("bottom offset of 1 zones is missing" in w for w in out["warnings"]) is warned


@BOTH_TOOLS
@pytest.mark.parametrize("bottom,thickness,unknown", [
    (3.25, 0.7, 1),            # the zone ends at 3.4, past the story line at 3.0
    (3.45, 0.7, 0),            # above both
    (2.85, 0.1, 1),            # the story line is the higher one
    (3.25, 0.1, 0),
    (3.25, 0.0, 0), (3.25, -0.7, 0), (3.25, float("nan"), 0), (3.25, float("inf"), 0),  # not usable
])
def test_floor_thickness_raises_the_limit_of_a_zone_top_that_cannot_be_read(room, tool, bottom, thickness, unknown):
    _window_near_the_top(room, bottom, 0.5, None, floorThickness=thickness)
    room.add_story(1, "2F", 3.0)
    out = tool(room, 1, 0)
    assert _others(out) == ([], unknown)  # never listed as certain
    assert any("top of 1 zones could not be read" in w and "floor thickness" in w for w in out["warnings"])


@BOTH_TOOLS
def test_a_zone_that_cannot_be_read_is_warned_about(room, tool):
    """Zone F ends at 2.8 and the double-height zone G at 5.8; only G reaches the window at 3.5 to 4.5."""
    _window_from_below(room, 6.5, 1.0)
    for z, top in ((ROOM, "2.8"), (OTHER, "5.8")):
        room.elements[z]["props"][TOP] = top
        room.elements[z]["details"]["bottomOffset"] = 0.0
    out = tool(room, 1, 0)
    assert _others(out) == (REACHES, 0) and not any("zones could not be read" in w for w in out["warnings"])
    _unreadable(room, OTHER)
    out = tool(room, 1, 0)
    assert _others(out) == ([], 0) and out["unreadable"]["zones"] == 1 and [z["guid"] for z in out["zones"]] == [ROOM]
    assert len([w for w in out["warnings"] if "1 zones could not be read" in w and "not compared" in w]) == 1


@pytest.mark.parametrize("height,net", [(1.2, 5 * 3 - 1.2), (float("nan"), 15.0), (float("inf"), 15.0)])
def test_wall_takeoff_does_not_deduct_an_opening_size_that_is_not_finite(height, net):
    m = FakeArchicad()
    m.add_story(0, "1F")
    m.add_element(WALL, "Wall", details={"begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 5, "y": 0}, "height": 3.0})
    m.add_element(WINDOW, "Window", eid="W", details={"width": 1.0, "height": height, "ownerElementId": {"guid": WALL}})
    out = takeoff.get_wall_takeoff_impl(m, 1, 0)
    wall = out["walls"][0]
    assert wall["net_area_m2"] == pytest.approx(net) and out["groups"]["(all)"]["net_area_m2"] == pytest.approx(net)
    assert wall["warnings"] == ([] if height == 1.2 else ["opening W has no size; not deducted"])


def test_exterior_openings_count_those_without_a_zone(room):
    assert review.get_exterior_openings_by_zone_impl(room, 1, 0)["openings_without_zone"] == 0
    room.relations[WINDOW] = {"openingRelations": {}}
    assert review.get_exterior_openings_by_zone_impl(room, 1, 0)["openings_without_zone"] == 1


def test_an_element_listed_twice_in_other_letter_case_counts_once(room):
    run = lambda: (review.get_exterior_openings_by_zone_impl(room, 1, 0, band_below_top_m=0.8),
                   takeoff.get_zone_takeoff_impl(room, 1, 0), openings.count_openings_by_zone_impl(room, 1, 0),
                   takeoff.get_wall_takeoff_impl(room, 1, 0))
    plain = run()
    for guid in (ROOM, WALL, DOOR, WINDOW):
        assert guid != guid.lower()
        room.elements[guid.lower()] = room.elements[guid]
        if guid in room.relations:
            room.relations[guid.lower()] = room.relations[guid]
    assert run() == plain  # the first spelling stays


def test_door_without_height_still_shortens_the_baseboard(room):
    room.elements[DOOR]["details"]["height"] = None
    z = _zone(takeoff.get_zone_takeoff_impl(room, 1, 0))
    assert z["baseboard_m"] == pytest.approx(16.3) and z["wall_finish_m2"] == pytest.approx(17.2 * 2.7 - 1.2)
    assert any("not deducted from wall_finish_m2" in w for w in z["warnings"])


def test_zone_takeoff_deducts_a_same_zone_opening_once(room):
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    z = _zone(out)
    assert z["baseboard_m"] == pytest.approx(16.3) and z["wall_finish_m2"] == pytest.approx(43.35)
    assert sorted(o["guid"] for o in z["openings_on_boundary"]) == [DOOR, WINDOW]
    same = out["same_zone_both_sides"]
    assert same["count"] == 2 and same["truncated"] is False and "same zone on both sides" in same["note"]
    assert {o["guid"]: o for o in same["openings"]}[WINDOW] == {
        "guid": WINDOW, "type": "Window", "id": "W", "libpart": "Leaf", "width_m": 1.0, "height_m": 1.2,
        "area_m2": pytest.approx(1.2), "zone": {"guid": ROOM, "number": "1", "name": "F"}, "on_boundary": True}


def test_same_zone_opening_off_the_boundary_is_listed_but_not_deducted(room):
    other_wall = g(705)
    room.add_element(other_wall, "Wall", details={})
    room.elements[DOOR]["details"]["ownerElementId"] = {"guid": other_wall}
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    assert _zone(out)["baseboard_m"] == pytest.approx(17.2)
    assert [o["guid"] for o in _zone(out)["openings_not_on_boundary"]] == [DOOR]
    assert {o["guid"]: o["on_boundary"] for o in out["same_zone_both_sides"]["openings"]} == {DOOR: False, WINDOW: True}
    out = review.get_exterior_openings_by_zone_impl(room, 1, 0)
    assert out["interior_openings_skipped"] == 1 and _zone(out)["opening_area_m2"] == pytest.approx(1.2)
    assert {o["guid"]: o["skipped_as_interior"] for o in out["same_zone_both_sides"]["openings"]} == {
        DOOR: True, WINDOW: False}


def test_openings_between_two_zones_or_with_one_side_are_as_before(room):
    room.relations[OTHER] = room.relations[ROOM]
    _sides(room, DOOR, ROOM, OTHER)
    _sides(room, WINDOW, ROOM)
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    assert (_zone(out)["baseboard_m"], _zone(out, OTHER)["baseboard_m"]) == (pytest.approx(16.3), pytest.approx(16.3))
    assert _zone(out)["wall_finish_m2"] == pytest.approx(43.35)
    assert _zone(out, OTHER)["wall_finish_m2"] == pytest.approx(17.2 * 2.7 - 1.89)
    assert out["same_zone_both_sides"] == NO_SAME_ZONE
    out = review.get_exterior_openings_by_zone_impl(room, 1, 0)
    assert _zone(out)["opening_area_m2"] == pytest.approx(3.09)
    assert _zone(out, OTHER)["opening_area_m2"] == pytest.approx(1.89)
    assert out["same_zone_both_sides"] == NO_SAME_ZONE


def test_same_zone_openings_of_an_excluded_zone_are_not_listed_and_long_lists_are_cut(room, monkeypatch):
    for call in (takeoff.get_zone_takeoff_impl, review.get_exterior_openings_by_zone_impl):
        assert call(room, 1, 0, exclude_zone_keywords=["F"])["same_zone_both_sides"] == NO_SAME_ZONE
    monkeypatch.setattr(openings, "MAX_LIST", 1)
    for call in (takeoff.get_zone_takeoff_impl, review.get_exterior_openings_by_zone_impl):
        same = call(room, 1, 0)["same_zone_both_sides"]
        assert (same["count"], len(same["openings"]), same["truncated"]) == (2, 1, True)


def test_the_same_zone_list_does_not_say_what_was_calculated(room):
    """Listed openings may count in part or not at all; the notes must not promise more."""
    room.elements[DOOR]["details"]["height"] = None
    out = takeoff.get_zone_takeoff_impl(room, 1, 0)
    assert _zone(out)["baseboard_m"] == pytest.approx(16.3)  # the door width is known
    assert _zone(out)["wall_finish_m2"] == pytest.approx(17.2 * 2.7 - 1.2)  # its area is not
    same = out["same_zone_both_sides"]
    assert all(o["on_boundary"] for o in same["openings"])
    assert "does not say what was deducted" in same["note"] and "300" in same["note"]
    room.elements[DOOR]["details"]["width"] = None
    assert _zone(takeoff.get_zone_takeoff_impl(room, 1, 0))["baseboard_m"] == pytest.approx(17.2)
    out = review.get_exterior_openings_by_zone_impl(room, 1, 0, band_below_top_m=0.1)
    assert _zone(out)["opening_area_m2"] == pytest.approx(1.2)
    assert _zone(out)["band_area_m2"] is None and _zone(out)["band_area_known_m2"] == 0  # the door is unknown
    same = out["same_zone_both_sides"]
    assert not any(o["skipped_as_interior"] for o in same["openings"])
    assert "does not say what was counted" in same["note"] and "300" in same["note"]


@pytest.mark.parametrize("window_related", [True, False])
def test_letter_case_of_related_guids_changes_nothing(room, window_related):
    room.relations[OTHER] = {"zoneRelations": {"wallParts": []}}
    if not window_related:
        room.relations[WINDOW] = {"openingRelations": {}}

    def run():
        return [takeoff.get_zone_takeoff_impl(room, 1, 0),
                review.get_exterior_openings_by_zone_impl(room, 1, 0, band_below_top_m=0.8),
                openings.count_openings_by_zone_impl(room, 1, 0, ["Door", "Window"])]

    plain = run()
    _sides(room, DOOR, ROOM, ROOM.lower())
    if window_related:
        _sides(room, WINDOW, ROOM.lower(), ROOM)
    parts = room.relations[ROOM]["zoneRelations"]["wallParts"]
    parts[0]["elementId"] = {"guid": WALL.lower()}
    assert ROOM != ROOM.lower() and WALL != WALL.lower()
    mixed = run()
    assert repr(mixed).lower() == repr(plain).lower()
    for out in mixed:  # answers keep the spelling Archicad lists
        assert {o["zone"]["guid"] for o in out["same_zone_both_sides"]["openings"]} == {ROOM}
        assert DOOR in {o["guid"] for o in out["same_zone_both_sides"]["openings"]}
