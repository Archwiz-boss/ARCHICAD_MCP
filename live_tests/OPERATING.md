# Archicad 28 實機測試

2026-12-30 已用本腳本在 Archicad 28 build 3001（Windows）、Tapir 3.2.0 跑過唯讀部分與寫入部分：唯讀案例在 commit 8ccb8b0，寫入與拒絕案例在 commit e5ff509，寫入在模型的副本上做、沒有按復原。結果與範圍見 `docs/version-support.md` 的「第十五輪的範圍」，各工具目前的狀態以 `src/archicad_study_mcp/versions.py` 為準。

- `get_layout_book`、`list_views` 的路徑多帶了專案名稱，修正後在 commit a1e8397 重跑，相符。
- `apply_table_worksheet` 讀回內容相符，但畫面上文字低一格。
- `apply_command_batch` 因腳本比對 GUID 時分大小寫，沒有跑到套用。
- `preview_table_worksheet`、`apply_table_worksheet`、`preview_command_batch`、`apply_command_batch`、`check_walking_distance` 仍是 `retest`。

上面那次之後，下列新增或改過的案例還沒用本腳本在實機跑過：

| 來源 | 案例 | 改了什麼 |
| --- | --- | --- |
| 代碼拆解與改號修正 | `check_finish_codes`、`apply_finish_code_remap_joined` | 新增；模型要補的見「舊模型副本要補的項目」 |
| 開啟方式係數 | `get_exterior_openings_by_zone`、`…:factors`、`…:designated` | 新增；`MCP-LIVE-03` 要補兩扇窗（見「舊模型副本要補的項目」），`check_duplicate_marks` 的窗數跟著改為 6 |
| 陽台、露台 | `get_exterior_openings_by_zone:balcony` | 新增；`MCP-LIVE-04` 要補兩個 Zone、一道牆、一扇窗，整個模型的牆、Zone、窗數跟著改 |
| 軸線字母照上游 | `preview_create_grids:letters` | 新增；只預覽 26 條橫向軸線的字母 |
| 同位置不重複建立 | `preview_create_grids:duplicate` | 新增；只預覽，現有的那條軸線要列為重複。測試模型不用改 |
| 同位置不重複建立 | `apply_create_grids`、`apply_facade_panels` | 預覽多比對會建與不建的數量 |
| 門窗編號比對照上游 | `check_duplicate_marks`、`check_duplicate_marks:elements` | 新增；模型要補的見「舊模型副本要補的項目」 |
| PR 36 | `apply_table_worksheet` | 一併比對每個文字的座標、錨點與角度 |
| PR 36 | `apply_command_batch` | GUID 比對改為不分大小寫（寫入案例共用這個比對）；這支的套用還沒跑到過 |
| PR 37 | `apply_command_batch_wall`、`reject_batch_unknown_story` | 新增 |
| PR 40 | `check_walking_distance` 的 `exit_by_guid`、`exit_by_keyword`、`two_exits`、`no_designated_exit`、`door_on_other_story`、`door_not_found` | 新增 |
| 梁頂對齊結構樓板 | `apply_beam_slab_alignment` | 改用新設定；上面多一片完成面樓板 |
| 梁頂對齊結構樓板 | `apply_beam_slab_alignment_flush`、`apply_beam_slab_alignment_named_slab`、`preview_beam_slab_alignment`、`preview_beam_slab_alignment:no_choice` | 新增 |
| PR 40 | `check_walking_distance`（原案例）、`get_model_summary` | 測試模型多一道牆與一扇門，預期值跟著改 |
| 重複步行距離 | `check_walking_distance` 的 `repeated_two_stairs`、`repeated_not_grouped` | 新增；測試模型不用改 |
| Zone 號碼屬性修正 | `apply_zone_numbering_property` | 新增：用自訂屬性 `MCP-LIVE/Finish` 編號，接在裝修代碼案例之後 |
| 綠建材效期與換證 | `get_green_material_info`、`reject_green_past_as_of`、`reject_green_existing_expired`、`reject_green_unparsed`、`apply_green_material_replacement` | 查詢比對效期原文；換證讀回效期與 TVOC 為未定義。缺自訂屬性時記「沒測」。 |
| 文字修改範圍修正 | `apply_text_edits`、`apply_text_edits_all_stories` | 預覽多比對視窗與範圍；新增不給樓層的案例，接在原案例之後 |
| 文字修改指定頁面 | `apply_text_edits_layout`、`apply_text_edits_two_layouts`、`apply_text_edits_worksheet`、`apply_text_edits_layout_wrapped`、`apply_text_edits_layout_move` | 新增；模型要補兩張圖紙與一張工作圖，見「舊模型副本要補的項目」 |
| 房間淨寬、淨深標註 | `apply_room_clear_dimensions`、`apply_room_clear_dimensions_columns` | 新增；`MCP-LIVE-02` 要補兩支柱，見「舊模型副本要補的項目」 |
| DXF 柱外框修正 | `read_dxf_columns` | 新增；讀 `live_tests/columns.dxf`，不讀模型。沒有安裝 ezdxf 就記「沒測」 |
| 圖層顯示綁定視窗 | `apply_layer_visibility` | 案例不變，仍只在平面圖做；兩張圖紙的情況見「沒有自動化的項目」 |
| DXF 雙線梁與梁號 | `read_dxf_beams`、`preview_create_beams:marks` | 新增；前者讀 `live_tests/beams.dxf`，不讀模型，沒有安裝 ezdxf 就記「沒測」；後者只預覽 |

