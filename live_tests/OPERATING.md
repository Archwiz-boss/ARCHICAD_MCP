# Archicad 28 實機測試

腳本還沒在實機跑過。本目錄的離線驗證使用 `tests/fake_archicad.py`。

## 執行方式

從 repo 根目錄執行。先用 `--list` 離線查案例與前置條件。每個 `--tool` 選一支工具，可以重複指定。

```powershell
uv run python -m live_tests --list
uv run python -m live_tests
uv run python -m live_tests --tool find_tall_walls --tool get_grids
uv run python -m live_tests --write --tool apply_zone_heights --tool apply_text_edits
```

在 Windows 只開一個 Archicad 28 執行個體，裝好 Tapir 3.0.0 以上，開啟已儲存的單人 `.pln` 測試專案並停在平面圖。檔名須含 `MCP測試`。請先另存一份可丟棄的測試副本再跑寫入案例，測試期間保持專案與畫面狀態，不要編輯副本。

腳本檢查 Windows 行程數量、連線數量、版本、檔名與前景視窗類型。唯讀是預設。使用 `--write` 後才跑寫入案例，選到預覽或套用名稱都會選取同一組案例。腳本先核對目標、原值和預覽，再請操作者逐份輸入 `APPLY` 核准。套用只交連接埠與預覽回傳的一次性 `plan_token`，不重填參數；腳本限制 Tapir 只能派送與核准內容一致的一筆修改，所以工具依預覽存下的內容送出別的東西時會被擋下。腳本會獨立讀回，並用同一張 `plan_token` 再套用一次，確認被拒絕且沒有送出第二筆修改。寫入有疑義時就停止剩下的案例。

寫入留在當前未存檔的副本。要重跑，可在 Archicad 手動復原本次核准的變更，或由操作者重新開啟乾淨副本。腳本只讀取視窗類型，所有視窗操作、存檔、啟動與關閉均由操作者處理。

## 建立測試模型

`scenarios.py` 是案例資料，逐項列出輸入、預期的來源、驗收欄位與絕對容許差。用虛構資料準備模型，可先挑具備前置條件的工具跑。沒有對應模型的工具可先不選。案例以測試模型的固定值，以及直接從官方 JSON API 或 Tapir 取得的資料核對。準備模型時可依下表分工，精確的名稱、數值與條件見 `--list` 及案例資料。

| 模型內容 | 涵蓋工具 |
| --- | --- |
| index 0 的 `MCP-LIVE-01` 樓層、一個 6 × 4 m 的矩形 Zone、兩道直牆、兩個探測器物件、一個出風口物件 | `get_model_summary`、`check_zone_area_definitions`、`find_tall_walls`、`get_zone_contents`、`check_detectors_by_zone`、`get_library_part_usage` |
| 一個車位物件、一個 IFC 類別為 IfcBeam 的 Morph、一條 6 m 軸線 | `check_parking_spaces`、`find_ifc_structural_candidates`、`get_grids` |
| 專用材料、未使用圖層、圖層資料夾、分類系統、管線 MEP 表與複雜斷面 | `list_building_materials`、`get_unused_attributes`、`get_attribute_folders`、`get_classification_tree`、`get_mep_preference_tables`、`get_profile_preview` |
| 一個圖紙子集與編號圖紙、一個視圖資料夾與樓層平面視圖 | `get_layout_book`、`list_views` |
| Zone 101 的 Element ID 設為 `MCP-LIVE-ZONE-ID`，固定高度 3 m。純文字的 Element ID 設為 `MCP-LIVE-TEXT-ID`，內容為 `MCP-LIVE-TEXT-OLD` | `preview_zone_heights` → `apply_zone_heights`、`preview_text_edits` → `apply_text_edits` |

要核對面積差異，在屬性管理員加 `MCP-LIVE` 群組，為 Zone 定義兩個面積型屬性 `Area A` 與 `Area B`。填入 24.0 與 23.5 m²。探測器位置以同一張平面圖的專案原點為基準。用 Zone 邊界設定讓第一道牆成為邊界，第二道牆在外側。放在其他地方的軸線、Zone、牆或同名物件會影響案例中的計數。切換工作環境、模板、語言或 Tapir 版本後，若出現差異，先核對測試模型的實際設定與 API 回覆。

## 記錄與待補範圍

每次執行會在 Git 忽略的 `live_tests/reports/` 寫出同名的 JSON 與 Markdown，列出四種判定、案例輸入、預期、讀回與沒測的原因。未宣告的模型文字會隱去，專案名稱、本機路徑、原始錯誤訊息與 `plan_token` 不寫入記錄。結束碼 `0` 表示沒有比對差異或執行失敗，仍可有「沒測」。`1` 表示至少一個案例不符，`2` 表示執行失敗或安全閘門停止。

報告中的待補工具清單來自工具註冊表，會標記本批尚缺固定案例的唯讀工具、需要另外核對畫面的工具，以及需要專用副本與讀回方案的其他寫入工具。本批也還缺內建 Zone 面積扣除規則、完整未使用庫件及屬性清查、多種 MEP 表和斷面外觀核對。版本宣告 `get_version_support` 由既有離線測試涵蓋。`docs/version-support.md` 的更新由維護者評估實機記錄後另行處理。

既有 `tests/test_live_ac28.py` 仍是離線回歸測試，後續可另案改名。CI 只執行 `tests/` 內使用假 gateway 的測試。此目錄由維護者手動執行，wheel、`.mcpb` 與 `plugin/` 的建置範圍均不包含它。
