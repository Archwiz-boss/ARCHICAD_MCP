import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from inspect import signature
from threading import Event

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools import design, dxf, greenmaterial, sheets, structure, write_previews
from fake_archicad import FakeArchicad, g

_gateway = {}
_server = build_server(lambda: _gateway["now"])


def call_tool(gw, name, arguments):
    """Call a tool as an MCP client does, so that the arguments the server accepts are checked too."""
    _gateway["now"] = gw
    return asyncio.run(_server.call_tool(name, arguments))


@pytest.fixture(params=[
    (dxf, "create_columns", "CreateColumns", {
        "story": "1F", "columns": [{"x": 0, "y": 0, "width": 0.6, "depth": 0.8}],
        "height_m": 3.0, "building_material": "Concrete",
    }),
    (dxf, "create_beams", "CreateBeams", {
        "story": "1F", "beams": [{"start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}}],
        "level_m": 2.7, "width_m": 0.4, "height_m": 0.6,
    }),
    (structure, "create_grids", "CreateGridElements", {"story": "1F", "x_spacings_m": [6], "y_spacings_m": [8]}),
    (design, "facade_panels", "CreateMorphs", {"wall_guid": g(1), "panel_width_m": 1, "panel_height_m": 1}),
    (sheets, "wall_thickness_dimensions", "CreateWallThicknessDimensions", {"story": "1F"}),
    (sheets, "place_views", "CreateDrawings", {"layout": "A-101", "views": ["1"]}),
    (greenmaterial, "green_material_write", "SetPropertyValuesOfElements", {
        "element_guids": [g(1), g(2)], "certified": True, "as_of": "2099-12-21",
    }),
], ids=lambda case: case[1])
def workflow(request):
    module, tool, command, args = request.param
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(10)}, "name": "Concrete"}]}
    gw.add_property(g(20), "Green Material", "GreenMaterial_Certified")
    for guid in (g(1), g(2)):
        gw.add_element(guid, "Wall", 0, {
            "geometryType": "Straight", "begCoordinate": {"x": 0, "y": 0},
            "endCoordinate": {"x": 6, "y": 0}, "begThickness": 0.2, "height": 3,
        }, {g(20): "false"})
    layout = gw.add_nav("LayoutBook", "LayoutItem", "Floor Plan", "A-101")
    gw.databases[layout["navigatorItemId"]["guid"]] = g(30)
    gw.add_nav("PublicViewMap", "StoryItem", "Floor Plan", "1")
    preview = partial(getattr(module, f"preview_{tool}_impl"), gw, **args)
    apply = partial(getattr(module, f"apply_{tool}_impl"), gw)
    return gw, preview, apply, command


@pytest.fixture
def tracked_workflow(workflow, monkeypatch):
    gw, preview, apply, command = workflow
    calls = []
    tapir = gw.tapir

    def intercept_write(hook):
        def dispatch(port, name, params=None):
            if name == command and not (params or {}).get("dryRun"):
                calls.append(name)
                return hook(partial(tapir, port, name), params)
            return tapir(port, name, params)

        monkeypatch.setattr(gw, "tapir", dispatch)
        return calls

    return gw, partial(preview, port=1), partial(apply, port=1), command, intercept_write


REFUSED = "plan_token.*[Cc]heck the model"


def test_repeated_application_dispatches_only_once(tracked_workflow):
    _, preview, apply, command, intercept = tracked_workflow
    calls = intercept(lambda run, params: run(params))
    token = preview()["plan_token"]
    assert apply(plan_token_=token)["success"]
    assert calls == [command]
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply(plan_token_=token)
    assert calls == [command]


def test_parallel_apply_dispatches_only_once(tracked_workflow):
    _, preview, apply, command, intercept = tracked_workflow
    entered, release = Event(), Event()

    def pause_before_write(run, params):
        if not entered.is_set():
            entered.set()
            assert release.wait(5)
        return run(params)

    calls = intercept(pause_before_write)
    token = preview()["plan_token"]
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(apply, plan_token_=token)
        try:
            assert entered.wait(5)
            with pytest.raises(ArchicadDataError, match=REFUSED):
                apply(plan_token_=token)
        finally:
            release.set()
        assert first.result()["success"]
    assert calls == [command]


