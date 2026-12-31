import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import consistency, query, readiness, stories, visual, walls, zones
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
        zones.apply_zone_numbering_impl(model, 1, "bad")
    out = zones.apply_zone_numbering_impl(model, 1, pv["plan_token"])
    assert out["success"] and out["read_back_ok"] == 3
    assert model.elements[g(1)]["props"]["num"] == "B101"
    assert model.elements[g(4)]["props"]["num"] == "x4"  # locked zone untouched


def test_zone_numbering_detects_silent_write_failure(model):
    model.elements[g(5)]["props"]["num"] = "201"
    pv = zones.preview_zone_numbering_impl(model, 1, "1F", "101", y_tolerance_m=1.0)
    model.silently_drop_writes = True
    out = zones.apply_zone_numbering_impl(model, 1, pv["plan_token"])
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
    out = consistency.check_duplicate_marks_impl(model, 1, judgement="elements")
    assert [(d["mark"], d["count"], d["elements"]) for d in out["by_type"]["Door"]["duplicates"]] \
        == [("D1", 2, [g(20), g(21)])]
    assert out["by_type"]["Door"]["empty_mark"] == [g(22)]
    assert out["by_type"]["Window"]["duplicates"] == []


def test_duplicate_marks_default_to_different_types(model):
    _openings(model, [(20, "D1", "F1", 0.9, 2.1), (21, "D1", "F1", 0.9, 2.1),
                      (22, "D2", "F1", 0.9, 2.1), (23, "D2", "F1", 1.0, 2.1)])
    out = consistency.check_duplicate_marks_impl(model, 1, ["Door"])
    assert (out["judgement"], out["judgement_defaulted"]) == ("types", True)
    assert [d["mark"] for d in out["by_type"]["Door"]["duplicates"]] == ["D2"]
    assert consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement="types")["judgement_defaulted"] is False


def _openings(model, rows, etype="Door"):
    """rows: (GUID number, mark, library part, width, height)."""
    for n, mark, libpart, width, height in rows:
        model.add_element(g(n), etype, 0, {"libPart": {"name": libpart}, "width": width, "height": height},
                          props={EID: mark})


@pytest.mark.parametrize("raw", ["Ｄ１", "D 1", "d1", " d\u30001 ", "D1\t"])
def test_marks_are_compared_after_nfkc_without_spaces_in_upper_case(model, raw):
    _openings(model, [(20, "D1", "Door", 0.9, 2.1), (21, raw, "Door", 0.9, 2.1)])
    door = consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement="elements")["by_type"]["Door"]
    [dup] = door["duplicates"]
    assert dup["mark"] == "D1" and dup["original_marks"] == sorted({"D1", raw})
    assert [(i["guid"], i["original_mark"]) for i in dup["items"]] == [(g(20), "D1"), (g(21), raw)]


def test_duplicate_marks_two_readings(model):
    """The upstream example: D1 on two library parts, D2 twice on one type, D9 and D10 on two sizes, one blank."""
    _openings(model, [(20, "D1", "F1", 0.9, 2.1), (21, "Ｄ１", "F1", 0.9, 2.1), (22, "D1", "F2", 0.9, 2.1),
                      (23, "D2", "F1", 1.6, 2.1), (24, "D2", "F1", 1.6, 2.1), (25, "　", "F1", 1.6, 2.1),
                      (26, "D10", "F1", 0.8, 2.1), (27, "D10", "F1", 0.9, 2.1),
                      (28, "D9", "F1", 0.9, 2.0), (29, "D9", "F1", 0.9, 2.1)])
    out = consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement="types")
    door = out["by_type"]["Door"]
    assert out["judgement"] == "types"
    assert [(d["mark"], d["type_count"], d["count"]) for d in door["duplicates"]] \
        == [("D1", 2, 3), ("D10", 2, 2), ("D9", 2, 2)]
    assert door["type_undetermined"] == [] and door["empty_mark"] == [g(25)]
    assert door["duplicates"][0]["items"][2] == {"guid": g(22), "original_mark": "D1", "library_part": "F2",
                                                 "width_m": 0.9, "height_m": 2.1}
    door = consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement="elements")["by_type"]["Door"]
    assert [(d["mark"], d["count"]) for d in door["duplicates"]] == [("D1", 3), ("D10", 2), ("D2", 2), ("D9", 2)]
    assert "type_undetermined" not in door and "library_part" not in door["duplicates"][0]["items"][0]