本目錄另有離線測試（`tests/fake_archicad.py` 的假 gateway）。本文的數值是依測試模型手算的預期值，不是實機讀回值。

## 執行方式

從 repo 根目錄執行。`read_dxf_columns`、`read_dxf_beams` 的案例要有 ezdxf，把下面的 `uv run` 改成 `uv run --extra dxf` 才會跑到。`--list` 不連 Archicad，列出每個案例的代號、工具與前置條件。`--tool` 後面接工具名稱，可以重複指定；選到預覽或套用名稱，會選到所有用到它的案例。拒絕不存在樓層的 `reject_batch_unknown_story` 只用到預覽，`--tool apply_command_batch` 選不到，要加 `--tool preview_command_batch`。

```powershell
uv run python -m live_tests --list
uv run python -m live_tests
uv run python -m live_tests --write
uv run python -m live_tests --write --tool apply_zone_heights --tool apply_text_edits
```

不加 `--write` 只跑唯讀案例，包含三個只預覽、不套用的長清單案例、一個只預覽的逐支斷面梁案例、一個只預覽的軸線字母案例，和兩個只預覽的梁頂對齊樓板案例。

## 安全閘門

- 只開一個 Archicad 28 執行個體，裝好 Tapir；單人、已儲存的 `.pln`，檔名含 `MCP測試`。案例開始前要停在平面圖。
- 唯讀是預設。寫入要加 `--write`，每份預覽另外輸入 `APPLY`。
- 每份核准列出可以送出的要求與完整內容。順序、指令或任一個值不同，要求不會送出，整輪停止。
- 有一類要求在 `APPLY` 之前就會到 Archicad：`preview_zone_numbering`、`preview_finish_code_remap`、`preview_green_material_write`、`preview_command_batch` 的試跑（`dryRun`）。批次的試跑是 Archicad 實際執行後退回。腳本只放行內容完全符合預期的試跑，並在預覽後讀回；模型有變就停止。
- 套用只交連接埠與 `plan_token`。
- 腳本不存檔、不開啟或關閉 Archicad、不刪除元件。只有核准過的套用會切換樓層平面圖（建立類工具本身的行為）。
- 送出寫入後只要結果不是「相符」，其餘案例全部停止。

請先另存一份可丟棄的測試副本再跑寫入案例，測試期間不要編輯它。

## 一次完整執行要做的事

1. 依「建立測試模型」做好副本，停在 `MCP-LIVE-01` 平面圖。
2. 先跑一次唯讀（不加 `--write`），修正模型到唯讀案例都相符。
3. 跑 `--write`。唯讀案例與七個拒絕案例先跑，不需要輸入。
4. 依序看 31 份預覽，每份輸入 `APPLY`（輸入別的字就略過該案例）。
5. 第一個批次案例之前，腳本會請你把畫面切到 `MCP-LIVE-02` 平面圖再按 Enter（輸入 `s` 跳過）。最後的批次建牆需要 `MCP-LIVE-04`；完整執行時前面的案例已停在這一層，只有用 `--tool` 單獨跑時才會請你切換。
6. Archicad 跳出對話框時，由你處理。腳本停在「請先開啟平面圖」時，切回平面圖，用 `--tool` 重跑還沒跑的案例。
7. 看完「畫面核對」各項後復原：最簡單是不存檔關閉，重新開啟乾淨副本。

寫入順序：Zone 高度、文字、文字（不給樓層）、文字（圖紙一頁、圖紙兩頁、工作圖、自動換行略過、只平移）、Zone 編號、裝修代碼、Zone 編號（自訂屬性）、批次、梁對齊樓板（三支梁）、綠建材、圖層、表格、視圖上圖、帷幕面板、牆剖面、牆厚標註、房間淨寬（牆面、柱面）、柱、梁、軸線、立面板、批次建牆。

## 復原與殘留

要在同一個副本裡復原時，依和寫入相反的順序做。每次執行的 Markdown 記錄會照實際送出的寫入列出步驟。

| 案例 | 復原方式 | 留下的東西 |
| --- | --- | --- |
| `apply_command_batch_wall`（批次建牆） | 復原一次（步驟名稱 `MCP-LIVE batch wall`） | 無；畫面停在 `MCP-LIVE-04` |
| `apply_facade_panels` | 復原一次 | 無 |
| `apply_create_grids`、`apply_create_beams`、`apply_create_columns` | 各復原一次 | 無；畫面停在 `MCP-LIVE-04` |
| `apply_room_clear_dimensions_columns`、`apply_room_clear_dimensions` | 各復原一次 | 無；畫面停在 `MCP-LIVE-02` 或 `MCP-LIVE-03` |
| `apply_wall_thickness_dimensions` | 復原一次 | 無 |
| `apply_wall_sections` | 復原一次；其他附加元件可能多加步驟，先看「編輯」選單的步驟名稱 | 視環境而定，檢查專案對應表有沒有 `MCP-LIVE-S01` |
| `apply_curtain_panel_pattern` | 復原一次 | 無 |
| `apply_place_views` | 復原一次 | 無；畫面可能停在圖紙 |
| `apply_table_worksheet` | 復原兩次（線、文字） | 空的工作圖 `MCP-LIVE-TABLE`，手動刪除 |
| `apply_height_ratio_drawings` | 復原三次（文字、線、填充） | 空的工作圖 `MCP-LIVE-HEIGHT`，手動刪除 |
| `apply_layer_visibility` | 不在復原清單；到圖層設定把 `MCP-LIVE-HIDE` 改回顯示 | 不改回就維持隱藏 |
| `apply_green_material_replacement` | 復原一次（步驟名稱 `Replace green material certificates`） | 無 |
| `apply_green_material_write`、`apply_beam_slab_alignment` 的三個案例、`apply_command_batch`、`apply_finish_code_remap`、`apply_finish_code_remap_joined`、`apply_zone_numbering`、`apply_text_edits`、`apply_zone_heights`、`apply_zone_numbering_property`、`apply_text_edits_all_stories` | 各復原一次 | 無 |
| `apply_text_edits_layout`、`apply_text_edits_two_layouts`、`apply_text_edits_worksheet`、`apply_text_edits_layout_wrapped`、`apply_text_edits_layout_move` | 次數不確定，沒有實測過。每次按復原前先看「編輯」選單的步驟名稱，並把實際次數記下來 | 退回後核對圖紙與工作圖上的文字 |

