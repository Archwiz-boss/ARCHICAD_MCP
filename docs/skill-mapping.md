# BIM_MCP_study Skill → Archicad 對照盤點

2026-12-21 · 基準：BIM_MCP_study `main` 的 70 支 skill、Tapir 3.0.0（846 個指令）、Archicad 官方 JSON API（73 個指令，取自 `multiconn_archicad` 0.11.2）。

分級沿用 BIM_MCP_study 的 [`domain/archicad-portability-matrix.md`](https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-portability-matrix.md)：

- **A 可直接共用**：處理知識、文件或資料，不碰模型物件。
- **B 需要 adapter**：方法可共用，工具、識別碼、單位要轉譯。B 不等於已支援。
- **C 綁定 Revit**：沒有獨立的 Archicad 設計前不轉。

「上游狀態」欄是 BIM_MCP_study 已有的判斷或實機證據；標 *新分級* 的是本次首次分級，尚未經上游確認。

**Tapir 指令名稱只代表「有對應入口」，不代表行為已驗證。** Tapir 有 92 個指令的說明提到版本限制，每支工具都要在 AC25–29 分別確認。

**實機驗證狀態不寫在本文件。** 下面的「已實作」只表示功能寫好了。哪些工具實測過、用什麼版本、哪些情境沒有測到，見 [version-support.md](version-support.md)；程式端正本是 `src/archicad_study_mcp/versions.py` 的 `LIVE_TOOLS`。

## 第一批（6 支，0.2.0 已實作）

挑選原則：已有上游實機證據或方法簡單、以唯讀為主、Tapir 有直接入口、對台灣事務所日常有用、能當後續工作流的地基。

| 順序 | Skill | 分級 | Archicad 路線 | 預定工具 | 寫入 |
|---:|---|:-:|---|---|:-:|
| 1 | `element-query` | B | `GetElementsByType`、`GetPropertyValuesOfElements`、`GetAllProperties`；探索→對齊→擷取三階段照搬 | `find_elements`、`get_element_table`、`list_properties` | 否 |
| 2 | `floor-level-ordering` | A | Story 名稱正規化與排序（`GetStoryInfo`），純演算法 | `get_stories`（含排序鍵） | 否 |
| 3 | `room-numbering` | B | Room → Zone、Level → Story；`IsEditable` 過濾 → dry-run → `SetPropertyValuesOfElements` → 逐筆 `executionResults` + read-back | `preview_zone_numbering`、`apply_zone_numbering` | 是，需預覽確認 |
| 4 | `wall-orientation-check` | B | Zone 的 `wallParts` 關係（`GetRelationsOfElements`，可批次），只產出「候選」 | `check_wall_orientation` | 否 |
| 5 | `element-coloring` | B | `HighlightElements` 暫態高亮；property 值分組前先處理格式化字串的單位陷阱 | `highlight_elements_by_value`、`clear_highlight` | 否（暫態） |
| 6 | `model-consistency-checks` | B *新分級* | 門窗編號重複（`GetPropertyValuesOfElements`）、Zone 面積定義不一致（計算面積 vs 被測量面積） | `check_duplicate_marks`、`check_zone_area_definitions` | 否 |

實作補充：Zone 編號的預覽直接用 Tapir 3.0 `SetPropertyValuesOfElements` 內建的 `dryRun`，不另外模擬；牆內外判定用 `GetRelationsOfElements` 每批 50 個 Zone 取 `wallParts`。

第 3 支是第一批唯一的寫入工具，用來把「預覽 → 確認 → 寫入 → read-back」這條路先做成共用元件，之後的寫入工具都沿用。

## 第二批分小批（2026-12-21 起）

第二批 17 支分成五個小批次，每批完成就推上 `main` 並升一個 minor 版本。

