"""What the write tools say about Archicad's undo: every batch that wrote something is its own undo step."""

import pytest

from archicad_study_mcp.tools import checks, design, dxf, edits, greenmaterial, layers, sheets, structure, undo, zones
from archicad_study_mcp.tools.write_previews import CHECK_MODEL
from fake_archicad import FakeArchicad, g

ONE_UNDO = "Writes are not atomic. Undo in Archicad (Ctrl+Z) if the result is not wanted."
# A write that did not succeed has used its preview: every tool then adds this to its note.
USED = " " + CHECK_MODEL
PROP, CODE = g(9000), g(9001)


def model():
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(10)}, "index": 1, "name": "RC"}]}
    return gw


def wall(gw, guid, y=0, length=6, name=""):
    gw.add_element(guid, "Wall", 0, {
        "geometryType": "Straight", "begCoordinate": {"x": 0, "y": y}, "endCoordinate": {"x": length, "y": y},
        "begThickness": 0.2, "height": 3}, eid=name)


def columns(n):
    args = {"story": "1F", "columns": [{"x": i, "y": 0, "width": 0.4, "depth": 0.4} for i in range(n)],
            "height_m": 3.0, "building_material": "RC"}
    return model(), dxf, "create_columns", args


def beams(n):
    args = {"story": "1F", "level_m": 3.0, "width_m": 0.3, "height_m": 0.6,
            "beams": [{"start": {"x": 0, "y": i}, "end": {"x": 6, "y": i}} for i in range(n)]}
    return model(), dxf, "create_beams", args


def panels(n):
    gw = model()
    wall(gw, g(1), length=n)
    return gw, design, "facade_panels", {"wall_guid": g(1), "panel_width_m": 1, "panel_height_m": 3}


def green(n):
    gw = model()
    gw.add_property(PROP, "Green Material", "GreenMaterial_Certified")
    guids = [g(100 + i) for i in range(n)]
    for guid in guids:
        gw.add_element(guid, "Wall", 0, {}, {PROP: "false"})
    return gw, greenmaterial, "green_material_write", {"element_guids": guids, "certified": True,
                                                       "as_of": "2099-12-21"}


def views(n):
    gw = model()
    layout = gw.add_nav("LayoutBook", "LayoutItem", "Plan", "A-101")
    gw.databases[layout["navigatorItemId"]["guid"]] = g(30)
    for i in range(n):
        gw.add_nav("PublicViewMap", "StoryItem", "Plan", f"V{i}")
    return gw, sheets, "place_views", {"layout": "A-101", "views": [f"V{i}" for i in range(n)]}


def sections(n):
    gw = model()
    for i in range(n):
        wall(gw, g(100 + i), i, name=f"W{i:03d}")
        gw.add_element(g(1000 + i), "Door", 0, {"owner": {"guid": g(100 + i)}, "ownerElementId": {"guid": g(100 + i)},
                                                "centerOffset": 1.0, "width": 0.9, "height": 2.1})
    return gw, sheets, "wall_sections", {"story": "1F"}


def zone_model(n):
    gw = model()
    gw.add_property(PROP, "Zone", "Zone Number", builtin="Zone_ZoneNumber")
    for i in range(n):
        gw.add_element(g(100 + i), "Zone", 0, {
            "name": "Room", "numberStr": f"old{i}", "height": 2.8, "relativeTopStory": 0,
            "referencePosition": {"x": i, "y": 0}, "stampPosition": {"x": i, "y": 0}}, {"num": f"old{i}"})
    return gw


def heights(n):
    return zone_model(n), edits, "zone_heights", {"story": "1F", "rules": [], "default_height_m": 3.0}


def numbering(n):
    return zone_model(n), zones, "zone_numbering", {"story": "1F", "start_number": "1001",
                                                   "number_property": PROP}


def remap(n):
    gw = zone_model(n)
    gw.add_property(CODE, "Finish", "Floor")
    for element in gw.elements.values():
        element["props"][CODE] = "F01"
    return gw, checks, "finish_code_remap", {"code_properties": [CODE], "mapping": {"F01": "F02"}}