寫入後的副本不能直接重跑：建立類案例會發現同名元件或原值不符而略過，軸線等計數也會改變。重跑前用乾淨副本。

## 建立測試模型

建一次，存成檔名含 `MCP測試` 的乾淨原始檔，每次測試複製一份來用。單位公尺，座標是專案原點。全部用虛構資料，不放熱連結，不放下表以外的牆、Zone、柱、梁、軸線、Morph、標註。名稱與 Element ID 要完全一致。

### 樓層

| index | 名稱 | 標高 |
| --- | --- | --- |
| 0 | `MCP-LIVE-01` | 0 |
| 1 | `MCP-LIVE-02` | 3 |
| 2 | `MCP-LIVE-03` | 6 |
| 3 | `MCP-LIVE-04` | 9 |

不要有地下層或其他樓層。

### `MCP-LIVE-01`

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| Zone 101 | 矩形 (0,0)–(6,4) | 名稱 `MCP-LIVE-ZONE`、ID `MCP-LIVE-ZONE-ID`、固定高度 3、頂部不連結樓層 |
| 牆 `MCP-LIVE-W1` | (0,0)→(6,0)，長 6、高 7 | 直牆，是 Zone 101 的邊界牆；參考線在 Zone 側的面上，牆體在 Zone 外（y = -0.2～0） |
| 牆 `MCP-LIVE-W2` | (0,-3)→(6,-3)，高 3 | 直牆，參考線置中，在 Zone 外 |
| 純文字 | 任意空白處，例如 (8,0) | 內容 `MCP-LIVE-TEXT-OLD` |
| 物件 `MCP-LIVE-DETECTOR` 兩個 | 原點 (0.3,2) 與 (7,2) | ID `D1`、`D2` |
| 物件 `MCP-LIVE-OUTLET` | 原點 (1.3,2) | ID `O1` |
| 物件 `MCP-LIVE-PARKING` | 任意空白處 | 尺寸 5.5 × 2.4 |
| Morph | 任意空白處 | IFC 類別 IfcBeam |
| 軸線一條 | (0,10)→(6,10)，不延伸 | 整個模型只有這一條 |
| 窗四扇 | 在牆 `MCP-LIVE-W2` 上，中心距牆起點 0.8、2.4、3.8、5.2，高 1.0；寬依序 1.0、1.2、0.8、0.8；同一個內建窗元件 | Element ID 依序 `MCP-LIVE-D1`、`mcp-live-d 1`（中間一個空白）、`MCP-LIVE-D2`、`MCP-LIVE-D2`；整個模型除了這四扇，只有 `MCP-LIVE-03` 的兩扇窗和 `MCP-LIVE-04` 的 `MCP-LIVE-BALWIN` |

物件的名稱是庫件名稱（另存成自訂庫件）。

Archicad 28 的純文字沒有 Element ID，腳本用內容辨識：`MCP-LIVE-01` 上要恰有一個內容完全等於 `MCP-LIVE-TEXT-OLD` 的文字，且不在熱連結內。找到 0 個或 2 個以上，文字案例記「沒測」。

### `MCP-LIVE-02`

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| Zone ZA | (0,6)–(4,9) | 名稱與 ID `MCP-LIVE-ZA`、號碼 901、固定高度 3、頂部不連結、`Finish` = `F01` |
| Zone ZB | (5,6)–(9,9) | 名稱與 ID `MCP-LIVE-ZB`、號碼 902、固定高度 3、頂部不連結、`Finish` = `F02` |
| Zone ZC | (0,0)–(4,3) | 名稱與 ID `MCP-LIVE-ZC`、號碼 903、固定高度 3、頂部不連結、`Finish` = `F01` |
| 梁 `MCP-LIVE-BEAM` | (21,12)→(27,12)，寬 0.3、高 0.6 | 水平直梁、錨點上緣置中、參考線偏移 0、相對樓層高度 2.5（梁頂標高 5.5） |
| 梁 `MCP-LIVE-BEAM-FLUSH` | (21,22)→(27,22)，寬 0.3、高 0.6 | 同上 |
| 梁 `MCP-LIVE-BEAM-STEP` | (21,32)→(27,32)，寬 0.3、高 0.6 | 同上 |
| 梁 `MCP-LIVE-BEAM-ARC` | (21,40)→(27,40)，寬 0.3、高 0.6 | 平面弧形梁，弧角約 57°（1 弧度），其餘同上 |
| 柱 `MCP-LIVE-RC1`、`MCP-LIVE-RC2` | 中心 (5.2,7.5) 與 (8.8,7.5)，0.4 × 0.4、高 3 | 矩形、直立、不旋轉、沒有飾面，底部偏移 0；放在顯示的圖層。Zone ZB 的外框維持 (5,6)–(9,9)，不扣掉柱 |