def test_a_type_that_cannot_be_read_is_not_taken_for_another_type_or_the_same(model):
    _openings(model, [(20, "D1", "F1", 0.9, 2.1), (22, "D2", "F1", 0.9, 2.1), (23, "D2", "F2", 0.9, 2.1)])
    for n, mark in ((21, "D1"), (24, "D2")):
        model.add_element(g(n), "Door", 0, {}, props={EID: mark})  # no library part or size
    door = consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement="types")["by_type"]["Door"]
    assert [(d["mark"], d["type_count"]) for d in door["duplicates"]] == [("D2", 2)]
    [unknown] = door["type_undetermined"]
    assert unknown["mark"] == "D1" and unknown["items"][1] == {"guid": g(21), "original_mark": "D1",
                                                               "type_unreadable": True}


@pytest.mark.parametrize("judgement, types", [("type", None), ("types", ["Wall"]), (None, ["Wall"])])
def test_duplicate_marks_needs_a_reading_that_fits(model, judgement, types):
    with pytest.raises(ArchicadDataError, match="types"):
        consistency.check_duplicate_marks_impl(model, 1, types, judgement=judgement)

    for i, (a, b) in zip((1, 2, 3), (("49.95", "53.34"), ("10", "10.005"), ("x", "1"))):
        model.elements[g(i)]["props"].update({AREA_A: a, AREA_B: b})
    out = consistency.check_zone_area_definitions_impl(model, 1)
    assert [r["guid"] for r in out["inconsistent"]] == [g(1)]
    assert out["consistent"] == 1
    assert {r["guid"] for r in out["unreadable"]} == {g(3), g(4), g(5)}


# ---- checks before issuing drawings


def _drawing(model, n, database, link, source=None, path=None):
    details = {"linkType": link} if link else {}
    if source:
        details["sourceNavigatorItemId"] = {"guid": source["navigatorItemId"]["guid"]}
    if path:
        details["linkPath"] = path
    model.add_element(g(n), "Drawing", 0, details)
    model.elements[g(n)]["database"] = database


def _views_and_a_layout(model):
    lay = model.add_nav("LayoutBook", "LayoutItem", "平面圖", "A-1")
    model.databases[lay["navigatorItemId"]["guid"]] = g(500)
    return [model.add_nav("PublicViewMap", "StoryItem", name, str(i))
            for i, name in enumerate(("一層平面", "二層平面", "工作用平面"), 1)]


def test_issue_readiness_lists_zones_without_name_or_number(model):
    for i, (name, number) in enumerate((("客廳", "101"), ("", "102"), ("臥室", " "), (None, "104"), ("書房", "201")), 1):
        model.elements[g(i)]["details"]["name"] = name
        model.elements[g(i)]["props"]["num"] = number  # what the fake reports as numberStr
    zones = readiness.check_issue_readiness_impl(model, 1)["zones"]
    assert zones["count"] == 5 and zones["unreadable"] == [g(4)]
    assert [z["guid"] for z in zones["missing_name"]] == [g(2)]
    assert [z["guid"] for z in zones["missing_number"]] == [g(3)]


def test_issue_readiness_lists_views_on_no_layout_and_keeps_external_drawings_apart(model):
    first, second, third = _views_and_a_layout(model)
    _drawing(model, 600, g(500), "InternalView", first)
    _drawing(model, 601, g(500), "ExternalView", second, "Fixtures/folder/other.pln")
    _drawing(model, 602, g(500), "PDF", path="C:\\folder\\detail.pdf")
    views = readiness.check_issue_readiness_impl(model, 1, ["工作用"])["views"]
    assert views["on_layouts"] == 1 and views["not_determined"] == []
    assert [v["view"] for v in views["not_on_layouts"]] == ["2 二層平面"]
    assert [v["view"] for v in views["excluded"]] == ["3 工作用平面"]
    assert [(d["link_type"], d["file"]) for d in views["external_drawings"]] \
        == [("ExternalView", "other.pln"), ("PDF", "detail.pdf")]


@pytest.mark.parametrize("case", ["no link", "layout not opened"])
def test_issue_readiness_does_not_call_a_view_unplaced_when_a_source_is_unreadable(model, case):
    first, _, _ = _views_and_a_layout(model)
    _drawing(model, 600, g(500), "InternalView", first)
    if case == "no link":
        _drawing(model, 601, g(500), None)
    else:
        model.unopened = {g(500)}
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert views["not_on_layouts"] == []
    assert len(views["not_determined"]) == (2 if case == "no link" else 3)
    assert views["drawings_with_unknown_source"] if case == "no link" else views["unread_layouts"]


# ---- partly exterior walls and outdoor zones