def texts(n):
    gw = model()
    for i in range(n):
        gw.add_element(g(100 + i), "Text", 0, {"text": "old", "position": {"x": 0.0, "y": float(i)}})
    return gw, edits, "text_edits", {"search": "old", "replace": "new"}


def alignment(n):
    gw = model()
    outline = [{"x": -1, "y": -1}, {"x": 10, "y": -1}, {"x": 10, "y": n + 1}, {"x": -1, "y": n + 1}]
    gw.add_element(g(1), "Slab", 0, {"thickness": 0.2, "level": 3.5, "offsetFromTop": 0.0, "polygonOutline": outline,
                                     "holes": []})
    gw.elements[g(1)]["function"] = "load_bearing"
    for i in range(n):
        gw.add_element(g(100 + i), "Beam", 0, {
            "begCoordinate": {"x": 0, "y": i}, "endCoordinate": {"x": 6, "y": i}, "level": 3.0,
            "anchorPoint": "TopCenter", "height": 0.6, "offset": 0.0, "slantAngle": 0.0, "verticalCurveHeight": 0.0})
    return gw, structure, "beam_slab_alignment", {"story": "1F", "alignment": "slab_bottom", "load_bearing_only": True}


# builder, command that writes, items per batch
TOOLS = [
    (columns, "CreateColumns", 200), (beams, "CreateBeams", 200), (panels, "CreateMorphs", 100),
    (green, "SetPropertyValuesOfElements", 500), (views, "CreateDrawings", 50), (sections, "CreateSections", 50),
    (heights, "ModifyZones", 100), (texts, "ModifyTexts", 100), (alignment, "ModifyBeams", 100),
    (numbering, "SetPropertyValuesOfElements", 500), (remap, "SetPropertyValuesOfElements", 500),
]
BY_NAME = pytest.mark.parametrize("build, command, size", TOOLS, ids=[t[0].__name__ for t in TOOLS])


def refuse(reply):
    error = {"code": -1, "message": "refused"}
    if "elements" in reply:
        return {"elements": [{"error": error} for _ in reply["elements"]]}
    return reply | {"executionResults": [{"success": False, "error": error} for _ in reply["executionResults"]]}


def run(case, command, monkeypatch, refused=(), refuse=refuse):
    """Preview and apply; the batches numbered in refused (from 1) are answered with errors only, or as refuse says."""
    gw, module, tool, args = case
    sent, tapir = [], gw.tapir

    def dispatch(port, name, params=None):
        if name != command or (params or {}).get("dryRun"):
            return tapir(port, name, params)
        sent.append(params)
        return refuse(tapir(port, name, params)) if len(sent) in refused else tapir(port, name, params)

    monkeypatch.setattr(gw, "tapir", dispatch)
    token = getattr(module, f"preview_{tool}_impl")(gw, 1, **args)["plan_token"]
    return getattr(module, f"apply_{tool}_impl")(gw, 1, token), len(sent)


@BY_NAME
def test_one_batch_keeps_the_plain_note(build, command, size, monkeypatch):
    out, batches = run(build(3), command, monkeypatch)
    assert batches == 1 and out["success"] and out["note"].startswith(ONE_UNDO) and "times" not in out["note"]


@BY_NAME
def test_note_counts_the_batches(build, command, size, monkeypatch):
    out, batches = run(build(size + 1), command, monkeypatch)
    assert batches == 2 and out["success"], out
    assert "Press Undo (Ctrl+Z) 2 times" in out["note"] and "only takes back the last batch" in out["note"]
    assert ONE_UNDO not in out["note"]


@BY_NAME
@pytest.mark.parametrize("refused", [1, 2])
def test_batch_that_wrote_nothing_is_not_counted(build, command, size, refused, monkeypatch):
    """Counting it would make the user undo work from before the write."""
    out, batches = run(build(size + 1), command, monkeypatch, {refused})
    assert batches == 2 and not out["success"] and ONE_UNDO in out["note"] and "times" not in out["note"]


# ---- layer visibility ------------------------------------------------------