這一層只有這三個 Zone、這四支梁、這兩支柱。沒有內容為 `MCP-LIVE-BATCH-NEW` 的文字。

### `MCP-LIVE-04` 的陽台案例

`get_exterior_openings_by_zone:balcony` 另外要準備（其他寫入案例用的元件不動）：

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| Zone 401 | (40,0)–(46,4) | 名稱 `MCP-LIVE-ROOM`、固定高度 3、底部偏移 0、樓板（裝修層）厚度 0 |
| Zone 402 | (40,4.2)–(46,5.7) | 名稱 `MCP-LIVE-陽台`，其餘同上 |
| 牆 `MCP-LIVE-BALWALL` | 參考線 (40,4)→(46,4)，厚 0.2、高 3、底部偏移 0 | 直牆；牆體在參考線與 Zone 402 之間 |
| 窗 `MCP-LIVE-BALWIN` | 在 `MCP-LIVE-BALWALL` 上，置中，寬 2.0、高 2.1、窗台高度 0 | 任一內建窗元件 |

兩個 Zone 的 `Area A`、`Area B` 保持預設值。

### `MCP-LIVE-03`

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| Zone 301 | (0,0)–(10,4) | 名稱 `MCP-LIVE-WALK`（不要含樓梯字樣） |
| 牆 `MCP-LIVE-WW` | 參考線 (-0.2,0)→(-0.2,4)，厚 0.2、高 3 | 直牆；牆體在參考線與 Zone 之間（內面是 x = 0） |
| 牆 `MCP-LIVE-WE` | 參考線 (10.2,0)→(10.2,4)，厚 0.2、高 3 | 直牆；牆體在參考線與 Zone 之間（內面是 x = 10） |
| 門 `MCP-LIVE-EXIT` | 在 WW 上，中心距牆起點 1.5，寬 1.0、高 2.1（中心 (-0.2, 1.5)） | 內建圖庫的門 |
| 門 `MCP-LIVE-EXT` | 在 WE 上，中心距牆起點 3.0，寬 1.0、高 2.1（中心 (10.2, 3.0)） | 和 `MCP-LIVE-EXIT` 不同的內建圖庫門元件 |
| 樓板 `MCP-LIVE-SLAB` | (20,10)–(28,14)，厚 0.2 | 承重；頂面對齊本層標高 6（板底 5.8） |
| 樓板 `MCP-LIVE-FIN-1` | (20,10)–(28,14)，厚 0.05 | 非承重（完成面），蓋在 `MCP-LIVE-SLAB` 上；頂 6.05 |
| 樓板 `MCP-LIVE-SF-N`、`MCP-LIVE-SF-S` | (20,22.15)–(28,26)、(20,18)–(28,21.85)，厚 0.2 | 承重，貼著梁 `MCP-LIVE-BEAM-FLUSH` 的兩側；頂 5.9 |
| 樓板 `MCP-LIVE-FIN-2` | (20,18)–(28,26)，厚 0.05 | 非承重（完成面），蓋在上面兩片與梁的位置上；頂 5.95 |
| 樓板 `MCP-LIVE-SS-N` | (20,32.15)–(28,36)，厚 0.2 | 承重，貼著梁 `MCP-LIVE-BEAM-STEP` 的北側；頂 5.9 |
| 樓板 `MCP-LIVE-SS-S` | (20,28)–(28,31.85)，厚 0.2 | 承重，貼著同一支梁的南側；頂 5.7 |
| 樓板 `MCP-LIVE-SA` | (20,38)–(28,44)，厚 0.2 | 承重，蓋過弧形梁；頂 6.0 |

承重、非承重是元件設定「分類與屬性」裡的結構功能。整個模型只有這 8 片樓板。

開口比率與開啟方式係數（`get_exterior_openings_by_zone` 的三個案例）另外要準備：

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| Zone 301 | 同上 | 固定高度 3、底部偏移 0、樓板（裝修層）厚度 0、頂部不連結，讓頂部標高是 3.0 |
| 牆 `MCP-LIVE-WW`、`MCP-LIVE-WE` | 同上 | 底部偏移 0 |
| 兩扇門 | 同上 | 窗台（門檻）高度 0 |
| 窗 `MCP-LIVE-SF1` | 在 WW 上，中心距牆起點 3.0，寬 1.0、高 1.2、窗台高度 1.0 | 自訂圖庫元件，名稱恰為 `MCP-LIVE-橫拉窗` |
| 窗 `MCP-LIVE-SF2` | 在 WE 上，中心距牆起點 1.0，寬 1.0、高 1.2、窗台高度 1.0 | 自訂圖庫元件，名稱恰為 `MCP-LIVE-橫拉固定組合窗` |

兩個自訂圖庫元件是把任一內建窗另存成新名稱。名稱要完全一致：工具依名稱判斷開啟方式。

