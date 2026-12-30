---
type: Knowledge Entry
title: "梁頂對齊結構樓板（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T00:46:00+08:00" }
sources:
  - id: bim-beam-slab
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/031580c0385384758ea2ee803b3df2fac58dfe5f/domain/beam-slab-alignment.md
    title: "BIM_MCP_study 梁頂貼齊樓板底（Revit 版，基準提交 031580c）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: beam-slab-alignment-archicad
description: "把一層樓的水平直梁調到對齊結構樓板：樓板貼著梁邊時梁頂齊樓板頂，樓板蓋過梁時梁頂貼樓板底，由使用者選；用圖層與結構功能認結構樓板，沿梁取樣，高度不同時列給使用者決定，預覽後先校準一支再批次。使用者要降梁、梁頂齊樓板頂、梁貼樓板底時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [ifc-structural-review-archicad.md, write-preview-archicad.md]
  tags: [梁, 樓板, beam, slab, 對齊, 結構, 結構功能, 圖層]
---

# 梁頂對齊結構樓板（Archicad）

## 先問使用者兩件事

工具不替使用者猜。少了任一項，預覽只回報還要選什麼，不給憑證。

1. **樓板怎麼畫**（`alignment`）

   | 值 | 樓板和梁的關係 | 梁頂對齊 |
   |---|---|---|
   | `slab_top` | 結構樓板貼著梁邊畫，梁的位置沒有結構樓板 | 結構樓板頂 |
   | `slab_bottom` | 結構樓板整片蓋過梁（上游 Revit 的方法） | 結構樓板底 |

2. **怎麼認結構樓板**：下面兩種可以單用，也可以並用。並用時兩個條件都要符合。

   - `structural_layers`：圖層名稱，要寫完整名稱（不分大小寫）。專案沒有這個圖層就拒絕預覽。
   - `load_bearing_only`：元件的結構功能是「承重」。

沒選時，預覽會列出專案的樓板在各圖層、各結構功能各有幾片，拿這份給使用者選。

結構樓板上面常另外蓋一層完成面樓板。沒有篩選就會對齊到完成面，所以工具不接受「全部樓板都算」。

## 上游怎麼做，這裡怎麼做

上游是 Revit 版的 `beam-slab-alignment.md`（基準提交 031580c）。

| 上游（Revit） | 這裡（Archicad） | 為什麼不同 |
|---|---|---|
| 只有一種對齊：梁頂貼樓板底 | 多一種 `slab_top`，由使用者選 | 刻意改。本專案維護者（執業建築師）2026-12-31 決定：專案裡結構樓板貼著梁邊畫，梁頂和結構樓板頂齊平 |
| 用樓板名稱認結構樓板：名稱含「樓板」或以 `RC_` 開頭，排除完成面、包板、面板 | 用圖層名稱、結構功能，沒給條件就不做 | 刻意改。維護者 2026-12-31 決定用這兩種；Archicad 的樓板沒有 Revit 的類型名稱 |
| 沿梁的 LocationCurve 取樣，兩端內縮；9 點 | `slab_bottom` 沿梁身中線取 9 點；`slab_top` 在梁兩側外各取 9 點 | 取樣數照上游。中線要換算，因為 Archicad 的參考線可以不在梁中間（軟體不同） |
| 命中最多的樓板為主；再比樓板底相對自身樓層最低、面積較大、距離較短；不取最近 | `slab_bottom` 照同一個順序 | 相同 |
| 選定一片就用，不管沿線還有沒有別的高度 | 高度不同時不自動挑，列給使用者決定；`slab_bottom` 的候選仍照上游順序排 | 刻意改。維護者 2026-12-31 決定 |
| 寫起始、結束樓層偏移兩個值，兩端同一片樓板 | 只寫一個 `level` | 軟體不同。Archicad 的水平梁兩端同高 |
| 逐點算斜板、形狀編輯樓板的局部高度 | 樓板工具畫的樓板是平的，用樓板設定算一個高度。屋頂、薄殼、網面不列入 | 軟體不同；斜板用別的工具畫時還沒做 |
| 套用前取消梁端接合，套用後取樣實際幾何再補償 | 不做，套用後只讀回 `level` | 還沒做。校準時請在剖面上看梁端 |
| 搜尋距離 3000 mm、最大位移 1000 mm、容差 5 mm | `search_distance_m` 3.0、`max_gap_m` 1.0；高度差 1 mm 以內算同高 | 前兩個是上游記錄的檢討值（須核驗），可以改。容差沒有沿用 |

本專案自己訂、不是上游的數字：兩端各內縮梁長的 5%（上游只說「一段距離」）、`slab_top` 的取樣點在梁側面外 0.05 m、高度差 1 mm 以內算同高。樓板和梁之間的縫大於 0.05 m 時會找不到樓板。