BUILT_IN = "\x14"


@pytest.fixture
def layered():
    gw = model()
    names = {"Plants": False, "Furniture": False, "Notes": True, BUILT_IN: False}
    gw.layers = [{"attributeId": {"guid": g(500 + i)}, "index": i + 1, "name": n, "isHidden": hidden, "isLocked": False}
                 for i, (n, hidden) in enumerate(names.items())]
    gw.attributes["Layer"] = [{k: r[k] for k in ("attributeId", "index", "name")} for r in gw.layers]
    gw.official_layer_names = {g(503): "Archicad Layer"}
    return gw


def show_layers(gw, hide=None, show=None):
    p = layers.preview_layer_visibility_impl(gw, 1, hide, show)
    return p, layers.apply_layer_visibility_impl(gw, 1, p["plan_token"])


def test_layer_visibility_says_undo_does_not_work_and_how_to_go_back(layered):
    before = {r["name"]: r["isHidden"] for r in layered.layers}
    p, out = show_layers(layered, ["Plants"], ["Notes"])
    assert "Undo in Archicad (Ctrl+Z) if" not in out["note"] and "not in Archicad's undo list" in out["note"]
    assert "undo" in p["note"]
    assert out["previous_state"] == [{"layer": "Plants", "hidden": False}, {"layer": "Notes", "hidden": True}]
    hide = [r["layer"] for r in out["previous_state"] if r["hidden"]]
    show = [r["layer"] for r in out["previous_state"] if not r["hidden"]]
    assert show_layers(layered, hide, show)[1]["success"]
    assert {r["name"]: r["isHidden"] for r in layered.layers} == before


def test_built_in_layer_gets_its_official_name(layered):
    assert [r["name"] for r in layers.list_layers_impl(layered, 1)["layers"]][-1] == "Archicad Layer"
    assert layers.list_layers_impl(layered, 1, "archicad")["count"] == 1
    p = layers.preview_table_worksheet_impl(layered, 1, "T", "T1", [["a"]], [0.1], 0.01, layer_index=4)
    assert p["layer"]["name"] == "Archicad Layer"


def test_failed_official_read_keeps_the_layer_list(layered):
    layered.failing.add("API.GetLayerAttributes")
    assert [r["name"] for r in layers.list_layers_impl(layered, 1)["layers"]][-1] == BUILT_IN


def test_readable_layer_names_need_no_official_call(layered):
    layered.failing.add("API.GetLayerAttributes")
    layered.layers[-1]["name"] = "Archicad"
    assert layers.list_layers_impl(layered, 1)["layers"][-1]["name"] == "Archicad"


# ---- table worksheet -------------------------------------------------------

@pytest.mark.parametrize("cell, times", [("a", "2 times"), ("", "1 time")], ids=["lines-and-texts", "lines-only"])
def test_table_note_says_what_undo_leaves(cell, times):
    gw = model()
    args = (gw, 1, "Areas", "T-01", [[cell]], [0.1], 0.01)
    p = layers.preview_table_worksheet_impl(*args)
    note = layers.apply_table_worksheet_impl(*args[:2], p["plan_token"])["note"]
    assert f"Press Undo (Ctrl+Z) {times} in Archicad" in note and ONE_UNDO not in note
    assert "empty worksheet 'Areas' stays" in note and "delete it by hand" in note


@pytest.mark.parametrize("n, said", [(3, True), (51, True)])
def test_sections_note_leaves_out_the_steps_of_other_add_ons(n, said, monkeypatch):
    out, _ = run(sections(n), "CreateSections", monkeypatch)
    assert ("Another installed add-on can add undo steps of its own" in out["note"]) is said


def test_sections_note_wording_fits_the_number_of_batches(monkeypatch):
    one, two = (run(sections(n), "CreateSections", monkeypatch)[0]["note"] for n in (3, 51))
    assert "the count leaves those out" not in one and "one Undo may not be enough" in one
    assert "the count leaves those out" in two


def test_sections_note_without_a_section_does_not_mention_add_ons(monkeypatch):
    out, _ = run(sections(3), "CreateSections", monkeypatch, {1})
    assert out["note"].startswith(ALL_REFUSED) and "add-on" not in out["note"]