這一層只有一個 Zone、兩道牆、兩扇門、兩扇窗。牆、門、窗的 Element ID 要和上表完全一致。

步行距離案例另有兩點要求：

1. 兩扇門都只有 Zone 301 一側。工具靠 Archicad 回報的門與 Zone 關聯判斷，建好後先跑唯讀案例：`undesignated_exterior_doors` 是空的，多半是關聯沒有建立，檢查 Zone 301 是否貼到兩道牆的內面、圖層是否顯示。
2. `exit_door_keywords` 比對圖庫元件名稱，腳本從模型讀出 `MCP-LIVE-EXT` 的名稱當關鍵字，名稱不用寫進案例，也不用新增自訂圖庫。條件是 `MCP-LIVE-EXT` 的名稱不能包含在 `MCP-LIVE-EXIT` 的名稱裡（忽略空白、標點與大小寫）；不符時兩個關鍵字案例記「沒測」，換一種內建的門即可。

別層的門用 `MCP-LIVE-04` 牆 `MCP-LIVE-SW` 上現有的那扇門，腳本依宿主牆找它，不用改那一層。

#### 步行距離的手算

網格 0.25、原點 (-1, -1)，Zone 301 佔欄 4–43、列 4–19（欄、列從 0 起算）。西門出口線在欄 3、列 8–11；東門出口線在欄 44、列 14–17。出口線到 Zone 邊緣那一欄算 1 格，之後走八方向；結果另加一格對角 0.354 m。

| 案例 | 指定 | 最遠格（欄, 列） | 計算 | 預期 |
| --- | --- | --- | --- | --- |
| `check_walking_distance` | `exit_doors`：`MCP-LIVE-EXIT` | (43, 19) | 0.25 × (32 + 8√2) + 0.354 | 11.18 m，超過 10 m 1.18 m；東門阻斷並列出 |
| `…:exit_by_guid` | `exit_doors`：`MCP-LIVE-EXT` 的 GUID | (4, 4) | 0.25 × (30 + 10√2) + 0.354 | 11.39 m，超過 1.39 m；西門阻斷並列出 |
| `…:exit_by_keyword` | `exit_door_keywords`：東門的圖庫元件名稱 | (4, 4) | 同上 | 11.39 m，`basis` 為 `exit_door_keywords:` 加名稱 |
| `…:two_exits` | 西門用 ID、東門用關鍵字 | (25, 4) | 0.25 × (9 + 10√2) + 0.354 | 6.14 m，沒有超過；兩扇門各自的 `basis` |
| `…:no_designated_exit` | 不指定 | — | — | 報錯，候選列出兩扇門與位置 |
| `…:door_on_other_story` | `MCP-LIVE-SW` 上那扇門的 GUID | — | — | 報錯，指出門在 `MCP-LIVE-04` |
| `…:door_not_found` | `MCP-LIVE-EXIT` 加不存在的 ID | — | — | 報錯，不略過找不到的那一個 |
| `…:repeated_two_stairs` | 兩扇門以 `stair_groups` 當兩座樓梯，步行上限 10 m | 起點 (0.625, 1.375) | 西 0.825 + 0.354；東 9.442 到門框角 (10, 2.5)，再 0.2 穿過牆厚，+ 0.354；分開前 2 m + 0.354。0.354 是一格對角線，用量測工具核對時不含 | 重複 2.35 m，兩條長 1.18 m、10.00 m；640 點中 72 點只有一座在距離內，Zone 與整層都是 `incomplete` |
| `…:repeated_not_grouped` | 兩扇門都指定、不分組 | — | — | 重複距離 `undetermined`，不給數字 |

表中 `…` 是 `check_walking_distance`。用 `--tool check_walking_distance` 會一次選到這 9 個案例。

`two_exits` 的 6.14 m 也是「東門被誤當成出口」時第一個案例會得到的值。

### `MCP-LIVE-04`

牆都是單一建材、直立直牆、厚 0.2、高 3、底部偏移 0、參考線置中，參考線座標如下。

| 元件 | 位置與尺寸 | 設定 |
| --- | --- | --- |
| 牆 `MCP-LIVE-SW` | (0,20)→(6,20) | 牆上一扇門：中心距起點 3.0、寬 0.9、高 2.1 |
| 牆 `MCP-LIVE-DIM` | (0,24)→(6,24) | 沒有牆厚標註；`GreenMaterial_Certified` = 否 |
| 牆 `MCP-LIVE-FW` | (0,28)→(4,28) | `GreenMaterial_Mat1_CertNo` = `MCP-LIVE-GBM`、`GreenMaterial_Mat1_ValidUntil` = `民國109年1月1日`、`GreenMaterial_Mat1_TVOC` = `0.05`；其他 Mat1 欄位未填 |
| 帷幕牆 `MCP-LIVE-CW` | (0,32)→(4,32)，單段直線、高 2 | 直立（90°）、參考線偏移 0.25（面板在參考線南側，y = 31.75）；分格 1 × 1、圖樣從起點開始；面板類別 1、2 都存在（名稱不要是純數字），8 片都是類別 1，沒有合併或刪除 |

