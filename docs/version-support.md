# Archicad 版本支援

正本是 `src/archicad_study_mcp/versions.py`，本頁只記錄驗證證據。

| Archicad | Windows | macOS | 驗證等級 | 證據 |
|---|---|---|---|---|
| 25 | 未驗證 | 未驗證 | offline | — |
| 26 | 未驗證 | 未驗證 | offline | — |
| 27 | 未驗證 | 未驗證 | offline | — |
| 28 | 部分工具通過 | 未驗證 | partial-windows | [2026-12-22 至 12-28 實測](#archicad-28-實測結果) |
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

2026-12-22，Archicad 28 build 3001（Windows）、Tapir 3.0.0。測試在專案複本上進行，用尺寸已知的測試房間核對：10 × 6 m、兩個區域、五道牆、兩樘門、兩樘窗。另外在一個有 42 個區域的真實樓層跑過一次，數值沒有逐一核對。

- 第一輪測 0.16.0，75 支工具都呼叫過。找出的問題在 0.17.0 修正。
- 第二輪測 0.17.0（commit b2e6dfd），待重測的 26 支主要情境全部通過。同時發現幾個較小的問題，在 0.18.0 處理。
- 第三輪測 0.18.0（commit 53794dc），指定的 8 支全部通過。
- 第四輪測 0.18.1（commit aca3140）的步行距離，5 項中 4 項通過，1 項有一半未通過。
- 第五輪測 0.18.2（commit 8bb58e4）的步行距離。上一輪的錯誤已修好，指定的 6 項中 5 項通過，兩層牆各有一扇門的情況沒有測到。但有一個樓層的 Zone 互相重疊，13 個 Zone 因此失去路徑。在 0.18.3 修正。
- 第六輪測 0.18.3（commit f120e50）的步行距離，指定的 5 項全部通過。走過 6 個樓層並和舊版比較，沒有距離變短，失去路徑的 13 個 Zone 全部恢復。
- 第七輪（2026-12-23）測 0.19.0（commit b2ff246）的重疊檢查，指定的 5 項中 4 項實機通過，關鍵字排除只用模擬名稱測過。已知的 9 對重疊全部列出，另外 5 個樓層沒有誤報。其他數量與距離和前一版相同。
- 第八輪（2026-12-27 至 12-28）改用另一個專門建立的小型測試模型（6 個樓層、虛構資料），對照官方 JSON API、手算與固定規則。最後一次測的是 commit 2df8c96。6 支由「未核對」改為通過，3 支寫入工具與改過讀值方式的工具重測後維持通過。範圍見[第八輪的範圍](#第八輪的範圍)。

### 通過（52 支）

讀取結果與已知答案一致，或寫入後讀回正確：

`list_archicad_instances`、`find_elements`、`list_layers`、`get_wall_takeoff`、`check_collisions`、`check_finish_codes`、`check_green_material_schema`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`preview_zone_heights`、`apply_zone_heights`、`preview_zone_numbering`、`apply_zone_numbering`、`preview_finish_code_remap`、`apply_finish_code_remap`、`preview_beam_slab_alignment`、`apply_beam_slab_alignment`、`check_wall_orientation`、`get_green_material_info`、`preview_green_material_write`、`apply_green_material_write`、`preview_place_views`、`preview_create_columns`、`apply_create_columns`、`preview_create_beams`、`apply_create_beams`、`preview_create_grids`、`apply_create_grids`、`preview_wall_sections`、`apply_wall_sections`、`preview_wall_thickness_dimensions`、`apply_wall_thickness_dimensions`、`preview_facade_panels`、`apply_facade_panels`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`、`preview_text_edits`、`apply_text_edits`、`preview_layer_visibility`、`apply_layer_visibility`、`preview_table_worksheet`、`apply_table_worksheet`、`count_openings_by_zone`、`apply_place_views`、`check_walking_distance`、`get_stories`、`list_properties`、`get_element_table`、`check_duplicate_marks`、`highlight_elements_by_value`、`clear_highlight`

有些情境沒有測到：

- 依類型列出元件的工具，需要平面圖或 3D 視窗在前景；前景是其他視窗時會停止並提示。
- `apply_create_columns`、`apply_create_beams`：只確認了指定建築材料的做法。用喜好設定建柱時，Tapir 回報找不到該名稱，試了 3 個都一樣，原因未查，所以喜好設定這條路還不能算可用。也沒有遇到讀回尺寸不符的情況。
- `apply_curtain_panel_pattern`：沒有測手動改過的框料、多段帷幕牆，以及預覽就該擋下的情況。
- `apply_wall_sections`：剖面的高度限制正確，但放到圖紙上的圖面高度沒有變小，原因未查。
- `apply_table_worksheet`：文字是否看得見，用 API 的可見性篩選確認，沒有用眼睛確認。
- `check_walking_distance`：距離是網格估算。以直線距離下限、不同格子大小、新舊版比較與追蹤路徑確認，沒有用量測工具逐一核對。前後兩層牆各有一扇門的情況只有離線測試。Zone 只有一部分走不到時，目前和完全沒有路徑顯示同樣的訊息，之後會改成分開列出。
- `check_wall_orientation`：真實樓層的結果沒有逐一核對。

下列工具仍標為通過，但有些行為是在實機測試之後才改的，或實機沒有遇到，**這些部分只有離線測試**：

- `count_openings_by_zone`：Zone 的真實名稱剛好等於另一個 Zone 加上 GUID 的名稱時，各自保留小計。天窗的各 Zone 數量，以及沒有 ID 或圖庫元件名稱的門窗分組，也沒有實機測過。
- `check_finish_codes`：每個代碼的 Zone 數改用 GUID 計數，同號同名的不同 Zone 分別計算。
- `get_green_material_info`：標章的元件數不重複計算，GUID 大小寫不同也視為同一個元件；整列讀取失敗的元件改計入「資料不明」；部分欄位讀不到時的合併。
- `highlight_elements_by_value`：輸入的文字剛好等於圖例「其他」那一列時，分開顯示。

### 可執行，數值未核對（19 支）

指令正常回應，但沒有獨立核對數值：

`get_version_support`、`get_model_summary`、`check_zone_area_definitions`、`check_parking_spaces`、`find_tall_walls`、`list_building_materials`、`get_unused_attributes`、`get_mep_preference_tables`、`get_attribute_folders`、`get_classification_tree`、`get_profile_preview`、`get_layout_book`、`list_views`、`get_grids`、`find_ifc_structural_candidates`、`get_library_part_usage`、`get_zone_contents`、`get_curtain_wall_panels`、`check_detectors_by_zone`

- `check_detectors_by_zone` 只測到「數量不足」，沒有測到距離檢查。
- `check_parking_spaces`、`find_tall_walls` 這一輪改了讀不到屬性時的處理。`find_tall_walls` 新舊版在實機比較過，有填值的結果相同，但數值沒有逐一核對；第八輪的模型沒有車位；之後另放 6 個車位補測，分組、數量與寬長不足都和手算相同，熱連結與讀不到尺寸的車位沒有測到，所以維持未核對。

### 待重測（4 支）

`preview_command_batch`、`apply_command_batch` 的下列問題由離線測試重現。修正前，建議避免在正式專案使用這兩支工具。

- 同一份預覽可以重複套用，可能把同一批操作執行多次。
- 工具可能混淆真正的「未定義」和使用者輸入的 `<Undefined>` 文字。
- 文字欄位中的「001」和「1」等看起來像數字的文字，可能被當成相同值。
- 屬性已恢復預設值時，工具仍可能回報失敗。
- 寫入後如果讀回失敗，工具可能只顯示錯誤，讓使用者看不到批次寫入結果。

`get_exterior_openings_by_zone`、`get_zone_takeoff` 在 Archicad 28 測試模型上發現重複計算，**已在這一版修正，但只有離線測試**，實機補測前仍標為待重測。修正前，同一個門或窗的兩側都回報為同一個 Zone 時：

- `get_exterior_openings_by_zone`（採光、排煙檢討用）把開口面積算兩次，開口面積與開口比偏大。
- `get_zone_takeoff` 把開口扣兩次，踢腳長度與粉刷面積偏小。

現在同一個開口在同一個 Zone 只算一次、只扣一次，並另外列出供確認。

**實機補測前，這兩支工具算出的外部開口面積、開口比、踢腳與粉刷數量，請人工複核。** 開口兩側是不同 Zone，或只有一側有 Zone 時，不受這個問題影響。

`get_zone_takeoff` 原本就沒有測到的情境：

- 用關鍵字排除重疊 Zone 中的一個，只用模擬名稱測過。真實模型裡每一對的兩個 Zone 名稱相同，關鍵字無法只排除其中一個，要先在 Archicad 改名或刪除。
- 真實樓層的結果沒有逐一核對。

### 第八輪的範圍

由「未核對」改為通過：

| 工具 | 對照與結果 | 沒有測到 |
|---|---|---|
| `list_properties` | 全部 1866 個屬性分頁讀完，沒有重複或遺漏。官方 API 查得到定義的 954 個，群組與名稱全部相同；官方列出的 840 個沒有漏列，關鍵字搜尋在這個範圍內相同。含多個「/」的 116 個參照讀回與用 GUID 相同，17 組同名參照都被拒絕 | 其餘 912 個官方 API 不提供定義，名稱沒有獨立對照。型別與度量只核對 6 個自訂屬性 |
| `get_element_table` | 10 個元件、6 種屬性共 60 格與官方 API 相同，未定義、空字串、讀不到分得開。切換工作單位與計算單位，SI 長度與角度都不變 | 屬性清單型與選項集、一次 200 個元件的上限、面積與體積的單位切換 |
| `get_stories` | 6 層的名稱、序號、標高、層高與樓層設定畫面相同。工作單位設為公釐、公尺、公分時，工具都回傳同樣的公尺數值，換算後與畫面相同。畫面由 AI 從截圖判讀，擁有者沒有逐一核對 | 英制單位、沒有跳過 0 的專案、多棟命名、Archicad 沒有回報跳過 0 的情況 |
| `highlight_elements_by_value` | 分組數量與官方 API 相同，送出的顏色與圖例相同，超過 8 組會合併，無效輸入會拒絕。平面圖上未填元件的線條量到圖例的深紫。擁有者已從截圖確認「沒填」的分色畫面，其他畫面由 AI 從截圖判讀 | 3D 視窗、`wireframe_3d`、剖面與立面、大量元件 |
| `clear_highlight` | 清除後平面圖與高亮前逐像素相同，屬性值與前景視窗不變 | 3D 視窗 |
| `check_duplicate_marks` | 門、窗、牆、Zone 的元件 ID，以及自訂屬性與不適用的屬性，重複、未填、讀不到都與官方 API 算出的相同 | 門窗以外的大量資料、熱連結內的元件 |

重測後維持通過：

- `preview_zone_numbering`、`apply_zone_numbering`：5 個 Zone，其中一個起始編號是空的。預覽不改模型，順序與手排相同，套用後讀回相符，舊的 token 會被拒絕。
- `preview_finish_code_remap`、`apply_finish_code_remap`：5 個 Zone，有填兩個，未定義、空字串、非代碼各一個。只改該改的兩個，改成空字串也讀回相符，不適用的屬性列為讀不到。
- `preview_green_material_write`、`apply_green_material_write`：3 道牆 27 格，起始值分別為有填、未定義、空字串，官方 API 讀回相同；過期標章會被擋下。
- 以上三支寫入工具的「讀回不符」，是在寫入與讀回之間真的改掉模型值（別的值、未定義、空字串），工具都列為不符。
- `apply_command_batch`：把 21 格設為未定義，官方狀態確認後不再誤報；測完副本的值與寫入前相同。
- `preview_command_batch`、`apply_command_batch`：第八輪之後改為拒絕附了值的 `Default` 與 `UserUndefined`，並在同一份副本重測。兩種狀態各試一般值、空字串、與現值相同的值，預覽和套用都拒絕，沒有送出寫入指令，模型不變。一般寫值、明寫 `Value`、空字串、不附值的設為未定義照常寫入並讀回相符，測完已還原。不附值的 `Default` 會寫入，但讀回仍誤報不符，尚未修正。這次重測的是 commit 211d613；之後把矛盾檢查提前到連線之前，這一項只有離線測試。
- `get_wall_takeoff`、`count_openings_by_zone`、`get_green_material_info`、`check_finish_codes`、`get_zone_takeoff`：和修正前的版本比較，有填值的結果相同。讀不到的屬性，前三支另外計數並附警告，`check_finish_codes` 只列出，`get_zone_takeoff` 只在該 Zone 的欄位顯示錯誤，當時沒有警告或計數。同一輪較早的 133 項手算比對也都相符。

只有離線測試：同一元件只有部分綠建材欄位讀不到、讀取狀態或屬性型別的指令整個失敗、清單型是／否屬性，以及 500 個元件以上的分批。

第八輪之後的補測（同一模型的另一份副本，指令經過預覽與確認，測完已把改過的值還原）：

- 分組標籤：真的輸入「(empty)」「(unreadable)」「"(empty)"」的門、牆、車位，都和沒填、讀不到分開。`count_openings_by_zone`、`get_wall_takeoff`、`highlight_elements_by_value`、`check_parking_spaces` 都測過。Archicad 沒有接受空白的元件 ID，所以沒有 ID 的門只有離線測試；沒有名稱的圖庫元件也只有離線測試。
- 不適用與沒讀到：16 個元件、269 個屬性共 4304 格，官方 API 回報「不適用」的 1980 格，Tapir 的 `isAvailable` 全部是 false；「適用但未計算」的 85 格全部是 true，錯誤文字卻相同。同一次呼叫就能取得，沒有增加呼叫次數。`get_element_table`、`check_duplicate_marks`、`find_tall_walls`、`check_finish_codes` 也測過。真正的讀取失敗在實機沒有遇到，只有離線測試。
- `get_zone_takeoff`：面積屬性不適用的 Zone 有警告與計數，面積合計和手算相同。
- `get_green_material_info`：同一標章的名稱與效期互相矛盾時列出所有值、不選；同一天的不同寫法不算矛盾。部分欄位讀不到時的合併只有離線測試。
- `count_openings_by_zone` 的各 Zone 數量改為同一樘只算一次，用 6 樘門、2 樘窗和手算核對：兩側不同 Zone 的門 2 樘、只有一側有 Zone 的門 2 樘、兩側是同一個 Zone 的門 2 樘與窗 1 樘，都相符。把兩個 Zone 改成同號同名後仍分開計數。總數、分組、寬度合計與排除規則不變。天窗只有離線測試。
- 屬性群組：Archicad 28 可以建立名稱以「BuiltIn:」開頭的屬性群組，照抄 `list_properties` 的 `ref` 可以讀到值。
- 沒有改動的資料，新舊版的讀取結果除了新欄位都相同；`preview_command_batch`、`preview_zone_numbering`、`preview_finish_code_remap` 的預覽與 token 完全相同。

補測之後又改了下列行為，**只有離線測試**，還沒有在 Archicad 上重測：

- `count_openings_by_zone`：Zone 的真實名稱剛好等於另一個 Zone 加上 GUID 的名稱時，各自保留小計。
- `get_green_material_info`：標章的元件數不重複計算，同一個元件的 GUID 以大寫、小寫各傳一次也只算一個；整列讀取失敗的元件計入 `data_unknown`。
- `check_finish_codes`：`zones_per_code` 以 GUID 計數，同號同名的不同 Zone 分別計算。
- `check_zone_area_definitions`：分出屬性不適用的那一邊。
- `get_zone_takeoff`、`get_exterior_openings_by_zone`：兩側是同一個 Zone 的開口只扣一次、只算一次，並列在 `same_zone_both_sides`。離線案例依補測時的數字重建同樣條件的房間：踢腳由 15.4 改為 16.3 公尺，粉刷由 40.26 改為 43.35 平方公尺，開口面積由 6.18 改為 3.09 平方公尺，開口比由 0.339 改為 0.169，都和手算相同。
- 以上兩支與 `count_openings_by_zone`：比對關聯 Zone 與牆的 GUID 時不分大小寫。

觀察到的情況：用 API 切換工作單位後，樓層設定畫面中正在編輯的那一列仍顯示原單位，其他列才是新單位，原因未查。上表的核對用非編輯的列。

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