# ---- nothing written, or not known -----------------------------------------

NOTHING = "Nothing was written, so there is nothing to undo. Do not press Undo (Ctrl+Z): it would take back earlier work."
ALL_REFUSED = "Writes are not atomic. Archicad refused every item. That normally leaves no undo step, but a refused item can"


@BY_NAME
def test_write_that_failed_completely_does_not_ask_to_undo(build, command, size, monkeypatch):
    out, batches = run(build(size + 1), command, monkeypatch, {1, 2})
    assert batches == 2 and not out["success"] and out["note"].startswith(ALL_REFUSED)
    assert ONE_UNDO not in out["note"] and "times" not in out["note"]


@pytest.mark.parametrize("build, command", [(heights, "ModifyZones"), (alignment, "ModifyBeams"), (texts, "ModifyTexts"),
                                            (remap, "SetPropertyValuesOfElements"),
                                            (numbering, "SetPropertyValuesOfElements")])
def test_empty_plan_does_not_ask_to_undo(build, command, monkeypatch):
    """The second time there is nothing left to change."""
    case = build(3)
    assert run(case, command, monkeypatch)[1] == 1
    out, batches = run(case, command, monkeypatch)
    assert batches == 0 and out["attempted"] == 0 and out["success"] and out["note"] == NOTHING


def say_nothing(reply):
    """Neither a success nor an error for any item."""
    key = "elements" if "elements" in reply else "executionResults"
    return reply | {key: [{} for _ in reply[key]]}


@BY_NAME
@pytest.mark.parametrize("silent", [1, 2])
def test_batch_without_a_clear_answer_makes_the_number_uncertain(build, command, size, silent, monkeypatch):
    out, batches = run(build(size + 1), command, monkeypatch, {silent}, say_nothing)
    items = size if silent == 1 else 1
    assert batches == 2 and not out["success"] and ONE_UNDO in out["note"]  # counted as before
    assert f"The result of {items} item(s) is unknown" in out["note"] and "may be more undo steps" in out["note"]
    assert "Edit > Undo" in out["note"]


@BY_NAME
def test_no_clear_answer_at_all_is_not_called_nothing_written(build, command, size, monkeypatch):
    out, _ = run(build(3), command, monkeypatch, {1}, say_nothing)
    assert NOTHING not in out["note"] and ONE_UNDO not in out["note"]
    assert "is confirmed as written" in out["note"] and "The result of 3 item(s) is unknown" in out["note"]


def test_unclear_item_in_a_batch_that_wrote_something_adds_no_step(monkeypatch):
    def first_silent(reply):
        return reply | {"elements": [{}] + reply["elements"][1:]}

    out, _ = run(columns(3), "CreateColumns", monkeypatch, {1}, first_silent)
    assert not out["success"] and out["note"].startswith(ONE_UNDO) and "unknown" not in out["note"]


# ---- layers: going back, and names -----------------------------------------

def test_names_that_contain_each_other_need_two_runs_to_go_back(layered):
    layered.layers[1]["name"] = "Plants 2"
    layered.layers[0]["isHidden"] = True
    before = [r["isHidden"] for r in layered.layers]
    notes = [show_layers(layered, hide=["Plants 2"])[1]["note"], show_layers(layered, show=["Plants"])[1]["note"]]
    assert all("one name per run, from the shortest to the longest" in n for n in notes)
    show_layers(layered, hide=["Notes"])
    assert "Plants" in layers.preview_layer_visibility_impl(layered, 1, ["Plants"], ["Plants 2"])["conflicts"][0]
    show_layers(layered, hide=["Plants"])
    show_layers(layered, show=["Plants 2"])
    assert [r["isHidden"] for r in layered.layers] == before


def test_unrelated_names_need_no_second_run(layered):
    assert "one name per run" not in show_layers(layered, ["Plants"], ["Notes"])[1]["note"]