這一層沒有柱、梁、軸線、Morph，也沒有 Element ID 為 `MCP-LIVE-BW` 的牆；(10,12)–(14,12) 附近留空，批次建牆案例會用到。牆工具的預設圖層要顯示、不鎖定。沒有名稱以 `MCP-LIVE-S` 開頭的剖面。另有陽台案例的兩個 Zone、一道牆與一扇窗（見上面「`MCP-LIVE-04` 的陽台案例」）。

### 屬性、自訂屬性與導覽器

| 項目 | 內容 |
| --- | --- |
| 建材 `MCP-LIVE-MATERIAL` | ID `LIVE-MAT`、交接優先序 321 |
| 圖層 | `MCP-LIVE-UNUSED`（完全沒人參照）；`MCP-LIVE-HIDE`（顯示、上面沒有元件） |
| 圖層資料夾 | 根目錄下 `MCP-LIVE-FOLDER`，裡面直接放圖層 `MCP-LIVE-LAYER` 和空的子資料夾 `MCP-LIVE-EMPTY` |
| 分類系統 `MCP-LIVE-CLASS` | 項目 A（名稱 `Parent`）下有 B（名稱 `Child`） |
| MEP | Piping 表 `MCP-LIVE-PIPE`，恰有 25 mm、50 mm 兩筆有效直徑 |
| 複雜斷面 | `MCP-LIVE-PROFILE` |
| 屬性群組 `MCP-LIVE` | 面積型 `Area A`、`Area B`（用於 Zone，預設 1.0；只有 Zone 101 改成 24.0、23.5）；文字型 `Finish`、`Wall Finish`（用於 Zone；`Wall Finish` 只填 ZA = `W01+W02`、ZB = `W 04`（中間一個空白）、ZC = `W05`，`check_finish_codes` 與 `apply_finish_code_remap_joined` 用） |
| 屬性群組 `GreenMaterial` | 是／否屬性 `GreenMaterial_Certified`、文字屬性 `GreenMaterial_Mat1_CertNo` 與 `GreenMaterial_Mat1_ValidUntil`（都用於牆） |
| 圖紙 | 子集 `MCP-LIVE-SHEETS` 內一張空白圖紙 `MCP-LIVE-LAYOUT`，手動編號 `LIVE-01` |
| 圖紙（文字用） | 同一子集內再放兩張圖紙 `MCP-LIVE-TEXT-A`（編號 `LIVE-11`）、`MCP-LIVE-TEXT-B`（編號 `LIVE-12`），文字見「圖紙與工作圖上的文字」 |
| 工作圖（文字用） | 獨立工作圖 `MCP-LIVE-NOTES`，ID `LIVE-N1`，文字見下一節 |
| 視圖地圖 | 根目錄資料夾 `MCP-LIVE-VIEWS` 內，存 `MCP-LIVE-01` 的平面視圖 `MCP-LIVE-PLAN`，ID `LIVE` |

七個自訂屬性（`Area A`、`Area B`、`Finish`、`Wall Finish`、`GreenMaterial_Certified`、`GreenMaterial_Mat1_CertNo`、`GreenMaterial_Mat1_ValidUntil`）要對元件使用的分類開放，沒開放的話元件上填不了值。現有模型開放給「Archicad 類別」分類系統的所有項目。

沒有名稱 `MCP-LIVE-TABLE`、`MCP-LIVE-HEIGHT` 或 ID `LIVE-T1`、`LIVE-H1` 的視圖或工作圖。

### 圖紙與工作圖上的文字

給文字修改的 5 個指定頁面案例用。都是純文字，一個段落、整個文字同一種格式、字寬與字距 100%、不旋轉，放在顯示且沒有鎖定的圖層。圖紙座標從圖紙左下角量起。

| 位置 | 內容 | 位置 (x, y) | 設定 |
| --- | --- | --- | --- |
| 圖紙 `LIVE-11` | `MCP-LIVE-PAGE-OLD` | (100 mm, 100 mm) | 不換行 |
| 圖紙 `LIVE-11` | `MCP-LIVE-BOTH-1` | (100 mm, 120 mm) | 不換行 |
| 圖紙 `LIVE-11` | `MCP-LIVE-WRAP-1` | (100 mm, 140 mm) | 開啟自動換行，寬 60 mm |
| 圖紙 `LIVE-11` | `MCP-LIVE-WRAP-2` | (100 mm, 160 mm) | 不換行 |
| 圖紙 `LIVE-12` | `MCP-LIVE-BOTH-2` | (100 mm, 100 mm) | 不換行 |
| 工作圖 `LIVE-N1` | `MCP-LIVE-NOTE-OLD` | (1.0 m, 1.0 m) | 不換行 |
| 工作圖 `LIVE-N1` | `MCP-LIVE-BOTH-3` | (1.0 m, 2.0 m) | 不換行；確認沒有指定的頁面不會變 |

1. 這三頁各開啟一次再存檔，切回平面圖後才跑腳本。沒開過的工作圖可能讀不到，案例會記「沒測」。
2. 位置由文字的錨點決定，腳本讀回要等於表列的值，差 0.000001 m 以內。用 Tapir 建立最準。
3. 每個案例都會比對這三頁其他文字與模型全部文字的完整讀回，確認沒有變。
4. 需要 Tapir 3.2.0 以上，較舊時這 5 個案例記「沒測」。

### 舊模型副本要補的項目

先前建好的模型副本照下表補齊，每項只列一次；尺寸、座標與數值以上面各節為準。沒補時，用到該項目的案例會記「沒測」或「不符」。

