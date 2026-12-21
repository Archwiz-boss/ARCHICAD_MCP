import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import edits
from fake_archicad import FakeArchicad, g

RULES = [{"keywords": ["樓梯", "梯間"], "height_m": 3.4}, {"keywords": ["廁所"], "height_m": 2.4}]


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    z = lambda name, num, h, top=0: {"name": name, "numberStr": num, "height": h, "relativeTopStory": top}
    m.add_element(g(1), "Zone", 0, z("樓梯", "S1", 3.0, top=1))
    m.add_element(g(2), "Zone", 0, z("男廁所", "101", 2.4))          # unchanged
    m.add_element(g(3), "Zone", 0, z("辦公室", "102", 2.8))
    m.add_element(g(4), "Zone", 0, z("女廁所", "103", 2.6), editable=False)
    m.add_element(g(5), "Zone", 0, z("梯間", "S2", 3.0), hotlink=g(99))
    m.add_element(g(10), "Text", 0, {"text": "1F 平面圖 1/100", "position": {"x": 1.0, "y": 2.0}})
    m.add_element(g(11), "Text", 0, {"text": "<PROJECTNAME> 平面圖", "rawText": "<PROJECTNAME> 平面圖",
                                     "position": {"x": 0.0, "y": 0.0}})
    m.add_element(g(12), "Text", 0, {"text": "專案 A 平面圖", "rawText": "<PROJECTNAME> 平面圖",
                                     "position": {"x": 0.0, "y": 0.0}})
    m.add_element(g(13), "Text", 0, {"text": "立面圖", "position": {"x": 0.0, "y": 0.0}})
    return m


def test_zone_height_preview_and_apply(model):
    p = edits.preview_zone_heights_impl(model, 1, "1F", RULES)
    assert [r["zone"] for r in p["plan"]] == ["S1 樓梯"]
    assert "linked" in p["plan"][0]["warning"]
    assert p["unchanged"] == 1
    assert {s["reason"].split(" ")[0] for s in p["skipped"]} == {"not", "hotlinked"}
    out = edits.apply_zone_heights_impl(model, 1, "1F", RULES, p["plan_token"])
    assert out["success"] and out["read_back_ok"] == 1
    assert model.elements[g(1)]["details"]["height"] == 3.4


def test_zone_height_default_and_token_guard(model):
    p = edits.preview_zone_heights_impl(model, 1, "1F", RULES, default_height_m=3.0)
    assert {r["zone"] for r in p["plan"]} == {"S1 樓梯", "102 辦公室"}
    model.elements[g(3)]["details"]["height"] = 2.9
    with pytest.raises(ArchicadDataError):
        edits.apply_zone_heights_impl(model, 1, "1F", RULES, p["plan_token"], default_height_m=3.0)
    with pytest.raises(ArchicadDataError):
        edits.preview_zone_heights_impl(model, 1, "1F", [{"keywords": [], "height_m": 3}])


def test_zone_height_detects_silent_failure(model):
    p = edits.preview_zone_heights_impl(model, 1, "1F", RULES)
    model.silently_drop_writes = True
    out = edits.apply_zone_heights_impl(model, 1, "1F", RULES, p["plan_token"])
    assert not out["success"] and out["read_back_mismatch"][0]["read_back"] == 3.0


def test_text_replace_skips_autotext_and_moves(model):
    p = edits.preview_text_edits_impl(model, 1, "平面圖", replace="平面配置圖", move_dx_m=0.5)
    assert [r["guid"] for r in p["plan"]] == [g(10), g(11)]
    assert p["plan"][0]["new_text"] == "1F 平面配置圖 1/100"
    assert p["plan"][0]["new_position"] == {"x": 1.5, "y": 2.0}
    assert [s["guid"] for s in p["skipped"]] == [g(12)]
    out = edits.apply_text_edits_impl(model, 1, "平面圖", p["plan_token"], replace="平面配置圖", move_dx_m=0.5)
    assert out["success"] and model.elements[g(10)]["details"]["text"] == "1F 平面配置圖 1/100"
    with pytest.raises(ArchicadDataError):
        edits.preview_text_edits_impl(model, 1, "平面圖")