@pytest.mark.parametrize("failure", ["timeout", "partial"])
def test_write_failure_cannot_reuse_preview(tracked_workflow, failure):
    _, preview, apply, command, intercept = tracked_workflow

    def fail_after_write(run, params):
        if failure == "partial":
            # All seven commands take a list of rows. Keep the first write and lose the operation.
            params = {key: value[:1] if isinstance(value, list) else value for key, value in params.items()}
        run(params)
        raise TimeoutError("No write reply") if failure == "timeout" else RuntimeError("Write interrupted")

    calls = intercept(fail_after_write)
    token = preview()["plan_token"]
    with pytest.raises(ArchicadDataError, match="Check the model.*new preview"):
        apply(plan_token_=token)
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply(plan_token_=token)
    assert calls == [command]


@pytest.mark.parametrize("boundary", ["port", "project", "restart"])
def test_unused_preview_cannot_cross_boundary(tracked_workflow, boundary, monkeypatch):
    gw, preview, apply, _, intercept = tracked_workflow
    calls = intercept(lambda run, params: run(params))
    token = preview()["plan_token"]
    port = 1
    if boundary == "port":
        port = 2
    elif boundary == "project":
        gw.project_location = "Other/Test.pln"
    else:
        monkeypatch.setattr(write_previews, "_dedicated_previews", write_previews.PreviewTokens())
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply(port=port, plan_token_=token)
    gw.project_location = "Fixtures/Test.pln"
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply(plan_token_=token)
    assert not calls


def test_preview_requires_saved_project(tracked_workflow):
    gw, preview, _, _, intercept = tracked_workflow
    calls = intercept(lambda run, params: run(params))
    gw.project_location = None
    with pytest.raises(ArchicadDataError, match="stable project identity"):
        preview()
    assert not calls


def test_each_preview_issues_a_fresh_token(tracked_workflow):
    """Applying one preview cancels the identical one; doing the same again takes a new preview."""
    gw, preview, apply, command, intercept = tracked_workflow
    calls = intercept(lambda run, params: run(params))
    first = preview()["plan_token"]
    second = preview()["plan_token"]
    assert first != second
    assert apply(plan_token_=first)["success"]
    with pytest.raises(ArchicadDataError, match="identical preview was applied first"):
        apply(plan_token_=second)
    assert calls == [command]
    for guid in (g(1), g(2)):
        gw.elements[guid]["props"][g(20)] = "false"
    for guid in [k for k, e in gw.elements.items() if e["type"] == "Drawing"]:
        del gw.elements[guid]  # the first drawings would block the cells of the next preview
    third = preview()["plan_token"]
    if command in ("CreateGridElements", "CreateMorphs", "CreateColumns", "CreateBeams"):  # what the first apply built would be duplicates now
        assert third is None and calls == [command]
        return
    assert third not in (first, second)
    assert apply(plan_token_=third)["success"]
    assert calls == [command, command]


def test_refused_arguments_preserve_preview(workflow):
    """Apply takes no settings any more, so an invalid one cannot reach the tool: the server refuses the call by the
    name of the argument, and the preview stays usable as it did after an invalid setting."""
    gw, preview, apply, command = workflow
    invalid = {
        "CreateColumns": {"height_m": -1},
        "CreateBeams": {"width_m": -1},
        "CreateGridElements": {"x_spacings_m": [-1]},
        "CreateMorphs": {"panel_width_m": -1},
        "CreateWallThicknessDimensions": {"position_ratio": -1},
        "CreateDrawings": {"columns": 0},
        "SetPropertyValuesOfElements": {"element_guids": []},
    }
    token = preview(port=1)["plan_token"]
    (setting, value), = invalid[command].items()
    with pytest.raises(ToolError, match=f"does not take {setting}"):
        call_tool(gw, apply.func.__name__.removesuffix("_impl"), {"port": 1, "plan_token": token, setting: value})
    assert apply(port=1, plan_token_=token)["success"]


# ---- what a broken write reports ------------------------------------------

def _model(walls=1):
    gw = FakeArchicad()
    gw.add_story(0, "1F")
    gw.attributes = {"BuildingMaterial": [{"attributeId": {"guid": g(9010)}, "name": "Concrete"},
                                          {"attributeId": {"guid": g(9011)}, "name": "Steel"}]}
    gw.add_property(g(9020), "Green Material", "GreenMaterial_Certified")
    for i in range(1, walls + 1):
        gw.add_element(g(i), "Wall", 0, {
            "geometryType": "Straight", "begCoordinate": {"x": 0, "y": i}, "endCoordinate": {"x": 6, "y": i},
            "begThickness": 0.2, "height": 3}, {g(9020): "false"})
    layout = gw.add_nav("LayoutBook", "LayoutItem", "Floor Plan", "A-101")
    gw.databases[layout["navigatorItemId"]["guid"]] = g(9030)
    for i in range(1, 121):
        gw.add_nav("PublicViewMap", "StoryItem", "View", str(i))
    return gw


