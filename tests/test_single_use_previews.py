from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Event

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import design, dxf, greenmaterial, sheets, structure, write_previews
from fake_archicad import FakeArchicad, g


@pytest.fixture(params=[
    (dxf, "create_columns", "CreateColumns", {
        "story": "1F", "columns": [{"x": 0, "y": 0, "width": 0.6, "depth": 0.8}],
        "height_m": 3.0, "building_material": "Concrete",
    }),
    (dxf, "create_beams", "CreateBeams", {
        "story": "1F", "beams": [{"start": {"x": 0, "y": 0}, "end": {"x": 6, "y": 0}}],
        "level_m": 2.7, "width_m": 0.4, "height_m": 0.6,
    }),
    (structure, "create_grids", "CreateGridElements", {"x_spacings_m": [6], "y_spacings_m": [8]}),
    (design, "facade_panels", "CreateMorphs", {"wall_guid": g(1), "panel_width_m": 1, "panel_height_m": 1}),
    (sheets, "wall_thickness_dimensions", "CreateWallThicknessDimensions", {"story": "1F"}),
    (sheets, "place_views", "CreateDrawings", {"layout": "A-101", "views": ["1"]}),
    (greenmaterial, "green_material_write", "SetPropertyValuesOfElements", {
        "element_guids": [g(1), g(2)], "certified": True, "as_of": "2026-12-21",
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
    apply = partial(getattr(module, f"apply_{tool}_impl"), gw, **args)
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
    _, preview, apply, command, intercept = tracked_workflow
    calls = intercept(lambda run, params: run(params))
    first = preview()["plan_token"]
    second = preview()["plan_token"]
    assert first != second
    assert apply(plan_token_=first)["success"]
    assert apply(plan_token_=second)["success"]
    assert calls == [command, command]


def test_invalid_arguments_preserve_preview(workflow):
    _, preview, apply, command = workflow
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
    with pytest.raises(write_previews.PreviewInputError):
        apply(port=1, plan_token_=token, **invalid[command])
    assert apply(port=1, plan_token_=token)["success"]
