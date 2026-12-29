"""Fixture data and independent expected values for the first Archicad 28 run."""

from __future__ import annotations

from dataclasses import dataclass, field

STORY = "MCP-LIVE-01"
ZONE = "MCP-LIVE-ZONE"


@dataclass(frozen=True)
class Scenario:
    tool: str
    preconditions: str
    inputs: dict
    oracle: str
    expected: dict
    tolerance: float = 0.0
    # Project the named rows out of lists that also include template defaults.
    rows: dict[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)
    adapter: str = ""
    preview: str = ""
    target: tuple[str, str, str] = ()  # element type, Element ID, Tapir field

    @property
    def tools(self) -> list[str]:
        return [self.preview, self.tool] if self.preview else [self.tool]


SCENARIOS = (
    Scenario("get_model_summary", "模型僅有兩道牆、一個 Zone（可有其他類型的元件）。", {},
             "依測試模型逐類點算牆與 Zone。", {"by_type": [{"elementType": "Wall", "count": 2},
                                                           {"elementType": "Zone", "count": 1}]},
             rows={"by_type": ("elementType", ("Wall", "Zone"))}),
    Scenario("check_zone_area_definitions", "模型僅有一個 Zone；建立兩個面積型自訂屬性供 Zone 使用，填 24.0 與 23.5 m²。",
             {"area_property_a": "MCP-LIVE/Area A", "area_property_b": "MCP-LIVE/Area B", "tolerance_m2": 0.01},
             "依測試模型填值手算差 0.5 m²，超過 0.01 m²。",
             {"zones": 1, "consistent": 0, "inconsistent": [{"a_m2": 24.0, "b_m2": 23.5, "diff_m2": 0.5}],
              "unreadable": []}, 0.0001),
    Scenario("check_parking_spaces", "測試樓層有一個名稱含 MCP-LIVE-PARKING 的非無障礙物件，尺寸 5.5 × 2.4 m。",
             {"story": STORY, "libpart_keywords": ["MCP-LIVE-PARKING"], "min_width_m": 2.5, "min_length_m": 5.5},
             "手算短邊是寬度，2.4 m 小於 2.5 m。",
             {"total": 1, "groups": {"standard": 1}, "spaces": [{"width_m": 2.4, "length_m": 5.5}],
              "below_minimum": [{"width_m": 2.4, "length_m": 5.5}], "size_unknown": [], "unreadable": 0}, 0.001),
    Scenario("find_tall_walls", "測試樓層有兩道直牆，MCP-LIVE-W1 高 7 m、參考線長 6 m；MCP-LIVE-W2 高 3 m。",
             {"story": STORY, "min_height_m": 6.0, "wall_keywords": ["MCP-LIVE-W"]},
             "依牆高門檻篩選，只有第一道牆達 6 m，參考線端點差 6 m。",
             {"walls": [{"id": "MCP-LIVE-W1", "height_m": 7.0, "length_m": 6.0}], "unreadable": 0}, 0.001),
    Scenario("list_building_materials", "建立唯一材料 MCP-LIVE-MATERIAL，ID 為 LIVE-MAT，交接優先序 321。",
             {"keyword": "MCP-LIVE-MATERIAL"}, "由材料設定中事先填入的名稱、ID、優先序核對。",
             {"building_materials": [{"name": "MCP-LIVE-MATERIAL", "id": "LIVE-MAT", "priority": 321}],
              "count": 1, "unreadable": 0}),
    Scenario("get_unused_attributes", "建立圖層 MCP-LIVE-UNUSED，無任何元件與其他設定參照，也不用作預設圖層。",
             {"types": ["layer"]}, "逐項確認專用圖層沒有參照，只核對此圖層是否列在未使用清單。",
             {"attribute_types": [{"type": "layer", "unused": [{"name": "MCP-LIVE-UNUSED"}]}]},
             rows={"attribute_types.0.unused": ("name", ("MCP-LIVE-UNUSED",))}),
    Scenario("get_mep_preference_tables", "啟用 MEP，建立 Piping 表 MCP-LIVE-PIPE，恰有 25 mm、50 mm 兩筆有效直徑。",
             {"domain": "Piping"}, "依手動設定的兩筆直徑與有效狀態核對。",
             {"domain": "Piping", "tables": [{"name": "MCP-LIVE-PIPE", "row_count": 2, "diameters_mm": [25.0, 50.0],
                                              "duplicate_diameters_mm": [], "invalid_rows": []}]}, 0.001,
             rows={"tables": ("name", ("MCP-LIVE-PIPE",))}),
    Scenario("get_attribute_folders", "在 Layer 根目錄建 MCP-LIVE-FOLDER，直接放入 MCP-LIVE-LAYER，子資料夾 MCP-LIVE-EMPTY 留空。",
             {"attribute_type": "Layer", "include_names": True}, "依人工建立的資料夾層級與圖層數點算。",
             {"truncated": False, "folders": [{"path": "MCP-LIVE-FOLDER", "depth": 1, "attributes": 1,
                                                "names": ["MCP-LIVE-LAYER"], "attributes_with_subfolders": 1},
                                               {"path": "MCP-LIVE-FOLDER/MCP-LIVE-EMPTY", "depth": 2,
                                                "attributes": 0, "names": [], "attributes_with_subfolders": 0}]},
             rows={"folders": ("path", ("MCP-LIVE-FOLDER", "MCP-LIVE-FOLDER/MCP-LIVE-EMPTY"))}),
    Scenario("get_classification_tree", "建分類系統 MCP-LIVE-CLASS，A 下有 B，兩項的名稱分別為 Parent、Child。",
             {"system": "MCP-LIVE-CLASS"}, "依人工建立的一條父子路徑與項目數核對。",
             {"item_count": 2, "matching": 2, "truncated": False, "duplicate_ids": [],
              "items": [{"id": "A", "name": "Parent", "path": "A", "depth": 1, "children": 1},
                        {"id": "B", "name": "Child", "path": "A > B", "depth": 2, "children": 0}]}),
    Scenario("get_profile_preview", "建立唯一的複雜斷面 MCP-LIVE-PROFILE，官方 API 可為它輸出預覽圖。",
             {"profile": "MCP-LIVE-PROFILE", "width": 256, "height": 256},
             "直接呼叫 API.GetProfileAttributePreview 取得基準圖，比對圖片格式與位元組。",
             {"profile": "MCP-LIVE-PROFILE", "width_px": 256, "height_px": 256, "matches_official_image": True},
             adapter="profile"),
    Scenario("get_layout_book", "圖紙子集 MCP-LIVE-SHEETS 內有一張名稱 MCP-LIVE-LAYOUT 的圖紙，手動編號 LIVE-01。",
             {}, "依人工建立的子集名稱、圖紙名稱與自訂編號核對。",
             {"layouts": [{"uiId": "LIVE-01", "name": "MCP-LIVE-LAYOUT", "subset": "MCP-LIVE-SHEETS"}]},
             rows={"layouts": ("name", ("MCP-LIVE-LAYOUT",))}),
    Scenario("list_views", "在視圖地圖根目錄存一個測試樓層平面視圖，資料夾為 MCP-LIVE-VIEWS、名稱 MCP-LIVE-PLAN、ID 為 LIVE。",
             {"map": "view", "keyword": "MCP-LIVE-PLAN"}, "依人工設定的視圖 ID、名稱與階層核對。",
             {"count": 1, "views": [{"label": "LIVE MCP-LIVE-PLAN", "type": "StoryItem", "folder": "MCP-LIVE-VIEWS"}],
              "truncated": False}),
    Scenario("get_grids", "模型僅有一條直線軸線，放在測試樓層（index 0），從 (0, 10) 到 (6, 10) m，無端部延伸。",
             {}, "兩端座標差為 (6, 0) m，方向 0°、長度 6 m。",
             {"count": 1, "grid_elements": [{"story_index": 0, "start": {"x": 0.0, "y": 10.0},
                                               "end": {"x": 6.0, "y": 10.0}, "angle_deg": 0.0, "length_m": 6.0}]},
             0.001),
    Scenario("find_ifc_structural_candidates", "模型僅有一個 Morph，其 IFC 類別在目前專案中設為 IfcBeam。",
             {"ifc_types": ["IfcBeam"], "element_types": ["Morph"]},
             "依事先設定的 IFC 類別核對。該元件原生類型為 Morph。",
             {"by_element_and_ifc_type": [{"element_type": "Morph", "ifc_type": "IfcBeam", "count": 1}],
              "non_native_candidates": [{"element_type": "Morph", "ifc_type": "IfcBeam"}],
              "candidate_count": 1, "unreadable": 0}),
    Scenario("get_library_part_usage", "在模型放兩次名為 MCP-LIVE-DETECTOR 的物件，兩個都在本專案。",
             {"keyword": "MCP-LIVE-DETECTOR", "include_unused": False}, "從測試模型的兩個放置位置點算。",
             {"placed_libpart_count": 1, "placed": [{"libpart": "MCP-LIVE-DETECTOR", "count": 2,
                                                       "by_type": {"Object": 2}, "in_hotlinks": 0}], "unreadable": 0}),
    Scenario("get_zone_contents", "測試樓層只有 Zone 101，第一道牆是其邊界，第二道牆在外側。",
             {"story": STORY, "element_types": ["Wall"]}, "直接用官方 API.GetElementsRelatedToZones 讀取關聯牆並逐區計數。",
             {"zone_count": 1, "zones": [{"number": "101", "counts": {"Wall": 1}}],
              "distinct_elements": {"Wall": 1}, "elements_in_more_than_one_zone": 0,
              "failed_zones": [], "unreadable_zones": 0}, adapter="zone_contents"),
    Scenario("check_detectors_by_zone", "Zone 101 為 (0, 0) 到 (6, 4) m 矩形。D1 在 (0.3, 2)、D2 在區域外；出風口在 (1.3, 2)。",
             {"story": STORY, "coverage_area_m2": 10.0, "detector_keywords": ["MCP-LIVE-DETECTOR"],
              "outlet_keywords": ["MCP-LIVE-OUTLET"], "min_wall_distance_m": 0.6, "min_outlet_distance_m": 1.5},
             "手算 6 × 4 = 24 m²，24 ÷ 10 無條件進位為 3，區內實放 1 個，短缺 2；D1 到邊界 0.3 m，到出風口 1 m。",
             {"detectors_found": 2, "outlets_found": 1, "detectors_outside_zones": ["D2"], "unreadable": 0,
              "zones": [{"zone": "101 MCP-LIVE-ZONE", "area_m2": 24.0, "detectors": 1, "required_by_area": 3, "short_by": 2,
                         "flags": [{"detector": "D1", "wall_distance_m": 0.3, "nearest_outlet_m": 1.0,
                                    "flag": "closer than 0.6 m to the zone boundary"},
                                   {"detector": "D1", "wall_distance_m": 0.3, "nearest_outlet_m": 1.0,
                                    "flag": "closer than 1.5 m to an air outlet"}]}]}, 0.001),
    Scenario("apply_zone_heights", "已開預先另存的測試副本；Zone 101 有固定 3 m 高度、無樓層連結且可編輯。",
             {"story": STORY, "rules": [{"keywords": [ZONE], "height_m": 3.25}]},
             "預覽與原值依模型設定；套用後直接用 Tapir GetDetailsOfElements 讀回高度。",
             {"preview": {"old_height_m": 3.0, "new_height_m": 3.25}, "before": 3.0, "after": 3.25},
             0.000001, preview="preview_zone_heights", target=("Zone", "MCP-LIVE-ZONE-ID", "height")),
    Scenario("apply_text_edits", "已開預先另存的測試副本；指定樓層有一個可編輯的純文字 MCP-LIVE-TEXT-OLD。",
             {"story": STORY, "search": "MCP-LIVE-TEXT-OLD", "replace": "MCP-LIVE-TEXT-NEW", "case_sensitive": True},
             "依人工設定的文字預先寫下替換結果；套用後直接用 Tapir GetDetailsOfElements 讀回。",
             {"preview": {"old_text": "MCP-LIVE-TEXT-OLD", "new_text": "MCP-LIVE-TEXT-NEW"},
              "before": "MCP-LIVE-TEXT-OLD", "after": "MCP-LIVE-TEXT-NEW"},
             preview="preview_text_edits", target=("Text", "MCP-LIVE-TEXT-ID", "text")),
)
