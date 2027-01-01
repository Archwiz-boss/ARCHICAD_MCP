<p align="center">
  <a href="https://mcp.archwiz.net/"><img src="docs/img/readme/banner.png" alt="Archwiz Bridge：讓 AI，走進 Archicad 的流程。右側示範把 1F 房間從 101 重新編號的預覽，資料為示意" width="100%"></a>
</p>

<p align="center">
  <a href="https://mcp.archwiz.net/"><img src="docs/img/readme/btn-site.svg" alt="開啟知識站" height="44"></a>
  <a href="https://mcp.archwiz.net/install.html"><img src="docs/img/readme/btn-install.svg" alt="安裝說明" height="44"></a>
  <a href="https://mcp.archwiz.net/tools.html"><img src="docs/img/readme/btn-tools.svg" alt="工具列表" height="44"></a>
  <a href="https://mcp.archwiz.net/versions.html"><img src="docs/img/readme/btn-versions.svg" alt="版本支援" height="44"></a>
  <a href="README.en.md"><img src="docs/img/readme/btn-readme-en.svg" alt="Read this README in English" height="44"></a>
</p>

<p align="center">
  <a href="https://github.com/Archwiz-boss/ARCHICAD_MCP/actions/workflows/ci.yml"><img src="https://github.com/Archwiz-boss/ARCHICAD_MCP/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI 狀態" height="24"></a>
  <a href="CHANGELOG.md"><img src="docs/img/readme/badge-version.svg" alt="目前版本" height="24"></a>
  <a href="docs/version-support.md"><img src="docs/img/readme/badge-archicad.svg" alt="支援的 Archicad 版本" height="24"></a>
  <a href="docs/version-support.md"><img src="docs/img/readme/badge-live-28.svg" alt="Archicad 28 實機測試通過的工具數" height="24"></a>
  <a href="https://github.com/ENZYME-APD/tapir-archicad-automation"><img src="docs/img/readme/badge-tapir.svg" alt="最低 Tapir 版本" height="24"></a>
  <a href="LICENSE"><img src="docs/img/readme/badge-license.svg" alt="授權" height="24"></a>
</p>

# Archwiz Bridge