def test_official_names_are_matched_by_guid_not_by_order(layered, monkeypatch):
    layered.layers[1]["name"] = BUILT_IN
    layered.official_layer_names[g(501)] = "Second Layer"
    official = layered.official

    def reversed_answer(port, command, params=None):
        reply = official(port, command, params)
        return {"attributes": reply["attributes"][::-1]}

    monkeypatch.setattr(layered, "official", reversed_answer)
    assert [r["name"] for r in layers.list_layers_impl(layered, 1)["layers"]] == [
        "Plants", "Second Layer", "Notes", "Archicad Layer"]


def test_layer_visibility_does_not_match_the_official_name(layered):
    assert layers.list_layers_impl(layered, 1, "Archicad Layer")["count"] == 1
    p, out = show_layers(layered, hide=["Archicad Layer"])
    assert p["plan"] == [] and out["attempted"] == 0 and not layered.layers[-1]["isHidden"]


@pytest.mark.parametrize("ref", ["missing", None, {}])
def test_layer_without_an_attribute_id_keeps_its_row(layered, monkeypatch, ref):
    rows = [dict(r) for r in layered.layers] + [{"index": 9, "name": BUILT_IN, "isHidden": False},
                                                {"index": 10, "name": "Extra", "isHidden": False}]
    if ref != "missing":
        for r in rows[-2:]:
            r["attributeId"] = ref
    monkeypatch.setattr(layers, "_layers", lambda gw, port: rows)
    assert [r["name"] for r in layers.list_layers_impl(layered, 1)["layers"]] == [
        "Plants", "Furniture", "Notes", "Archicad Layer", BUILT_IN, "Extra"]


# ---- grids and curtain walls: one command per write ------------------------

def grid_lines(monkeypatch, answer=None):
    case = (model(), structure, "create_grids", {"x_spacings_m": [6], "y_spacings_m": [8], "story": "1F"})
    return run(case, "CreateGridElements", monkeypatch, {1} if answer else (), answer)[0]


def test_grids_that_were_written_keep_the_note(monkeypatch):
    out = grid_lines(monkeypatch)
    assert out["success"] and out["note"].startswith(ONE_UNDO) and "unknown" not in out["note"]


def test_partly_refused_grids_keep_the_note(monkeypatch):
    out = grid_lines(monkeypatch, lambda reply: {"elements": refuse(reply)["elements"][:1] + reply["elements"][1:]})
    assert len(out["created"]) == 3 and out["note"].startswith(ONE_UNDO) and "unknown" not in out["note"]


def test_refused_grids_do_not_ask_to_undo(monkeypatch):
    out = grid_lines(monkeypatch, refuse)
    assert not out["success"] and not out["created"] and out["note"].startswith(ALL_REFUSED) and ONE_UNDO not in out["note"]


def test_grids_without_a_clear_answer_are_not_called_nothing_written(monkeypatch):
    note = grid_lines(monkeypatch, say_nothing)["note"]
    assert NOTHING not in note and "The result of 4 item(s) is unknown" in note


def curtain(monkeypatch, wanted="Solid", answer=None, moved=False, changed=False):
    """A curtain wall of one glass panel; answer replaces what Archicad says about the write."""
    gw = model()
    gw.panel_class_names = {1: "Glass", 2: "Solid"}
    pattern = {"logic": "FixedSizes", "origin": "StartWithPattern"}
    gw.add_element(g(2), "CurtainWallPanel", 0, {"centroid": {"x": 0.5, "y": 0, "z": 0.5}, "className": "Glass",
                                                 "classIndex": 1, "isHidden": False, "segmentIndex": 0, "at": (0, 0)})
    gw.add_element(g(1), "CurtainWall", 0, {
        "referenceLine": [{"x": 0, "y": 0}, {"x": 1, "y": 0}], "primaryPattern": pattern | {"sizes": [1.0]},
        "secondaryPattern": pattern | {"sizes": [1.0]},
        "cells": [{"columnIndex": 0, "rowIndex": 0, "panelClassIndex": 1}],
        "panelClasses": [{"classIndex": 1, "className": "Glass"}, {"classIndex": 2, "className": "Solid"}]})
    gw.elements[g(1)]["panels"] = [g(2)]
    tapir = gw.tapir

    def dispatch(port, name, params=None):
        if name != "ModifyCurtainWalls":
            return tapir(port, name, params)
        reply = tapir(port, name, params) if answer is None or changed else {}
        reply = reply if answer is None else {"executionResults": [answer]}
        if moved:
            gw.elements[g(2)]["details"]["centroid"] = {"x": 0.9, "y": 0, "z": 0.5}
        return reply

    monkeypatch.setattr(gw, "tapir", dispatch)
    p = design.preview_curtain_panel_pattern_impl(gw, 1, g(1), [[wanted]])
    return design.apply_curtain_panel_pattern_impl(gw, 1, p["plan_token"])


