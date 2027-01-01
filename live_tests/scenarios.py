"""Read cases: fixture data and independent expected values for the Archicad 28 run. Write cases are in writes.py.

The counts cover the whole fixture model described in OPERATING.md, including the elements the write cases start from."""

from __future__ import annotations

from dataclasses import dataclass, field

STORY = "MCP-LIVE-01"
STORY_2 = "MCP-LIVE-02"
STORY_3 = "MCP-LIVE-03"
STORY_4 = "MCP-LIVE-04"
ZONE = "MCP-LIVE-ZONE"
EXIT_DOOR = "MCP-LIVE-EXIT"
EXT_DOOR = "MCP-LIVE-EXT"
NO_DOOR = "MCP-LIVE-NO-DOOR"
WALK_ZONE = "301 MCP-LIVE-WALK"
# Stand for values the runner reads from the model: GUIDs and library part names are not written in the cases or records.
EXT_GUID = "（MCP-LIVE-EXT 的 GUID）"
SW_DOOR_GUID = "（MCP-LIVE-SW 牆上那扇門的 GUID）"
EXT_LIBPART = "（MCP-LIVE-EXT 的圖庫元件名稱）"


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
    name: str = ""  # tells apart the cases of one tool

    @property
    def id(self) -> str:
        return f"{self.tool}:{self.name}" if self.name else self.tool

    @property
    def tools(self) -> list[str]:
        return [self.tool]


# MCP-LIVE-03: a west door at (-0.2, 1.5) and an east door at (10.2, 3.0), both with Zone 301 on one side only.
WALK_DOORS = {EXIT_DOOR: (-0.2, 1.5), EXT_DOOR: (10.2, 3.0)}
WALK_MODEL = (
    "MCP-LIVE-03 只有矩形 Zone 301 MCP-LIVE-WALK (0,0)–(10,4)。西牆 MCP-LIVE-WW 參考線 (-0.2,0)→(-0.2,4)、"
    "東牆 MCP-LIVE-WE 參考線 (10.2,0)→(10.2,4)，都厚 0.2、牆體在參考線與 Zone 之間。WW 上的門 MCP-LIVE-EXIT "
    "中心距牆起點 1.5 m，WE 上的門 MCP-LIVE-EXT 中心距牆起點 3.0 m，兩扇都寬 1 m、只有 Zone 301 一側。"
)

WINDOW_MODEL = (
    "MCP-LIVE-01 的牆 MCP-LIVE-W2 上有四扇窗、同一個內建窗圖庫元件、高 1.0："
    "Element ID MCP-LIVE-D1（寬 1.0）、mcp-live-d 1（小寫、d 與 1 之間一個空白，寬 1.2）、"
    "兩扇 MCP-LIVE-D2（寬都是 0.8）。整個模型另外只有 MCP-LIVE-03 的兩扇窗 MCP-LIVE-SF1、MCP-LIVE-SF2 和 MCP-LIVE-04 的窗 MCP-LIVE-BALWIN。"
)

SMOKE_MODEL = WALK_MODEL + (
    "Zone 301 固定高度 3、底部偏移 0、樓板（裝修層）厚度 0，兩道牆底部偏移 0，兩扇門窗台高度 0、高 2.1。"
    "WW 上另有窗 MCP-LIVE-SF1（自訂圖庫元件 MCP-LIVE-橫拉窗，中心距牆起點 3.0），WE 上另有窗 MCP-LIVE-SF2"
    "（自訂圖庫元件 MCP-LIVE-橫拉固定組合窗，中心距牆起點 1.0），兩扇都寬 1、高 1.2、窗台高度 1.0。"
)
SMOKE_INPUTS = {"story": STORY_3, "band_below_top_m": 1.5}
SMOKE_ROWS = {"zones": ("number", ("301",)),
              "zones.0.openings": ("id", (EXIT_DOOR, EXT_DOOR, "MCP-LIVE-SF1", "MCP-LIVE-SF2"))}


# MCP-LIVE-04: one room with a French window onto a balcony zone.
BALCONY_MODEL = (
    "MCP-LIVE-04 另有 Zone 401 MCP-LIVE-ROOM (40,0)–(46,4) 與 Zone 402 MCP-LIVE-陽台 (40,4.2)–(46,5.7)，"
    "頂部都是本層起 3.0。兩者之間的牆 MCP-LIVE-BALWALL 參考線 (40,4)→(46,4)、厚 0.2、牆體在北側；牆上的窗 "
    "MCP-LIVE-BALWIN（落地窗）寬 2、高 2.1、窗台高度 0。"
)


def smoke_opening(mark: str, band: float, factor: float | None = None, effective: float | None = None,
                  kind: str | None = None, basis: str | None = None) -> dict:
    return {"id": mark, "band_area_m2": band, "operation_type": kind, "factor": factor, "factor_basis": basis,
            "effective_area_m2": effective}


def door_at(door: str) -> dict:
    x, y = WALK_DOORS[door]
    return {"id": door, "x": x, "y": y, "zones": [WALK_ZONE]}


def walk_result(worst: float, over: float | None, farthest: tuple, exits: dict, blocked: str | None = None) -> dict:
    """What the walking cases compare. exits is {door: basis}; blocked is the door that is not designated."""
    return {
        "story": {"index": 2, "name": STORY_3}, "cell_m": 0.25, "grid_allowance_m": 0.354,
        "zones": [{"zone": WALK_ZONE, "max_walking_m": worst, "over_limit_by_m": over,
                   "farthest_point": {"x": farthest[0], "y": farthest[1]}}],
        "exits": [{"kind": "door", "id": door, "basis": [exits[door]], "auto_detected": False}
                  for door in WALK_DOORS if door in exits],
        "doors": [{"id": door, "exit": door in exits, "blocked": door == blocked} for door in WALK_DOORS],
        "stair_zones": [], "undesignated_exterior_doors": [door_at(blocked)] if blocked else [],
        "overlapping_zones": [], "unreadable": 0,
    }


