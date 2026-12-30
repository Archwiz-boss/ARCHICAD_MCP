# Archicad 版本支援

正本是 `src/archicad_study_mcp/versions.py`，本頁只記錄驗證證據。

| Archicad | Windows | macOS | 驗證等級 | 證據 |
|---|---|---|---|---|
| 25 | 未驗證 | 未驗證 | offline | — |
| 26 | 未驗證 | 未驗證 | offline | — |
| 27 | 未驗證 | 未驗證 | offline | — |
| 28 | 部分工具通過 | 未驗證 | partial-windows | [2026-12-22 至 12-30 實測](#archicad-28-實測結果) |
| 29 | 未驗證 | 未驗證 | offline | — |

最低 Tapir 版本：3.0.0。Tapir 官方為 Archicad 25–29 的 Windows 與 macOS 都提供 Add-On。

**立面板（`preview_facade_panels`、`apply_facade_panels`）需要 Tapir 3.2.0 以上。** 連到較舊的 Tapir，或讀不到 Tapir 版本時，預覽與套用都會拒絕，不建立任何東西，也不發 `plan_token`；訊息會寫出目前連到的版本。版本只接受兩段到四段純數字，帶後綴（例如 3.2.0-beta）或其他格式一律視為讀不到。其他工具的最低版本仍是 3.0.0。

- 原因：依 Tapir 3.2.0 的發布說明與原始碼，先前版本建立 Morph 時旋轉方向相反，部分方向的牆會把板子放錯位置。
- 3.2.0：已在 Archicad 28（Windows）實測，30 度牆與沿 Y 牆的兩側位置都正確。
- 3.0.0、3.1.0：依原始碼判斷，沒有實機測試。
- 拒絕本身只有離線測試；在 3.2.0 放行已實測。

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
- 第九輪（2026-12-29）用新建的小型測試模型（3 個樓層、虛構資料）重測 commit 08348b5 的 `get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_wall_takeoff`，三支都和手算相符，改回通過。範圍見[第九輪的範圍](#第九輪的範圍)。
- 批次寫入的 2 支另外在四個提交上分段測試：d978fa8、b2ef7e2、66fe975、5fe3dfe，全部符合預期，當時改為通過。之後又改了樓層標高、宿主牆與 Zone 樓層的判斷，先改回待重測，再由第十輪重測。範圍見[批次寫入的範圍](#批次寫入的範圍)。
- 第十輪（2026-12-29）用 **Tapir 3.2.0** 重測 commit 1825795 的 `preview_command_batch`、`apply_command_batch`，指定的 10 項全部通過，改回通過。範圍見[第十輪的範圍](#第十輪的範圍)。
- 第十一輪（2026-12-29）用 **Tapir 3.2.0** 重測建柱、建梁、軸線、立面板、牆厚標註、放置視圖、綠建材寫入共 14 支（commit 9b5e6f4，綠建材另在 6852e2b 重跑）。12 支改回通過，牆厚標註 2 支因複合牆的標註值不對，維持待重測。範圍見[第十一輪的範圍](#第十一輪的範圍)。
- 第十二輪（2026-12-29）用 **Tapir 3.2.0** 重測牆厚標註的 2 支：全部項目在 commit ebb726b 測，只有一項和預期不同：超過 50 道時要復原好幾次，訊息沒有寫。訊息在 f0473f1 修正並重跑，次數相符。2 支改回通過。範圍見[第十二輪的範圍](#第十二輪的範圍)。
- 第十三輪（2026-12-29）用 **Tapir 3.2.0** 抽測 commit c65ad2b：55 支唯讀工具各至少呼叫一次，並測 9 組寫入，沒有發現退步；當時帷幕牆的 3 支因為模型沒有帷幕牆，沒有測到。範圍見[第十三輪的範圍](#第十三輪的範圍)。
- 第十四輪（2026-12-29）用 **Tapir 3.2.0** 測 commit 0621372 的復原次數與復原後留下的東西、內建圖層名稱、碰撞檢查不列出的牆，以及帷幕牆的 3 支。`get_curtain_wall_panels` 由「未核對」改為通過，另外 2 支維持通過。範圍見[第十四輪的範圍](#第十四輪的範圍)。
- 之後（2026-12-30）寫入工具的套用改為只交連接埠與預覽憑證，不再重給設定。17 支套用工具與 10 支預覽工具改回待重測，只有離線測試，沒有連接 Archicad。範圍見下面「待重測」一節。
- 同日，批次寫入的 2 支另外改了新元件樓層的規則：一律要寫明樓層，寫入後讀回實際樓層。維持待重測，只有離線測試，沒有連接 Archicad。範圍見下面「待重測」一節。
- 之後（2026-12-30）建柱、建梁、立面板的預覽加上沒列出的筆數與各尺寸數量，這 3 支改回待重測，只有離線測試，沒有連接 Archicad。範圍見下面「待重測」一節。
- 第十五輪（2026-12-30）用 **Tapir 3.2.0** 跑 `live_tests` 的案例：唯讀案例在 commit 8ccb8b0，寫入與拒絕案例在 commit e5ff509。唯讀那次讀到 `get_layout_book` 的 `subset` 與 `list_views` 的 `folder` 多帶了導覽器最上層以專案命名的節點，修正後在 commit a1e8397 重跑兩支，相符。28 支由「待重測」改為通過，6 支由「未核對」改為通過。工作圖表格的文字在畫面上低一格，批次寫入因比對腳本出錯沒有跑到套用，這 4 支和步行距離維持待重測。範圍見[第十五輪的範圍](#第十五輪的範圍)。
- 之後（2026-12-31）梁頂對齊樓板改寫了對齊方式、結構樓板篩選與取樣，2 支改回待重測，只有離線測試，沒有連接 Archicad。範圍見下面「待重測」一節。

第一輪到第九輪與先前四次批次測試用的都是 Tapir 3.0.0。Tapir 3.2.0 測過第十輪的 2 支、第十一輪的 14 支（其中牆厚標註 2 支在第十二輪重測），第十三、十四輪的抽測，以及第十五輪的案例。抽測與第十五輪只確認下面列出的情境，不等於每支工具都在 3.2.0 完整重測。

### 通過（58 支）

讀取結果與已知答案一致，或寫入後讀回正確：

`list_archicad_instances`、`find_elements`、`list_layers`、`get_wall_takeoff`、`check_collisions`、`check_finish_codes`、`check_green_material_schema`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`check_wall_orientation`、`get_green_material_info`、`count_openings_by_zone`、`get_stories`、`list_properties`、`get_element_table`、`check_duplicate_marks`、`highlight_elements_by_value`、`clear_highlight`、`get_zone_takeoff`、`get_exterior_openings_by_zone`、`preview_create_grids`、`preview_place_views`、`preview_green_material_write`、`preview_wall_thickness_dimensions`、`get_curtain_wall_panels`、`check_zone_area_definitions`、`check_detectors_by_zone`、`list_building_materials`、`get_attribute_folders`、`get_classification_tree`、`get_grids`、`preview_zone_heights`、`apply_zone_heights`、`preview_text_edits`、`apply_text_edits`、`preview_zone_numbering`、`apply_zone_numbering`、`preview_finish_code_remap`、`apply_finish_code_remap`、`preview_layer_visibility`、`apply_layer_visibility`、`preview_create_columns`、`apply_create_columns`、`preview_create_beams`、`apply_create_beams`、`apply_create_grids`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`、`preview_wall_sections`、`apply_wall_sections`、`apply_wall_thickness_dimensions`、`preview_facade_panels`、`apply_facade_panels`、`apply_place_views`、`apply_green_material_write`、`get_layout_book`、`list_views`

有些情境沒有測到：

- 第十五輪的寫入案例每支只測一組小型案例（1 到 8 個元件或值），沒有測復原、超過一批、寫入中斷與讀回失敗。下列套用工具只測了「同一份預覽不能再用」，沒有「預覽後模型改變要拒絕」這一步：`apply_place_views`、`apply_wall_thickness_dimensions`、`apply_create_columns`、`apply_create_beams`、`apply_create_grids`、`apply_facade_panels`。
- `apply_green_material_write`：只寫一個是／否欄位；過期標章經核准後寫入（allow_expired）這次沒有測，改為只交憑證之前的第十一輪測過。
- `apply_curtain_panel_pattern`：面板類別只用讀回值核對，畫面上分不出兩種類別。只測單段直線的帷幕牆，沒有測手動改過的框料、多段或弧形帷幕牆，以及預覽就該擋下的情況。Tapir 3.2.0 改過的框料保留方式沒有另外核對。
- `apply_wall_sections`：讀回只核對剖面名稱，位置與高度範圍另在畫面上看過一次。放到圖紙上的圖面高度沒有變小，原因未查。
- `preview_wall_sections`、`apply_wall_sections`、`preview_place_views`、`apply_place_views`：實測的是 e5ff509。之後導覽樹的讀法改過（a1e8397），這 4 支只用剖面名稱、圖紙與視圖的 ID 和名稱，判斷結果不受影響，沒有在實機重跑。
- `get_layout_book`、`list_views`：只測一個子集、一張圖紙與一層視圖資料夾。視圖對應表的最上層除了專案資料夾還有其他項目時，路徑仍保留專案名稱，這個情況只有離線測試。
- `check_zone_area_definitions`：只比兩個自訂面積屬性（5 個 Zone，1 個不一致）；內建面積的扣除規則與單位切換沒有測。
- `check_detectors_by_zone`：一個矩形 Zone、兩個探測器、一個出風口；弧邊或有洞的 Zone、熱連結沒有測。
- `list_building_materials`：只用關鍵字核對一筆。`get_attribute_folders`：只測圖層的兩層資料夾。`get_classification_tree`：只測兩層兩個項目。`get_grids`：只測一條直線軸線。
- `preview_create_columns`、`preview_create_beams`、`preview_facade_panels`：超過 60 筆清單的總數與尺寸數量只看預覽，套用只用小型案例。
- 依類型列出元件的工具，需要平面圖或 3D 視窗在前景；前景是其他視窗時會停止並提示。
- `get_curtain_wall_panels`：只測單段直線的帷幕牆，沒有測多段或弧形帷幕牆。
- `check_wall_orientation`：真實樓層的結果沒有逐一核對。
- `get_exterior_openings_by_zone`：高度帶的跨樓層換算與錨定方式只用窗、直牆核對，沒有測門、斜牆與牆頂連結樓層的牆。換算用的樓層標高只在公制專案實測，英制專案未實測。真實樓層的結果沒有逐一核對。
- `get_zone_takeoff`：用關鍵字排除重疊 Zone 中的一個，只用模擬名稱測過。真實模型裡每一對的兩個 Zone 名稱相同，關鍵字無法只排除其中一個，要先在 Archicad 改名或刪除。真實樓層的結果沒有逐一核對。

下列工具仍標為通過，但有些行為是在實機測試之後才改的，或實機沒有遇到，**這些部分只有離線測試**：

- 建柱、建梁、軸線、立面板、放置視圖、綠建材寫入的套用：寫入中斷時的數量回報，以及綠建材欄位讀取失敗時的拒絕，只有離線測試。
- `apply_wall_thickness_dimensions`：讀回的數字和預期不同、讀回指令失敗、標註讀不到或顯示自訂文字、多批中有一批全部沒有建立，以及寫入中斷時的回報，只有離線測試。Tapir 3.0.0 沒有實機比對。
- `preview_green_material_write`：綠建材欄位讀取失敗時不發憑證。
- `preview_wall_thickness_dimensions`：複合結構讀不到或各層相加不等於牆厚。Tapir 3.0.0 沒有實機比對。
- `list_layers`：沒有屬性 ID 時的圖層名稱顯示是在實機測試之後才改的（commit 51b9165），只有離線測試。
- `count_openings_by_zone`：天窗的各 Zone 數量，以及沒有 ID 或圖庫元件名稱的門窗分組。
- `get_green_material_info`：整列讀取失敗的元件改計入「資料不明」；部分欄位讀不到時的合併。
- `highlight_elements_by_value`：輸入的文字剛好等於圖例「其他」那一列時，分開顯示。
- `count_openings_by_zone`、`get_exterior_openings_by_zone`、`get_zone_takeoff`：關聯資料或元件清單的 GUID 大小寫不同時，仍視為同一個元件。兩側同一個 Zone 的開口清單超過 300 筆時截短。
- `get_exterior_openings_by_zone`：有一樘算不出來時整區高度帶留空，以及讀不到 Zone 頂部標高、樓層標高，或缺寬、缺高、缺窗台高度的開口。
- `get_zone_takeoff`：同一道牆另有開口缺少 Zone 關係時，相關工項留空。
- `get_exterior_openings_by_zone`、`get_zone_takeoff` 的別層開口清單：開口的始位樓層是別層，但 Archicad 仍把它關聯到這一層的 Zone；缺資料而無法判斷高度；讀不到 Zone 頂部標高時，改用底部偏移加高度，並以上方最近的樓層線或再加地板厚度為上限；清單需要的讀取失敗時回傳 null 與原因，主要結果照常回傳。
- `get_exterior_openings_by_zone`、`get_zone_takeoff` 的警告：開口、Zone 或開口所在的牆讀不到，Zone 缺底部偏移，隱藏圖層的檢查失敗。
- `get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_wall_takeoff`：開口尺寸或 Zone 高度不是有限數值（例如 NaN）時視為缺值。

### 可執行，數值未核對（10 支）

指令正常回應，但沒有獨立核對數值，或只核對了主要輸出的一部分。下面各支在第十五輪的唯讀案例都相符，列出的是還沒核對的部分：

`get_version_support`、`get_model_summary`、`check_parking_spaces`、`find_tall_walls`、`get_unused_attributes`、`get_mep_preference_tables`、`get_profile_preview`、`find_ifc_structural_candidates`、`get_library_part_usage`、`get_zone_contents`

- `get_version_support`：回傳內建的版本表，不讀模型，不是實機讀值。
- `get_model_summary`：案例只核對牆與 Zone 兩類的數量（6、5），其他類型沒有核對。
- `check_parking_spaces`、`find_tall_walls`：先前改過讀不到屬性時的處理。`find_tall_walls` 新舊版在實機比較過，有填值的結果相同；這次核對了牆的編號、高度與長度，但每道牆所在的 Zone 沒有核對。第八輪的模型沒有車位；之後另放 6 個車位補測，分組、數量與寬長不足都和手算相同，這次另核對 1 個車位，熱連結與讀不到尺寸的車位沒有測到，所以維持未核對。
- `get_unused_attributes`：只核對一個人工建立的未使用圖層，其他屬性類型沒有核對。
- `get_mep_preference_tables`：只核對一張管線表；風管、電纜架與無效列沒有核對。
- `get_profile_preview`：圖檔和工具自己呼叫的官方 API 輸出一致，沒有和斷面編輯器的外觀核對。
- `find_ifc_structural_candidates`：只有一個 Morph；原生梁柱是否正確排除沒有測。
- `get_library_part_usage`：只核對已放置的物件；未使用的圖庫元件沒有核對。
- `get_zone_contents`：只有一個 Zone 的一道牆，預期值也由同一個官方 API 讀出；家具、燈具等沒有核對。

### 待重測（7 支）

**工作圖表格（2 支）。** `preview_table_worksheet`、`apply_table_worksheet`：第十五輪（commit e5ff509、Tapir 3.2.0）套用後工作圖、線與文字的數量和內容相符，但畫面上文字低一格：座標是按文字左下算的，送出時沒有指定錨點，實際用了文字工具預設的左上。已改為每個文字指定左下錨點、不旋轉，套用後讀回錨點、座標與角度比對；修正後只有離線測試。

- 先前實測的可見性是用 API 的可見性篩選確認的。
- `preview_table_worksheet`：沒有屬性 ID 時的圖層名稱顯示是在較早的實機測試之後才改的（commit 51b9165）。

**批次寫入（2 支）。** `preview_command_batch`、`apply_command_batch`：第十五輪（commit e5ff509）的預覽值和預期相同，但實機腳本比對 GUID 時分大小寫（預覽回小寫、Archicad 回大寫），判為不符，套用沒有跑到。腳本已改，尚未重跑。這 2 支在上一次通過之後改了六件事，都只有離線測試：套用只收連接埠與預覽憑證；新元件的樓層規則；不存在的樓層在試跑前拒絕；新牆的絕對高程列在預覽、綁定樓層標高，並在寫入後讀回比對（容許誤差 1 mm）；送出前讀完樓層後再核對一次專案；套用結果的每份清單最多列 100 筆，並附總數與省略筆數。

- 新元件一律要在指令裡寫明樓層，沒寫明的在試跑前拒絕，並指出第幾個指令、第幾筆與該填的欄位。寫入後逐一讀回新元件的樓層，和寫明的樓層比對，門窗則和宿主牆的樓層比對；不同或讀不到都不算成功，並列出是哪一個。有複本（`copy: true`）的批次，因為複本讀不回來，回報為未核對。原本依目前樓層、依高程推測樓層，以及為了推測樓層而綁定樓層標高的做法已拿掉；門窗、複本與始位樓層連結仍綁定目前樓層，宿主牆的綁定不變。這些改動只有離線測試。本頁先前各輪中「沒寫明樓層」「依高程」「樓層標高改變時拒絕」的項目，測的是已拿掉的做法；「寫明樓層後建在該層」的結果仍適用。
- 新元件寫明的樓層不在專案裡，或讀不到樓層清單，在試跑前拒絕。套用時與送出前再核對：樓層已刪除，或 index 已換成另一層，就拒絕。
- 送出前讀完樓層之後，再核對一次專案：已換成別的專案或讀不到，就拒絕，不寫入。只有離線測試。
- 套用結果的每份清單最多列 100 筆，總數與省略筆數一定附上；成功與否依完整清單判定，不受省略影響。只有離線測試。
- 批次建牆的預覽列出每面牆的牆底絕對高程與分組數量；算不出來的給空值與原因。這些牆寫明的樓層標高改變或讀不到，套用拒絕並列出前後標高。寫入後讀回牆底比對，不符、讀不到或預覽就沒有高程的，都不算成功。
- 緣由：直接用 Tapir 的建牆指令在 Archicad 28 build 3001、Tapir 3.2.0 建測試模型時，寫了樓層又填樓層標高，牆浮高了一個樓層標高，之後把牆的底部偏移改為 0 才修正。那是建模型的步驟，只說明 Tapir 的算法和原始碼一致，不算這兩支工具的實測。
- 實機測試腳本已加上一個批次建牆案例與一個不存在樓層的拒絕案例，還沒在實機跑過。

**梁頂對齊樓板（2 支）。** `preview_beam_slab_alignment`、`apply_beam_slab_alignment`：第十五輪（commit e5ff509、Tapir 3.2.0）測的是舊做法：只看梁中點、所有樓板都算、取最近的一片，一支梁上移 0.3 m 相符。之後改了下列各項，都只有離線測試：

- 對齊方式由使用者選：樓板頂（樓板貼著梁邊）或樓板底（樓板蓋過梁）。沒選就不給憑證。
- 結構樓板用圖層名稱、結構功能認。結構功能用 Tapir 的 GetCategoryValuesOfElements 讀，還沒在實機讀過。
- 沿梁取 9 點，兩端內縮；樓板頂在梁兩側外取樣，會算梁寬、參考線偏移與錨點。偏移不是 0、錨點在左右緣的梁還沒在實機核對過。
- 高度不同，或同一條取樣線命中不到 5 點時，不自動挑，由使用者指定樓板。
- 看不出是不是結構樓板的樓板在取樣點上時，要寫入、要決定、略過與已對齊的梁都附警告；採用的樓板有複合樓板時附警告；梁列與候選樓板列出圖層名稱。
- 平面弧形梁、斷面旋轉的梁略過並附原因。
- 實機測試腳本已加上兩種畫法、完成面樓板蓋在上面、兩側不同高、弧形梁與沒選設定的案例，還沒在實機跑過。

**步行距離（1 支）。**

- `check_walking_distance`：行為已改為只認指定出口，不再把只有一側有 Zone 的門一律視為出口；改為可依門的 GUID 或 Element ID 逐扇指定出口門並驗證同層與唯一性，未指定的單側外門於計算期間阻斷並另列候選清單，且結果會標明出口認定依據。第十五輪（commit 8ccb8b0、Tapir 3.2.0）用一個 Zone、一道牆、一扇指定的出口門核對，最遠距離 11.18 m 與超過上限 1.18 m 都和手算相同。模型只有一扇門，沒有測到阻斷未指定的單側外門、列出候選門、用門名關鍵字或 GUID 指定出口，所以改掉的行為仍算沒有實機核對。先前實測未涵蓋的情境也仍未實測：前後兩層牆各有一扇門、逐一以量測工具核對距離，以及 Zone 只有一部分走不到時的拆分顯示。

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

### 重複計算與高度帶的補測

2026-12-28，在同一模型的另一份副本，先手算再執行，測完已還原：

- 兩側是同一個 Zone 的開口（房間 4.8 × 3.8 m，門、窗各一）：踢腳 16.3 公尺、粉刷 43.35 平方公尺、外部開口面積 3.09 平方公尺、開口比 0.169，都和手算相同。修正前是 15.4、40.26、6.18、0.339。其他 Zone 新舊版相同。
- `get_exterior_openings_by_zone` 的高度帶，牆與 Zone 同一始位樓層：以前的 Zone 頂部是底部偏移加高度，漏算地板厚度。現在直接讀 Archicad 顯示的「相對於始位樓層的頂部標高」，和 Zone 的 3D 範圍相同。下表是上述房間的結果，每個開口都和手算相同：

| Zone 設定 | 顯示的頂部（m） | 高度帶（m） | 門（m²） | 窗（m²） | 合計（m²） |
|---|---:|---:|---:|---:|---:|
| 地板厚度 0.1 | 2.8 | 0.8 | 0.18 | 0.10 | 0.28 |
| 地板厚度 0.1 | 2.8 | 0.5 | 0 | 0 | 0 |
| 地板厚度 0 | 2.7 | 0.8 | 0.27 | 0.20 | 0.47 |
| 地板厚度 0.1、底部偏移 −0.5 | 2.3 | 0.8 | 0.63 | 0.60 | 1.23 |
| 地板厚度 0.1、底部偏移 −0.5 | 2.3 | 1.2 | 0.99 | 1.00 | 1.99 |
| 地板厚度 0、底部偏移 −0.5 | 2.2 | 0.8 | 0.72 | 0.70 | 1.42 |
| 地板厚度 0.1、頂部鏈接上一樓層 | 1.35 | 0.8 | 0.72 | 0.45 | 1.17 |

另外三個房間（各一個開口）、底部偏移 +0.3 的 Zone，以及底部偏移 0.2 的牆，也都相符。
- `get_exterior_openings_by_zone` 的高度帶，換算樓層與錨定方式：2F 的房間 4.6 × 5.6 m，頂部 2.8 m，帶高 0.8 m，共 7 樘窗。一樘在始位樓層為 1F、高 7.5 m 的牆上，手算 0.60 平方公尺；其餘六樘各用一種錨定方式。合計手算與工具都是 2.04。把六樘所在牆的底部偏移由 0.3 改為 0.1、牆高由 3.0 改為 2.6 後，三類錨定方式的窗各自移動，逐樘仍相符，合計都是 1.32。
- `other_story_openings`：兩樘始位樓層為 1F、上緣伸進 2F 房間高度的窗，Archicad 沒有給任何 Zone 關聯。`get_exterior_openings_by_zone` 與 `get_zone_takeoff` 都列為 `reaches_zone_height`。把高 7.5 m 的牆改成只在始位樓層顯示後，牆上兩樘 2F 的窗失去 Zone 關聯，都列為 `no_zone_relation`。
- `count_openings_by_zone`：Zone 的真實名稱剛好等於另一個 Zone 加上 GUID 的名稱時，各自保留小計。
- `get_green_material_info`：同一元件的兩個槽位用同一證號、同一元件的 GUID 以大寫與小寫各傳一次，都只算一個。
- `check_finish_codes`：`zones_per_code` 以 GUID 計數，同號同名的不同 Zone 分別計算。
- `check_zone_area_definitions`：標出屬性不適用的那一邊，另一邊的數字照常回傳。預設的兩個內建屬性名稱可以使用。沒有測到兩種面積真的不一致的 Zone，所以維持未核對。

觀察到的情況：用 API 切換工作單位後，樓層設定畫面中正在編輯的那一列仍顯示原單位，其他列才是新單位，原因未查。上表的核對用非編輯的列。

### 第九輪的範圍

2026-12-29，新建的測試模型：樓層標高 0、3、6 m，牆厚 0.2 m、高 3 m。每一例先手算再執行。工作單位是公釐，樓層設定畫面的 6000 換算後等於工具的 6 m。

- `get_zone_takeoff`：3 個 Zone（20、16、30 平方公尺），3 樘門、9 樘窗，其中一樘門在兩個 Zone 之間。踢腳 16.3、15.2、21.0 公尺，粉刷 41.81、38.3、47.12 平方公尺，開口、周長、面積、體積與合計都和手算相同。
- `get_exterior_openings_by_zone`：同一批 Zone，地板厚度 0 與 0.1，其中一個底部偏移 +0.3；頂部 2.7、2.8、2.8，帶高 0.8。11 樘外部開口有在帶內、帶外與部分在帶內的，逐樘面積都相符，帶內合計 1.28、0.98、0.93 平方公尺。兩個 Zone 之間的門沒有列為外部開口。
- 高度帶的跨樓層換算：2F 的窗在始位樓層為 1F、高 6 m 的牆上，帶內 0.80 平方公尺，和手算相同。
- 別層開口清單（`get_zone_takeoff` 與 `get_exterior_openings_by_zone` 相同）：上一層的窗底部在 2.7 m，只伸進頂部 2.8 m 的 Zone 裡含地板厚度的那一段，有列出；底部 3.9 m 的窗與 3.0 m 的門沒有列出。1F 的牆上、兩側沒有 Zone 的 2F 窗列為 `no_zone_relation`。
- Zone 高度等於層高 3 m 時：地板厚度 0，頂部 3.0 m，上一層的門沒有列出；地板厚度 0.1，頂部 3.1 m，上一層的門會列出。清單只比高度，不比平面位置，所以這種 Zone 會讓上一層從樓板面起的門都列進來，要由使用者判斷。
- `get_wall_takeoff`：11 道牆，6 道有門窗。逐道的長度、毛面積、扣除面積、淨面積都和手算相同，合計 162.6、15.77、146.83 平方公尺。
- Zone 邊線落在牆內 5 cm（沒有貼齊牆面）時，Archicad 沒有回報邊界牆，`get_zone_takeoff` 對每個 Zone 附警告，門窗沒有扣除。
- 三支工具的輸出都沒有 NaN 或 Infinity。

### 第十輪的範圍

2026-12-29，Archicad 28 build 3001（Windows）、Tapir 3.2.0、commit 1825795。小型測試模型，樓層標高 0、3、6 m。每一項先寫下預期再執行，預覽顯示的樓層都和套用後讀回的樓層核對。以下兩支工具都通過：

| 項目 | 結果 |
|---|---|
| 樓層標高在預覽後改變 | 決定落點的那一層改變時拒絕，列出前後樓層。只改名或只改無關樓層時可以套用，樓層與預覽相同 |
| 宿主牆在預覽後移動或換樓層 | 門、窗的套用都拒絕，指出哪面牆與前後樓層。牆沒變時可以套用，門窗在預覽寫的樓層 |
| 同一批改動宿主牆的樓層 | 兩種順序的預覽都不顯示樓層，並列出改牆的指令。先改牆再開門，門在牆的新樓層；先開門再改牆，讀回時門仍在原樓層，牆已在新樓層 |
| 同一批建牆、改牆的樓層、開門 | 牆與門都不顯示樓層，列出相關指令。套用後兩者都在牆的新樓層 |
| Zone 與牆寫明樓層與 `newCreationMode: false` | 切換目前樓層後仍可套用，實際建在寫明的樓層。Zone 加喜好設定也相同，包括由帶相對樓層連結的 Zone 建立的喜好設定 |
| `newCreationMode` 為 `true` 或沒寫 | 切換樓層後拒絕，列出兩個樓層 |
| 牆同時寫 `favoriteName` 與 `floorIndex` | 喜好設定由帶相對樓層連結（`homeStoryDifference` 為 1）的牆建立，試 3 種樓層組合，都建在寫明的樓層 |
| `copy: true` | 移動（水平、垂直）、升降、旋轉、鏡射的牆，來源都不變，複本都有建立，回應有 `copies_not_checked`。垂直移動、升降、旋轉、鏡射的複本，始位樓層都和來源相同，垂直位移 3.2 m 也一樣；水平移動的複本這一輪只核對數量。來源是同批新牆時（只測水平移動）也列得出來源 |
| 基本流程 | 預覽後模型不變，套用後讀回相符，復原一次回到原狀，同一份預覽不能再用，刪除沒有核准會拒絕 |
| 其他類型的新元件 | 樑、柱、樓板、物件、燈具、變形體、文字、網面、殼、弧、圓、填充、熱點、折線、樣條線，寫明樓層與沒寫明各一次，預覽與實際都相同 |
| 同一批其他指令碰到新牆 | 改圖層、垂直移動、升降，始位樓層都沒有改變；預覽仍不顯示樓層。寫屬性、分類時預覽照常顯示樓層，也與實際相同 |
| 超過 100 個 | 101 個元件與 101 筆屬性變更，各列 100 筆並標示省略 1 筆；101 筆都有寫入 |

沒有測到：讀回失敗的回報、宿主牆讀不到、來源解析不到的複本、高程或樓層是 `resultOf` 參照、樓層增刪，以及喜好設定本身的 `newCreationMode` 為 `true`（由元件建立的喜好設定，來源元件讀回都是 `false`）。

### 第十一輪的範圍

2026-12-29，Archicad 28 build 3001（Windows）、Tapir 3.2.0。小型測試模型，樓層標高 0、3、6 m，每一項先寫下預期再執行。七組都在 commit 9b5e6f4 測試；綠建材寫入改了拒絕訊息的數字顯示後，在 commit 6852e2b 把沒動過的套用、各種變更後的拒絕、不適用的元件與過期標章整組重跑，66 項判斷相同。

七組共同的結果：預覽後模型不變；同一份預覽只能套用一次；預覽後改設定、換到另一個專案都拒絕，換回原專案後，試過的那份仍拒絕；拒絕時模型沒有改變。每次套用按一次復原就回到原狀，分兩批寫入的要按兩次。

| 工具組 | 另外核對的內容 |
|---|---|
| 建柱 | 由 DXF 讀出的矩形、旋轉 30 度的矩形與圓柱，位置、寬深、高度、轉角、編號、樓層都和讀回及 3D 範圍相符。預覽後改樓層標高會拒絕。喜好設定名稱可以使用（3.0.0 時回報找不到）；名稱不存在時沒有建立元件，並回報失敗 |
| 建梁 | 起訖點、斷面、梁頂與梁底高程相符，改樓層標高後重新預覽也相符。預覽後改樓層標高會拒絕。喜好設定名稱可以使用 |
| 軸線 | 指定樓層時建在指定的樓層。不指定時建在 index 0，不是當時顯示的樓層（index 1）。用 `AC_MarkerText_1` 寫入的編號讀回相符 |
| 立面板 | 左、右兩側的位置、尺寸、樓層、圖層與喜好設定；板與牆面相距 0.02 m。預覽後移動牆會拒絕 |
| 放置視圖 | 不指定比例與指定 0.5 倍，左下角位置相符，大小剛好一半。預覽後兩個視圖的名稱對調，或名稱不見，都拒絕。疊到原有圖面時會列出。套用後回到原本的平面圖與樓層。用復原退回後，Archicad 會停在圖紙視窗 |
| 綠建材寫入 | 沒人動過的是／否、數字、文字、未定義、預設值都能寫入。三道牆有一個欄位被改就整批不寫，並列出兩個值；填值、清空，以及未定義、空字串、`<Undefined>` 文字互換都拒絕；數字 0.301 改成 0.304 或 0.3010000001 也拒絕。屬性不適用的元件不發憑證，原因是 `not_available`，混在一批也一樣。過期標章沒核准會拒絕，核准後同一份可用一次，核准前值被改會拒絕。預覽後改工作單位或計算單位的小數位數，不會多擋一次 |

已知限制的實測：建柱、建梁、軸線、立面板、牆厚標註、放置視圖，同樣內容預覽兩次、各套用一次，都會多出一份；按兩次復原可以退回。

分批：柱 201 支、梁 201 支、立面板 144 片、綠建材 504 筆，各分兩批，全部寫入。

沒有測到：真的刪除視圖（只用改名模擬）、寫入中斷時的數量回報、讀取失敗的拒絕（這兩項只有離線測試）、Teamwork、熱連結，以及其他 Archicad 版本。

### 第十二輪的範圍

2026-12-29，Archicad 28 build 3001（Windows）、Tapir 3.2.0。小型測試模型，每一項先寫下預期再執行。

| 項目 | 結果 |
|---|---|
| 單一材料牆 2 道、單層核心複合牆 4 道 | 預期值與讀回值逐道相符，單一材料牆是牆厚，複合牆是核心厚度，不是總厚。`verification` 是 `checked`，`success` 是 true |
| 什麼都沒改就套用 | 沒有誤擋，包含各層厚度有尾數的複合結構 |
| 預覽後改核心厚度（總厚不變、總厚跟著變）、改構造層的類別、換另一個複合結構、改成單一材料（總厚不變） | 都在寫入前拒絕，模型沒有改變 |
| 多層核心、沒有核心、複雜斷面、斜牆 | 預覽標不明並附原因；套用後 `success` 是 false，列為已建立但未核對，附讀回值。實際標到的數字見下表 |
| 3 道相符、2 道未核對混在一批 | 數量正確，兩類都列對 |
| 同一份預覽再套用、預覽後移動牆或改牆厚、換到另一個專案 | 都拒絕，模型沒有改變 |
| 首層全部 197 道牆 | 分批寫入與讀回，129 道相符、68 道未核對；清單列 50 道，總數與省略數正確，數字沒有對錯牆 |
| 尺寸喜好設定 5 個 | 都是 `checked`。用帶自訂文字的標註建立的喜好設定，文字沒有套到新標註，新標註仍顯示量測值，所以也是 `checked` |
| 不存在的喜好設定名稱 | 預覽沒有擋下；套用時每道牆都回報錯誤，沒有建立標註，`success` 是 false |
| 復原 | 50 道以內按一次回到原狀。**超過 50 道時，每 50 道是一個復原步驟**：51 道要按 2 次，101 道與 142 道要按 3 次，和訊息寫的次數相同。整批都沒有建立時，不會留下復原步驟 |

預期值不明的牆，實際標到的數字（單位 m，構造由外往內）：

| 牆 | 構造 | 總厚 | 標到 | 等於 |
|---|---|---|---|---|
| 相鄰兩層核心 | 飾面 0.015、核心 0.12、核心 0.08、飾面 0.025 | 0.24 | 0.2 | 兩層核心相加 |
| 相鄰三層核心 | 飾面 0.01、核心 0.05、核心 0.06、核心 0.07、飾面 0.02 | 0.21 | 0.18 | 三層核心相加 |
| 核心不相鄰（一） | 核心 0.09、其他 0.05、核心 0.07、飾面 0.02 | 0.23 | 0.21 | 兩層核心加中間那一層 |
| 核心不相鄰（二） | 飾面 0.011、核心 0.06、其他 0.04、核心 0.03、其他 0.02 | 0.161 | 0.13 | 兩層核心加中間那一層 |
| 沒有核心 | 飾面 0.013、其他 0.15、飾面 0.027 | 0.19 | 0.19 | 總厚 |
| 複雜斷面（一） | 斷面定義寬 0.287，核心寬 0.1 | 0.300 | 0.113 | 斷面定義的核心寬再加 0.013，和總厚比定義多出的量相同 |
| 複雜斷面（二） | 斷面定義寬 0.23，核心寬 0.19 | 0.300 | 0.26 | 斷面定義的核心寬再加 0.07，和總厚比定義多出的量相同 |
| 斜牆，單一材料，80 度 | 單一材料 0.2 | 0.2 | 0.203 | 牆厚除以 sin 80° |
| 斜牆，複合，80 度 | 核心 0.1，只有一層 | 0.287 | 0.102 | 核心厚度除以 sin 80° |
| 雙斜牆，80 度與 100 度 | 單一材料 0.2 | 0.2 | 0.588 | 不等於牆厚；和這道牆在牆底以上 1.1 m 處的水平寬度相同（計算值） |

每種只測上列的牆，參考線都在外側，工具仍把這些牆標為預期值不明。

量測點的位置：Tapir 把牆厚標註的兩點固定接在牆上編號 11 與 21。直接用 Tapir 逐一試編號 1 到 40，直立的複合牆上，11 與 21 落在最外側與最內側核心的兩面，10 與 20 落在牆的兩個外側面，25 落在參考線上。同一道複合牆接 10 與 20 量到總厚，接 11 與 21 量到核心厚度。單一材料牆的 10 與 11、20 與 21 位置相同。

沒有測到：讀回的數字不同、讀回指令失敗、手動標註的比對、改變尺寸工具預設的複合牆標註方式、Tapir 3.0.0、其他 Archicad 版本、Teamwork 與熱連結。

第十一輪另外測過參考線的六種位置，複合牆的標註值都是核心厚度；單一材料牆的三種位置都等於牆厚。

### 第十三輪的範圍

2026-12-29，Archicad 28 build 3001（Windows）、Tapir 3.2.0、commit c65ad2b。小型測試模型，每一項先寫下預期再執行。這一輪是抽測，不改任何工具的狀態。

**核對過數值：**

- 和 Tapir 3.0.0 的紀錄逐值相同：`get_stories`、`get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_wall_takeoff`。
- 和官方 JSON API 相同：`get_model_summary`（同類型的數量）、`list_building_materials`（名稱、ID、優先度）、`list_layers`（狀態）、`list_views`（項目）、`get_layout_book`、`check_zone_area_definitions`（只有一致的案例）。
- 和已知輸入相同：`list_archicad_instances`、`check_detectors_by_zone`、`check_parking_spaces`、`check_finish_codes`、`find_tall_walls`、`get_grids`、`check_green_material_schema`、`get_green_material_info`、`check_collisions`（一道牆穿過兩片板）。
- 寫入的預覽與讀回一致：Zone 高度、Zone 編號、裝修代碼更名、梁底對齊、文字修改、牆剖面（起訖點與深度）、圖層顯示、表格工作圖、立面板（30 度牆與沿 Y 牆的兩側）。

上面有幾支仍列在「可執行，數值未核對」，因為抽測只核對其中一部分數值。

**只確認可執行，數值沒有核對：** `get_version_support`、`list_properties`、`find_elements`、`get_element_table`、`check_wall_orientation`、`check_duplicate_marks`、`count_openings_by_zone`、`get_library_part_usage`、`get_unused_attributes`、`get_mep_preference_tables`、`find_ifc_structural_candidates`、`check_walking_distance`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`get_profile_preview`、`get_attribute_folders`、`get_classification_tree`、`get_zone_contents`、`highlight_elements_by_value`、`clear_highlight`，以及建柱、建梁、軸線、放置視圖、牆厚標註、綠建材寫入的預覽。

**沒有測到：** `get_curtain_wall_panels`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`，因為模型沒有帷幕牆。這 3 支在[第十四輪](#第十四輪的範圍)補測。

### 第十四輪的範圍

2026-12-29，Archicad 28 build 3001（Windows）、Tapir 3.2.0、commit 0621372。小型測試模型，每一項先寫下預期再執行。

復原次數：每一支各寫入一次「只有一批」與一次「超過一批」，再按復原直到模型回到原狀。

| 工具組 | 每批 | 一批 | 超過一批 | 訊息寫的次數 | 實際按的次數 |
|---|---|---|---|---|---|
| 建柱 | 200 支 | 3 支 | 201 支 | 1、2 | 1、2 |
| 建梁 | 200 支 | 104 支 | 201 支 | 1、2 | 1、2 |
| 立面板 | 100 片 | 6 片 | 144 片 | 1、2 | 1、2 |
| 綠建材寫入 | 500 個值 | 9 個值 | 513 個值 | 1、2 | 1、2 |
| 放置視圖 | 50 個 | 2 個 | 51 個 | 1、2 | 1、2 |
| 牆剖面 | 50 個 | 1 個 | 55 個 | 1、2 | 剖面本身 1、2；另一個已安裝的附加元件每批多加一步，實際按了 2、4 次 |
| Zone 高度 | 100 個 | 2 個 | 512 個 | 1、6 | 1、6 |
| Zone 編號 | 500 個 | 2 個 | 512 個 | 1、2 | 1、2 |
| 文字修改 | 100 個 | 3 個 | 101 個 | 1、2 | 1、2 |
| 梁底對齊 | 100 支 | 3 支 | 101 支 | 1、2 | 1、2 |
| 裝修代碼更名 | 500 個值 | 3 個值 | 502 個值 | 1、2 | 1、2 |

裝修代碼更名用元件 ID 欄位存放代碼來測。以下只有離線測試，是實測之後才加或沒有遇到的情況：其中一批全部沒有寫入時不計入次數，整批被拒絕時補一句實際步驟可能更多；沒有東西要寫時說明不需要復原；每一筆都被拒絕時請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；整批結果不明時說明可能還有復原步驟；牆剖面提醒其他附加元件的那一句（只有一批時也會提醒）。

| 其他項目 | 結果 |
|---|---|
| 圖層顯示 | 寫入前後，Archicad 的復原清單相同，按復原不會改回。實測只改了 1 個圖層；照回傳的 `previous_state` 用同一組工具改回，全部圖層狀態和原來相同。名稱互相包含時由短到長、一次一個名稱改回，只有離線測試 |
| 表格工作圖 | 有文字的表格按 2 次復原，沒有文字的按 1 次，線與文字全部退回。空的工作圖留著，和訊息相同。線或文字全部被拒絕、結果不明時的說明只有離線測試 |
| 內建圖層名稱 | Tapir 回的名稱是控制字元 0x14，`list_layers` 與表格預覽改顯示官方 JSON API 的名稱；其他 40 個圖層的名稱不變 |
| 碰撞檢查的交叉牆 | 圖層交集群組相同（Archicad 會接合）：0 對，容許值調小也一樣。交集群組不同：1 對。同一條線上重疊的兩道牆：1 對 |
| 牆厚標註 | 預期值不明的原因改寫成「只在少數幾道牆試過」，只看預覽，沒有套用 |

帷幕牆：用 Tapir 的 `CreateCurtainWalls` 建一道 6 × 3 m、分格 1 × 1 m 的單段直線帷幕牆，共 3 列 6 欄 18 片，有兩種面板類別。

| 步驟 | 結果 |
|---|---|
| 讀面板 | 3 列、6 欄、18 片。每片重心都在算出的格位，工具的格子和直接用 Tapir 讀到的類別逐格相同 |
| 預覽 | 要改的片數和手算相同：棋盤排列 9 片、上下左右都不對稱的排列 7 片、全部換成同一類 18 片。預覽後帷幕牆的設定不變 |
| 套用 | 三種排列都逐格讀回相符，工具與直接讀取都一樣。前兩種用整面牆的樣式，第三種只改樣式單元。`grid_changed` 都是 false |
| 復原一次 | 每次都回到套用前的類別與整道牆的設定，復原清單也回到原來那一步 |

帷幕牆沒有測到：手動改過的框料、多段與弧形、被擋下的情況，以及畫面外觀。

### 第十五輪的範圍

2026-12-30，Archicad 28 build 3001（Windows）、Tapir 3.2.0，`live_tests` 腳本與固定的測試模型，每案的預期值事先寫定。寫入在模型的副本上做，沒有按復原。

| 工具 | commit | 核對的內容 |
|---|---|---|
| `preview_zone_heights`、`apply_zone_heights` | e5ff509 | 一個 Zone 高度 3 → 3.25 m，讀回相符 |
| `preview_text_edits`、`apply_text_edits` | e5ff509 | 一個文字改內容，讀回相符 |
| `preview_zone_numbering`、`apply_zone_numbering` | e5ff509 | 3 個 Zone 改號 201–203，讀回相符 |
| `preview_finish_code_remap`、`apply_finish_code_remap` | e5ff509 | F01 → F09 兩筆，另一筆不變 |
| `preview_beam_slab_alignment`、`apply_beam_slab_alignment` | e5ff509 | 一支梁上移 0.3 m，梁頂貼齊板底（3D 範圍）；之後做法改寫，現為待重測 |
| `preview_layer_visibility`、`apply_layer_visibility` | e5ff509 | 隱藏一個圖層 |
| `preview_green_material_write`、`apply_green_material_write` | e5ff509 | 一道牆一個是／否欄位 |
| `preview_place_views`、`apply_place_views` | e5ff509 | 一個視圖放到空圖紙，左下角 (0.02, 0.02) m，畫面上看過 |
| `preview_curtain_panel_pattern`、`apply_curtain_panel_pattern` | e5ff509 | 2 × 4 共 8 片改類別，只用讀回值 |
| `preview_wall_sections`、`apply_wall_sections` | e5ff509 | 一道剖面，名稱讀回相符，畫面上看過 |
| `preview_wall_thickness_dimensions`、`apply_wall_thickness_dimensions` | e5ff509 | 一道單一材料牆，標註值 0.2 m |
| `preview_create_columns`、`apply_create_columns` | e5ff509 | 一支柱的位置、斷面、高度、樓層；另在 8ccb8b0 預覽 61 支 |
| `preview_create_beams`、`apply_create_beams` | e5ff509 | 一支梁的起訖點、斷面、高程；另在 8ccb8b0 預覽 61 支 |
| `preview_create_grids`、`apply_create_grids` | e5ff509 | 4 條軸線的位置與長度 |
| `preview_facade_panels`、`apply_facade_panels` | e5ff509 | 6 片板的位置與尺寸（3D 範圍），畫面上看過；另在 8ccb8b0 預覽 88 片 |
| `check_zone_area_definitions` | 8ccb8b0 | 5 個 Zone，1 個相差 0.5 m² |
| `check_detectors_by_zone` | 8ccb8b0 | 短缺 2 個、區域外 1 個、離牆與離出風口過近 |
| `list_building_materials` | 8ccb8b0 | 一筆材料的名稱、ID、優先序 |
| `get_attribute_folders` | 8ccb8b0 | 兩層圖層資料夾與圖層數 |
| `get_classification_tree` | 8ccb8b0 | 父子兩個項目 |
| `get_grids` | 8ccb8b0 | 一條軸線的端點、角度、長度 |
| `get_layout_book`、`list_views` | a1e8397 | 子集與資料夾路徑不含專案名稱；用專案名稱當關鍵字查視圖是 0 筆 |

三支拒絕案例（附上其他設定、拿別的工具的憑證、拿批次的憑證）都沒有寫入。唯讀案例中其餘相符的工具仍列為「可執行，數值未核對」，原因見上面該節。

沒有相符的：`apply_table_worksheet` 的讀回內容相符但畫面排版錯（當時的腳本只比文字內容）；`apply_command_batch` 因腳本的比對問題沒有跑到套用。

### 批次寫入的範圍

以下「實測」指先前四個提交的結果，用的是 Tapir 3.0.0。之後改動的樓層標高、宿主牆與 Zone 樓層判斷，見[第十輪的範圍](#第十輪的範圍)。

之後（2026-12-30）新元件的樓層改為一律寫明、寫入後讀回，見「待重測」一節。下面「依高程」「依目前樓層」與「部分元件寫明樓層」的項目，記錄的是當時的做法，現在沒寫明樓層的批次會在試跑前拒絕。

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
- 門窗建在所屬牆的樓層，水平移動的複本建在來源元件的樓層。預覽現在會顯示門窗宿主牆的樓層，複本仍不顯示。
- 目前樓層改變、同一批只有部分元件寫明樓層、3D 視窗在前時切換樓層，都會拒絕。每個新元件都寫明樓層時，切換後仍可套用。

使用時要知道：

- 複本不會列在 `created`，也沒有核對，因為 Tapir 不回傳複本的 GUID。回應會以 `copies_not_checked` 說明；這個說明是 5fe3dfe 之後加的，第十輪已實測。
- `property_changes` 也會列出新值與舊值相同的寫入。
- 在目前看不見的樓層建立元件，Archicad 會跳出提示視窗並停住，要由使用者按「繼續」。指令可能逾時，不可重送，請先檢查模型。

沒有測到：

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