def _columns(n):
    return [{"x": i, "y": 0, "width": 0.6, "depth": 0.8} for i in range(n)]


def _beams(n):
    return [{"start": {"x": 0, "y": i}, "end": {"x": 6, "y": i}} for i in range(n)]


# module, tool, write command, arguments for more than two batches, walls in the model, batch size, total
MULTI_BATCH = [
    (dxf, "create_columns", "CreateColumns",
     {"story": "1F", "columns": _columns(450), "height_m": 3.0, "building_material": "Concrete"}, 1, 200, 450),
    (dxf, "create_beams", "CreateBeams",
     {"story": "1F", "beams": _beams(450), "level_m": 2.7, "width_m": 0.4, "height_m": 0.6}, 1, 200, 450),
    (design, "facade_panels", "CreateMorphs",
     {"wall_guid": g(1), "panel_width_m": 0.08, "panel_height_m": 1}, 1, 100, 222),
    (sheets, "wall_thickness_dimensions", "CreateWallThicknessDimensions", {"story": "1F"}, 120, 50, 120),
    (sheets, "place_views", "CreateDrawings",
     {"layout": "A-101", "views": [str(i) for i in range(1, 121)]}, 1, 50, 120),
    (greenmaterial, "green_material_write", "SetPropertyValuesOfElements",
     {"element_guids": [g(i) for i in range(1, 1201)], "certified": True}, 1200, 500, 1200),
]


def _functions(module, tool, gw, args):
    return (partial(getattr(module, f"preview_{tool}_impl"), gw, 1, **args),
            partial(getattr(module, f"apply_{tool}_impl"), gw, 1))


@pytest.mark.parametrize("module, tool, command, args, walls, size, total", MULTI_BATCH,
                         ids=[case[1] for case in MULTI_BATCH])
@pytest.mark.parametrize("failure", ["timeout", "misaligned"])
def test_second_batch_failure_reports_confirmed_unknown_and_unsent(
        module, tool, command, args, walls, size, total, failure, monkeypatch):
    gw = _model(walls)
    preview, apply = _functions(module, tool, gw, args)
    token = preview()["plan_token"]
    tapir, batches, first = gw.tapir, [], []

    def fail_second(port, name, params=None):
        if name != command or (params or {}).get("dryRun"):
            return tapir(port, name, params)
        batches.append(name)
        reply = tapir(port, name, params)
        if len(batches) == 1:
            first.extend(x["elementId"]["guid"] for x in reply.get("elements") or
                         params["elementPropertyValues"])
            return reply
        if failure == "timeout":
            raise TimeoutError("No reply")
        return {key: value[:-1] if isinstance(value, list) else value for key, value in reply.items()}

    monkeypatch.setattr(gw, "tapir", fail_second)
    with pytest.raises(ArchicadDataError) as caught:
        apply(plan_token_=token)
    text = str(caught.value)
    assert f"Confirmed as written: {size} of {total} " in text
    shown = min(size, write_previews.SHOWN_IDENTIFIERS)
    assert all(guid in text for guid in first[:shown])
    assert not any(guid in text for guid in first[shown:])
    assert (f"{size - shown} more identifiers omitted" in text) == (size > shown)
    assert f"Result unknown: batch 2, {size} item(s), which may or may not have been written." in text
    assert f"Not sent: {total - 2 * size}." in text
    assert "Answered with an error" not in text
    assert "Check the model" in text and "new preview" in text
    with pytest.raises(ArchicadDataError, match=REFUSED):
        apply(plan_token_=token)
    assert len(batches) == 2


