# Archicad 版本支援

正本是 `src/archicad_study_mcp/versions.py`，本頁只記錄驗證證據。

| Archicad | Windows | macOS | 驗證等級 | 證據 |
|---|---|---|---|---|
| 25 | 未驗證 | 未驗證 | offline | — |
| 26 | 未驗證 | 未驗證 | offline | — |
| 27 | 未驗證 | 未驗證 | offline | — |
| 28 | 部分工具通過 | 未驗證 | partial-windows | [2026-12-22 實測](#archicad-28-實測結果) |
| 29 | 未驗證 | 未驗證 | offline | — |

最低 Tapir 版本：3.0.0。Tapir 官方為 Archicad 25–29 的 Windows 與 macOS 都提供 Add-On。

## 需要較新版本的工具

依 multiconn_archicad 0.11.2 的指令說明與 Graphisoft `archicad` 套件的各版指令清單整理，正本是 `versions.py` 的 `TOOL_MIN_ARCHICAD`。在較舊的 Archicad 上呼叫這些工具，會直接告知需要哪一版，不會送出指令。`list_archicad_instances` 也會列出目前版本不能用的工具。

| 最低版本 | 工具 |
|---|---|
| 26 | `check_wall_orientation`、`count_openings_by_zone`、`get_zone_takeoff`、`get_exterior_openings_by_zone`、`find_tall_walls`、`check_walking_distance`、`get_grids`、`preview_create_grids`、`apply_create_grids` |
| 27 | `get_unused_attributes`、`get_attribute_folders` |
| 28 | `get_mep_preference_tables` |

其他工具依說明可用於 25 以上。`preview_command_batch` 的還原，Tapir 只註明在 27 與 29 測過。

## Archicad 28 實測結果

2026-12-22，Archicad 28 build 3001（Windows）、Tapir 3.0.0、本 repo 0.16.0。測試在專案複本上進行，用尺寸已知的測試房間核對：10 × 6 m、兩個區域、五道牆、兩樘門、兩樘窗。

75 支工具都呼叫過。實測找出的問題在 0.17.0 修正，修正後**還沒有**在實機重測，所以行為有改動的工具一律列在「待重測」，只算離線測試通過。

### 通過（24 支）

讀取結果與已知答案一致，或寫入後讀回正確：

`list_archicad_instances`、`find_elements`、`list_layers`、`get_wall_takeoff`、`check_collisions`、`check_finish_codes`、`check_green_material_schema`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`preview_layer_visibility`、`apply_layer_visibility`、`preview_zone_heights`、`apply_zone_heights`、`preview_zone_numbering`、`apply_zone_numbering`、`preview_finish_code_remap`、`apply_finish_code_remap`、`preview_beam_slab_alignment`、`apply_beam_slab_alignment`、`preview_table_worksheet`、`apply_table_worksheet`、`preview_command_batch`、`apply_command_batch`

`find_elements` 的結果在平面圖或 3D 視窗在前景時正確。0.17.0 起，前景是其他視窗時，依類型列出元件的工具會停止並提示。

### 可執行，數值未核對（25 支）

指令正常回應，但沒有獨立核對數值：

`get_version_support`、`get_stories`、`list_properties`、`get_element_table`、`get_model_summary`、`check_duplicate_marks`、`check_zone_area_definitions`、`check_parking_spaces`、`find_tall_walls`、`list_building_materials`、`get_unused_attributes`、`get_mep_preference_tables`、`get_attribute_folders`、`get_classification_tree`、`get_profile_preview`、`get_layout_book`、`list_views`、`get_grids`、`find_ifc_structural_candidates`、`get_library_part_usage`、`get_zone_contents`、`get_curtain_wall_panels`、`check_detectors_by_zone`、`highlight_elements_by_value`、`clear_highlight`

- `check_detectors_by_zone` 只測到「數量不足」，沒有測到距離檢查。
- 高亮與清除的指令成功，沒有用眼睛確認顏色。

### 待重測（26 支）

0.16.0 實測失敗、部分失敗，或通過後行為有改動：

`check_walking_distance`、`check_wall_orientation`、`count_openings_by_zone`、`get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_green_material_info`、`preview_green_material_write`、`apply_green_material_write`、`preview_place_views`、`apply_place_views`、`preview_create_columns`、`apply_create_columns`、`preview_create_beams`、`apply_create_beams`、`preview_create_grids`、`apply_create_grids`、`preview_wall_sections`、`apply_wall_sections`、`preview_wall_thickness_dimensions`、`apply_wall_thickness_dimensions`、`preview_facade_panels`、`apply_facade_panels`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`、`preview_text_edits`、`apply_text_edits`

### 沒有測到的範圍

- Archicad 25、26、27、29 與 macOS。
- Teamwork 專案、同時開啟多個專案、大量寫入。
- 曲牆、斜牆、多邊形牆、複合牆的數量計算。

## 驗證等級

- `offline`：只跑過離線單元測試，**不代表**該版本可用。
- `partial-windows`：在 Windows 實機跑過，只有上面列為「通過」的工具有證據，其他工具視同 offline。
- `live-windows` / `live-macos` / `live-both`：在實機 Archicad 上跑過該版本的驗收清單。

## 升級驗證等級的條件

1. 在該版本開啟測試專案，執行 `list_archicad_instances`，確認版本號與 Tapir 版本讀回正確。
2. 逐支執行工具的驗收案例（每支工具的 skill 內列出）。
3. 在上表填入日期、作業系統、build 號與結果，再改 `versions.py` 的 `VERIFICATION`。