REFUSED = {"success": False, "error": {"code": -1, "message": "refused"}}


def test_changed_curtain_wall_keeps_the_note(monkeypatch):
    out = curtain(monkeypatch)
    assert out["success"] and out["note"] == ONE_UNDO


def test_curtain_wall_whose_grid_moved_keeps_the_note(monkeypatch):
    out = curtain(monkeypatch, moved=True)
    assert out["grid_changed"] and not out["success"]
    assert out["note"] == "The panel grid moved; undo in Archicad (Ctrl+Z). " + ONE_UNDO + USED


def test_unchanged_curtain_wall_does_not_ask_to_undo(monkeypatch):
    out = curtain(monkeypatch, "Glass")
    assert out == {"curtain_wall": g(1), "attempted": 0, "success": True, "note": NOTHING}


def test_refused_curtain_wall_does_not_ask_to_undo(monkeypatch):
    out = curtain(monkeypatch, answer=REFUSED)
    assert not out["success"] and out["write_failed"] and out["note"].startswith(ALL_REFUSED)


@pytest.mark.parametrize("answer, moved", [({}, False), ({}, True), (REFUSED, True)])
def test_curtain_wall_with_an_unclear_result_is_not_called_nothing_written(answer, moved, monkeypatch):
    out = curtain(monkeypatch, answer=answer, moved=moved)
    assert not out["success"] and NOTHING not in out["note"] and "undo in Archicad" not in out["note"]
    assert "The result of 1 item(s) is unknown" in out["note"] and ("grid moved" in out["note"]) is moved


def test_refused_curtain_wall_whose_panels_changed_is_not_called_nothing_written(monkeypatch):
    out = curtain(monkeypatch, answer=REFUSED, changed=True)
    assert out["write_failed"] and not out["read_back_mismatch"]
    assert NOTHING not in out["note"] and "The result of 1 item(s) is unknown" in out["note"]


@pytest.mark.parametrize("answer", [{}, REFUSED])
def test_moved_grid_without_a_confirmed_write_says_what_to_do_next(answer, monkeypatch):
    note = curtain(monkeypatch, answer=answer, moved=True)["note"]
    assert note.endswith("If the step shown there is this change of the curtain wall, press Undo once." + USED)
    assert "press Undo once" not in curtain(monkeypatch, answer=answer)["note"]


# ---- an error does not prove that the model is unchanged -------------------

def grids(n):
    return model(), structure, "create_grids", {"x_spacings_m": [6] * (n - 3), "y_spacings_m": [8], "story": "1F"}


ALL_TOOLS = [(build, command) for build, command, _ in TOOLS] + [(grids, "CreateGridElements")]
BY_TOOL = pytest.mark.parametrize("build, command", ALL_TOOLS, ids=[t[0].__name__ for t in ALL_TOOLS])


@BY_TOOL
def test_errors_after_the_model_changed_do_not_say_nothing_was_written(build, command, monkeypatch):
    case = build(3)
    before = repr((case[0].elements, case[0].writes))
    out, batches = run(case, command, monkeypatch, {1})  # the fake model writes as usual, only the answers are errors
    assert batches == 1 and repr((case[0].elements, case[0].writes)) != before and out["write_failed"]
    assert "Nothing was written" not in out["note"] and "Do not press Undo" not in out["note"]
    assert "check the model" in out["note"] and "Edit > Undo" in out["note"]