def test_refused_items_are_not_reported_as_written(monkeypatch):
    gw = _model()
    preview, apply = _functions(dxf, "create_columns", gw, {
        "story": "1F", "columns": _columns(201), "height_m": 3.0, "building_material": "Concrete"})
    token = preview()["plan_token"]
    tapir, batches = gw.tapir, []

    def refuse_one_then_fail(port, name, params=None):
        if name != "CreateColumns":
            return tapir(port, name, params)
        batches.append(name)
        if len(batches) == 2:
            raise TimeoutError("No reply")
        reply = tapir(port, name, params)
        reply["elements"][0] = {"error": {"code": -1, "message": "refused"}}
        return reply

    monkeypatch.setattr(gw, "tapir", refuse_one_then_fail)
    with pytest.raises(ArchicadDataError) as caught:
        apply(plan_token_=token)
    text = str(caught.value)
    assert "Confirmed as written: 199 of 201 " in text
    assert "Answered with an error or without confirmation: 1." in text
    assert "Result unknown: batch 2, 1 item(s)" in text and "Not sent" not in text


READ_BACK = {"CreateGridElements": "GetGridElements",
             "SetPropertyValuesOfElements": "GetTypedPropertyValuesOfElements"}


def test_read_back_failure_reports_what_was_written(workflow, monkeypatch):
    gw, preview, apply, command = workflow
    token = preview(port=1)["plan_token"]
    tapir, written = gw.tapir, []

    def lose_read_back(port, name, params=None):
        if written and name in (READ_BACK.get(command, "GetDetailsOfElements"), "GetPropertyValuesOfElements"):
            raise TimeoutError("Read-back lost")
        reply = tapir(port, name, params)
        if name == command and not (params or {}).get("dryRun"):
            written.extend(x["elementId"]["guid"] for x in reply.get("elements") or params["elementPropertyValues"])
        return reply

    monkeypatch.setattr(gw, "tapir", lose_read_back)
    with pytest.raises(ArchicadDataError) as caught:
        apply(port=1, plan_token_=token)
    text = str(caught.value)
    assert written and f"Confirmed as written: {len(written)} of {len(written)} " in text
    assert all(guid in text for guid in written)
    assert "the read-back is incomplete" in text and "Check the model" in text
    assert "Result unknown" not in text and "Not sent" not in text


def test_failure_before_the_first_batch_reports_nothing_sent(monkeypatch):
    gw = _model()
    preview, apply = _functions(design, "facade_panels", gw, {
        "wall_guid": g(1), "panel_width_m": 1, "panel_height_m": 1})
    p = preview()
    monkeypatch.setattr(gw, "_t_ChangeWindow", lambda params: {"success": False})
    with pytest.raises(ArchicadDataError) as caught:
        apply(plan_token_=p["plan_token"])
    assert f"Confirmed as written: 0 of {p['panel_count']}. Not sent: {p['panel_count']}." in str(caught.value)


# ---- every setting that affects the result is bound ------------------------

