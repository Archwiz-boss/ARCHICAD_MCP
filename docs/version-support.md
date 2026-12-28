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

其他工具依說明可用於 25 以上。`preview_command_batch` 的還原，Tapir 只註明在 27 與 29 測過；本專案另外在 28 實測過。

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
- 批次寫入的 2 支另外在四個提交上分段測試：d978fa8、b2ef7e2、66fe975、5fe3dfe，全部符合預期，當時改為通過。之後又改了樓層標高、宿主牆與 Zone 樓層的判斷，新行為只有離線測試，所以改回待重測。範圍見[批次寫入的範圍](#批次寫入的範圍)。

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

### 可執行，數值未核對（19 支）

指令正常回應，但沒有獨立核對數值：

`get_version_support`、`get_model_summary`、`check_zone_area_definitions`、`check_parking_spaces`、`find_tall_walls`、`list_building_materials`、`get_unused_attributes`、`get_mep_preference_tables`、`get_attribute_folders`、`get_classification_tree`、`get_profile_preview`、`get_layout_book`、`list_views`、`get_grids`、`find_ifc_structural_candidates`、`get_library_part_usage`、`get_zone_contents`、`get_curtain_wall_panels`、`check_detectors_by_zone`

- `check_detectors_by_zone` 只測到「數量不足」，沒有測到距離檢查。
- `check_parking_spaces`、`find_tall_walls` 這一輪改了讀不到屬性時的處理。`find_tall_walls` 新舊版在實機比較過，有填值的結果相同，但數值沒有逐一核對；測試模型沒有車位，`check_parking_spaces` 的新處理只有離線測試。

### 待重測（4 支）

`preview_command_batch`、`apply_command_batch` 先前實測通過，之後又改了樓層標高、宿主牆與 Zone 樓層的判斷，新行為只有離線測試。先前的紀錄見[批次寫入的範圍](#批次寫入的範圍)。

`get_exterior_openings_by_zone`、`get_zone_takeoff` 在 Archicad 28 測試模型上發現重複計算。同一個門或窗的兩側都回報為同一個 Zone 時：

- `get_exterior_openings_by_zone`（採光、排煙檢討用）把開口面積算兩次，開口面積與開口比偏大。
- `get_zone_takeoff` 把開口扣兩次，踢腳長度與粉刷面積偏小。

**修好前，這兩支工具算出的外部開口面積、開口比、踢腳與粉刷數量，請人工複核。** 開口兩側是不同 Zone，或只有一側有 Zone 時，不受這個問題影響。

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
- `preview_command_batch`、`apply_command_batch`：第八輪之後改為拒絕附了值的 `Default` 與 `UserUndefined`，並在同一份副本重測。兩種狀態各試一般值、空字串、與現值相同的值，預覽和套用都拒絕，沒有送出寫入指令，模型不變。一般寫值、明寫 `Value`、空字串、不附值的設為未定義照常寫入並讀回相符，測完已還原。不附值的 `Default` 會寫入，但當時讀回仍誤報不符，之後已修正並通過實測。這次重測的是 commit 211d613；之後把矛盾檢查提前到連線之前，這一項只有離線測試。
- `get_wall_takeoff`、`count_openings_by_zone`、`get_green_material_info`、`check_finish_codes`、`get_zone_takeoff`：和修正前的版本比較，有填值的結果相同，讀不到的屬性另外列出並有警告或計數。同一輪較早的 133 項手算比對也都相符。

只有離線測試：同一元件只有部分綠建材欄位讀不到、讀取狀態或屬性型別的指令整個失敗、清單型是／否屬性、停車位分組，以及 500 個元件以上的分批。

觀察到的情況：用 API 切換工作單位後，樓層設定畫面中正在編輯的那一列仍顯示原單位，其他列才是新單位，原因未查。上表的核對用非編輯的列。

### 批次寫入的範圍

這 2 支目前是待重測。以下「實測」指先前四個提交的結果，不包含之後改動的樓層標高、宿主牆與 Zone 樓層判斷；這些新行為只有離線測試。

`preview_command_batch`、`apply_command_batch` 先前列出的五個問題都已修正：

| 原本的問題 | 現在的行為 | 證據 |
|---|---|---|
| 同一份預覽可以重複套用 | 每份預覽只能用一次，再套用會拒絕 | 實測 |
| 混淆未定義和使用者輸入的 `<Undefined>` 文字 | 兩者分開顯示與核對 | 實測 |
| 文字「001」和「1」被當成相同值 | 文字逐字核對 | 實測 |
| 已恢復預設值仍回報失敗 | 以 Archicad 的預設值標記確認 | 實測 |
| 讀回失敗時看不到寫入結果 | 保留批次回應，標示未核對並附復原提示 | 只有離線測試 |

實測過的情境：

- 角度與長度、元件 ID、Zone 編號、恢復預設值、刪除核准、按一次復原、換專案、伺服器重啟。
- 預覽後切換樓層或 3D 視窗：只改既有元件的批次仍可套用。
- 新元件的樓層：牆、柱、樓板依高程，線、Zone 依目前樓層，共 7 筆，預覽的樓層與實際相同。牆不寫樓層與高程時，停在 2F 直接套用也建在 1F，因為高程以 0 計算。
- 門窗建在所屬牆的樓層，水平移動的複本建在來源元件的樓層。預覽現在會顯示門窗宿主牆的樓層（離線測試），複本仍不顯示。
- 目前樓層改變、同一批只有部分元件寫明樓層、3D 視窗在前時切換樓層，都會拒絕。每個新元件都寫明樓層時，切換後仍可套用。

使用時要知道：

- 複本不會列在 `created`，也沒有核對，因為 Tapir 不回傳複本的 GUID。回應會以 `copies_not_checked` 說明；這個說明是 5fe3dfe 之後加的，只有離線測試。
- `property_changes` 也會列出新值與舊值相同的寫入。
- 在目前看不見的樓層建立元件，Archicad 會跳出提示視窗並停住，要由使用者按「繼續」。指令可能逾時，不可重送，請先檢查模型。

沒有測到：

- 樑、物件、燈具、網面、殼、變形體、文字，以及線以外的 2D 元件，樓層規則依 Tapir 原始碼整理。
- 升降、旋轉、鏡射與垂直位移的複製。
- 超過 100 個元件時的省略提示。
- Teamwork、熱連結、大量寫入與其他 Archicad 版本。

四個提交各測一部分，沒有在同一個提交上把全部情境重測一次。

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