| 位置 | 要補的項目 | 用到的案例 |
| --- | --- | --- |
| 自訂屬性 | 文字屬性 `MCP-LIVE/Wall Finish`（用於 Zone），填 `MCP-LIVE-02` 的 ZA、ZB、ZC | `check_finish_codes`、`apply_finish_code_remap_joined` |
| 自訂屬性 | 文字屬性 `GreenMaterial_Mat1_CertNo`、`GreenMaterial_Mat1_ValidUntil` 與數字屬性 `GreenMaterial_Mat1_TVOC` 用於牆，填在 `MCP-LIVE-FW`。查詢另需 `GreenMaterial_Certified` 及各槽的名稱、證號、類別與效期屬性。 | 綠建材效期與換證案例 |
| 圖冊與專案對應表 | 圖紙 `MCP-LIVE-TEXT-A`、`MCP-LIVE-TEXT-B`，工作圖 `MCP-LIVE-NOTES` 與上面的 7 個文字 | 文字修改的 5 個指定頁面案例 |
| `MCP-LIVE-01` | 牆 `MCP-LIVE-W2` 上的四扇窗 | `check_duplicate_marks`、`check_duplicate_marks:elements` |
| `MCP-LIVE-02` | 三支梁 `MCP-LIVE-BEAM-FLUSH`、`MCP-LIVE-BEAM-STEP`、`MCP-LIVE-BEAM-ARC`；原有的 `MCP-LIVE-BEAM` 確認參考線偏移 0 | 梁頂對齊樓板的案例 |
| `MCP-LIVE-02` | 兩支柱 `MCP-LIVE-RC1`、`MCP-LIVE-RC2` | `apply_room_clear_dimensions_columns` |
| `MCP-LIVE-03` | 七片樓板 `MCP-LIVE-FIN-1`、`MCP-LIVE-SF-N`、`MCP-LIVE-SF-S`、`MCP-LIVE-FIN-2`、`MCP-LIVE-SS-N`、`MCP-LIVE-SS-S`、`MCP-LIVE-SA`；原有的 `MCP-LIVE-SLAB` 設為承重 | 梁頂對齊樓板的案例 |
| `MCP-LIVE-03` | 牆 `MCP-LIVE-WE` 與門 `MCP-LIVE-EXT` | 步行距離的案例、`get_model_summary` |
| `MCP-LIVE-03` | 兩扇窗 `MCP-LIVE-SF1`、`MCP-LIVE-SF2`（含兩個自訂窗圖庫元件），Zone 301 的高度、底部偏移與樓板厚度照上面設定 | `get_exterior_openings_by_zone` 的三個案例、`check_duplicate_marks` |
| `MCP-LIVE-04` | Zone 401、402、牆 `MCP-LIVE-BALWALL`、窗 `MCP-LIVE-BALWIN` | `get_exterior_openings_by_zone:balcony`；整個模型的計數也用到（`get_model_summary`、`check_zone_area_definitions`、`check_duplicate_marks`） |

新的自訂屬性要對元件使用的分類開放。`read_dxf_columns`、`read_dxf_beams` 的案例不用補模型，只要有 ezdxf（見「執行方式」）。

### 模型的建置現況

模型已用 Tapir 3.2.0 與官方 API 建好一份，重複使用；建置腳本與模型檔不在 repo。要重建時注意三點：

1. `CreateWalls` 寫了樓層後，`zCoordinate` 是相對該樓層的偏移，不是絕對標高。填樓層標高會讓牆浮高；已浮高的牆用 `ModifyWalls` 把 `bottomOffset` 設 0。
2. `CreateCurtainWalls` 的 `angle` 單位是度。
3. Archicad 28 的 Piping 直管表每個公稱尺寸一列：用 `SetMEPPreferenceTableRows` 設值，再刪掉預設列。

## 畫面核對（腳本不判定）

寫入後、復原前，用眼睛看：

1. 帷幕牆 8 片面板的外觀是否都換成類別 2，框沒有移位。
2. 剖面設定：`MCP-LIVE-S01` 深度 1.2、垂直範圍 8.5 到 12.5，平面上的剖面線在牆的南側。
3. 工作圖 `MCP-LIVE-TABLE`：格線閉合、三個文字在格子內。工作圖 `MCP-LIVE-HEIGHT`：比例設成 1:200 後，平面、表格、剖面各自分開，文字沒有互相壓到。
4. 圖紙 `MCP-LIVE-LAYOUT`：圖面左下角離原點 (20 mm, 20 mm)。
5. 立面板在 `MCP-LIVE-FW` 的南側，離參考線 0.2。
6. 圖紙 `LIVE-11`、`LIVE-12` 與工作圖 `LIVE-N1`：改過的文字字型、字高、筆與對齊和原本相同；`MCP-LIVE-WRAP-1` 往右 10 mm、換行寬度不變。套用時最前面一直是平面圖。
7. 牆 `MCP-LIVE-BW` 在 (10,12)–(14,12)，始位樓層 `MCP-LIVE-04`，底部相對樓層 0.5、相對專案原點 9.5。
8. 房間淨寬：`MCP-LIVE-03` 的標註顯示 10.0，兩端落在兩道牆的內面；`MCP-LIVE-02` 的標註顯示 3.2，兩端落在兩支柱相對的面。

## 沒有自動化的項目