| 小批 | Skill | 工具 | 狀態 |
|---|---|---|---|
| 2a 碰撞與門窗 | `detect-clashes`、`threshold-opening-takeoff` | `check_collisions`、`count_openings_by_zone` | 0.3.0 已實作 |
| 2b 算量 | `quantity-takeoff-excel`（本 repo 名為 `quantity-takeoff`）、`partition-takeoff`、`scaffold-takeoff` | `get_zone_takeoff`、`get_wall_takeoff` | 0.4.0 已實作；寫入既有 Excel 不在這一批（後來由 3f 的 `excel-workbook-update` 處理） |
| 2c 法規檢討 | `building-compliance`、`fire-safety-check`、`smoke-exhaust`、`parking-check` | `get_exterior_openings_by_zone`、`check_parking_spaces` | 0.5.0 已實作；輸出一律待核驗；鄰地距離、淨高、走廊不支援 |
| 2d 寫入與資料 | `batch-room-height`、`text-note-batch`（`GM_query`、`GM_inject` 延後） | `preview_zone_heights`、`apply_zone_heights`、`preview_text_edits`、`apply_text_edits` | 0.6.0 已實作；GM 兩支移到 3d |
| 2e 圖紙 | `sheet-management`、`viewport-arrangement`、`auto-dimension`、`wall-section-batch` | `get_layout_book`、`list_views`、`preview_place_views`、`apply_place_views`、`preview_wall_sections`、`apply_wall_sections`、`preview_wall_thickness_dimensions`、`apply_wall_thickness_dimensions`、`preview_room_clear_dimensions`、`apply_room_clear_dimensions` | 0.7.0 已實作，房間淨寬、淨深之後補上；圖號改號與重排、裝箱排版、軸線串接尺寸不在範圍內 |

## 第三批分小批（2026-12-21 起）

使用者當時決定所有批次做完再進行實機驗證；實測結果見 [version-support.md](version-support.md)。