def _straight_wall_room(model, zones):
    """A 10 m wall along y = 0 and zones given as (name, x0, x1, side), side +1 above the wall and -1 below."""
    model.add_element(g(50), "Wall", 0, {"geometryType": "Straight", "arcAngle": 0.0, "begThickness": 0.2,
                                         "begCoordinate": {"x": 0, "y": 0}, "endCoordinate": {"x": 10, "y": 0}})
    for n, (name, x0, x1, side) in enumerate(zones, 60):
        low, high = sorted((0.0, side * 3.0))
        outline = [{"x": x, "y": y} for x, y in ((x0, low), (x1, low), (x1, high), (x0, high))]
        model.add_element(g(n), "Zone", 0, {"name": name, "polygonOutline": outline})
        model.relations[g(n)] = {"zoneRelations": {"wallParts": [
            {"elementId": {"guid": g(50)}, "begDistance": x0, "endDistance": x1}]}}


def test_a_long_wall_that_faces_outside_along_part_is_listed_apart(model):
    _straight_wall_room(model, [("客廳", 0, 10, 1), ("臥室", 0, 6, -1)])
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    [part] = out["partly_exterior_candidates"]
    assert (part["guid"], part["exterior_length_m"], part["exterior_ratio"]) == (g(50), 4.0, 0.4)
    assert g(50) not in out["interior_candidates"] + out["exterior_candidates"]


def test_the_gap_of_a_partition_does_not_make_a_wall_partly_exterior(model):
    _straight_wall_room(model, [("客廳", 0, 10, 1), ("臥室", 0, 4.9, -1), ("書房", 5.1, 10, -1)])
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert g(50) in out["interior_candidates"] and out["partly_exterior_candidates"] == []


def test_the_exterior_part_is_unknown_without_distances(model):
    _straight_wall_room(model, [("客廳", 0, 10, 1), ("臥室", 0, 10, -1)])
    for rel in model.relations.values():
        for wp in rel["zoneRelations"]["wallParts"]:
            del wp["begDistance"], wp["endDistance"]
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert out["exterior_part_not_determined"] == [{"guid": g(50), "exterior_part": "無法判斷"}]


@pytest.mark.parametrize("name", ["前陽台", "陽臺", "露台", "屋頂露臺"])
def test_a_balcony_zone_is_outdoors(model, name):
    _straight_wall_room(model, [("客廳", 0, 10, 1), (name, 0, 10, -1)])
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert out["exterior_candidates"] == [g(50)] and [z["guid"] for z in out["outdoor_zones"]] == [g(61)]
    out = walls.check_wall_orientation_impl(model, 1, "1F", outdoor_zone_keywords=[])
    assert out["interior_candidates"] == [g(50)] and out["outdoor_zones"] == []


def test_a_wall_of_a_balcony_alone_is_neither_interior_nor_without_zones(model):
    _straight_wall_room(model, [("陽台", 0, 10, -1)])
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert out["only_outdoor_zones"] == [g(50)]
    assert g(50) not in out["exterior_candidates"] + out["no_zone_boundary"]


@pytest.mark.parametrize("sources, not_placed, not_determined, warned", [
    (("elsewhere",), 0, 3, True),  # no source matches: the two kinds of GUID may differ
    (("first", "elsewhere"), 2, 0, True),
    ((), 3, 0, False),  # no drawing at all
])
def test_issue_readiness_when_drawing_sources_are_not_in_the_view_map(model, sources, not_placed, not_determined,
                                                                      warned):
    first, _, _ = _views_and_a_layout(model)
    known = {"first": first, "elsewhere": {"navigatorItemId": {"guid": g(700)}}}
    for n, source in enumerate(sources, 600):
        _drawing(model, n, g(500), "InternalView", known[source])
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert (len(views["not_on_layouts"]), len(views["not_determined"])) == (not_placed, not_determined)
    assert bool(views["warnings"]) is warned
    assert views["drawings_of_other_items"] == sources.count("elsewhere")


@pytest.mark.parametrize("child_count", [1, None])
@pytest.mark.parametrize("where", ["subset", "book"])
def test_issue_readiness_does_not_call_a_view_unplaced_when_a_layout_branch_is_not_read(model, where, child_count):
    first, _, _ = _views_and_a_layout(model)
    _drawing(model, 600, g(500), "InternalView", first)
    node = model.add_nav("LayoutBook", "SubSetItem", "立面圖") if where == "subset" else model.project_item("LayoutBook")
    node["childCount"] = len(node.get("children") or []) + child_count if child_count else None
    if child_count is None:  # Archicad could not count them, and none came
        node.pop("children", None)
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert views["not_on_layouts"] == [] and len(views["not_determined"]) >= 2
    [warning] = views["warnings"]
    assert (node["name"] or "layout book") in warning