Archwiz Bridge 是供 Graphisoft® Archicad® 軟體使用的開源 MCP 伺服器，讓 AI 在 Archicad 裡完成具體的建築工作流。本專案是 [BIM_MCP_study](https://github.com/shuotao/REVIT_MCP_study) 的 Archicad 對應版：同樣用「domain SOP + skill + 具名工具」三層，把建築師的作業方法交給 AI 執行。

> **狀態：0.20.0，所有批次完成，Archicad 28 部分工具通過實機測試。** 第一批 6 個、第二批 15 個、第三批與評估項 20 個工作流（加上批次寫入閘門與官方 API 補充工具，共 81 支工具）已完成。Archicad 28（Windows）有 27 支通過，8 支可以執行但數值未核對，46 支待重測。待重測的是：高度比檢討（`check_height_ratio`，新增，只有離線測試）；高度比檢討圖（`preview_height_ratio_drawings`、`apply_height_ratio_drawings`），新增的工具，只有離線測試；綠建材查詢（日期解析變更，只有離線測試）；內外牆候選（`check_wall_orientation`），改為陽台、露台視為室外，並另列部分是外牆的牆，只有離線測試；出圖前缺漏檢查（`check_issue_readiness`），新增的工具，只有離線測試；高牆索引（`find_tall_walls`），改了排除房間的處理，只有離線測試；隔間牆算量（`get_wall_takeoff`），加了超過相鄰 Zone 頂部的清單，並扣除別層始位的宿主門窗，只有離線測試；逐區算量（`get_zone_takeoff`），加了各室淨高，只有離線測試；外部開口（`get_exterior_openings_by_zone`），加上依開啟方式套用自然排煙係數的選項，只有離線測試；工作圖表格（預覽與套用），實機上文字低一格，已改為指定文字錨點，修正後只有離線測試；批次寫入（`preview_command_batch`、`apply_command_batch`），改了套用方式與新元件樓層規則後，實機案例因比對腳本出錯沒有跑到套用；步行距離（`check_walking_distance`），實機案例只有一扇門，沒有測到阻斷未指定的單側外門；粉刷代碼（`check_finish_codes`、`preview_finish_code_remap`、`apply_finish_code_remap`），改了 `+` 串接、含空白代碼的拆解與改號方式，只有離線測試；建立軸線（`preview_create_grids`、`apply_create_grids`），預設字母改為略過 I、O 並在 Z 之後接 AA，只有離線測試；門窗編號重複（`check_duplicate_marks`），改了編號正規化與判定方式（現在預設同號不同類型才算），只有離線測試；Zone 重新編號（預覽與套用），指定自訂號碼屬性時誤讀內建號碼，已改為讀實際寫入的屬性，修正後只有離線測試；綠建材寫入（預覽與套用），沒給效期或把判定日期設在過去時沒有擋下過期標章，已修正，修正後只有離線測試；文字批次修改（預覽與套用），沒給樓層時會處理圖冊或工作圖的文字，已改為只處理模型文字，修正後只有離線測試；讀 DXF 柱外框（`read_dxf_columns`），沒有封閉或不是直角的四點折線會當成矩形柱，已改為不認，修正後只有離線測試；讀 DXF 梁與建梁（`read_dxf_beams`、`preview_create_beams`、`apply_create_beams`），加上雙線配對、梁號對尺寸表與每支梁自己的斷面，建梁在同位置已有梁時預設不建，只有離線測試；建柱（`preview_create_columns`、`apply_create_columns`）改為拒絕不是有限數的尺寸與座標，同位置已有柱時預設不建，只有離線測試；梁頂對齊樓板（`preview_beam_slab_alignment`、`apply_beam_slab_alignment`），實測後改寫了對齊方式、結構樓板篩選與取樣，只有離線測試；停車位檢查（`check_parking_spaces`），無障礙車位的長度改用自己的預設值 6.0 m（原本和一般車位共用 5.5 m），只有離線測試；視圖放上圖紙（`preview_place_views`、`apply_place_views`），改為預覽時讀圖紙上原有的圖並跳過會重疊的格子，只有離線測試；剖面批次建立（`preview_wall_sections`、`apply_wall_sections`），編號改為預設照平面位置由左到右、由上到下，只有離線測試；房間淨寬、淨深標註（`preview_room_clear_dimensions`、`apply_room_clear_dimensions`），新增的工具，只有離線測試；立面板（`preview_facade_panels`、`apply_facade_panels`），改為同位置已有板件時預設不建，只有離線測試；圖層顯示（`preview_layer_visibility`、`apply_layer_visibility`），預覽改為綁定最前面那一個視窗，只有離線測試。寫入工具的套用只交連接埠與預覽憑證（`plan_token`），上列待重測以外的已用 Tapir 3.2.0 重測通過，每支只測一組小型案例，這次沒有測復原。牆厚標註（預覽與套用）在複合牆上標到的是核心厚度，不是總厚；預覽會標出複合牆與預期的標註值，套用後讀回數字核對，數字不同或無法核對都不算成功，已用 Tapir 3.2.0 重測通過，其中讀回數字不同與讀取失敗的處理只有離線測試。2026-12-30 重測的案例用 Tapir 3.2.0；其他工具的完整實測多用 Tapir 3.0.0，3.2.0 只抽測過。Archicad 25、26、27、29 與 macOS 只跑過離線測試。逐支結果見 [docs/version-support.md](docs/version-support.md)。

## 架構

```text
AI Client (Claude Code / Claude Desktop / Codex / Gemini CLI / VS Code)
  -> stdio
archwiz-bridge (Python, 本 repo)
  -> multiconn_archicad
  -> Archicad 官方 JSON API + Tapir Add-On
  -> Archicad 25–29 (Windows / macOS)
```

| 層 | 位置 | 用途 |
|---|---|---|
| Domain | `domain/*.md` | 建築作業 SOP、法規、算式。人和 AI 都讀，以繁體中文為主；OKF v0.3 格式 |
| Skill | `.claude/skills/*/SKILL.md` | AI 工作流：先呼叫哪些工具、怎麼核對 |
| Principles | `principles/*.md` | 原則、skill 撰寫標準、工具能力邊界、session 防呆、QA 清單、正反教材 |
| Tool | `src/archicad_study_mcp/tools/` | 具名 MCP 工具，每支都在 `tools/registry.py` 登記讀寫等級 |

和 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的分工：那邊是通用指令引擎（AI 自己從 Tapir 指令中挑），本專案是工作流層（每支工具對應一個建築作業）。兩者可以在同一個 MCP client 裡並行使用。

## 安裝

### 最快方式：直接貼給 AI Agent 幫你裝

如果你使用 Claude Code、Codex、Cursor、Gemini CLI 或其他支援終端機的 AI Agent，把下面這段貼給它，即可自動完成 clone、Tapir Add-On 安裝與 MCP server 設定：

```text
請幫我安裝並設定 https://github.com/Archwiz-boss/ARCHICAD_MCP.git ：
1. 把這個 repo clone 到本機，並完成 Python 環境同步（uv sync）
2. 檢查我電腦上安裝的 Archicad 版本（25–29），下載並安裝對應的 Tapir Add-On（3.0.0 以上）
3. 把 archwiz-bridge MCP server 設定到我正在使用的 AI client，指向剛 clone 下來的本機 repo
4. 完成後帶我做第一次連線測試（list_archicad_instances）
請依照該 repo 的 docs/install.md 執行；需要我輸入密碼、點選安裝程式或重開 Archicad／client 時再提醒我。
```

> **給 AI Agent 的提示**：完整的環境檢查、Tapir 安裝程式參數、各 client 設定路徑與驗證步驟都在 [docs/install.md](docs/install.md)。

### 手動安裝：Clone 本 repo（推薦）

需求：Archicad 25–29（開著要處理的專案）、[Tapir Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 3.0.0 以上、[Git](https://git-scm.com/)、[uv](https://docs.astral.sh/uv/getting-started/installation/)。

建議把整個 repo clone 到本機，這樣 AI 才能同時讀到 57 份 `domain/` SOP、46 支 `.claude/skills/`、`principles/` 與內建的 `.mcp.json`：

```bash
git clone https://github.com/Archwiz-boss/ARCHICAD_MCP.git
cd ARCHICAD_MCP
uv sync
```

- **Claude Code**：直接開啟 `ARCHICAD_MCP` 資料夾即可使用內建的 `.mcp.json`（代號維持 `archicad-study`，讓既有的工具允許清單繼續有效）。
- **Claude Desktop／其他 MCP client**：將 `<repo>` 換成 clone 下來的絕對路徑，加入 `mcpServers`：

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uv",
      "args": ["--directory", "<repo>", "run", "archwiz-bridge"]
    }
  }
}
```

### 免 clone 快速試用（僅 MCP 工具）

若暫時不需要本機的 `domain/` 與 `skills/`，只想透過 `uvx` 直接啟動 MCP server（仍需要 Git 與 uv；`--with ezdxf` 供 3 支讀 DXF 的工具使用，用不到可以拿掉）：

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uvx",
      "args": ["--with", "ezdxf", "--from", "git+https://github.com/Archwiz-boss/ARCHICAD_MCP", "archwiz-bridge"]
    }
  }
}
```