| 小批 | Skill | 工具 | 狀態 |
|---|---|---|---|
| 3a 檢討 | `smoke-detector-check`、`tall-partition-index`、`finish-schedule-governance`、`qa-review` | `check_detectors_by_zone`、`find_tall_walls`、`check_finish_codes`、`preview_finish_code_remap`、`apply_finish_code_remap`、`get_model_summary`、`check_issue_readiness` | 0.8.0 已實作；梁下距離、區格未檢查 |
| 3b 屬性與圖庫 | `batch-material`、`family-inventory-cleanup`、`mep-settings-curation` | `get_library_part_usage`、`get_unused_attributes`、`list_building_materials`、`get_mep_preference_tables` | 0.9.0 已實作；全部唯讀，刪除與改表留給 Archicad 對話框，白模改走圖形取代 |
| 3c 結構與對位 | `beam-slab-alignment`、`ifc-structural-sync`、`cad-floor-grid-align` | `preview_beam_slab_alignment`、`apply_beam_slab_alignment`、`find_ifc_structural_candidates`、`get_grids`、`preview_create_grids`、`apply_create_grids` | 0.10.0 已實作；IFC 候選改建原生、讀 DWG 內容不做 |
| 3d 綠建材 | `GM_query`、`GM_inject`（`GM_import`、`GM_set`、`GM_update` 沿用上游） | `check_green_material_schema`、`get_green_material_info`、`preview_green_material_write`、`apply_green_material_write` | 0.11.0 已實作；資料流定為「Archicad 自訂屬性沿用上游 v5 欄位名」，屬性由使用者建立；不收錄 TABC 資料 |
| 3e 幾何與路徑 | `curtain-wall`、`facade-generation`、`walking-egress-review` | `get_curtain_wall_panels`、`preview_curtain_panel_pattern`、`apply_curtain_panel_pattern`、`preview_facade_panels`、`apply_facade_panels`、`check_walking_distance` | 0.12.0 已實作；立面只做平板方塊；步行距離為網格近似，不繪製路徑；可加算重複步行距離 |
| 3f 其餘 | `revit-excel-workbook-update`（本 repo 名為 `excel-workbook-update`）、評估 4 支：`view-category-visibility`、`excel-to-legend`、`dwg-column-import`、`dwg-beam-import` | `list_layers`、`preview_layer_visibility`、`apply_layer_visibility`、`preview_table_worksheet`、`apply_table_worksheet`、`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`preview_create_columns`、`apply_create_columns`、`preview_create_beams`、`apply_create_beams` | 0.13.0 已實作；評估 4 支翻案為可轉；共用工具類 4 支（`claude-md-sync`、`domain-diagram`、`hj-pr-proposal`、`loop-up`）屬上游 repo 流程，不轉 |

2a 補充：Tapir 3.0 的 `GetDetailsOfElements` 有 `hotlinkId`，可以直接判斷元件是否來自熱連結，所以上游擔心的「熱連結歸屬」改成預設排除、使用者要求才納入。門窗兩側的 Zone 取自 `GetRelationsOfElements` 的 `openingRelations`。

## 第二批候選（2026-12-21 的評估紀錄）

以下是盤點當時的判斷，所列項目後來都已在第二、三批實作，範圍見上面各批的表。

| Skill | 分級 | Archicad 路線 | 當時延後的理由與後來的版本 |
|---|:-:|---|---|
| `detect-clashes` | B | `GetCollisions`（`settings` 三欄必填） | 上游已知 Hotlink 不回 GUID 歸屬，需先設計排除規則 |
| `quantity-takeoff-excel` | B | Zone 屬性 + `wallParts` 證據鏈 | 上游停在 approximate mapping，Zone 面積定義要先統一（第一批第 6 支會先抓出來） |
| `partition-takeoff`、`threshold-opening-takeoff`、`scaffold-takeoff` | B | 牆、門窗與 Zone 關係 | 依賴 quantity-takeoff 的共用證據鏈 |
| `building-compliance`、`fire-safety-check`、`smoke-exhaust`、`parking-check` | B | 法規公式共用，模型資料走 Zone／Opening 屬性 | 先有第一批的查詢與上色才做得動；Zone 面積不得當送審依據 |
| `batch-room-height` | B | Zone 高度屬性 / `ModifyZones` | 寫入，等共用寫入元件穩定；0.6.0 `preview/apply_zone_heights`（2d） |
| `sheet-management`、`viewport-arrangement` | B | Tapir 3.0 新增 `CreateLayout`、`CreateDrawings`、`ChangeDrawingLink` | Layout Book 語意與 Revit 不同，需另寫 domain |
| `auto-dimension` | B | `CreateAssociativeDimensions`、`CreateWallThicknessDimensions` | 標註見證點要重新設計；0.7.0 牆厚標註（2e），之後補上房間淨寬、淨深 |
| `wall-section-batch` | B | `CreateSections` | 同上；0.7.0 `preview/apply_wall_sections`（2e） |
| `text-note-batch` | B | `ModifyTexts`、`SetDetailsOfElements`（圖冊頁與工作圖）、`MeasureTexts` | 價值中等；0.6.0 `preview/apply_text_edits`（2d） |
| `GM_query`、`GM_inject` | B *新分級* | 綠建材共享參數 → Property；材料 → Building Material / Surface | 台灣在地價值高，但 GM 資料流要先拆出不綁 Revit 的部分 |

## 全部 70 支

| Skill | 分級 | 上游狀態 | Archicad 對應入口／說明 | 批次 |
|---|:-:|---|---|:-:|
| `element-query` | B | pilot，verified | 見第一批 | 1 |
| `floor-level-ordering` | A | *新分級* | 見第一批 | 1 |
| `room-numbering` | B | pilot，verified | 見第一批 | 1 |
| `wall-orientation-check` | B | 建議升 pilot（94.6% 覆蓋） | 見第一批 | 1 |
| `element-coloring` | B | candidate，維持降級為 Highlight | 見第一批 | 1 |
| `model-consistency-checks` | B | *新分級* | 見第一批；牆貼附樓板、群組偏移兩項延後 | 1 |
| `detect-clashes` | B | candidate | `GetCollisions`；0.3.0 已實作 | 2a |
| `quantity-takeoff-excel` | B | pilot，approximate mapping | Zone + `wallParts`；0.4.0 `get_zone_takeoff` | 2b |
| `partition-takeoff` | B | candidate | 牆高、門窗宿主關係；0.4.0 `get_wall_takeoff` | 2b |
| `threshold-opening-takeoff` | B | candidate | `openingRelations`；0.3.0 已實作 | 2a |
| `scaffold-takeoff` | B | candidate | Zone 周長、高度；0.4.0 `get_zone_takeoff` | 2b |
| `building-compliance` | B | candidate | Zone 面積、Opening；0.5.0 | 2c |
| `fire-safety-check` | B | candidate | 屬性 + 上色；0.5.0 部分（無鄰地距離） | 2c |
| `smoke-exhaust` | B | candidate | Opening 有效面積；0.5.0 | 2c |
| `parking-check` | B | candidate | Object 尺寸；0.5.0（不含淨高） | 2c |
| `batch-room-height` | B | candidate | `ModifyZones`；0.6.0 `preview/apply_zone_heights` | 2d |
| `sheet-management` | B | candidate | `CreateLayout`；0.7.0 `get_layout_book` | 2e |
| `viewport-arrangement` | B | candidate | `CreateDrawings`、`GetDetailsOfElements`（bounds）；0.7.0 `preview/apply_place_views` | 2e |
| `auto-dimension` | B | candidate | `CreateAssociativeDimensions`；0.7.0 牆厚標註，之後補上房間淨寬、淨深 | 2e |
| `wall-section-batch` | B | candidate | `CreateSections`；0.7.0 `preview/apply_wall_sections` | 2e |
| `text-note-batch` | B | candidate | `ModifyTexts`；0.6.0 `preview/apply_text_edits` | 2d |
| `GM_query` | B | *新分級* | Property 讀取；0.11.0 自訂屬性讀取 | 3d |
| `GM_inject` | B | *新分級* | `CreatePropertyDefinitions`、`SetPropertyValuesOfElements`；0.11.0 自訂屬性寫入 | 3d |
| `smoke-detector-check` | B | candidate | Object 與 Zone 關係、覆蓋半徑；0.8.0 | 3a |
| `tall-partition-index` | B | candidate | 牆頂、Story、Slab 關係；0.8.0 | 3a |
| `walking-egress-review` | B | *新分級* | 需路徑幾何，Archicad 無直接入口，工作量大；0.12.0 網格近似 | 3e |
| `batch-material` | B | candidate | `CreateBuildingMaterials`、`CreateSurfaces`；0.9.0 唯讀 | 3b |
| `family-inventory-cleanup` | B | candidate | Library Part、`GetLibraries`；與 Family 無 1:1；0.9.0 唯讀 | 3b |
| `finish-schedule-governance` | B | candidate | Zone / Property / Attribute；0.8.0 | 3a |
| `curtain-wall` | B | candidate | `CreateCurtainWalls`、`RecreateCurtainWalls`；0.12.0 | 3e |
| `facade-generation` | B | candidate | `CreateMorphs`、`CreateShells`；0.12.0 平板方塊 | 3e |
| `ifc-structural-sync` | B | candidate | `GetIFCPropertiesOfElements`、`CreateBeams`、`CreateColumns`；0.10.0 只找候選 | 3c |
| `beam-slab-alignment` | B | *新分級* | 梁頂與結構樓板頂或樓板底，需讀幾何與寫入偏移；0.10.0 | 3c |
| `mep-settings-curation` | B | *新分級* | `GetMEPPreferenceTables`、`ModifyMEPPreferenceTables`；0.9.0 唯讀 | 3b |
| `cad-floor-grid-align` | B | *新分級* | `CreateHotlinkInstances`、`CreateGridElements`、`CreateSlabs`；0.10.0 軸線 | 3c |
| `qa-review` | B | candidate | 框架共用，逐項路由到第一、二批工具；0.8.0 | 3a |
| `GM_import` | A | *新分級* | 規劃報告，不碰模型；沿用上游 | 3d |
| `GM_set` | A | *新分級* | 資料比對；沿用上游 | 3d |
| `GM_update` | A | *新分級* | 外部資料更新；沿用上游 | 3d |
| `GM_web`、`GM_kanban` | A | *新分級* | 開啟本機網頁，綁 Windows | — |
| `revit-excel-workbook-update` | A | *新分級* | workbook 端方法共用，資料來源換成 Archicad 工具；0.13.0 `excel-workbook-update` | 3f |
| `claude-md-sync` | A | 可共用 | repo 文件一致性 | 工具 |
| `domain-diagram` | A | 可共用 | domain 流程圖 | 工具 |
| `hj-pr-proposal` | A | 可共用 | PR 草案 | 工具 |
| `loop-up` | A | *新分級* | 多模型迴圈流程 | 工具 |
| `archicad-skill-adapter` | — | infrastructure | 本 repo 的工具本身就是 adapter，不需另轉 | — |
| `view-category-visibility` | B | backend-specific | Tapir 3.0 有 `CreateLayerCombinations`、Graphic Override 規則，已翻案；0.13.0 圖層隱藏／顯示 | 3f |
| `excel-to-legend` | B | backend-specific | 可用 `CreateWorksheets` + `CreateTexts` + `CreateLines` 重建，已翻案；0.13.0 表格工作表 | 3f |
| `dwg-column-import`、`dwg-beam-import` | B | backend-specific | 解析 DWG 的部分共用，建立改走 `CreateColumns`、`CreateBeams`；0.13.0 DXF 讀取 + 建柱梁 | 3f |
| `align-views-on-sheets` | C | backend-specific | ScopeBox / TitleBlock | — |
| `batch-apply-view-template` | C | backend-specific | View Template 無 1:1 | — |
| `copy-detail-items` | C | backend-specific | | — |
| `copy-sheets-cross-project` | C | backend-specific | | — |
| `dedup-detail-elements` | C | backend-specific | | — |
| `dependent-view-crop` | C | backend-specific | | — |
| `detail-component-sync` | C | backend-specific | | — |
| `floor-plan-from-template` | C | backend-specific | | — |
| `scale-drafting-width` | C | backend-specific | | — |
| `stair-hidden-line` | C | backend-specific | | — |
| `unjoin-geometry` | C | backend-specific | | — |
| `matchline-automation` | C | *新分級* | Archicad 無對應的從屬視圖機制 | — |
| `fill-pattern-conversion` | C | *新分級* | Revit 填充樣式專屬 | — |
| `rc-filled-region` | C | *新分級* | Archicad 由 Building Material 原生處理剖面填充 | — |
| `set-project-units` | C | *新分級* | JSON API 與 Tapir 都沒有改專案單位的入口 | — |
| `build-revit`、`deploy-addon`、`core-reload-dev`、`dll-to-mcp-tool` | C | backend-specific | Revit 建置與開發 | — |

合計 70 支：第一批 6、第二批 17、第三批 17（含沿用上游的 `GM_import`、`GM_set`、`GM_update`）、評估翻案為 B 並於 3f 實作 4、共用工具類 4（上游 repo 流程，不轉）、不轉 22（含 `archicad-skill-adapter`、`GM_web`、`GM_kanban`）。

**2026-12-21 狀態：所有批次完成（0.13.0，69 支工具），當時全部只跑過離線測試。**

**實機狀態：** 通過、只確認可執行與待重測的工具、逐輪範圍與使用的 Tapir 版本，一律看 [version-support.md](version-support.md)。

## 驗證計畫

每支工具完成時：

1. 離線測試：用 fake gateway 覆蓋正常、空結果、錯誤與部分失敗。
2. 實機：先在 AC28 Windows 跑 skill 內的驗收案例，再抽測 AC25、AC29 與 macOS，結果記進 [version-support.md](version-support.md)。
3. 寫入工具另驗：鎖定樓層（`IsEditable` 過濾）、per-element 失敗、read-back 不一致。
