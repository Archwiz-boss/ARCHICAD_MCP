import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import structure
from fake_archicad import FakeArchicad, g


def rect(x0, y0, x1, y1):
    return [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.5)
    # 2F slab: reference at top (offsetFromTop 0), 0.15 thick -> underside at 3.35
    m.add_element(g(1), "Slab", 1, {"thickness": 0.15, "level": 0.0, "offsetFromTop": 0.0,
                                    "polygonOutline": rect(0, 0, 10, 10), "holes": [{"polygonOutline": rect(8, 8, 9, 9)}]},
                  eid="S2F")
    m.elements[g(1)]["function"] = "load_bearing"
    beam = lambda x0, y0, x1, y1, level, anchor="TopCenter", h=0.6, **kw: {
        "begCoordinate": {"x": x0, "y": y0}, "endCoordinate": {"x": x1, "y": y1}, "level": level,
        "anchorPoint": anchor, "width": 0.3, "height": h, "offset": 0.0, "arcAngle": 0.0, "slantAngle": 0.0, "verticalCurveHeight": 0.0} | kw
    m.add_element(g(10), "Beam", 0, beam(0, 5, 10, 5, 3.20), eid="B1")                    # top 3.20 -> 3.35
    m.add_element(g(11), "Beam", 0, beam(5, 0, 5, 10, 2.75, anchor="BottomCenter"), eid="B2")  # top 3.35 already
    m.add_element(g(12), "Beam", 0, beam(2, 2, 4, 2, 3.05, anchor="Center"), eid="B3")    # top 3.35 already? 3.05+0.3
    m.add_element(g(13), "Beam", 0, beam(8.2, 8.5, 8.8, 8.5, 3.2), eid="B4")              # over the hole
    m.add_element(g(14), "Beam", 0, beam(20, 0, 25, 0, 3.2), eid="B5")                    # no slab
    m.add_element(g(15), "Beam", 0, beam(1, 1, 3, 1, 3.2, slantAngle=0.1), eid="B6")
    m.add_element(g(16), "Beam", 0, beam(1, 9, 3, 9, 3.0), eid="B7", editable=False)
    m.add_element(g(20), "Object", 0, {}, ifc="IfcBeam")
    m.add_element(g(21), "Beam", 0, beam(0, 0, 1, 0, 0), ifc="IfcBeam")
    m.add_element(g(22), "Object", 0, {}, ifc="IfcFurniture")
    return m


UNDERSIDE = {"alignment": "slab_bottom", "load_bearing_only": True}


def test_beam_alignment(model):
    p = structure.preview_beam_slab_alignment_impl(model, 1, "1F", **UNDERSIDE)
    assert [(r["beam"], r["new_level_m"]) for r in p["plan"]] == [("B1", 3.35)]
    assert p["unchanged"] == 2
    reasons = {s["beam"]: s["reason"] for s in p["skipped"]}
    assert reasons["B4"].startswith("no slab") and reasons["B5"].startswith("no slab")
    assert reasons["B6"].startswith("slanted") and reasons["B7"].startswith("not editable")
    out = structure.apply_beam_slab_alignment_impl(model, 1, p["plan_token"])
    assert out["success"] and model.elements[g(10)]["details"]["level"] == 3.35


def test_beam_alignment_silent_failure(model):
    model.silently_drop_writes = True
    p = structure.preview_beam_slab_alignment_impl(model, 1, "1F", **UNDERSIDE)
    out = structure.apply_beam_slab_alignment_impl(model, 1, p["plan_token"])
    assert not out["success"] and out["read_back_mismatch"]


def test_ifc_candidates(model):
    out = structure.find_ifc_structural_candidates_impl(model, 1)
    assert out["candidate_count"] == 1 and out["non_native_candidates"][0]["guid"] == g(20)
    pairs = {(r["element_type"], r["ifc_type"]): r["count"] for r in out["by_element_and_ifc_type"]}
    assert pairs == {("Object", "IfcBeam"): 1, ("Beam", "IfcBeam"): 1}


def test_grids(model):
    p = structure.preview_create_grids_impl(model, 1, [6, 6], [8], extension_m=1, story="1F", label_parameter="AC_MarkerText")
    assert [r["label"] for r in p["plan"]] == ["1", "2", "3", "A", "B"]
    assert p["plan"][2]["start"] == {"x": 12.0, "y": -1.0} and p["plan"][4]["end"] == {"x": 13.0, "y": 8.0}
    out = structure.apply_create_grids_impl(model, 1, p["plan_token"])
    assert out["success"] and len(out["created"]) == 5
    assert structure.get_grids_impl(model, 1)["count"] == 5
    # Apply takes the token only, so other settings cannot be sent with it; a used token is refused.
    with pytest.raises(ArchicadDataError, match="plan_token"):
        structure.apply_create_grids_impl(model, 1, p["plan_token"])
    assert structure.get_grids_impl(model, 1)["count"] == 5
    with pytest.raises(ArchicadDataError):
        structure.preview_create_grids_impl(model, 1, [6], [8], story="1F", x_labels=["1"])


@pytest.mark.parametrize("index, label", [
    (0, "A"), (7, "H"), (8, "J"), (12, "N"), (13, "P"), (23, "Z"), (24, "AA"), (25, "AB"), (31, "AH"), (32, "AJ"),
    (47, "AZ"), (48, "BA"), (599, "ZZ"), (600, "AAA"),
])
def test_default_grid_letters_skip_i_and_o(index, label):
    assert structure.grid_letter(index) == label


def test_grid_preview_shows_default_letters_and_keeps_given_labels(model):
    p = structure.preview_create_grids_impl(model, 1, [6], [3] * 25, story="1F", label_parameter="AC_MarkerText")
    letters = [r["label"] for r in p["plan"][2:]]
    assert letters == list("ABCDEFGHJKLMNPQRSTUVWXYZ") + ["AA", "AB"]
    out = structure.apply_create_grids_impl(model, 1, p["plan_token"])
    assert out["success"] and [r["label"] for r in out["created"]][2:] == letters
    given = structure.preview_create_grids_impl(model, 1, [6], [8], story="1F", origin_x_m=100, x_labels=["X1", "X2"],
                                                  y_labels=["I", "O"])
    assert [r["label"] for r in given["plan"]] == ["X1", "X2", "I", "O"]
