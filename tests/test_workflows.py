import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import consistency, query, stories, visual, walls, zones
from fake_archicad import FakeArchicad, g

NUM = g(9001)
EID = g(9002)
AREA_A = g(9003)
AREA_B = g(9004)


def square(x, y, s=4.0):
    return [{"x": x, "y": y}, {"x": x + s, "y": y}, {"x": x + s, "y": y + s}, {"x": x, "y": y + s}]


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(-1, "B1F", -3.0)
    m.add_story(0, "1F", 0.0)
    m.add_story(1, "2F", 3.0)
    m.add_property(NUM, "區域", "區域號碼", builtin="Zone_ZoneNumber")
    m.add_property(EID, "ID和類別", "元素ID", builtin="General_ElementID")
    m.add_property(AREA_A, "區域", "計算面積", builtin="Zone_CalculatedArea")
    m.add_property(AREA_B, "區域", "被測量的面積", builtin="Zone_MeasuredArea")
    # 1F: four zones in a 2x2 grid, one on top row locked
    m.add_element(g(1), "Zone", 0, {"name": "Lobby", "polygonOutline": square(0, 10)}, {"num": "x1"})
    m.add_element(g(2), "Zone", 0, {"name": "Office", "polygonOutline": square(10, 10.5)}, {"num": "x2"})
    m.add_element(g(3), "Zone", 0, {"name": "WC", "polygonOutline": square(0, 0)}, {"num": "x3"})
    m.add_element(g(4), "Zone", 0, {"name": "Store", "polygonOutline": square(10, 0)}, {"num": "x4"}, editable=False)
    # 2F zone already using 102
    m.add_element(g(5), "Zone", 1, {"name": "Up", "polygonOutline": square(0, 0)}, {"num": "102"})
    return m


def test_list_properties_search(model):
    out = query.list_properties_impl(model, 1, search="號碼")
    assert out["total"] == 1 and out["properties"][0]["ref"] == "區域/區域號碼"


def test_find_elements_story_and_empty_selection(model):
    out = query.find_elements_impl(model, 1, "Zone", story_index=0)
    assert out["total"] == 4
    out = query.find_elements_impl(model, 1, "Zone", selection_only=True)
    assert out["total"] == 0 and "not widening" in out["note"]
    with pytest.raises(ArchicadDataError):
        query.find_elements_impl(model, 1, "Zone", filters=["Bogus"])


def test_element_table_keeps_errors(model):
    out = query.get_element_table_impl(model, 1, [g(1)], ["區域/區域號碼", "BuiltIn:General_ElementID"])
    row = out["rows"][0]
    assert row["區域/區域號碼"] == "x1"
    assert "error" in row["BuiltIn:General_ElementID"]


def test_get_stories_order(model):
    out = stories.get_stories_impl(model, 1)
    assert out["report_order"] == ["B1F", "1F", "2F"] and out["name_order_matches_story_index"]
    model.stories[0]["name"] = "5F"
    assert stories.get_stories_impl(model, 1)["name_order_matches_story_index"] is False


def test_resolve_story_alias(model):
    assert stories.resolve_story(model, 1, "1樓")["index"] == 0
    assert stories.resolve_story(model, 1, 1)["index"] == 1


def test_zone_numbering_preview(model):
    out = zones.preview_zone_numbering_impl(model, 1, "1F", "101", y_tolerance_m=1.0)
    names = [r["name"] for r in out["plan"]]
    assert names == ["Lobby", "Office", "WC"]  # top row L->R (0.5 m apart within tolerance), then bottom
    assert [r["new_number"] for r in out["plan"]] == ["101", "102", "103"]
    assert [s["reason"].split(" ")[0] for s in out["skipped"]] == ["not"]
    assert out["conflicts"] == [{"new_number": "102", "guid": g(2), "already_used_by": [g(5)]}]
    assert model.writes == []  # preview never writes


def test_zone_numbering_apply_requires_matching_token(model):
    model.elements[g(5)]["props"]["num"] = "201"
    pv = zones.preview_zone_numbering_impl(model, 1, "1F", "B101", y_tolerance_m=1.0)
    assert not pv["conflicts"] and not pv["dry_run_failures"]
    with pytest.raises(ArchicadDataError, match="plan_token"):
        zones.apply_zone_numbering_impl(model, 1, "1F", "B101", "bad", y_tolerance_m=1.0)
    out = zones.apply_zone_numbering_impl(model, 1, "1F", "B101", pv["plan_token"], y_tolerance_m=1.0)
    assert out["success"] and out["read_back_ok"] == 3
    assert model.elements[g(1)]["props"]["num"] == "B101"
    assert model.elements[g(4)]["props"]["num"] == "x4"  # locked zone untouched