# The two doors of MCP-LIVE-03 taken as two stairs, to check the repeated walking distance on the same model.
STAIR_W, STAIR_E = "MCP-LIVE-STAIR-W", "MCP-LIVE-STAIR-E"
REPEAT_INPUTS = {"story": STORY_3, "cell_m": 0.25, "limit_m": 10.0, "exit_doors": [EXIT_DOOR, EXT_DOOR],
                 "repeated_distance": True}


def repeat_result(row: dict, summary: dict) -> dict:
    """Both doors designated, so the walking distance is that of the case with two exits."""
    result = walk_result(6.14, None, (5.38, 0.12), {EXIT_DOOR: "exit_doors", EXT_DOOR: "exit_doors"})
    result["zones"][0]["repeated"] = row
    result["repeated_distance"] = summary
    return result


SCENARIOS = (
    Scenario("get_green_material_info",
             "牆 MCP-LIVE-FW 的 Mat1 證號為 MCP-LIVE-GBM，ValidUntil 填「民國109年1月1日」。"
             "其餘槽未填，查詢用的綠建材屬性已設置。",
             {"as_of": "2020-01-02"},
             "民國 109 年 1 月 1 日是 2020 年 1 月 1 日，早於判定日。",
             {"elements_checked": 1, "with_data": 1, "expired": ["MCP-LIVE-GBM"], "unparsed_validity": [],
              "certificates": [{"cert_no": "MCP-LIVE-GBM", "valid_until": "民國109年1月1日"}]},
             adapter="green_material_wall"),
    Scenario("read_dxf_columns", "不讀 Archicad，讀 live_tests/columns.dxf；要安裝 ezdxf（uv run --extra dxf）。",
             {"path": "columns.dxf", "layer": "MCP-LIVE-COL"},
             "單位 mm。五個圖形依序是：封閉矩形 400 × 500、把第一點重複畫在最後的矩形 600 × 800、沒有封閉的四點折線、"
             "封閉的梯形、半徑 250 的圓。只有兩個矩形與圓是柱。",
             {"count": 3, "columns": [
                 {"x": 0.2, "y": 0.25, "width": 0.4, "depth": 0.5, "round": False},
                 {"x": 2.3, "y": 0.4, "width": 0.6, "depth": 0.8, "round": False},
                 {"x": 8.0, "y": 0.0, "width": 0.5, "depth": 0.5, "round": True}],
              "skipped_entities": {"POLYLINE": 2},
              "skipped_polylines": [{"reason": "not closed", "count": 1, "at": [{"x": 4.0, "y": 0.0}]},
                                    {"reason": "corners are not right angles", "count": 1,
                                     "at": [{"x": 6.0, "y": 0.0}]}]},
             tolerance=0.000001, adapter="dxf"),
    Scenario("read_dxf_beams", "不讀 Archicad，讀 live_tests/beams.dxf；要安裝 ezdxf（uv run --extra dxf）。",
             {"path": "beams.dxf", "layer": "MCP-LIVE-BEAM", "double_line": True, "text_layer_x": "MCP-LIVE-MARK",
              "text_layer_y": "MCP-LIVE-MARK",
              "size_table": [{"mark": "B1", "width_m": 0.3, "height_m": 0.6},
                             {"mark": "G1", "width_m": 0.4, "height_m": 0.8}]},
             "單位 mm。X 向梁 B1 兩側線在 y = 0、300，Y 向梁 G1 在 x = 8000、8400，所以中心線是 y = 0.15、x = 8.2，"
             "寬 0.3、0.4。第三支梁的梁號是小寫 b1，不在表裡。另有三條等距平行線、一條單線與 600 × 800 的矩形，都不是梁。",
             {"count": 2, "beams": [
                 {"id": "B1", "start": {"x": 0.0, "y": 0.15}, "end": {"x": 6.0, "y": 0.15}, "width": 0.3, "height": 0.6},
                 {"id": "G1", "start": {"x": 8.2, "y": 1.0}, "end": {"x": 8.2, "y": 7.0}, "width": 0.4, "height": 0.8}],
              "not_built": [{"reason": "could pair with more than one line", "count": 3},
                            {"reason": "suspected column outline", "count": 1}, {"reason": "no partner", "count": 1},
                            {"reason": "mark not in the size table", "count": 1}]},
             tolerance=0.000001, adapter="dxf"),
    Scenario("get_version_support", "不讀模型；預期值照 docs/version-support.md 的版本表。", {},
             "版本表寫明支援 25–29、最低 Tapir 3.0.0，只有 28 為部分工具通過。",
             {"archicad_versions": [25, 26, 27, 28, 29], "min_tapir_version": "3.0.0",
              "verification": {"25": "offline", "26": "offline", "27": "offline", "28": "partial-windows",
                               "29": "offline"}},
             adapter="no_gateway"),
    Scenario("get_model_summary", "完整測試模型：8 道牆、7 個 Zone（其他類型的元件不核對）。", {},
             "牆：W1、W2、WW、WE、SW、DIM、FW、BALWALL 共 8；Zone：101、ZA、ZB、ZC、301、401、402 共 7。帷幕牆是另一種類型。",
             {"by_type": [{"elementType": "Wall", "count": 8}, {"elementType": "Zone", "count": 7}]},
             rows={"by_type": ("elementType", ("Wall", "Zone"))}),
    Scenario("check_wall_orientation", WALK_MODEL,
             {"story": STORY_3},
             "Zone 301 的西牆與東牆都只有一側有 Zone：沒有部分是外牆、沒有室外 Zone。部分是外牆與陽台要另外建模型，本案例沒有涵蓋。",
             {"partly_exterior_candidates": [], "exterior_part_not_determined": [], "outdoor_zones": [],
              "only_outdoor_zones": [], "no_zone_boundary": []}),
    Scenario("check_issue_readiness", "完整測試模型：7 個 Zone 都有名稱與編號；視圖與圖面的結果不核對。", {},
             "事先建立的 7 個 Zone 名稱與編號都有填。視圖有沒有上圖紙另需人工核對。",
             {"zones": {"count": 7, "missing_name": [], "missing_number": [], "unreadable": []}}),
    Scenario("check_zone_area_definitions",
             "建立兩個面積型自訂屬性 MCP-LIVE/Area A、Area B 供 Zone 使用，預設值都是 1.0 m²；"
             "只有 Zone 101 改填 24.0 與 23.5 m²。模型共 7 個 Zone。",
             {"area_property_a": "MCP-LIVE/Area A", "area_property_b": "MCP-LIVE/Area B", "tolerance_m2": 0.01},
             "其他 6 個 Zone 兩值相同；Zone 101 手算差 0.5 m²，超過 0.01 m²。",
             {"zones": 7, "consistent": 6, "inconsistent": [{"a_m2": 24.0, "b_m2": 23.5, "diff_m2": 0.5}],
              "unreadable": []}, 0.0001),
    Scenario("check_duplicate_marks", WINDOW_MODEL,
             {"element_types": ["Window"], "judgement": "types"},
             "正規化後 MCP-LIVE-D1 與 mcp-live-d 1 相同、開口寬不同，是兩種類型；兩扇 MCP-LIVE-D2 尺寸相同，不算重複。",
             {"judgement": "types",
              "by_type": {"Window": {"elements": 7, "duplicates": [
                  {"mark": "MCP-LIVE-D1", "original_marks": ["MCP-LIVE-D1", "mcp-live-d 1"], "count": 2,
                   "type_count": 2}], "type_undetermined": [], "empty_mark": [], "unreadable": []}}}),
    Scenario("check_duplicate_marks", WINDOW_MODEL,
             {"element_types": ["Window"], "judgement": "elements"},
             "每個元件一號的讀法：正規化後的兩組各有 2 扇。",
             {"judgement": "elements",
              "by_type": {"Window": {"elements": 7, "duplicates": [
                  {"mark": "MCP-LIVE-D1", "original_marks": ["MCP-LIVE-D1", "mcp-live-d 1"], "count": 2},
                  {"mark": "MCP-LIVE-D2", "original_marks": ["MCP-LIVE-D2"], "count": 2}],
                  "empty_mark": [], "unreadable": []}}}, name="elements"),
    Scenario("check_parking_spaces", "測試樓層有一個名稱含 MCP-LIVE-PARKING 的非無障礙物件，尺寸 5.5 × 2.4 m。",
             {"story": STORY, "libpart_keywords": ["MCP-LIVE-PARKING"], "min_width_m": 2.5, "min_length_m": 5.5},
             "手算短邊是寬度，2.4 m 小於 2.5 m。",
             {"total": 1, "groups": {"standard": 1}, "spaces": [{"width_m": 2.4, "length_m": 5.5}],
              "below_minimum": [{"width_m": 2.4, "length_m": 5.5}], "size_unknown": [], "unreadable": 0}, 0.001),
    Scenario("check_height_ratio", "MCP-LIVE-03 的矩形 Zone 301 (0,0)–(10,4) 當基地；另畫一塊 Element ID 為 "
             "MCP-LIVE-ROAD 的矩形填充 (-5,-6)–(15,0) 當南側 6 m 道路。建築部分用座標給。",
             {"site": {}, "roads": [{"name": "S", "legal_width": 6.0}],
              "parts": [{"name": "A", "points": [[2, 1], [8, 1], [8, 3], [2, 3]], "height_m": 18.0}],
              "volume_control": True, "method_15": "none", "roads_confirmed": True},
             "手算：臨路長 10、填充量到的寬 6；最近點 D = 1，3.6 × (6 + 1) = 25.2；陰影深 18 ÷ 3.6 − 1 = 4，"
             "As = 6 × 4 = 24，上限 10 × 6 ÷ 2 = 30。",
             {"status": "checked", "site_area": 40.0,
              "roads": [{"name": "S", "L": 10.0, "width": 6.0, "measured": {"least": {"width": 6.0}}}],
              "parts": [{"art164": {"allowed": 25.2, "D": 1.0}}],
              "art164": {"shadow": [{"As": 24.0, "limit": 30.0, "within_limit": True}]}}, 0.001,
             adapter="height_ratio"),
    Scenario("get_exterior_openings_by_zone", SMOKE_MODEL, SMOKE_INPUTS,
             "Zone 頂部 3.0，帶為 1.5–3.0。門 0–2.1 在帶內 0.6 m、寬 1；窗 1.0–2.2 在帶內 0.7 m、寬 1。"
             "帶內面積合計 0.6 + 0.6 + 0.7 + 0.7 = 2.6，除以 40 m²。沒開係數選項，沒有有效面積欄位。",
             {"zones": [{"number": "301", "zone_top_m": 3.0, "polygon_area_m2": 40.0, "band_area_m2": 2.6,
                         "band_ratio": 0.065, "openings": [
                             {"id": mark, "band_area_m2": band} for mark, band in
                             ((EXIT_DOOR, 0.6), (EXT_DOOR, 0.6), ("MCP-LIVE-SF1", 0.7), ("MCP-LIVE-SF2", 0.7))]}]},
             0.001, rows=SMOKE_ROWS),
    Scenario("get_exterior_openings_by_zone", SMOKE_MODEL,
             SMOKE_INPUTS | {"apply_operation_factors": True, "required_effective_ratio": 0.02},
             "兩扇門沒有指定、SF2 是組合窗，三樘未知。SF1 名稱「橫拉」係數 0.5，有效 0.35，只是已知部分；"
             "整區有效面積、比率與是否低於要求值都是 null。",
             {"zones": [{"number": "301", "band_area_m2": 2.6, "effective_area_m2": None,
                         "effective_area_is_complete": False, "effective_area_known_part_m2": 0.35,
                         "effective_ratio": None, "effective_below_required": None, "unknown_openings_count": 3,
                         "openings": [smoke_opening(EXIT_DOOR, 0.6), smoke_opening(EXT_DOOR, 0.6),
                                      smoke_opening("MCP-LIVE-SF1", 0.7, 0.5, 0.35, "sliding", "libpart_name"),
                                      smoke_opening("MCP-LIVE-SF2", 0.7, basis="libpart_name")]}]},
             0.001, rows=SMOKE_ROWS, name="factors"),
    Scenario("get_exterior_openings_by_zone", SMOKE_MODEL,
             SMOKE_INPUTS | {"apply_operation_factors": True, "required_effective_ratio": 0.02,
                             "opening_types": {EXIT_DOOR: "casement", EXT_DOOR: "sliding", "MCP-LIVE-SF2": "fixed"}},
             "用 Element ID 指定三樘：0.6 × 1 + 0.6 × 0.5 + 0.7 × 0.5 + 0.7 × 0 = 1.25，除以 40 m² = 0.03125，"
             "不低於 0.02。",
             {"zones": [{"number": "301", "effective_area_m2": 1.25, "effective_area_is_complete": True,
                         "effective_ratio": 0.03125, "effective_below_required": False, "unknown_openings_count": 0,
                         "openings": [smoke_opening(EXIT_DOOR, 0.6, 1.0, 0.6, "casement", "designated"),
                                      smoke_opening(EXT_DOOR, 0.6, 0.5, 0.3, "sliding", "designated"),
                                      smoke_opening("MCP-LIVE-SF1", 0.7, 0.5, 0.35, "sliding", "libpart_name"),
                                      smoke_opening("MCP-LIVE-SF2", 0.7, 0.0, 0.0, "fixed", "designated")]}]},
             0.00001, rows=SMOKE_ROWS, name="designated"),
    Scenario("get_exterior_openings_by_zone", BALCONY_MODEL,
             {"story": STORY_4, "required_ratio": 0.125, "deep_balcony_openings": ["MCP-LIVE-BALWIN"]},
             "落地窗通陽台，算 Zone 401 的外部開口：2 × 2.1 = 4.2，除以 24 m² = 0.175；指定為深陽台，"
             "4.2 × 0.7 = 2.94，除以 24 = 0.1225，低於 0.125。陽台 Zone 402 不列為房間。",
             {"zones": [{"number": "401", "opening_area_m2": 4.2, "ratio": 0.175, "daylight_area_m2": 2.94,
                         "daylight_ratio": 0.1225, "below_required": True,
                         "openings": [{"id": "MCP-LIVE-BALWIN", "adjoins_outdoor_zone": {"number": "402"}}]}],
              "outdoor_zones": [{"number": "402"}], "interior_openings_skipped": 0},
             0.001, rows={"zones": ("number", ("401",))}, name="balcony"),
    Scenario("get_zone_takeoff", SMOKE_MODEL + "Zone 301 的邊界牆是 WW、WE。",
             {"story": STORY_3, "clear_heights_m": {"301": 2.0}},
             "周長 28、淨高 2.0。兩扇門高 2.1 各扣 1 × 2.0，兩扇窗窗台 1.0、高 1.2 各扣 1 × 1.0：粉刷 28 × 2 − 6 = 50。",
             {"zones": [{"number": "301", "finish_height_m": 2.0, "wall_finish_m2": 50.0, "baseboard_m": 26.0,
                         "volume_m3": 120.0}]}, 0.001, rows={"zones": ("number", ("301",))}),
    Scenario("get_wall_takeoff", "MCP-LIVE-01 有兩道直牆，MCP-LIVE-W1 高 7 m、參考線長 6 m、底部偏移 0，是 Zone 101"
             "（高 3 m、底部偏移 0、樓板厚度 0）的邊界牆；MCP-LIVE-W2 高 3 m。",
             {"story": STORY},
             "W1 毛面積 6 × 7 = 42；牆頂 7 m 高過 Zone 101 頂部 3 m，超出 4 m。",
             {"walls": [{"id": "MCP-LIVE-W1", "length_m": 6.0, "height_m": 7.0, "gross_area_m2": 42.0}],
              "walls_above_zone_top": {"walls": [{"id": "MCP-LIVE-W1", "zones": [{"above_m": 4.0}]}]}}, 0.001,
             rows={"walls": ("id", ("MCP-LIVE-W1",))}),
    Scenario("find_tall_walls", "MCP-LIVE-01 有兩道直牆，MCP-LIVE-W1 高 7 m、參考線長 6 m；MCP-LIVE-W2 高 3 m。",
             {"story": STORY, "min_height_m": 6.0, "wall_keywords": ["MCP-LIVE-W"]},
             "依牆高門檻篩選，只有第一道牆達 6 m，參考線端點差 6 m。",
             {"walls": [{"id": "MCP-LIVE-W1", "height_m": 7.0, "length_m": 6.0}], "unreadable": 0}, 0.001),
    Scenario("find_tall_walls", "同上；MCP-LIVE-W1 只有一個相鄰 Zone 101（名稱 MCP-LIVE-ZONE）。",
             {"story": STORY, "min_height_m": 6.0, "wall_keywords": ["MCP-LIVE-W"],
              "exclude_zone_keywords": ["MCP-LIVE-ZONE"]},
             "唯一的相鄰 Zone 命中排除字詞，牆改列在只剩排除房間的那一類。",
             {"walls": [], "walls_only_excluded_zones": [{"id": "MCP-LIVE-W1", "height_m": 7.0, "length_m": 6.0}],
              "removed_zones": ["101 MCP-LIVE-ZONE"], "unreadable": 0}, 0.001, name="excluded"),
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
    Scenario("get_grids", "模型僅有一條直線軸線，放在 MCP-LIVE-01（index 0），從 (0, 10) 到 (6, 10) m，無端部延伸。",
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
    Scenario("get_zone_contents", "MCP-LIVE-01 只有 Zone 101，第一道牆是其邊界，第二道牆在外側。",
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
    Scenario("check_walking_distance", WALK_MODEL,
             {"story": STORY_3, "cell_m": 0.25, "limit_m": 10.0, "exit_doors": [EXIT_DOOR]},
             "網格原點 (-1, -1)、格 0.25。Zone 佔欄 4–43、列 4–19（40 × 16 格）。指定的西門出口線在 x = -0.2（欄 3），"
             "寬度內為列 8–11。最遠格在欄 43、列 19：出口線到 Zone 第一欄 1 格，再走橫 39 格、縱 8 格（31 直 + 8 斜），"
             "0.25 × (32 + 8√2) = 10.828；加一格對角 0.354 = 11.18 m。上限 10 m 是測試輸入、不是法規值，超過 1.18 m。"
             "東門沒有指定，要阻斷並列出；它若被當成出口，距離會變成兩個出口案例的 6.14 m。",
             walk_result(11.18, 1.18, (9.88, 3.88), {EXIT_DOOR: "exit_doors"}, blocked=EXT_DOOR),
             0.011, adapter="walking"),
    Scenario("check_walking_distance", WALK_MODEL,
             {"story": STORY_3, "cell_m": 0.25, "limit_m": 10.0, "exit_doors": [EXT_GUID]},
             "只指定東門。出口線在 x = 10.2（欄 44），門中心 y = 3.0，寬度內為列 14–17。最遠格在欄 4、列 4：出口線到欄 43 "
             "1 格，再走橫 39 格、縱 10 格（29 直 + 10 斜），0.25 × (30 + 10√2) = 11.036；加 0.354 = 11.39 m，"
             "超過 1.39 m。格子中心 (0.125, 0.125) 取兩位小數。西門這次沒有指定，要阻斷並列出。",
             walk_result(11.39, 1.39, (0.12, 0.12), {EXT_DOOR: "exit_doors"}, blocked=EXIT_DOOR),
             0.011, adapter="walking", name="exit_by_guid"),
    Scenario("check_walking_distance", WALK_MODEL + "兩扇門用不同的圖庫元件，東門的名稱不包含在西門的名稱裡。",
             {"story": STORY_3, "cell_m": 0.25, "limit_m": 10.0, "exit_door_keywords": [EXT_LIBPART]},
             "關鍵字是東門的圖庫元件名稱（腳本從模型讀出），只認東門，距離與用 GUID 指定東門相同："
             "0.25 × (30 + 10√2) + 0.354 = 11.39 m，超過 1.39 m。basis 是 exit_door_keywords 加命中的關鍵字。",
             walk_result(11.39, 1.39, (0.12, 0.12), {EXT_DOOR: "exit_door_keywords:" + EXT_LIBPART},
                         blocked=EXIT_DOOR),
             0.011, adapter="walking", name="exit_by_keyword"),
    Scenario("check_walking_distance", WALK_MODEL + "兩扇門用不同的圖庫元件，東門的名稱不包含在西門的名稱裡。",
             {"story": STORY_3, "cell_m": 0.25, "limit_m": 10.0, "exit_doors": [EXIT_DOOR],
              "exit_door_keywords": [EXT_LIBPART]},
             "西門用 Element ID、東門用關鍵字指定，各自的 basis 不同。每格取兩個出口較近的一個，最遠格在欄 25、列 4："
             "到東門是 1 格加橫 18、縱 10（8 直 + 10 斜），0.25 × (9 + 10√2) = 5.786，比到西門的 "
             "0.25 × (18 + 4√2) = 5.914 近；加 0.354 = 6.14 m，沒有超過 10 m。最遠格中心 (5.375, 0.125) 取兩位小數。",
             walk_result(6.14, None, (5.38, 0.12),
                         {EXIT_DOOR: "exit_doors", EXT_DOOR: "exit_door_keywords:" + EXT_LIBPART}),
             0.011, adapter="walking", name="two_exits"),
    Scenario("check_walking_distance", WALK_MODEL, {"story": STORY_3, "cell_m": 0.25},
             "沒有指定出口、Zone 名稱不含樓梯字樣，工具要報錯。兩扇門都只有一側有 Zone，都要列為候選："
             "西門中心 (-0.2, 1.5)、東門中心 (10.2, 3.0)。",
             {"refused": True, "message": "No designated exits found on this story.",
              "candidates": [door_at(EXIT_DOOR), door_at(EXT_DOOR)]},
             0.001, adapter="walking_refused", name="no_designated_exit"),
    Scenario("check_walking_distance", WALK_MODEL + "MCP-LIVE-04 的牆 MCP-LIVE-SW 上恰有一扇門。",
             {"story": STORY_3, "cell_m": 0.25, "exit_doors": [SW_DOOR_GUID]},
             "指定的門在 MCP-LIVE-04（index 3），不在檢討的 MCP-LIVE-03（index 2），整個呼叫要失敗。",
             {"refused": True, "message": "is on story MCP-LIVE-04 (index 3), not on MCP-LIVE-03 (index 2)."},
             adapter="walking_refused", name="door_on_other_story"),
    Scenario("check_walking_distance", WALK_MODEL + "模型沒有 Element ID 為 MCP-LIVE-NO-DOOR 的門。",
             {"story": STORY_3, "cell_m": 0.25, "exit_doors": [EXIT_DOOR, NO_DOOR]},
             "第一個指定有效、第二個找不到，整個呼叫要失敗，不能略過找不到的門繼續算。",
             {"refused": True, "message": "Exit door 'MCP-LIVE-NO-DOOR' not found on story MCP-LIVE-03 (index 2)."},
             adapter="walking_refused", name="door_not_found"),
    Scenario("check_walking_distance", WALK_MODEL + "兩扇門以 stair_groups 當成兩座樓梯。",
             REPEAT_INPUTS | {"stair_groups": [{"name": STAIR_W, "doors": [EXIT_DOOR]},
                                               {"name": STAIR_E, "doors": [EXT_DOOR]}]},
             "步行上限 10 m（測試輸入）先篩樓梯。東側（座標約 x < 0.9 到東門）：72 點只有一座在距離內——到東門 "
             "(10.2, 2.5–3.5) 的直線加 0.354 超過 10 m 的有欄 x=0.125、0.375 各 16 點與 x=0.625 的 5 點，共 37 點；到西門 "
             "(-0.2, 1.0–2.0) 超過的有 x=9.875、9.625 各 16 點與 x=9.375 的 3 點，共 35 點。其餘 568 點有兩座。"
             "0.354 是一格的對角線 0.25 × √2，補償起點只取格子中心；用量測工具核對時量到的長度不含它。"
             "起點 (0.625, 1.375)：西門正對著起點，直走 0.825 到 (-0.2, 1.375)，加 0.354 = 1.18 m。東門直走 9.442 到門框角 "
             "(10, 2.5)，再 0.2 穿過牆厚到 (10.2, 2.5)，加 0.354 = 9.996，取 10.00 m。兩條往相反方向走，東側的路離開起點 2 m "
             "後就離西側的路超過 2 m，分開點是起點沿東側的路走 2 m 的 (2.61, 1.61)，重複 2 + 0.354 = 2.35 m；重複上限 5 m"
             "（步行上限的一半），沒有超過。568 個起點逐一手算，最長都是 2.35 m（兩條路在每個起點的夾角都不小於 90°，離起點 2 m "
             "就分開），所以取座標最小的一點。要轉彎的起點也一樣，例如 (1.125, 3.625) 往西先走 1.976 到門框角 (0, 2.0)；轉彎後"
             "還有 0.041 離起點 2 m 以內，但中間隔著門框的牆身，不算重複。",
             repeat_result({"status": "incomplete", "sample_points": 640, "points_with_two_stairs": 568,
                            "points_with_one_stair": 72, "points_with_no_stair": 0,
                            "one_stair_points": {"second_over_limit": {"points": 72}},
                            "least_repeated_pair": {"status": "computed", "stairs": [STAIR_W, STAIR_E],
                                                    "path_lengths_m": [1.18, 10.0], "max_repeated_m": 2.35,
                                                    "start_point": {"x": 0.62, "y": 1.38},
                                                    "separates_at": [None, {"x": 2.61, "y": 1.61}]},
                            "nearest_pair": {"same_as_least_repeated_pair": True}},
                           {"status": "incomplete", "separation_m": 2.0, "limit_m": 5.0}),
             0.011, adapter="walking", name="repeated_two_stairs"),
    Scenario("check_walking_distance", WALK_MODEL, REPEAT_INPUTS,
             "兩扇指定的門都不通往樓梯 Zone，也沒有 stair_groups，不能自行當成兩座樓梯：重複距離回報 undetermined，"
             "不給數字，兩扇門列在 exits_not_identified_as_stair。步行距離照舊是 6.14 m。",
             repeat_result({"status": "undetermined"},
                           {"status": "undetermined", "limit_m": 5.0,
                            "exits_not_identified_as_stair": [{"id": EXIT_DOOR}, {"id": EXT_DOOR}]}),
             0.011, adapter="walking", name="repeated_not_grouped"),
    Scenario("check_finish_codes",
             "自訂文字屬性 MCP-LIVE/Wall Finish 可用於 Zone：MCP-LIVE-02 的 ZA 為 W01+W02、ZB 為 W 04（中間一個空白）、"
             "ZC 為 W05。在寫入案例之前執行。",
             {"code_properties": ["MCP-LIVE/Wall Finish"], "story": STORY_2},
             "W01+W02 是兩個代碼、W 04 是一個代碼，所以用到 W01、W02、W04、W05，跳號只有 W03，各用在 1 個 Zone，"
             "沒有格式錯誤或缺漏。",
             {"zones_checked": 3,
              "by_prefix": {"W": {"codes": ["W01", "W02", "W04", "W05"], "count": 4, "gaps": ["W03"],
                                  "zones_per_code": {"W01": 1, "W02": 1, "W04": 1, "W05": 1}}},
              "malformed": [], "missing": [], "unreadable": []}),
    # Long previews: more rows than the 60 a preview lists. Nothing is applied and the tokens are dropped.
    Scenario("preview_create_columns",
             "MCP-LIVE-04 與建材 MCP-LIVE-MATERIAL 存在。只預覽，不套用。",
             {"story": STORY_4, "height_m": 3.0, "building_material": "MCP-LIVE-MATERIAL",
              "columns": [{"x": 40.0 + n, "y": 0.0, "width": 0.4, "depth": 0.5} for n in range(60)]
              + [{"x": 40.0, "y": 2.0, "width": 0.5, "depth": 0.5, "round": True}]},
             "60 支 0.4 × 0.5 矩形柱加 1 支直徑 0.5 圓柱共 61；清單上限 60，未列出 1；sizes 要涵蓋 61 支。"
             "MCP-LIVE-04 這些位置沒有柱，所以沒有重複。",
             {"count": 61, "plan_total": 61, "plan_listed": 60, "plan_omitted": 1,
              "to_create": 61, "not_created": 0, "duplicates": [], "unreadable_existing": 0,
              "sizes": [{"shape": "rectangular", "width_m": 0.4, "depth_m": 0.5, "height_m": 3.0, "count": 60},
                        {"shape": "round", "diameter_m": 0.5, "height_m": 3.0, "count": 1}]}, 0.000001),
    Scenario("preview_create_columns",
             "MCP-LIVE-02 有柱 MCP-LIVE-RC1 中心 (5.2, 7.5)、0.4 × 0.4、高 3 m；(50, 50) 附近沒有柱。只預覽，不套用。",
             {"story": STORY_2, "height_m": 3.0, "building_material": "MCP-LIVE-MATERIAL",
              "columns": [{"x": 5.2, "y": 7.5, "width": 0.4, "depth": 0.4}, {"x": 50.0, "y": 50.0, "width": 0.4, "depth": 0.4},
                          {"x": 8.83, "y": 7.5, "width": 0.5, "depth": 0.4}]},
             "第 1 支和 MCP-LIVE-RC1 同位置同尺寸；第 3 支離 MCP-LIVE-RC2 中心 30 mm（50 mm 以內）而寬度不同；"
             "兩支都不建，只建 (50, 50) 那一支。",
             {"count": 1, "to_create": 1, "not_created": 2, "unreadable_existing": 0,
              "plan": [{"x": 50.0, "y": 50.0}],
              "duplicates": [
                  {"item": 1, "kind": "same place and size", "create": False,
                   "existing": [{"id": "MCP-LIVE-RC1", "distance_m": 0.0, "same_size": True}]},
                  {"item": 3, "kind": "same place, other size", "create": False,
                   "existing": [{"id": "MCP-LIVE-RC2", "distance_m": 0.03, "same_size": False}]}]}, 0.000001,
             name="duplicate"),
    Scenario("preview_create_beams",
             "MCP-LIVE-04 與建材 MCP-LIVE-MATERIAL 存在。只預覽，不套用。",
             {"story": STORY_4, "level_m": 3.0, "width_m": 0.3, "height_m": 0.6,
              "building_material": "MCP-LIVE-MATERIAL",
              "beams": [{"start": {"x": 40.0, "y": float(n)}, "end": {"x": 46.0, "y": float(n)}} for n in range(60)]
              + [{"start": {"x": 40.0, "y": 60.0}, "end": {"x": 46.0, "y": 60.0}, "width": 0.4, "height": 0.8}]},
             "60 支 0.3 × 0.6 加 1 支 0.4 × 0.8 共 61；清單上限 60，未列出 1；sizes 要涵蓋 61 支。"
             "MCP-LIVE-04 這些位置沒有梁，所以沒有重複。",
             {"count": 61, "plan_total": 61, "plan_listed": 60, "plan_omitted": 1,
              "to_create": 61, "not_created": 0, "duplicates": [], "overlaps": [], "unreadable_existing": 0,
              "sizes": [{"width_m": 0.3, "height_m": 0.6, "count": 60},
                        {"width_m": 0.4, "height_m": 0.8, "count": 1}]}, 0.000001),
    Scenario("preview_create_beams", "MCP-LIVE-04 與建材 MCP-LIVE-MATERIAL 存在。只預覽，不套用。",
             {"story": STORY_4, "level_m": 3.0, "building_material": "MCP-LIVE-MATERIAL",
              "beams": [{"start": {"x": 40.0, "y": float(n)}, "end": {"x": 46.0, "y": float(n)}} | own for n, own in enumerate(
                  [{"id": "MCP-LIVE-B1", "width": 0.3, "height": 0.6}] * 2
                  + [{"id": "MCP-LIVE-B2", "width": 0.4, "height": 0.8}])]},
             "三支梁各帶自己的斷面與梁號，沒有給整批的斷面：MCP-LIVE-B1 兩支、MCP-LIVE-B2 一支。",
             {"count": 3, "marks": [{"id": "MCP-LIVE-B1", "width_m": 0.3, "height_m": 0.6, "count": 2},
                                    {"id": "MCP-LIVE-B2", "width_m": 0.4, "height_m": 0.8, "count": 1}]}, 0.000001,
             name="marks"),
    Scenario("preview_create_beams",
             "MCP-LIVE-02 標高 3 m，有梁 MCP-LIVE-BEAM (21,12)→(27,12)、0.3 × 0.6、參考線標高 5.5；(50, 50) 附近沒有梁。"
             "只預覽，不套用。",
             {"story": STORY_2, "level_m": 2.5, "width_m": 0.3, "height_m": 0.6, "building_material": "MCP-LIVE-MATERIAL",
              "beams": [{"start": {"x": 27.0, "y": 12.0}, "end": {"x": 21.0, "y": 12.0}},
                        {"start": {"x": 22.0, "y": 12.0}, "end": {"x": 26.0, "y": 12.0}},
                        {"start": {"x": 50.0, "y": 50.0}, "end": {"x": 56.0, "y": 50.0}}]},
             "參考線 = 3 + 2.5 = 5.5，和 MCP-LIVE-BEAM 同高。第 1 支方向相反、兩端相同、尺寸相同：重複，不建。"
             "第 2 支在同一直線上、較短：只提醒，照建。第 3 支照建。這也確認梁的 zCoordinate 讀回是絕對標高。",
             {"count": 2, "to_create": 2, "not_created": 1, "unreadable_existing": 0, "same_place_other_level": 0,
              "duplicates": [{"item": 1, "kind": "same place and size", "create": False,
                              "existing": [{"id": "MCP-LIVE-BEAM", "distance_m": 0.0, "same_size": True}]}],
              "overlaps": [{"item": 2, "existing": [{"id": "MCP-LIVE-BEAM", "level_difference_m": 0.0}]}]}, 0.000001,
             name="duplicate"),
    Scenario("preview_create_beams",
             "MCP-LIVE-02 標高 3 m，有梁 MCP-LIVE-BEAM (21,12)→(27,12)、0.3 × 0.6、參考線標高 5.5。只預覽，不套用。",
             {"story": STORY_2, "level_m": 1.0, "width_m": 0.3, "height_m": 0.6, "building_material": "MCP-LIVE-MATERIAL",
              "beams": [{"start": {"x": 21.0, "y": 12.0}, "end": {"x": 27.0, "y": 12.0}}]},
             "參考線 = 3 + 1 = 4，比 MCP-LIVE-BEAM 低 1.5 m：同一平面位置、不同高程，不算重複，照建並提醒；"
             "level_difference_m = 5.5 - 4 = 1.5。",
             {"count": 1, "to_create": 1, "not_created": 0, "duplicates": [], "same_place_other_level": 1,
              "overlaps": [{"item": 1, "existing": [{"id": "MCP-LIVE-BEAM", "level_difference_m": 1.5,
                                                     "same_place_in_plan": True}]}]}, 0.000001,
             name="other_level"),
    Scenario("preview_create_grids", "MCP-LIVE-04 存在。只預覽，不套用。",
             {"story": STORY_4, "x_spacings_m": [5.0], "y_spacings_m": [1.0] * 25, "origin_x_m": 60.0},
             "直向 2 條編 1、2；橫向 26 條由下到上：24 個字母（沒有 I、O）之後接 AA、AB。",
             {"plan": [{"label": label} for label in ["1", "2", *"ABCDEFGHJKLMNPQRSTUVWXYZ", "AA", "AB"]]},
             name="letters"),
    Scenario("preview_create_grids",
             "MCP-LIVE-01 只有一條軸線，從 (0, 10) 到 (6, 10) m。只預覽，不套用。",
             {"story": STORY, "x_spacings_m": [6.0], "y_spacings_m": [1.0], "origin_y_m": 10.0, "extension_m": 0.0},
             "橫向第 1 條 A 是 (0, 10)–(6, 10)，和現有軸線相同，預設不建；其餘 3 條照建。",
             {"story_index": 0, "to_create": 3, "not_created": 1, "unreadable_existing": 0, "overlaps": [],
              "plan": [{"label": label} for label in ("1", "2", "B")],
              "duplicates": [{"label": "A", "create": False, "kind": "same place and size",
                              "existing": [{"distance_m": 0.0}]}]}, 0.0001,
             name="duplicate"),
    Scenario("preview_facade_panels",
             "MCP-LIVE-04 有直牆 MCP-LIVE-FW (0,28)–(4,28)，厚 0.2、高 3 m。Tapir 3.2.0 以上。只預覽，不套用。",
             {"wall_guid": "MCP-LIVE-FW", "panel_width_m": 0.3, "panel_height_m": 0.3, "gap_m": 0.05,
              "side": "right", "face_offset_m": 0.2, "depths_m": [0.05]},
             "欄數 floor(4.05 / 0.35) = 11，列數 floor(3.05 / 0.35) = 8，共 88 片；清單上限 60，未列出 28。",
             {"panel_count": 88, "plan_total": 88, "plan_listed": 60, "plan_omitted": 28,
              "sizes": [{"width_m": 0.3, "height_m": 0.3, "depth_m": 0.05, "count": 88}]}, 0.000001,
             adapter="wall_guid"),
    Scenario("preview_beam_slab_alignment",
             "MCP-LIVE-02 恰有四支梁：MCP-LIVE-BEAM、-BEAM-FLUSH、-BEAM-STEP（直梁，寬 0.3、錨點上緣置中、相對樓層高度 2.5）與"
             "平面弧形梁 -BEAM-ARC；MCP-LIVE-03 恰有 6 片承重樓板與 2 片完成面樓板，位置照 OPERATING.md。只預覽，不套用。",
             {"story": STORY_2, "alignment": "slab_top", "load_bearing_only": True},
             "梁頂都是 5.5。BEAM 兩側都在 SLAB（頂 6.0）內 → 6 − 3 = 3.0；FLUSH 兩側頂 5.9 → 2.9；STEP 北側 5.9、南側 5.7，"
             "不同高，要使用者決定；ARC 的弦中點下雖然有樓板，仍要因平面弧形略過。",
             {"plan": [{"beam": "MCP-LIVE-BEAM", "new_level_m": 3.0, "slab_top_m": 6.0},
                       {"beam": "MCP-LIVE-BEAM-FLUSH", "new_level_m": 2.9, "slab_top_m": 5.9}],
              "needs_decision": [{"beam": "MCP-LIVE-BEAM-STEP", "candidates": [
                  {"slab": "MCP-LIVE-SS-N", "slab_top_m": 5.9, "points": 9, "shift_m": 0.4},
                  {"slab": "MCP-LIVE-SS-S", "slab_top_m": 5.7, "points": 9, "shift_m": 0.2}]}],
              "skipped": [{"beam": "MCP-LIVE-BEAM-ARC", "reason": "curved in plan"}],
              "slab_filter": {"matched": 6, "excluded": 2, "unreadable": 0}, "unchanged": 0, "unreadable": 0}, 0.001,
             rows={"plan": ("beam", ("MCP-LIVE-BEAM", "MCP-LIVE-BEAM-FLUSH")),
                   "needs_decision.0.candidates": ("slab", ("MCP-LIVE-SS-N", "MCP-LIVE-SS-S"))}),
    Scenario("preview_beam_slab_alignment", "MCP-LIVE-02 存在。只預覽，不套用。", {"story": STORY_2},
             "沒選對齊方式、也沒說怎麼認結構樓板：兩項都要問，不給憑證。",
             {"needs_choice": [{"setting": "alignment"}, {"setting": "structural slabs"}], "plan": [], "plan_token": None},
             name="no_choice"),
)