COLUMN = {"x": 0, "y": 0, "width": 0.6, "depth": 0.8}
BEAM = {"start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}}
BOUND = {
    "create_columns": (dxf, "CreateColumns", {
        "story": "1F", "columns": [COLUMN], "height_m": 3.0, "dx_m": 0.0, "dy_m": 0.0, "favorite_name": "A",
        "building_material": "Concrete"}, {
        "story": "2F", "columns": [COLUMN | {"angle": 0.5}], "height_m": 4.0, "dx_m": 1.0, "dy_m": 1.0,
        "favorite_name": "B", "building_material": "Steel"}),
    "create_beams": (dxf, "CreateBeams", {
        "story": "1F", "beams": [BEAM], "level_m": 2.7, "width_m": 0.4, "height_m": 0.6, "dx_m": 0.0, "dy_m": 0.0,
        "favorite_name": "A", "building_material": "Concrete"}, {
        "story": "2F", "beams": [BEAM | {"id": "B1"}], "level_m": 3.0, "width_m": 0.5, "height_m": 0.7, "dx_m": 1.0,
        "dy_m": 1.0, "favorite_name": "B", "building_material": "Steel"}),
    "create_grids": (structure, "CreateGridElements", {
        "x_spacings_m": [6], "y_spacings_m": [8], "origin_x_m": 0.0, "origin_y_m": 0.0, "extension_m": 2.0,
        "x_labels": ["1", "2"], "y_labels": ["A", "B"], "story": "1F", "label_parameter": "P"}, {
        "x_spacings_m": [7], "y_spacings_m": [9], "origin_x_m": 1.0, "origin_y_m": 1.0, "extension_m": 3.0,
        "x_labels": ["1", "3"], "y_labels": ["A", "C"], "story": "2F", "label_parameter": "Q"}),
    "facade_panels": (design, "CreateMorphs", {
        "wall_guid": g(1), "panel_width_m": 1, "panel_height_m": 1, "gap_m": 0.0, "depths_m": [0.05],
        "side": "right", "face_offset_m": 0.2, "bottom_m": 0.0, "top_m": 3.0, "favorite_name": "A",
        "layer_index": 1}, {
        "wall_guid": g(2), "panel_width_m": 0.9, "panel_height_m": 0.9, "gap_m": 0.1, "depths_m": [0.1],
        "side": "left", "face_offset_m": 0.3, "bottom_m": 0.1, "top_m": 1.5, "favorite_name": "B",
        "layer_index": 2}),
    "wall_thickness_dimensions": (sheets, "CreateWallThicknessDimensions", {
        "story": "1F", "wall_guids": [g(1), g(2), g(3)], "position_ratio": 0.5, "favorite_name": "A"}, {
        "story": "2F", "wall_guids": [g(1)], "position_ratio": 0.4, "favorite_name": "B"}),
    "place_views": (sheets, "CreateDrawings", {
        "layout": "A-101", "views": ["1", "2", "3"], "columns": 2, "cell_width_m": 0.3, "cell_height_m": 0.2,
        "origin_x_m": 0.02, "origin_y_m": 0.02, "scale": 0.5, "rows": 2, "row_gap_m": 0.015, "column_gap_m": 0.01}, {
        "layout": "A-102", "views": ["2", "1", "3"], "columns": 3, "cell_width_m": 0.4, "cell_height_m": 0.3,
        "origin_x_m": 0.03, "origin_y_m": 0.03, "scale": 2.0, "rows": 3, "row_gap_m": 0.02, "column_gap_m": 0.03}),
    "green_material_write": (greenmaterial, "SetPropertyValuesOfElements", {
        "element_guids": [g(1)], "certified": True, "recycled_ratio": 0.3, "acoustic_nrc": 0.5,
        "slots": {"Mat1": {"Name": "A"}}, "as_of": "2099-12-21"}, {
        "element_guids": [g(1), g(2)], "certified": False, "recycled_ratio": 0.4, "acoustic_nrc": 0.6,
        "slots": {"Mat1": {"Name": "B"}}, "as_of": "2099-12-22"}),
}
# Settings the preview has to show by name, besides those that are visible in the plan itself.
SHOWN = {"create_columns": ("favorite_name", "height_m"), "create_beams": ("favorite_name",),
         "create_grids": ("label_parameter",), "facade_panels": ("favorite_name", "layer_index"),
         "wall_thickness_dimensions": ("favorite_name",), "place_views": ("scale",),
         "green_material_write": ("as_of",)}
# Not settings: the gateway, the token and the user's approval of expired licences. view_map only picks where the
# view labels are looked up; the views found are bound by GUID. approved_duplicates needs a duplicate in the model:
# tests/test_duplicates.py.
UNBOUND = {"gw", "port", "plan_token_", "allow_expired", "view_map", "approved_duplicates"}


@pytest.fixture
def bound_model():
    gw = _model(2)
    gw.add_story(1, "2F", 3.5)
    gw.add_element(g(3), "Wall", 1, dict(gw.elements[g(1)]["details"]))
    for n, name in enumerate(("RecycledRatio", "AcousticNRC", "Mat1_Name"), 9021):
        gw.add_property(g(n), "Green Material", f"GreenMaterial_{name}")
        for wall in (g(1), g(2)):
            gw.elements[wall]["props"][g(n)] = None
    other = gw.add_nav("LayoutBook", "LayoutItem", "Floor Plan", "A-102")
    gw.databases[other["navigatorItemId"]["guid"]] = g(9031)
    return gw


OPTIONAL = ("favorite_name", "layer_index", "scale", "label_parameter")
CHANGES = [(tool, name, value) for tool, case in BOUND.items() for name, value in case[3].items()]
CHANGES += [(tool, name, None) for tool, case in BOUND.items() for name in case[3] if name in OPTIONAL]


@pytest.mark.parametrize("tool, setting, value", CHANGES, ids=lambda x: x if isinstance(x, str) else "")
def test_changed_setting_is_refused_before_writing(bound_model, tool, setting, value, monkeypatch):
    """A setting sent with the apply, changed or not, is refused before Archicad is asked anything. The write that
    follows uses the settings of the preview: test_same_settings_are_shown_and_written."""
    module, command, args, _ = BOUND[tool]
    preview, apply = _functions(module, tool, bound_model, args)
    token = preview()["plan_token"]
    tapir, sent = bound_model.tapir, []
    monkeypatch.setattr(bound_model, "tapir", lambda port, name, params=None: (
        sent.append(name), tapir(port, name, params))[1])
    for sent_value in (value, args[setting]):
        with pytest.raises(ToolError, match=f"apply_{tool} does not take {setting}"):
            call_tool(bound_model, f"apply_{tool}", {"port": 1, "plan_token": token, setting: sent_value})
    assert not sent
    apply(plan_token_=token)
    assert command in sent


# ---- model changes after the preview -------------------------------------

def _raise_story(gw):
    gw.stories[0]["level"] = 0.5


def _replace_material(gw):
    gw.attributes["BuildingMaterial"][0]["attributeId"]["guid"] = g(9099)


def _reindex_story(gw):
    gw.stories[0]["index"], gw.stories[1]["index"] = 1, 0


def _move_wall(gw):
    gw.elements[g(1)]["details"]["begCoordinate"]["x"] = 1


def _replace_view(gw):
    views = [child["navigatorItem"] for child in gw.project_item("PublicViewMap")["children"]]
    next(view for view in views if view["uiId"] == "1")["navigatorItemId"] = {"guid": g(9098)}


def _lock_element(gw):
    gw.elements[g(1)]["editable"] = False


MODEL_CHANGES = [
    ("create_columns", _raise_story), ("create_columns", _replace_material),
    ("create_beams", _raise_story), ("create_beams", _replace_material),
    ("create_grids", _reindex_story),
    ("facade_panels", _move_wall), ("facade_panels", _raise_story),
    ("wall_thickness_dimensions", _move_wall),
    ("place_views", _replace_view),
    ("green_material_write", _lock_element),
]


@pytest.mark.parametrize("tool, change", MODEL_CHANGES,
                         ids=[f"{tool}-{change.__name__.strip('_')}" for tool, change in MODEL_CHANGES])
def test_changed_model_is_refused_before_writing(bound_model, tool, change, monkeypatch):
    module, command, args, _ = BOUND[tool]
    preview, apply = _functions(module, tool, bound_model, args)
    token = preview()["plan_token"]
    change(bound_model)
    tapir, sent = bound_model.tapir, []
    monkeypatch.setattr(bound_model, "tapir", lambda port, name, params=None: (
        sent.append(name), tapir(port, name, params))[1])
    for _ in range(2):
        with pytest.raises(ArchicadDataError, match=REFUSED):
            apply(plan_token_=token)
    assert sent and command not in sent and "ChangeWindow" not in sent


@pytest.mark.parametrize("tool", BOUND)
def test_same_settings_are_shown_and_written(bound_model, tool, monkeypatch):
    module, command, args, _ = BOUND[tool]
    preview, apply = _functions(module, tool, bound_model, args)
    p = preview()
    assert {name: p[name] for name in SHOWN[tool]} == {name: args[name] for name in SHOWN[tool]}
    tapir, sent = bound_model.tapir, []

    def record(port, name, params=None):
        if name == command:
            sent.append(params)
        return tapir(port, name, params)

    monkeypatch.setattr(bound_model, "tapir", record)
    apply(plan_token_=p["plan_token"])
    rows = next(value for value in sent[0].values() if isinstance(value, list))
    assert rows
    for setting, field in (("favorite_name", "favoriteName"), ("layer_index", "layerIndex"), ("scale", "scale")):
        if setting in args:
            assert all(row[field] == args[setting] for row in rows)


@pytest.mark.parametrize("tool", BOUND)
def test_every_apply_argument_is_previewed_and_bound(tool):
    """Apply takes the token only, besides the user's approval of expired licences. A new preview argument must get
    a case above."""
    module, _, args, changed = BOUND[tool]
    preview, apply = (set(signature(getattr(module, f"{kind}_{tool}_impl")).parameters)
                      for kind in ("preview", "apply"))
    consent = {"allow_expired", "approved_unparsed_validity"} if tool == "green_material_write" else set()
    assert apply == {"gw", "port", "plan_token_"} | consent
    assert preview - UNBOUND == set(args) == set(changed)


def test_scale_must_be_positive(bound_model):
    with pytest.raises(write_previews.PreviewInputError, match="scale"):
        sheets.preview_place_views_impl(bound_model, 1, "A-101", ["1"], scale=0)