@pytest.mark.parametrize("unread_subset", [False, True])
def test_issue_readiness_distinguishes_database_errors_from_unread_subsets(model, monkeypatch, unread_subset):
    _views_and_a_layout(model)
    if unread_subset:
        model.add_nav("LayoutBook", "SubSetItem", "Unread subset")["childCount"] = 1
    error = {"code": -1, "message": "navigator item has no database"}
    monkeypatch.setattr(model, "_t_GetDatabaseIdFromNavigatorItemId",
                        lambda p: {"databases": [{"error": error} for _ in p["navigatorItemIds"]]})

    views = readiness.check_issue_readiness_impl(model, 1)["views"]

    assert not views["not_on_layouts"] and len(views["not_determined"]) == 3
    assert sum(row["error"] == "-1: navigator item has no database" for row in views["unread_layouts"]) == 1
    assert len(views["warnings"]) == int(unread_subset)
    if unread_subset:
        assert "Unread subset" in views["warnings"][0]


def test_issue_readiness_judges_an_empty_subset_as_usual(model):
    _views_and_a_layout(model)
    model.add_nav("LayoutBook", "SubSetItem", "空子集")
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert len(views["not_on_layouts"]) == 3 and views["warnings"] == []


def test_issue_readiness_warns_when_a_view_map_folder_is_not_read(model):
    _views_and_a_layout(model)
    model.add_nav("PublicViewMap", "FolderItem", "剖面資料夾")["childCount"] = 2
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert len(views["not_on_layouts"]) == 3 and "剖面資料夾" in views["warnings"][0]


@pytest.mark.parametrize("answer", [{}, {"elements": [{}]}])
def test_issue_readiness_does_not_take_a_missing_drawing_list_for_none(model, answer):
    _views_and_a_layout(model)
    real = model._t_GetElementsByType
    model._t_GetElementsByType = lambda p: (answer | {"executionResultForDatabases": [{"success": True}]}
                                            if p["elementType"] == "Drawing" else real(p))
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert views["not_on_layouts"] == [] and views["unread_layouts"]


@pytest.mark.parametrize("missing", ["begDistance", "endDistance"])
@pytest.mark.parametrize("zone", [61, 62])
def test_a_missing_end_of_a_wall_part_is_not_taken_for_zero(model, missing, zone):
    _straight_wall_room(model, [("客廳", 0, 10, 1), ("臥室", 4, 10, -1)])
    part = model.relations[g(zone - 1 if zone == 61 else 61)]["zoneRelations"]["wallParts"][0]
    del part[missing]
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert [w["guid"] for w in out["exterior_part_not_determined"]] == [g(50)]
    assert out["partly_exterior_candidates"] == []


def test_wall_check_names_what_it_could_not_read(model):
    _straight_wall_room(model, [("客廳", 0, 10, 1), ("臥室", 0, 10, -1)])
    del model.elements[g(61)]["details"]["name"]
    model.relations[g(60)]["zoneRelations"]["wallParts"].append({"begDistance": 0, "endDistance": 1})
    out = walls.check_wall_orientation_impl(model, 1, "1F")
    assert g(61) in out["zones_name_unreadable"] and out["wall_parts_without_element"] == 1


@pytest.mark.parametrize("judgement", [""])
def test_an_empty_judgement_is_refused_like_any_other_value(model, judgement):
    with pytest.raises(ArchicadDataError, match='"types"'):
        consistency.check_duplicate_marks_impl(model, 1, ["Door"], judgement=judgement)


def test_a_mark_value_that_is_not_there_is_unreadable_not_empty(model):
    _openings(model, [(20, "D1", "F1", 0.9, 2.1)])
    real = model._t_GetPropertyValuesOfElements
    def no_value(p):
        out = real(p)
        for row in out["propertyValuesForElements"]:
            row["propertyValues"] = [{"propertyValue": {}} for _ in row["propertyValues"]]
        return out
    model._t_GetPropertyValuesOfElements = no_value
    door = consistency.check_duplicate_marks_impl(model, 1, ["Door"])["by_type"]["Door"]
    assert door["unreadable"] == [g(20)] and door["empty_mark"] == []


def test_issue_readiness_counts_a_view_placed_twice_once(model):
    first, _, _ = _views_and_a_layout(model)
    master = model.add_nav("LayoutBook", "MasterLayoutItem", "母圖")
    model.databases[master["navigatorItemId"]["guid"]] = g(501)
    _drawing(model, 600, g(500), "InternalView", first)
    _drawing(model, 601, g(501), "InternalView", first)
    views = readiness.check_issue_readiness_impl(model, 1)["views"]
    assert views["on_layouts"] == 1 and len(views["not_on_layouts"]) == 2