已經裝過的使用者不必改設定：舊指令 `archicad-study-mcp` 與代號 `archicad-study` 都繼續可用，見[從舊名稱升級](docs/install.md#從舊名稱升級)。

開啟 Archicad 後問 AI：「列出目前開著的 Archicad 專案」。

Tapir 安裝程式、各 client 設定檔位置、macOS、DXF 選用套件與疑難排解見 [docs/install.md](docs/install.md)（[線上閱讀](https://mcp.archwiz.net/install.html)）。從 Revit 轉過來的使用者，先看 [名詞與資料對照](domain/archicad-terminology-map.md)。

## 目前的工具

| 工具 | 等級 | 用途 | Skill |
|---|---|---|---|
| `list_archicad_instances` | read | 列出執行中的 Archicad、版本、Tapir 版本、專案名稱與支援狀態 | `archicad-connect` |
| `get_version_support` | read | 支援的 Archicad 版本、最低 Tapir 版本、各版本驗證進度 | `archicad-connect` |
| `list_properties` | read | 依關鍵字找屬性定義 | `element-query` |
| `find_elements` | read | 依類型、filter、樓層或選取列出元素 GUID | `element-query` |
| `get_element_table` | read | 讀取元素屬性值（SI 單位，錯誤逐格保留） | `element-query` |
| `get_stories` | read | 樓層清單與命名解析、報表順序 | `floor-level-ordering` |
| `preview_zone_numbering` | read | Zone 重新編號預覽（Tapir dryRun，不改模型） | `zone-numbering` |
| `apply_zone_numbering` | **write** | 依確認過的預覽寫入，逐筆檢查並讀回核對 | `zone-numbering` |
| `check_wall_orientation` | read | 依 Zone 邊界判定內牆／外牆／部分是外牆的候選，陽台、露台視為室外 | `wall-orientation-check` |
| `highlight_elements_by_value` | visual | 依屬性值暫時高亮，回傳圖例 | `element-coloring` |
| `clear_highlight` | visual | 清除高亮 | `element-coloring` |
| `check_duplicate_marks` | read | 門窗編號重複（預設：同號用在不同類型才算；也可改成同號多個元件就算） | `model-consistency-checks` |
| `check_zone_area_definitions` | read | Zone 兩種面積定義不一致 | `model-consistency-checks` |
| `check_collisions` | read | 兩組元件的碰撞配對，依嚴重度排序，排除熱連結 | `detect-clashes` |
| `count_openings_by_zone` | read | 依兩側 Zone 統計門窗，套用排除規則與分組 | `threshold-opening-takeoff` |
| `get_zone_takeoff` | read | 逐區面積、周長、高度、邊界牆與門窗，推出踢腳、粉刷、體積 | `quantity-takeoff`、`scaffold-takeoff` |
| `get_wall_takeoff` | read | 逐道牆長度、面積、宿主門窗扣除，依屬性篩選與分組 | `partition-takeoff` |
| `get_exterior_openings_by_zone` | read | 各 Zone 外部門窗、開口比率、頂部高度帶面積，可依開啟方式係數算排煙有效面積（待核驗資料） | `building-compliance`、`smoke-exhaust`、`fire-safety-check` |
| `check_parking_spaces` | read | 車位分類計數、低於指定尺寸的車位（待核驗資料） | `parking-check` |
| `preview_zone_heights` | read | 依關鍵字規則預覽 Zone 高度變更（讀取後計算，不改模型） | `batch-room-height` |
| `apply_zone_heights` | **write** | 依確認過的預覽寫入 Zone 高度，逐筆檢查並讀回核對 | `batch-room-height` |
| `preview_text_edits` | read | 預覽文字取代與平移（自動文字不改內容）；圖冊頁與工作圖要逐頁指定（需要 Tapir 3.2.0 以上，只有離線測試） | `text-note-batch` |
| `apply_text_edits` | **write** | 依確認過的預覽修改文字，讀回文字與位置核對；圖冊頁與工作圖另核對格式 | `text-note-batch` |
| `get_layout_book` | read | 圖冊子集、圖紙與母圖，重複與缺漏圖號 | `sheet-management` |
| `list_views` | read | 視圖對應表或專案對應表的視圖清單 | `sheet-management`、`viewport-arrangement` |
| `preview_place_views` | read | 預覽視圖在圖紙上的格狀排列，跳過被原有的圖擋住的格子 | `viewport-arrangement` |
| `apply_place_views` | **write** | 依確認過的預覽建立圖面，讀回並檢查重疊（含圖紙上原有的圖） | `viewport-arrangement` |
| `preview_wall_sections` | read | 預覽有開口牆的平行或垂直剖面與命名，編號由左到右、由上到下 | `wall-section-batch` |
| `apply_wall_sections` | **write** | 依確認過的預覽建立剖面，到專案對應表核對 | `wall-section-batch` |
| `preview_wall_thickness_dimensions` | read | 預覽每道直牆的牆厚尺寸位置 | `auto-dimension` |
| `apply_wall_thickness_dimensions` | **write** | 依確認過的預覽建立牆厚尺寸並讀回 | `auto-dimension` |
| `preview_room_clear_dimensions` | read | 預覽每個 Zone 兩個方向的淨尺寸、兩端的牆或柱，以及不標的原因 | `auto-dimension` |
| `apply_room_clear_dimensions` | **write** | 依確認過的預覽建立房間淨尺寸標註，讀回數值與兩端 | `auto-dimension` |
| `check_detectors_by_zone` | read | 逐 Zone 偵煙探測器數量、探測面積推算、距邊界與出風口（待核驗） | `smoke-detector-check` |
| `find_tall_walls` | read | 高於門檻的牆、關鍵字篩選、排除 Zone、相鄰 Zone | `tall-partition-index` |
| `check_finish_codes` | read | Zone 屬性中的粉刷代碼：跳號、使用數、格式錯誤、缺漏 | `finish-schedule-governance` |
| `preview_finish_code_remap` | read | 粉刷代碼改號預覽（Tapir dryRun） | `finish-schedule-governance` |
| `apply_finish_code_remap` | **write** | 依確認過的預覽改代碼並讀回 | `finish-schedule-governance` |
| `get_model_summary` | read | 依類型、樓層、圖層的元件數量概況 | `qa-review` |
| `check_issue_readiness` | read | 出圖前缺漏：沒有名稱或編號的房間、沒放上圖紙的視圖 | `qa-review`、`sheet-management` |
| `get_library_part_usage` | read | 已放置的圖庫元件與數量、已載入但未使用的元件 | `family-inventory-cleanup` |
| `get_unused_attributes` | read | 各類屬性的總數、使用數與未使用清單 | `family-inventory-cleanup` |
| `list_building_materials` | read | 建築材料的編號、剖切材質與填充、優先序、物理性質 | `batch-material` |
| `get_mep_preference_tables` | read | MEP 尺寸偏好表的尺寸、重複與無效列 | `mep-settings-curation` |
| `preview_beam_slab_alignment` | read | 預覽梁頂對齊結構樓板頂或樓板底的新舊高度，並列出樓板篩選結果與要使用者決定的梁 | `beam-slab-alignment` |
| `apply_beam_slab_alignment` | **write** | 依確認過的預覽改梁高度並讀回 | `beam-slab-alignment` |
| `find_ifc_structural_candidates` | read | 工具與結構 IFC 類型對應、非原生候選 | `ifc-structural-sync` |
| `get_grids` | read | 軸線位置、角度、長度 | `cad-floor-grid-align` |
| `preview_create_grids` | read | 依跨距預覽正交軸網 | `cad-floor-grid-align` |
| `apply_create_grids` | **write** | 依確認過的預覽建立軸線並讀回 | `cad-floor-grid-align` |
| `check_green_material_schema` | read | 檢查 64 個 GreenMaterial_* 屬性是否齊全 | `GM_query`, `GM_inject` |
| `get_green_material_info` | read | 元件上的綠建材資料、依證號彙整、效期 | `GM_query` |
| `preview_green_material_write` | read | 綠建材寫入預覽（Tapir dryRun），標出過期標章 | `GM_inject` |
| `apply_green_material_write` | **write** | 依確認過的預覽寫入，過期標章需明確核准，讀回核對 | `GM_inject` |
| `get_curtain_wall_panels` | read | 帷幕牆面板類別與面板網格 | `curtain-wall` |
| `preview_curtain_panel_pattern` | read | 預覽依重複樣式指定面板類別 | `curtain-wall` |
| `apply_curtain_panel_pattern` | **write** | 依確認過的預覽改帷幕牆樣式中的面板類別並讀回 | `curtain-wall` |
| `preview_facade_panels` | read | 預覽牆面上的造型板件陣列（需要 Tapir 3.2.0 以上） | `facade-generation` |
| `apply_facade_panels` | **write** | 依確認過的預覽建立造型板件 | `facade-generation` |
| `check_walking_distance` | read | 網格最短路徑估算各 Zone 到指定出口的步行距離，可加算到兩座樓梯的重複步行距離（待核驗） | `walking-egress-review` |
| `check_height_ratio` | read | 面前道路分區、3.6 斜線、道路陰影面積與 1.5 規定的檢討資料，只供建築師判斷（離線測試） | `height-ratio-review` |
| `preview_height_ratio_drawings` | read | 預覽把高度比檢討的平面陰影圖與各路剖面斜線圖畫進新工作圖（離線測試） | `height-ratio-review` |
| `apply_height_ratio_drawings` | **write** | 依確認過的預覽建立高度比檢討工作圖，並讀回核對填充、線與文字（離線測試） | `height-ratio-review` |
| `list_layers` | read | 圖層與隱藏、鎖定、線框狀態 | `view-category-visibility` |
| `preview_layer_visibility` | read | 預覽以關鍵字隱藏或顯示圖層 | `view-category-visibility` |
| `apply_layer_visibility` | **write** | 依確認過的預覽改圖層顯示並讀回 | `view-category-visibility` |
| `preview_table_worksheet` | read | 預覽把表格畫進新工作圖 | `excel-to-legend` |
| `apply_table_worksheet` | **write** | 依確認過的預覽建立工作圖表格 | `excel-to-legend` |
| `read_dxf_layers` | read | 本機 DXF 的圖層、實體數量與單位 | `dwg-column-import`, `dwg-beam-import` |
| `read_dxf_columns` | read | DXF 圖層中的柱外框、尺寸、旋轉與柱號 | `dwg-column-import` |
| `read_dxf_beams` | read | DXF 圖層中的梁軸線；雙線可配成中心線與梁寬，梁號可對尺寸表 | `dwg-beam-import` |
| `preview_create_columns` | read | 預覽建立柱 | `dwg-column-import` |
| `apply_create_columns` | **write** | 依確認過的預覽建立柱，讀回斷面、高度與位置核對 | `dwg-column-import` |
| `preview_create_beams` | read | 預覽建立梁，列出每種梁號的尺寸與支數 | `dwg-beam-import` |
| `apply_create_beams` | **write** | 依確認過的預覽建立梁，讀回斷面與軸線核對 | `dwg-beam-import` |
| `preview_command_batch` | visual | 批次寫入試跑：Archicad 執行後還原，列出舊值、新值與回應 | `guarded-batch-write` |
| `apply_command_batch` | **write** | 依確認過的預覽以單一復原步驟寫入並讀回，刪除需明確核准 | `guarded-batch-write` |
| `get_profile_preview` | read | 複雜輪廓的斷面圖（官方 API） | `project-standards-review` |
| `get_attribute_folders` | read | 屬性管理員的資料夾樹、空資料夾與未歸類數量（官方 API，需 27 以上） | `project-standards-review` |
| `get_classification_tree` | read | 分類系統的完整項目與路徑，檢查重複 ID（官方 API） | `project-standards-review` |
| `get_zone_contents` | read | 每個 Zone 的相關元件依類型計數（官方 API，25 也能用） | `zone-contents` |

寫入工具都要先預覽、經使用者確認後才執行。依樓層或類型列出元件的工具，需要平面圖或 3D 視窗在 Archicad 的前景。哪些工具已通過實機測試，見 [docs/version-support.md](docs/version-support.md)。

## 台灣建築知識庫

本 repo 的 `domain/` 放的是在 Archicad 裡怎麼做。台灣法規、建照流程與材料的實務內容，連到這兩個開源知識庫：

- [HJPLUS 台灣建築師知識庫](https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/)（[GitHub](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB)）：建築法規、建築執照、綠建材、施工與顧問方法。內容採 CC BY-SA 4.0，本 repo 只放連結，沒有複製內容。
- [BIM_MCP_study 的 domain](https://github.com/shuotao/REVIT_MCP_study/tree/main/domain)：Revit 端的作業方法，本 repo 的方法大多改寫自這裡。

法規檢討從[建築法規查證入口](domain/building-code-lookup-tw.md)開始。所有法規內容都標示「待核驗」，使用前要核對現行條文。

## 知識站

repo 就是知識站的資料庫。`scripts/gen_site.py` 從 domain、skill、原則、`docs/*.md` 說明、server 註冊的工具、版本矩陣與 CHANGELOG 產生 `docs/` 底下的網頁，每份文件都有自己的頁面，視覺風格延續 archwiz.net 的圖紙語彙。

- 改了 repo 內容，可在本機執行 `python scripts/gen_site.py` 預覽；網頁不放進程式庫，合併到主線時由發佈流程重新產生。CI 會檢查網站能完整產生、連結與圖片不斷。
- 另一個獨立產品：[Archwiz Platform 介紹頁](https://mcp.archwiz.net/platform.html)。
- 推上 `main` 後，`.github/workflows/pages.yml` 會重新產生網站並發布到 [mcp.archwiz.net](https://mcp.archwiz.net/)。

## 開發

```bash
uv run --with pytest --with pyyaml --with markdown==3.7 pytest -q
uv run --with pyyaml python scripts/validate_okf.py
uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py --check
python3 scripts/check_public_safety.py
```

AI 開發規則見 [CLAUDE.md](CLAUDE.md)。BIM_MCP_study 70 支 skill 的轉譯對照與批次規劃見 [docs/skill-mapping.md](docs/skill-mapping.md)。想把 Archicad 的成果回貢獻到 BIM_MCP_study，見 [docs/contributing-upstream.md](docs/contributing-upstream.md)。

## English

[Read the full English README](README.en.md) · [Archicad 中英文術語對照](README.en.md#archicad-terminology)

## 致謝

- [BIM_MCP_study](https://github.com/shuotao/REVIT_MCP_study)：作業方法與三層架構的來源。57 份 domain 中有 53 份在 `sources` 標了對應的上游檔案，其餘 4 份是本專案新增的。
- [Tapir Archicad Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) 與 [multiconn_archicad](https://github.com/SzamosiMate/multiconn_archicad)（皆為 MIT）：連接 Archicad 的依賴套件，本 repo 沒有複製它們的程式碼。

- [HJPLUS 台灣建築師知識庫](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB)（內容 CC BY-SA 4.0）：台灣建築實務的延伸閱讀。
- [第三方聲明](THIRD_PARTY_NOTICES.md)：哪些內容來自上游，以及各專案自述的授權。

## 隱私與資安

- [隱私權說明](docs/privacy.md)：伺服器不蒐集、不回傳使用資料；模型資料會交給你自己選的 AI 用戶端與模型。
- [資安回報](SECURITY.md)：用 GitHub 私下回報弱點。

## 商標

Graphisoft 與 Archicad 是 Graphisoft SE 的註冊商標。其他名稱可能是各自所有人的商標。

Archwiz Bridge 是獨立的開源專案，供 Archicad 軟體使用，與 Graphisoft SE 沒有隸屬關係，也未經其授權、贊助、背書或核准。文中的 Tapir、Revit 與各 AI 用戶端名稱只用來說明來源與相容性，不代表隸屬、贊助或背書關係。

## License

MIT