| 項目 | 原因 | 人工步驟 |
| --- | --- | --- |
| 文字修改：圖冊、工作圖在最前面時拒絕，以及 3D 視窗在最前面時能不能列出文字 | 腳本要求平面圖在最前面，不切換視窗 | 各切到最前面後呼叫預覽：圖冊與工作圖應拒絕；3D 視窗的筆數要和平面圖相同 |
| 文字修改指定頁面：主版拒絕、同名圖紙、從沒開過的工作圖、縮排與定位點、局部格式、多段落 | 測試模型沒有固定的主版名稱；縮排與定位點 Tapir 讀不到，要目視 | 各建一例後呼叫預覽：主版與同名要拒絕並列出候選；沒開過的工作圖記下讀不讀得到；另用一個有縮排的單段文字取代內容，看縮排是否被清掉 |
| 預覽後換專案再套用 | 腳本不開關專案；安全閘門會先停（離線測試涵蓋） | 用 MCP 用戶端預覽 → 開另一個測試副本 → 套用，應拒絕 |
| server 重啟後舊憑證 | 腳本在單一行程內呼叫工具 | 預覽 → 重啟 MCP server → 套用，應拒絕 |
| 建立類工具套用第二次預覽 | 內容相同的第二份預覽應該作廢；目前只有離線測試 | 預覽兩次 → 套用第一份 → 套用第二份，應拒絕、說明相同內容已套用過，且模型沒有多出元件 |
| 圖層顯示：兩張圖紙（或兩個工作圖）各自預覽 | 腳本要求平面圖在最前面，不切換視窗 | 圖紙 A 預覽 → 切到圖紙 B → 套用，應拒絕；再各自預覽、各自切回套用，兩張都要改到。另在平面圖預覽後換樓層再套用，記下是否被拒絕 |
| 批次的刪除核准與 `resultOf` | 刪除需要另一份可消耗的元件 | 副本中預覽一筆刪除，確認沒給 `allow_delete` 時拒絕 |
| 綠建材過期標章核准後寫入（`allow_expired`） | 沒有核准的拒絕已有案例；核准後的寫入還沒有 | 填一個過期日期，核准後寫入並讀回 |
| 超過單批上限的多批寫入與多步復原 | 產生大量元件，復原步數需要目視 | 在另一副本建超過 200 個元件後照回報的步數復原 |
| 手動編輯過框的、多段或弧形帷幕牆 | 狀態無法用固定尺寸描述 | 各建一道，確認預覽回報無法保留時不寫入 |
| 房間淨寬標註跟著牆移動 | 要移動模型裡的牆，腳本不做 | 跑完 `apply_room_clear_dimensions` 後，把牆 `MCP-LIVE-WE` 往東移 0.5 m：標註應變成 10.5。看完復原 |
| 房間淨寬標註：門、窗與開口（Opening） | 標在開口處該怎麼算還沒決定 | 在一間矩形房間的牆中間放一個全高開口，標註位置對著開口，看標註接在哪裡、讀回多少，由使用者判斷是否合用 |
| 房間淨寬標註：Zone 與牆的關聯 | 需要不同畫法的 Zone | 開放側、貼薄粉刷牆的房間各一間，用 `GetRelationsOfElements` 看 `wallParts` 列了哪些牆，和預覽的略過原因比對 |
| 房間淨寬標註：獨立薄粉刷牆、複合牆、弧牆、L 形房間 | 測試模型沒有這些牆；計算由離線測試涵蓋 | 另建一間有薄粉刷牆的房間，完成面與結構面各標一次，和手算比對 |
| 鎖定、熱連結、Teamwork 保留造成的略過 | 需要額外專案設定；Teamwork 被安全閘門排除 | 鎖定一個目標圖層，確認預覽列在 skipped |
| 立面板在 Tapir 3.2.0 以下的拒絕 | 要換附加元件版本 | 在舊版 Tapir 環境呼叫預覽 |
| 步行距離：兩層牆、通道、樓梯 Zone、走不到 | 各需另一層樓的模型 | 另建模型後比對手算路徑 |
| 步行距離：路徑不能穿過未指定的門抄捷徑 | 測試模型只有一個 Zone，穿過那扇門沒有別處可去，只能核對它列在 `undesignated_exterior_doors`、不算出口（抄捷徑由離線測試涵蓋） | 另建隔間兩側各有一扇外門的模型，確認沒有室內通路的那一側沒有路徑 |
| 內建 Zone 面積扣除規則、完整未使用庫件與屬性清查、多種 MEP 表、斷面外觀 | 依環境而定，沒有固定預期值 | 目視或依專案設定核對 |

## 記錄

每次執行會在 Git 忽略的 `live_tests/reports/` 寫出同名的 JSON 與 Markdown：四種判定、案例輸入、預期、讀回、沒測原因、復原步驟、待補工具。未宣告的模型文字會隱去；專案名稱、本機路徑、元件 GUID、原始錯誤訊息與 `plan_token` 不寫入。結束碼 `0` 表示沒有比對差異或執行失敗（仍可有「沒測」），`1` 表示至少一個案例不符，`2` 表示執行失敗或安全閘門停止。

跑完後，工具狀態與 `docs/version-support.md` 由維護者看過記錄再更新，腳本不改。

既有 `tests/test_live_ac28.py` 仍是離線回歸測試。此目錄由維護者手動執行，wheel、`.mcpb` 與 `plugin/` 的建置範圍不包含它。