def left_behind(reply):
    """What Tapir says when a new element failed and could not be deleted again."""
    error = {"code": -1, "message": "Failed to set it up; it was left in the project with elementId X."}
    return {"elements": [{"error": error}] + refuse(reply)["elements"][1:]}


CREATE = [t for t in ALL_TOOLS if t[1].startswith("Create")]


@pytest.mark.parametrize("build, command", CREATE, ids=[t[0].__name__ for t in CREATE])
def test_element_left_in_the_project_counts_as_unknown(build, command, monkeypatch):
    out, _ = run(build(3), command, monkeypatch, {1}, left_behind)
    assert len(out["write_failed"]) == out["attempted"] and "left in the project" in str(out["write_failed"][0])
    assert "The result of 1 item(s) is unknown, so there may be an undo step" in out["note"]
    assert "than that" not in out["note"] and "Nothing was written" not in out["note"]


@BY_TOOL
def test_unknown_result_without_a_confirmed_write_names_no_number(build, command, monkeypatch):
    note = run(build(3), command, monkeypatch, {1}, say_nothing)[0]["note"]
    assert "there may be an undo step" in note and "than that" not in note


# ---- three layer names that contain each other -----------------------------

def test_three_names_go_back_one_name_per_run(layered):
    names = ["Walls", "Walls North", "Walls North Upper"]
    for row, name, hidden in zip(layered.layers, names, (True, False, True)):
        row.update(name=name, isHidden=hidden)
    before = [r["isHidden"] for r in layered.layers]
    note = show_layers(layered, show=["Walls"])[1]["note"]
    assert "set one name per run, from the shortest to the longest" in note and "two runs" not in note
    show_layers(layered, hide=names[:1])
    assert layers.preview_layer_visibility_impl(layered, 1, names[2:], names[1:2])["conflicts"]  # two runs do not do
    show_layers(layered, show=names[1:2])
    show_layers(layered, hide=names[2:])
    assert [r["isHidden"] for r in layered.layers] == before


# ---- batches refused completely beside batches that were written -----------

def refused_batches(what):
    return (f" Archicad refused {what}. That normally leaves no undo step, but a refused item can still have changed, so "
            "there may be more undo steps: check the model, and look at the name of the step in Edit > Undo before each "
            "Undo.")


ONE_REFUSED = refused_batches("every item of 1 batch(es)")


@BY_NAME
@pytest.mark.parametrize("refused", [1, 2])
def test_refused_batch_beside_a_written_one_is_mentioned(build, command, size, refused, monkeypatch):
    out, _ = run(build(size + 1), command, monkeypatch, {refused})
    assert (ONE_UNDO + ONE_REFUSED) in out["note"]


@BY_NAME
def test_partly_refused_batch_adds_nothing_to_the_note(build, command, size, monkeypatch):
    def first_refused(reply):
        key = "elements" if "elements" in reply else "executionResults"
        return reply | {key: refuse(reply)[key][:1] + reply[key][1:]}

    written = run(build(3), command, monkeypatch)[0]["note"]
    out, _ = run(build(3), command, monkeypatch, {1}, first_refused)
    assert not out["success"] and out["note"].startswith(written) and "refused" not in out["note"]


SEVERAL = ("Writes are not atomic. The columns went out in several batches and each is its own undo step. Press Undo (Ctrl+Z) "
           "2 times in Archicad if the result is not wanted: pressed once, it only takes back the last batch.")
UNKNOWN = (" The result of 2 item(s) is unknown, so there may be more undo steps than that: check the model, and look at the "
           "name of the step in Edit > Undo before each Undo.")
W, R, U = [True, True], [False, False], [None, None]


