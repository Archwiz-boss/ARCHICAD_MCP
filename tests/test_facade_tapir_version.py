"""Facade panels need Tapir 3.2.0: earlier versions turn a Morph the opposite way, according to their source code."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import design
from archicad_study_mcp.versions import MIN_TAPIR_VERSION
from fake_archicad import g
from test_undo_notes import TOOLS, panels, run

ARGS = {"panel_width_m": 1, "panel_height_m": 3}
UNREADABLE = [None, "", "unknown"]


@pytest.fixture
def gw(monkeypatch):
    """Records every Tapir command that was sent."""
    model = panels(3)[0]
    model.sent, tapir = [], model.tapir

    def dispatch(port, command, params=None):
        model.sent.append(command)
        return tapir(port, command, params)

    monkeypatch.setattr(model, "tapir", dispatch)
    return model


def preview(gw):
    return design.preview_facade_panels_impl(gw, 1, g(1), **ARGS)


def apply(gw, token):
    return design.apply_facade_panels_impl(gw, 1, g(1), **ARGS, plan_token_=token)


def check_message(error, version):
    text = str(error.value)
    for part in ("Tapir 3.2.0 or later", "opposite", "some directions", "source code", "not tested live", version):
        assert part in text, part


@pytest.mark.parametrize("version", ["3.1.0", "3.0.0", "2.9.9"])
def test_preview_is_refused_below_3_2_0(gw, version):
    gw.tapir_version = version
    with pytest.raises(ArchicadDataError) as error:
        preview(gw)
    check_message(error, f"is {version}")
    assert gw.sent == ["GetAddOnVersion"]


@pytest.mark.parametrize("version", ["3.1.0", "3.0.0"])
def test_apply_is_refused_below_3_2_0(gw, version):
    token = preview(gw)["plan_token"]
    gw.tapir_version = version
    gw.sent.clear()
    with pytest.raises(ArchicadDataError) as error:
        apply(gw, token)
    check_message(error, f"is {version}")
    assert gw.sent == ["GetAddOnVersion"] and not gw.writes


@pytest.mark.parametrize("version", ["3.2.0", "3.2", "3.2.1", "3.10.0", "4.0.0"])
def test_3_2_0_and_later_are_accepted(gw, version):
    gw.tapir_version = version
    assert apply(gw, preview(gw)["plan_token"])["success"]


@pytest.mark.parametrize("version", UNREADABLE)
def test_unreadable_version_is_refused(gw, version):
    token = preview(gw)["plan_token"]
    gw.tapir_version = version
    for call in (lambda: preview(gw), lambda: apply(gw, token)):
        with pytest.raises(ArchicadDataError) as error:
            call()
        check_message(error, "could not be read")
    assert not gw.writes


def test_failed_version_read_is_refused(gw):
    gw.failing.add("GetAddOnVersion")
    with pytest.raises(ArchicadDataError) as error:
        preview(gw)
    check_message(error, "could not be read")


OTHERS = [t for t in TOOLS if t[0] is not panels]


@pytest.mark.parametrize("version", ["3.0.0", None])
@pytest.mark.parametrize("build, command, size", OTHERS, ids=[t[0].__name__ for t in OTHERS])
def test_other_tools_do_not_check_for_3_2_0(build, command, size, version, monkeypatch):
    case = build(2)
    case[0].tapir_version = version
    assert run(case, command, monkeypatch)[0]["success"]


def test_project_minimum_is_unchanged():
    assert MIN_TAPIR_VERSION == "3.0.0"
