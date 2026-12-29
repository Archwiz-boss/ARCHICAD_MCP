# Archicad 版本支援

正本是 `src/archicad_study_mcp/versions.py`，本頁只記錄驗證證據。

| Archicad | Windows | macOS | 驗證等級 | 證據 |
|---|---|---|---|---|
| 25 | 未驗證 | 未驗證 | offline | — |
| 26 | 未驗證 | 未驗證 | offline | — |
| 27 | 未驗證 | 未驗證 | offline | — |
| 28 | 部分工具通過 | 未驗證 | partial-windows | [2026-12-22 至 12-29 實測](#archicad-28-實測結果) |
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
- 第九輪（2026-12-29）用新建的小型測試模型（3 個樓層、虛構資料）重測 commit 08348b5 的 `get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_wall_takeoff`，三支都和手算相符，改回通過。範圍見[第九輪的範圍](#第九輪的範圍)。
- 批次寫入的 2 支另外在四個提交上分段測試：d978fa8、b2ef7e2、66fe975、5fe3dfe，全部符合預期，當時改為通過。之後又改了樓層標高、宿主牆與 Zone 樓層的判斷，先改回待重測，再由第十輪重測。範圍見[批次寫入的範圍](#批次寫入的範圍)。
- 第十輪（2026-12-29）用 **Tapir 3.2.0** 重測 commit 1825795 的 `preview_command_batch`、`apply_command_batch`，指定的 10 項全部通過，改回通過。範圍見[第十輪的範圍](#第十輪的範圍)。
- 第十一輪（2026-12-29）用 **Tapir 3.2.0** 重測建柱、建梁、軸線、立面板、牆厚標註、放置視圖、綠建材寫入共 14 支（commit 9b5e6f4，綠建材另在 6852e2b 重跑）。12 支改回通過，牆厚標註 2 支因複合牆的標註值不對，維持待重測。範圍見[第十一輪的範圍](#第十一輪的範圍)。

第一輪到第九輪與先前四次批次測試用的都是 Tapir 3.0.0。Tapir 3.2.0 只測過第十輪的 2 支與第十一輪的 14 支，其他工具沒有用 3.2.0 重測。

### 通過（54 支）

讀取結果與已知答案一致，或寫入後讀回正確：

`list_archicad_instances`、`find_elements`、`list_layers`、`get_wall_takeoff`、`check_collisions`、`check_finish_codes`、`check_green_material_schema`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`preview_zone_heights`、`apply_zone_heights`、`preview_zone_numbering`、`apply_zone_numbering`、`preview_finish_code_remap`、`apply_finish_code_remap`、`preview_beam_slab_alignment`、`apply_beam_slab_alignment`、`check_wall_orientation`、`get_green_material_info`、`preview_wall_sections`、`apply_wall_sections`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`、`preview_text_edits`、`apply_text_edits`、`preview_layer_visibility`、`apply_layer_visibility`、`preview_table_worksheet`、`apply_table_worksheet`、`count_openings_by_zone`、`check_walking_distance`、`get_stories`、`list_properties`、`get_element_table`、`check_duplicate_marks`、`highlight_elements_by_value`、`clear_highlight`、`get_zone_takeoff`、`get_exterior_openings_by_zone`、`preview_command_batch`、`apply_command_batch`、`preview_create_columns`、`apply_create_columns`、`preview_create_beams`、`apply_create_beams`、`preview_create_grids`、`apply_create_grids`、`preview_facade_panels`、`apply_facade_panels`、`preview_place_views`、`apply_place_views`、`preview_green_material_write`、`apply_green_material_write`

有些情境沒有測到：

- 依類型列出元件的工具，需要平面圖或 3D 視窗在前景；前景是其他視窗時會停止並提示。
- `apply_curtain_panel_pattern`：沒有測手動改過的框料、多段帷幕牆，以及預覽就該擋下的情況。
- `apply_wall_sections`：剖面的高度限制正確，但放到圖紙上的圖面高度沒有變小，原因未查。
- `apply_table_worksheet`：文字是否看得見，用 API 的可見性篩選確認，沒有用眼睛確認。
- `check_walking_distance`：距離是網格估算。以直線距離下限、不同格子大小、新舊版比較與追蹤路徑確認，沒有用量測工具逐一核對。前後兩層牆各有一扇門的情況只有離線測試。Zone 只有一部分走不到時，目前和完全沒有路徑顯示同樣的訊息，之後會改成分開列出。
- `check_wall_orientation`：真實樓層的結果沒有逐一核對。
- `get_exterior_openings_by_zone`：高度帶的跨樓層換算與錨定方式只用窗、直牆核對，沒有測門、斜牆與牆頂連結樓層的牆。換算用的樓層標高只在公制專案實測，英制專案未實測。真實樓層的結果沒有逐一核對。
- `get_zone_takeoff`：用關鍵字排除重疊 Zone 中的一個，只用模擬名稱測過。真實模型裡每一對的兩個 Zone 名稱相同，關鍵字無法只排除其中一個，要先在 Archicad 改名或刪除。真實樓層的結果沒有逐一核對。

下列工具仍標為通過，但有些行為是在實機測試之後才改的，或實機沒有遇到，**這些部分只有離線測試**：

- 建柱、建梁、軸線、立面板、放置視圖、綠建材寫入：寫入中斷時的數量回報，以及綠建材欄位讀取失敗時的拒絕。
- `count_openings_by_zone`：天窗的各 Zone 數量，以及沒有 ID 或圖庫元件名稱的門窗分組。
- `get_green_material_info`：整列讀取失敗的元件改計入「資料不明」；部分欄位讀不到時的合併。
- `highlight_elements_by_value`：輸入的文字剛好等於圖例「其他」那一列時，分開顯示。
- `count_openings_by_zone`、`get_exterior_openings_by_zone`、`get_zone_takeoff`：關聯資料或元件清單的 GUID 大小寫不同時，仍視為同一個元件。兩側同一個 Zone 的開口清單超過 300 筆時截短。
- `get_exterior_openings_by_zone`：有一樘算不出來時整區高度帶留空，以及讀不到 Zone 頂部標高、樓層標高，或缺寬、缺高、缺窗台高度的開口。
- `get_zone_takeoff`：同一道牆另有開口缺少 Zone 關係時，相關工項留空。
- `get_exterior_openings_by_zone`、`get_zone_takeoff` 的別層開口清單：開口的始位樓層是別層，但 Archicad 仍把它關聯到這一層的 Zone；缺資料而無法判斷高度；讀不到 Zone 頂部標高時，改用底部偏移加高度，並以上方最近的樓層線或再加地板厚度為上限；清單需要的讀取失敗時回傳 null 與原因，主要結果照常回傳。
- `get_exterior_openings_by_zone`、`get_zone_takeoff` 的警告：開口、Zone 或開口所在的牆讀不到，Zone 缺底部偏移，隱藏圖層的檢查失敗。
- `get_zone_takeoff`、`get_exterior_openings_by_zone`、`get_wall_takeoff`：開口尺寸或 Zone 高度不是有限數值（例如 NaN）時視為缺值。

### 可執行，數值未核對（19 支）

指令正常回應，但沒有獨立核對數值：

`get_version_support`、`get_model_summary`、`check_zone_area_definitions`、`check_parking_spaces`、`find_tall_walls`、`list_building_materials`、`get_unused_attributes`、`get_mep_preference_tables`、`get_attribute_folders`、`get_classification_tree`、`get_profile_preview`、`get_layout_book`、`list_views`、`get_grids`、`find_ifc_structural_candidates`、`get_library_part_usage`、`get_zone_contents`、`get_curtain_wall_panels`、`check_detectors_by_zone`

- `check_detectors_by_zone` 只測到「數量不足」，沒有測到距離檢查。
- `check_parking_spaces`、`find_tall_walls` 這一輪改了讀不到屬性時的處理。`find_tall_walls` 新舊版在實機比較過，有填值的結果相同，但數值沒有逐一核對；第八輪的模型沒有車位；之後另放 6 個車位補測，分組、數量與寬長不足都和手算相同，熱連結與讀不到尺寸的車位沒有測到，所以維持未核對。

### 待重測（2 支）

`preview_wall_thickness_dimensions`、`apply_wall_thickness_dimensions` 在第十一輪實測，單次使用、改設定後拒絕、移動牆或改牆厚後拒絕、換專案拒絕與復原都符合預期，但**複合牆的標註值不對**，所以維持待重測：

- 複合牆的標註量到的是核心厚度，不是總厚，參考線在六種位置（外側、中心、內側、核心外側、核心中心、核心內側）都一樣。總厚 0.287 m、核心 0.100 m 的牆都標成 0.100；總厚 0.300 m、核心 0.250 m 的牆標成 0.250。兩個量測點落在核心的外側面與內側面。
- 單一材料牆的三種位置（外側、中心、內側）標註值都等於牆厚。
- 實測當時的工具預覽只寫總厚，套用後只核對標註有建立，不核對標註值，所以仍回報成功。直接呼叫 Tapir 3.2.0 的同一個指令，結果相同。
- 之後的修改**只有離線測試**：預覽列出每道牆的預期標註值，標出複合牆會標核心厚度，算不出來或沒實測過的牆（含多層核心）寫明不明；套用後用 Tapir 的 GetDimensionData 讀回數字，和預期不同，或已建立但未核對，都會列出、不算成功。Tapir 3.0.0 沒有實機比對。**實機重測前，套用後仍請人工核對標註值。**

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

### 批次寫入的範圍

以下「實測」指先前四個提交的結果，用的是 Tapir 3.0.0。之後改動的樓層標高、宿主牆與 Zone 樓層判斷，見[第十輪的範圍](#第十輪的範圍)。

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