def test_zone_numbering_detects_silent_write_failure(model):
    model.elements[g(5)]["props"]["num"] = "201"
    pv = zones.preview_zone_numbering_impl(model, 1, "1F", "101", y_tolerance_m=1.0)
    model.silently_drop_writes = True
    out = zones.apply_zone_numbering_impl(model, 1, "1F", "101", pv["plan_token"], y_tolerance_m=1.0)
    assert out["success"] is False and len(out["read_back_mismatch"]) == 3


def test_zone_numbering_refuses_when_dry_run_ignored(model):
    model.ignore_dry_run = True
    with pytest.raises(ArchicadDataError, match="dryRun"):
        zones.preview_zone_numbering_impl(model, 1, "1F", "101")


def test_zone_number_padding():
    assert zones.number_sequence("B098", 3) == ["B098", "B099", "B100"]
    with pytest.raises(ArchicadDataError):
        zones.number_sequence("ABC", 1)


def test_wall_orientation(model):
    for i in (11, 12, 13, 14):
        model.add_element(g(i), "Wall", 0)
    model.add_element(g(15), "Wall", 1)  # other story
    model.relations[g(1)] = {"zoneRelations": {"elementsGroupedByType": [], "beamParts": [], "curtainWallSegmentParts": [],
                                               "wallParts": [{"elementId": {"guid": g(11)}}, {"elementId": {"guid": g(12)}}]}}
    model.relations[g(2)] = {"zoneRelations": {"elementsGroupedByType": [], "beamParts": [], "curtainWallSegmentParts": [],
                                               "wallParts": [{"elementId": {"guid": g(12)}}, {"elementId": {"guid": g(15)}}]}}
    model.relations[g(3)] = {"zoneRelations": {"elementsGroupedByType": [], "beamParts": [], "curtainWallSegmentParts": [],
                                               "wallParts": []}}
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert out["interior_candidates"] == [g(12)]
    assert out["exterior_candidates"] == [g(11)]
    assert out["no_zone_boundary"] == [g(13), g(14)]
    assert out["zones_without_wallparts"] == [g(3)]
    assert [z["guid"] for z in out["zones_without_relations"]] == [g(4)]
    assert out["wall_refs_off_story"] == 1


def test_highlight_groups_and_clear(model):
    model.elements[g(1)]["props"][AREA_A] = "16.00"
    model.elements[g(2)]["props"][AREA_A] = "16.00"
    model.elements[g(3)]["props"][AREA_A] = ""
    out = visual.highlight_elements_by_value_impl(model, 1, [g(1), g(2), g(3), g(4)], AREA_A)
    vals = [(r["value"], r["count"]) for r in out["legend"]]
    assert vals == [("16.00", 2), ("(empty)", 1), ("(unreadable)", 1)]
    visual.clear_highlight_impl(model, 1)
    assert model.highlight_calls[-1]["elements"] == []


def test_highlight_overflow_merges_other(model):
    guids = []
    for i in range(12):
        model.add_element(g(100 + i), "Object", 0, props={AREA_A: str(i)})
        guids.append(g(100 + i))
    out = visual.highlight_elements_by_value_impl(model, 1, guids, AREA_A)
    assert len(out["legend"]) == 8 and out["legend"][-1]["value"].startswith("(other")


def test_duplicate_marks(model):
    model.add_element(g(20), "Door", 0, props={EID: "D1"})
    model.add_element(g(21), "Door", 0, props={EID: "D1"})
    model.add_element(g(22), "Door", 0, props={EID: ""})
    model.add_element(g(23), "Window", 0, props={EID: "D1"})
    out = consistency.check_duplicate_marks_impl(model, 1)
    assert out["by_type"]["Door"]["duplicates"] == [{"mark": "D1", "count": 2, "elements": [g(20), g(21)]}]
    assert out["by_type"]["Door"]["empty_mark"] == [g(22)]
    assert out["by_type"]["Window"]["duplicates"] == []


def test_zone_area_definitions(model):
    for i, (a, b) in zip((1, 2, 3), (("49.95", "53.34"), ("10", "10.005"), ("x", "1"))):
        model.elements[g(i)]["props"].update({AREA_A: a, AREA_B: b})
    out = consistency.check_zone_area_definitions_impl(model, 1)
    assert [r["guid"] for r in out["inconsistent"]] == [g(1)]
    assert out["consistent"] == 1
    assert {r["guid"] for r in out["unreadable"]} == {g(3), g(4), g(5)}
