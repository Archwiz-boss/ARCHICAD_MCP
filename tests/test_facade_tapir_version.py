"""Facade panels need Tapir 3.2.0: earlier versions turn a Morph the opposite way, according to their source code."""

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import design
from archicad_study_mcp.versions import MIN_TAPIR_VERSION, tapir_meets_minimum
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


ODD = ["3.2.0-beta", "3.2.0-rc.1", "3.2.0 beta", "3.1-20", "3.1 (3000)", "3,1,0", "AC28 3.2.0", "v3.2.0", "4", "3.2.", ".3.2",
       "3.2.0.1.5", " 3.2.0", "3.2.0\n", "\u0663.\u0662.\u0660"]


@pytest.mark.parametrize("version", ODD)
def test_only_plain_numbers_count_as_a_version(gw, version):
    token = preview(gw)["plan_token"]
    gw.tapir_version = version
    gw.sent.clear()
    for call in (lambda: preview(gw), lambda: apply(gw, token)):
        with pytest.raises(ArchicadDataError) as error:
            call()
        check_message(error, "could not be read as plain numbers")
    assert gw.sent == ["GetAddOnVersion"] * 2 and not gw.writes


@pytest.mark.parametrize("version", ["3.2", "3.2.0.1", "3.2.0.0"])
def test_two_to_four_numbers_are_accepted(gw, version):
    gw.tapir_version = version
    assert preview(gw)["plan_token"]


@pytest.mark.parametrize("version", ["3.1", "3.1.9.9", "0.0"])
def test_two_to_four_numbers_below_3_2_0_are_refused(gw, version):
    gw.tapir_version = version
    with pytest.raises(ArchicadDataError) as error:
        preview(gw)
    check_message(error, f"is {version}")


@pytest.mark.parametrize("version", ["3.2.0-beta", "3,1,0", "unknown"])
@pytest.mark.parametrize("build, command, size", OTHERS, ids=[t[0].__name__ for t in OTHERS])
def test_other_tools_take_odd_versions_as_before(build, command, size, version, monkeypatch):
    case = build(2)
    case[0].tapir_version = version
    assert run(case, command, monkeypatch)[0]["success"]


@pytest.mark.parametrize("version, meets", [
    ("3.0.0", True), ("3.0.0-beta", True), ("v3.0.0", True), ("3.1-20", True), ("3,1,0", True), ("4", True),
    ("2.9.9", False), ("2.9-rc", False), ("3", False), ("unknown", False), ("", None), (None, None)])
def test_project_minimum_reads_versions_as_before(version, meets):
    assert tapir_meets_minimum(version) is meets


@pytest.mark.parametrize("version", ODD + ["unknown"])
def test_refusal_shows_the_version_as_it_was_read(gw, version):
    gw.tapir_version = version
    with pytest.raises(ArchicadDataError) as error:
        preview(gw)
    assert f"it says {version!r}." in str(error.value)
