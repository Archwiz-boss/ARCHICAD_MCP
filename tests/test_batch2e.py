import math

import pytest

from archicad_study_mcp.archicad.common import ArchicadDataError
from archicad_study_mcp.tools import sheets
from fake_archicad import FakeArchicad, g


def wall(x0, y0, x1, y1, t=0.2, **kw):
    return {"geometryType": "Straight", "begCoordinate": {"x": x0, "y": y0}, "endCoordinate": {"x": x1, "y": y1},
            "arcAngle": 0.0, "begThickness": t, "height": 3.0, "bottomOffset": 0.0} | kw


@pytest.fixture
def model():
    m = FakeArchicad()
    m.add_story(0, "1F", 0.0)
    sub = m.add_nav("LayoutBook", "SubSetItem", "平面圖", "A")
    lay = m.add_nav("LayoutBook", "LayoutItem", "一層平面圖", "A-101", parent=sub)
    m.add_nav("LayoutBook", "LayoutItem", "二層平面圖", "A-101", parent=sub)
    m.add_nav("LayoutBook", "LayoutItem", "封面", "", parent=None)
    m.databases[lay["navigatorItemId"]["guid"]] = g(500)
    folder = m.add_nav("PublicViewMap", "FolderItem", "出圖")
    m.add_nav("PublicViewMap", "StoryItem", "1F 平面", "1", parent=folder)
    m.add_nav("PublicViewMap", "StoryItem", "2F 平面", "2", parent=folder)
    m.add_nav("PublicViewMap", "SectionItem", "A-A 剖面", "S1", parent=folder)
    m.add_nav("ProjectMap", "SectionItem", "WS-02", "WS-02")
    m.add_element(g(1), "Wall", 0, wall(0, 0, 10, 0), eid="W1")
    m.add_element(g(2), "Wall", 0, wall(0, 0, 0, 5), eid="W2")
    m.add_element(g(3), "Wall", 0, wall(5, 5, 9, 5, arcAngle=0.5), eid="W3")
    m.add_element(g(4), "Wall", 0, wall(0, 8, 4, 8), eid="W4", hotlink=g(99))
    m.add_element(g(5), "Wall", 0, wall(20, 0, 25, 0), eid="W5")  # no openings
    win = lambda owner, c, name="Window 1": {"libPart": {"name": name}, "ownerElementId": {"guid": owner},
                                              "width": 1.2, "height": 1.5, "sillHeight": 0.9, "centerOffset": c}
    m.add_element(g(10), "Window", 0, win(g(1), 2.0))
    m.add_element(g(11), "Window", 0, win(g(1), 7.0, "套管 圓"))
    m.add_element(g(12), "Window", 0, win(g(2), 1.0))
    m.add_element(g(13), "Window", 0, win(g(3), 1.0))
    m.add_element(g(14), "Window", 0, win(g(4), 1.0))
    return m


def test_layout_book_and_views(model):
    lb = sheets.get_layout_book_impl(model, 1)
    assert lb["layout_count"] == 3 and lb["duplicate_numbers"] == ["A-101"] and lb["unnumbered"] == ["封面"]
    assert lb["layouts"][0]["subset"] == "平面圖"
    v = sheets.list_views_impl(model, 1, keyword="平面")
    assert [x["label"] for x in v["views"]] == ["1 1F 平面", "2 2F 平面"]
    assert sheets.list_views_impl(model, 1, keyword="出圖")["count"] == 3


def test_paths_start_below_the_item_named_after_the_project(model):
    book = sheets.get_layout_book_impl(model, 1)
    assert [(s["name"], s["path"]) for s in book["subsets"]] == [("平面圖", "")]
    assert [row["subset"] for row in book["layouts"]] == ["平面圖", "平面圖", ""]
    assert [v["folder"] for v in sheets.list_views_impl(model, 1)["views"]] == ["出圖"] * 3
    (section,) = sheets.list_views_impl(model, 1, map="project")["views"]
    assert section["folder"] == ""


@pytest.mark.parametrize("which", ["view", "project"])
def test_the_project_name_as_keyword_selects_nothing_by_itself(model, which):
    model.project_location = "Fixtures/住宅案.pln"
    assert sheets.list_views_impl(model, 1, map=which, keyword="住宅案")["count"] == 0


def test_a_folder_of_the_user_with_the_project_name_is_kept(model):
    model.project_location = "Fixtures/出圖.pln"
    inner = model.add_nav("PublicViewMap", "FolderItem", "出圖",
                          parent=model.project_item("PublicViewMap")["children"][0]["navigatorItem"])
    model.add_nav("PublicViewMap", "StoryItem", "3F 平面", "3", parent=inner)
    views = sheets.list_views_impl(model, 1, keyword="出圖")["views"]
    assert [v["folder"] for v in views] == ["出圖", "出圖", "出圖", "出圖 / 出圖"]


def test_a_view_map_folder_beside_the_project_folder_drops_no_folder(model):
    """The View Map project folder has the type of any folder. With a second folder beside it, which one it is
    cannot be told from the types, so both stay in the paths."""
    project = model.project_item("PublicViewMap")
    beside = {"navigatorItemId": {"guid": g(600)}, "type": "FolderItem", "name": "外掛建立"}
    model.trees["PublicViewMap"]["children"].append({"navigatorItem": beside})
    model.add_nav("PublicViewMap", "StoryItem", "3F 平面", "3", parent=beside)
    folders = [v["folder"] for v in sheets.list_views_impl(model, 1)["views"]]
    assert folders == [f"{project['name']} / 出圖"] * 3 + ["外掛建立"]