@pytest.mark.parametrize("wrote, note", [
    ([], NOTHING), (W, ONE_UNDO), ([True, False], ONE_UNDO), ([None, True], ONE_UNDO), (W + W, SEVERAL),
    (W + U, ONE_UNDO + UNKNOWN), (W + U + W, SEVERAL + UNKNOWN),  # these seven are as before
    (W + R, ONE_UNDO + ONE_REFUSED), (R + W + W, SEVERAL + ONE_REFUSED),
    (R + W + R, ONE_UNDO + refused_batches("every item of 2 batch(es)")), (W + U + R, ONE_UNDO + UNKNOWN + ONE_REFUSED),
])
def test_whole_note_for_every_mix_of_batches(wrote, note):
    assert undo.undo_note(wrote, 2, "columns") == note


def table(monkeypatch, lines=None, texts=None, cell="a"):
    """Apply a table; lines and texts replace what Archicad answers, the fake model writes as usual."""
    gw, change = model(), {"CreateLineElements": lines, "CreateTexts": texts}
    tapir = gw.tapir

    def dispatch(port, name, params=None):
        reply = tapir(port, name, params)
        return change[name](reply) if change.get(name) else reply

    monkeypatch.setattr(gw, "tapir", dispatch)
    args = (gw, 1, "Areas", "T-01", [[cell]], [0.1], 0.01)
    return layers.apply_table_worksheet_impl(*args[:2], layers.preview_table_worksheet_impl(*args)["plan_token"])


PLACE = " Place the worksheet on a layout with preview_place_views (map=project)."
BY_HAND = " The empty worksheet 'Areas' is in the project: delete it by hand in Archicad if it is not wanted."


def table_steps(times, what):
    return (f"Writes are not atomic. Press Undo (Ctrl+Z) {times} in Archicad if the result is not wanted: it takes back "
            f"{what}. The empty worksheet 'Areas' stays, because undo does not remove it: delete it by hand in Archicad.")


@pytest.mark.parametrize("cell", ["a", ""], ids=["lines-and-texts", "lines-only"])
def test_table_refused_completely_does_not_say_nothing_to_undo(cell, monkeypatch):
    out = table(monkeypatch, refuse, refuse, cell)
    assert not out["success"] and out["lines_created"] == out["texts_created"] == 0 and out["errors"]
    assert out["note"] == undo.ALL_REFUSED + BY_HAND + PLACE + USED and "nothing to undo" not in out["note"]


def test_table_with_nothing_sent_has_nothing_to_undo():
    assert layers._table_undo_note("Areas", [], []) == (
        "Writes are not atomic. No line or text was created, so there is nothing to undo." + BY_HAND)


@pytest.mark.parametrize("cell, times, what", [("a", "2 times", "the lines and the texts"), ("", "1 time", "the lines")])
def test_written_table_keeps_its_whole_note(cell, times, what, monkeypatch):
    assert table(monkeypatch, cell=cell)["note"] == table_steps(times, what) + PLACE


def test_table_with_one_refused_line_keeps_its_whole_note(monkeypatch):
    out = table(monkeypatch, lambda reply: {"elements": refuse(reply)["elements"][:1] + reply["elements"][1:]})
    assert not out["success"] and out["note"] == table_steps("2 times", "the lines and the texts") + PLACE + USED


@pytest.mark.parametrize("bad, written", [("texts", "lines"), ("lines", "texts")])
def test_table_with_only_lines_or_texts_refused_mentions_them(bad, written, monkeypatch):
    out = table(monkeypatch, **{bad: refuse})
    assert out[f"{bad}_created"] == 0 and out[f"{written}_created"] > 0
    assert not out["success"]
    assert out["note"] == table_steps("1 time", f"the {written}") + refused_batches(f"all of the {bad}") + PLACE + USED


@pytest.mark.parametrize("answer", [left_behind, lambda reply: {"elements": []}], ids=["left-behind", "no-answer"])
def test_table_with_an_unknown_result_says_so(answer, monkeypatch):
    texts_only = table(monkeypatch, texts=answer)
    assert not texts_only["success"] and "Press Undo (Ctrl+Z) 1 time in" in texts_only["note"]
    assert "The result of 1 item(s) is unknown, so there may be more undo steps than that" in texts_only["note"]
    both = table(monkeypatch, answer, answer)["note"]
    assert "None of the lines and texts is confirmed as written" in both and BY_HAND in both
    assert "nothing to undo" not in both