## 結構功能怎麼讀

用 Tapir 的 `GetCategoryValuesOfElements`，類別填 `StructuralFunction`（[指令說明](https://github.com/ENZYME-APD/tapir-archicad-automation/blob/3.2.0/docs/commands/element-3.md)，Tapir 1.7.3 起有）。

- 值的名稱會跟著 Archicad 介面語言改變，GUID 不會，所以用 GUID 判斷。承重是 `C852BD7D-1198-2802-7E37-E4925B997B8B`（[Tapir 3.2.0 原始碼](https://github.com/ENZYME-APD/tapir-archicad-automation/blob/3.2.0/archicad-addon/Sources/GraphicOverrideCriterion.cpp)）。
- 「非承重」和「未定義」都不算承重。
- 讀不到的樓板不當成符合。`slab_filter` 會寫幾片讀不到和原因；這種樓板在某支梁的取樣點上時，那支梁會附警告。

這個讀法依 Tapir 的文件與原始碼寫成，還沒在實機跑過。

## 高度與位置換算

- 梁頂 = 所屬樓層標高 + `level` + 參考線到梁頂的距離。
- 參考線到梁頂：錨點在上緣（Top…）為 0；在中線（Center、Middle…）為梁高 / 2；在下緣（Bottom…）為梁高。讀不到錨點時假設上緣置中並附警告。
- 樓板頂 = 樓板所屬樓層標高 + `level` + `offsetFromTop`；樓板底 = 樓板頂 − 厚度。
- 複合樓板算整片的頂，含面層。`slab_top` 對到複合樓板時會附警告。
- 梁身中線離參考線多遠，從起點往終點看：`offset` 為正，梁往左；錨點在左緣，梁往右半個梁寬；錨點在右緣，梁往左半個梁寬。
- 梁的兩側 = 梁身中線 ± 梁寬 / 2。

左右換算依 Tapir 的欄位說明與範例程式。實機測過的只有「錨點上緣、偏移 0、樓板頂對齊樓層」一種，其他組合要先校準。

## 找樓板

### `slab_top`

1. 在梁兩側外各取 9 點。
2. 收集取樣點上、頂面離目前梁頂不超過 `max_gap_m` 的結構樓板。
3. 高度都相同就用這個高度。只有一側有樓板（邊梁）也算，並附警告寫明哪一側幾點沒有。
4. 高度不同，列入 `needs_decision`。

### `slab_bottom`

1. 沿梁身中線取 9 點。
2. 收集取樣點上、底面離目前梁頂不超過 `search_distance_m` 的結構樓板。
3. 照上游順序排：命中點最多 → 底面相對自身樓層最低 → 面積較大 → 距離較短。
4. 第一名離梁頂超過 `max_gap_m`，這支梁略過並寫明是哪片樓板，不改用較近的。樓層高接近 3 m 時，下一層的樓板可能排到第一，這時把 `search_distance_m` 改小。
5. `max_gap_m` 內的候選高度不同，列入 `needs_decision`。

樓板的挖空與弧形邊都算進去。

## 高度不同時

`needs_decision` 列出每片候選樓板的 GUID、ID、高度、命中點數與位移。這些梁不會寫入。

使用者決定後，重新預覽，用 `target_slabs` 指定「梁 GUID：樓板 GUID」。指定的樓板要通過同樣的檢查：取樣點上有這片樓板，而且位移不超過 `max_gap_m`；不通過就略過並附原因。指定的樓板不符合篩選條件時仍會採用，但附警告。

## 略過的梁

斜梁、垂直彎曲梁、平面弧形梁、斷面繞軸旋轉的梁、熱連結內或不可編輯的梁。需要用到的梁寬或梁高讀不到、沿梁有變化時也略過；翻轉的梁若參考線不在中間，看不出梁身在哪一側，也略過。每一支都附原因。

## 流程

1. 問清楚上面兩件事。
2. 預覽。先和使用者核對 `slab_filter`：用了什麼條件、幾片符合、幾片排除、幾片讀不到。
3. 逐支看舊高度、新高度、位移、目標樓板與依據；看 `needs_decision`、`skipped` 與警告。已對齊的計入 `unchanged`。
4. **校準**：先只對一支梁（`beam_guids`）預覽並寫入，請使用者在 Archicad 剖面上確認。
5. 確認後對整批重新預覽，取得確認再寫入，逐筆檢查並讀回 `level`。

**憑證綁定的內容**：所有設定、篩選結果、專案裡每片樓板的高度與輪廓、這批梁的高度與取樣位置、指定的樓板。預覽後任一項改變，套用會拒絕，要重新預覽。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 100 支梁送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不調整樓板、不改梁斷面。
- 熱連結內與不可編輯的梁列為 skipped。