def test_trees_without_the_project_item_keep_every_folder(model):
    for map_id in ("LayoutBook", "PublicViewMap", "ProjectMap"):
        model.trees[map_id]["children"] = model.project_item(map_id)["children"]
    model._t_GetNavigatorItemTree = lambda p: {"navigatorItemTree": model.trees[p["navigatorMapId"]]}
    other = {"navigatorItemId": {"guid": g(601)}, "type": "FolderItem", "name": "草圖"}
    model.trees["PublicViewMap"]["children"].append({"navigatorItem": other})
    book = sheets.get_layout_book_impl(model, 1)
    assert [row["subset"] for row in book["layouts"]] == ["平面圖", "平面圖", ""]
    assert [v["folder"] for v in sheets.list_views_impl(model, 1)["views"]] == ["出圖"] * 3
    assert sheets.list_views_impl(model, 1, map="project")["count"] == 1


def test_place_views_preview_apply(model):
    with pytest.raises(ArchicadDataError, match="ambiguous"):
        sheets.preview_place_views_impl(model, 1, "A-101", ["1"])
    args = (model, 1, "A-101 一層平面圖", ["1 1F 平面", "2F 平面", "S1"])
    p = sheets.preview_place_views_impl(*args, columns=2)
    assert p["grid"]["rows"] == 2 and not model.writes
    assert p["plan"][0]["position_m"] == {"x": 0.02, "y": 0.22}
    assert p["plan"][2]["position_m"] == {"x": 0.02, "y": 0.02}
    out = sheets.apply_place_views_impl(*args[:2], p["plan_token"])
    assert out["success"] and len(out["created"]) == 3 and out["overlaps"] == []
    data = model.writes[0]["CreateDrawings"]["drawingsData"]
    assert {d["layoutDatabaseId"]["guid"] for d in data} == {g(500)}
    p2 = sheets.preview_place_views_impl(*args, columns=2, cell_width_m=0.1, origin_x_m=1.0)
    out2 = sheets.apply_place_views_impl(*args[:2], p2["plan_token"])
    assert out2["overlaps"]  # fake boxes are 0.25 wide
    # Apply takes the token only, so other settings cannot be sent with it; a used token is refused.
    placed = len(model.writes)
    with pytest.raises(ArchicadDataError, match="plan_token"):
        sheets.apply_place_views_impl(*args[:2], p["plan_token"])
    assert len(model.writes) == placed


def test_wall_sections_parallel(model):
    p = sheets.preview_wall_sections_impl(model, 1, "1F")
    assert [s["wall"] for s in p["plan"]] == ["W2", "W1"]  # midpoints (0, 2.5) and (5, 0): left to right
    assert {s["reason"] for s in p["skipped"]} == {"hotlinked", "not a straight wall"}
    s1 = p["plan"][1]
    assert s1["start"] == {"x": -0.3, "y": -0.7} and s1["end"] == {"x": 10.3, "y": -0.7}
    assert math.isclose(s1["depth_m"], 1.2)
    assert p["name_conflicts"] == ["WS-02"]
    with pytest.raises(ArchicadDataError, match="already exist"):
        sheets.apply_wall_sections_impl(model, 1, p["plan_token"])
    p = sheets.preview_wall_sections_impl(model, 1, "1F", name_prefix="S-")
    out = sheets.apply_wall_sections_impl(model, 1, p["plan_token"])
    assert out["success"] and [c["name"] for c in out["created"]] == ["S-01", "S-02"]


def test_wall_sections_perpendicular_and_keywords(model):
    p = sheets.preview_wall_sections_impl(model, 1, "1F", mode="perpendicular", opening_keywords=["套管"])
    assert len(p["plan"]) == 1
    s = p["plan"][0]
    assert s["start"] == {"x": 7.0, "y": -0.5} and s["end"] == {"x": 7.0, "y": 0.5}
    p = sheets.preview_wall_sections_impl(model, 1, "1F", mode="perpendicular", name_prefix="P-")
    assert [x["name"] for x in p["plan"]] == ["P-01", "P-02", "P-03"]


def test_wall_sections_detects_silent_failure(model):
    model.silently_drop_writes = True
    p = sheets.preview_wall_sections_impl(model, 1, "1F", name_prefix="S-")
    out = sheets.apply_wall_sections_impl(model, 1, p["plan_token"])
    assert not out["success"] and out["read_back_missing"] == ["S-01", "S-02"]


def test_wall_thickness_dimensions(model):
    p = sheets.preview_wall_thickness_dimensions_impl(model, 1, "1F")
    assert [r["wall"] for r in p["plan"]] == ["W1", "W2", "W5"]
    assert p["plan"][0]["reference_point"] == {"x": 5.0, "y": 0.0}
    assert p["plan"][0]["direction"] == {"x": -0.0, "y": 1.0}
    p = sheets.preview_wall_thickness_dimensions_impl(model, 1, "1F", favorite_name="牆厚")
    out = sheets.apply_wall_thickness_dimensions_impl(model, 1, p["plan_token"])
    assert out["success"] and len(out["created"]) == 3
    assert model.writes[-1]["CreateWallThicknessDimensions"]["dimensionsData"][0]["favoriteName"] == "牆厚"
    with pytest.raises(ArchicadDataError):
        sheets.preview_wall_thickness_dimensions_impl(model, 1, "1F", position_ratio=2)
