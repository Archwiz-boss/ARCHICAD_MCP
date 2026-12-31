---
type: Knowledge Entry
title: "梁頂對齊結構樓板（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T01:12:17+08:00" }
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
  version: "1.4"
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

## 結構功能怎麼讀

用 Tapir 的 `GetCategoryValuesOfElements`，類別填 `StructuralFunction`（[指令說明](https://github.com/ENZYME-APD/tapir-archicad-automation/blob/3.2.0/docs/commands/element-3.md)，Tapir 1.7.3 起有）。

- 值的名稱會跟著 Archicad 介面語言改變，GUID 不會，所以用 GUID 判斷。承重是 `C852BD7D-1198-2802-7E37-E4925B997B8B`（[Tapir 3.2.0 原始碼](https://github.com/ENZYME-APD/tapir-archicad-automation/blob/3.2.0/archicad-addon/Sources/GraphicOverrideCriterion.cpp)）。
- 「非承重」和「未定義」都不算承重。
- 讀不到的樓板（結構功能或圖層讀不到，看不出符不符合條件）不當成符合。`slab_filter` 會寫幾片讀不到和原因。
- 這種樓板在某支梁的取樣點上時，不論離梁頂多遠，那支梁都會附警告，寫明片數，並列出最近三片的 ID、GUID、圖層與高度差。要寫入、要使用者決定、略過的梁都寫在該列的 `warning`；已對齊的梁寫在 `unchanged_warnings`。
- 有兩種情形判斷不了，不會附這個警告：梁本身因幾何或權限略過，沒有取樣點；樓板的輪廓或高度讀不到，只計入 `slab_filter` 的 `unreadable_geometry`。

這個讀法依 Tapir 的文件與原始碼寫成，還沒在實機跑過。

## 高度與位置換算

- 梁頂 = 所屬樓層標高 + `level` + 參考線到梁頂的距離。
- 參考線到梁頂：錨點在上緣（Top…）為 0；在中線（Center、Middle…）為梁高 / 2；在下緣（Bottom…）為梁高。讀不到錨點時假設上緣置中並附警告。
- 樓板頂 = 樓板所屬樓層標高 + `level` + `offsetFromTop`；樓板底 = 樓板頂 − 厚度。
- 複合樓板算整片的頂與底，含面層。採用的樓板中有任何一片是複合樓板，就附警告並寫明是哪幾片。
- 梁身中線離參考線多遠，從起點往終點看：`offset` 為正，梁往左；錨點在左緣，梁往右半個梁寬；錨點在右緣，梁往左半個梁寬。
- 梁的兩側 = 梁身中線 ± 梁寬 / 2。

左右換算依 Tapir 的欄位說明與範例程式。實機測過的只有「錨點上緣、偏移 0、樓板頂對齊樓層」一種，其他組合要先校準。

## 找樓板

### `slab_top`

1. 在梁兩側外各取 9 點。
2. 收集取樣點上、頂面離目前梁頂不超過 `max_gap_m` 的結構樓板。
3. 高度不同，列入 `needs_decision`。
4. 高度都相同，再看命中點數夠不夠（見下面「命中太少」）。夠就用這個高度。只有一側有樓板的邊梁是正常情形，照樣對齊，並附警告寫明哪一側幾點沒有。

### `slab_bottom`

1. 沿梁身中線取 9 點。
2. 收集取樣點上、底面離目前梁頂不超過 `search_distance_m` 的結構樓板。
3. 照上游順序排：命中點最多 → 底面相對自身樓層最低 → 面積較大 → 距離較短。
4. 第一名離梁頂超過 `max_gap_m`，這支梁略過並寫明是哪片樓板，不改用較近的。樓層高接近 3 m 時，下一層的樓板可能排到第一，這時把 `search_distance_m` 改小。
5. `max_gap_m` 內的候選高度不同，列入 `needs_decision`。高度都相同，再看命中點數夠不夠。

### 命中太少

同一條取樣線的 9 點裡，至少要有 5 點落在採用的樓板上，否則不移梁，列入 `needs_decision`。

- **為什麼是 5 點**：上游要的是梁跨越的「主要樓板範圍」。5 點是過半；沒有過半，表示梁的大半段沒有這個高度的樓板，可能只是碰到一塊小板。上游沒有寫最少幾點，這個門檻是本專案訂的。
- **怎麼算**：`slab_top` 左右兩側分開算，取命中較多的一側，所以邊梁不會因為另一側沒有樓板被擋。同高的幾片樓板合起來算，同一點不重複計。
- **已經對齊的梁**：不必移動，仍計入 `unchanged`，命中不足寫在 `unchanged_warnings`。
- 使用者用 `target_slabs` 指定的樓板不受這個門檻限制，但命中不足會附警告。

樓板的挖空與弧形邊都算進去。

取樣 9 點、`search_distance_m` 3.0、`max_gap_m` 1.0 是上游記錄的檢討值（須核驗），後兩個可以改。本專案自己訂的是：兩端各內縮梁長的 5%、`slab_top` 的取樣點在梁側面外 0.05 m、高度差 1 mm 以內算同高。樓板和梁之間的縫大於 0.05 m 時，`slab_top` 會找不到樓板。

## 要使用者決定的梁

樓板高度不同，或命中太少時，梁列入 `needs_decision`，`reason` 寫是哪一種。每片候選樓板都列出 GUID、ID、圖層、高度、命中點數與位移。這些梁不會寫入。

使用者決定後，重新預覽，用 `target_slabs` 指定「梁 GUID：樓板 GUID」。指定的樓板要通過同樣的檢查：取樣點上有這片樓板，而且位移不超過 `max_gap_m`；不通過就略過並附原因。指定的樓板不符合篩選條件時仍會採用，但附警告。

## 略過的梁

斜梁、垂直彎曲梁、平面弧形梁、斷面繞軸旋轉的梁、熱連結內或不可編輯的梁。需要用到的梁寬或梁高讀不到、沿梁有變化時也略過；翻轉的梁若參考線不在中間，看不出梁身在哪一側，也略過。每一支都附原因。

## 流程

1. 上面兩件事一次問完，可附建議，由使用者決定。
2. 預覽。先和使用者核對 `slab_filter`：用了什麼條件、幾片符合、幾片排除、幾片讀不到。
3. 看舊高度 → 新高度（相同的合併）、樓板圖層、`needs_decision`、`skipped` 與警告；逐支的位移、目標樓板與依據「看明細」才列。已對齊的計入 `unchanged`，其中有警告的列在 `unchanged_warnings`。樓板圖層是完成面時，表示那片的結構功能設成了承重，要先和使用者確認。
4. **校準**：先只對一支梁（`beam_guids`）預覽並寫入，請使用者在 Archicad 剖面上確認。
5. 確認後對整批重新預覽，取得確認再寫入，逐筆檢查並讀回 `level`。

**憑證綁定的內容**：所有設定、篩選結果、專案裡每片樓板的圖層名稱、高度與輪廓、這批梁的高度與取樣位置、指定的樓板。預覽後任一項改變，套用會拒絕，要重新預覽。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 100 支梁送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不調整樓板、不改梁斷面。
- 熱連結內與不可編輯的梁列為 skipped。

## 上游方法對照

下表照上游 BIM_MCP_study `beam-slab-alignment.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `preview_beam_slab_alignment`／`apply_beam_slab_alignment` 的程式行為為準；改寫後只有離線測試。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。「2026-12-31 主人決定」指本專案的主人（執業建築師）當天回覆自己的畫法與要的做法。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 適用對象：模型中已存在的原生 StructuralFraming 樑；IFC 或連結模型的轉換不在此流程 | `direct`：指定樓層的 Beam 元件，可用 `beam_guids` 限定 | 無 | 熱連結內與不可編輯的梁列為 `skipped`。`beam_guids` 裡不在該樓層的 GUID 也列為 `skipped`。 |
| 對齊目標：樑頂貼齊樓板底 | `direct`：`slab_bottom`。另外多一種 `slab_top`（梁頂齊結構樓板頂），由使用者選，沒選就不給憑證 | 軟體不同（結構樓板與梁的畫法）／刻意改（2026-12-31 主人決定） | 主人的畫法是結構樓板貼著梁邊畫、梁頂和結構樓板頂齊平，完成面樓板另外蓋在上面。 |
| 寫入目標：起始樓層偏移、結束樓層偏移兩個例證參數；不為此建立新參數 | `approximate`：只寫梁的 `level` 一個值 | 軟體不同（Revit 樑兩端各有樓層偏移參數；Archicad 梁以參考線的 `level` 表示高度） | Archicad 的水平梁兩端同高。 |
| 兩端偏移可以分別寫入（斜樑） | `unsupported`：斜梁與垂直彎曲梁列為 `skipped` | 還沒做 | |
| 偏移量直接代表高度調整 | `approximate`：先依斷面錨點把梁頂換算成參考線高度；讀不到錨點時假設上緣置中並附警告 | 軟體不同（Archicad 梁的斷面錨點） | 換算依 Tapir 欄位說明推定，實機要先確認（見「高度與位置換算」）。 |
| 樓板候選只取結構樓板：名稱含 `樓板` 或以 `RC_` 開頭；排除完成面、包板、面板與其他非結構樓板，除非使用者明確指定 | `approximate`：用圖層名稱、結構功能（承重）篩選，可單用或並用，由使用者給條件；沒給就不給憑證（`beam_guids` 的每支梁都已指定樓板時除外） | 軟體不同（Revit 用樓板的類型名稱；Archicad 用圖層與結構功能）／刻意改（2026-12-31 主人決定） | 預覽列出幾片符合、排除、讀不到；讀不到的不當成符合。使用者可用 `target_slabs` 指定不符合條件的樓板，會附警告。Roof、Mesh、Shell 不在候選內。 |
| 沿樑的 LocationCurve 取樣（`beamSampleCount` 9，兩端內縮） | `direct`：`slab_bottom` 沿梁身中線取 9 點。`slab_top` 改在梁的左右兩側外各取 9 點 | 軟體不同（Archicad 的參考線可以不在梁中間；樓板貼著梁邊時，梁的位置沒有結構樓板）／刻意改（2026-12-31 主人決定） | 9 是上游記錄的檢討值（須核驗）。上游沒有寫內縮多少，本專案用梁長的 5%。 |
| `requireBothEnds`：兩端都要命中 | `approximate`：不要求兩端都命中；一條取樣線要有過半（5 點）落在樓板上才移梁，否則列入 `needs_decision`。沒命中的點數寫在警告 | 還沒做 | 過半的門檻是本專案訂的，理由見「命中太少」。 |
| 弧形樑沿實際 LocationCurve 取樣 | `unsupported`：平面弧形梁列為 `skipped` 並附原因 | 還沒做 | |
| 搜尋距離 `maxSearchDistanceMm` 3000 內收集樓板底命中 | `direct`：`slab_bottom` 用 `search_distance_m`（預設 3 m），和位移上限分開。`slab_top` 只看 `max_gap_m` 內的樓板頂 | 無（`slab_top` 不在上游範圍） | 3000 mm 是上游記錄的檢討值（須核驗）。 |
| 依樓板分組，以命中數最多者為主要覆蓋；組內取樓板底相對自身樓層偏移最低者，再比面積大、距離短。上游明寫正確樓板**不是最近的命中**，也不是面積最大的樓板 | `approximate`：`slab_bottom` 照同一個順序排；排第一的超過 `max_gap_m` 就略過這支梁，不改用較近的。兩種對齊方式遇到可及的樓板高度不同（超過 1 mm），都不自動挑，列入 `needs_decision` | 刻意改（2026-12-31 主人決定） | 使用者用 `target_slabs` 為個別梁指定樓板，指定的也要通過同樣的取樣點與位移檢查。上游另有警告：不得悄悄把選板規則切回 nearest-floor 或整個模型最大面積。 |
| 起點與終點共用同一片目標樓板，避免端點分裂 | `direct`：一支梁只寫一個值 | 無 | |
| 斜板或形狀編輯樓板：以取樣點所在三角面內插 Z；不得用整體 bounding box 或平均高程 | `unsupported`：樓板頂＝樓層標高＋`level`＋`offsetFromTop`，樓板底再減厚度，一片只有一個高度 | 還沒做 | Archicad 的 Slab 能不能傾斜、斜屋面類元件怎麼讀，未查證。 |
| `toleranceMm` 5 內視為已貼齊 | `approximate`：差值在 0.000001 m 以內才算 `unchanged`，讀回容差 0.1 mm | 原因不明 | 5 mm 是上游記錄的檢討值（須核驗）。差 1 mm 的梁本專案也會移動。 |
| `maxDeltaMm` 1000 作為位移安全上限；診斷時可暫時提高，未經使用者確認不套用大幅位移 | `direct`：超出 `max_gap_m`（預設 1 m）的梁不移動，可由使用者改值 | 無 | 1000 mm 是上游記錄的檢討值（須核驗）。使用者指定的樓板也受這個上限限制。 |
| `alignWhenTopAboveFloorBottom`：梁頂高於樓板底就要降，即使還沒超過樓板頂 | `direct`：`slab_bottom` 只要高度不同就移 | 無 | |
| 本流程以降梁為題；梁頂低於樓板底時是否上移，上游文件沒有寫明 | `approximate`：梁頂低於對齊目標時會往上移 | 原因不明 | 預覽的 `shift_m` 正值表示上移，確認前要看。 |
| `disallowJoinsBeforeAlign`：套用前取消樑兩端接合；dry-run 不改接合 | `unsupported` | 還沒做 | Archicad 梁接合是否影響結果、Tapir 有無對應指令，未查證。校準時請在剖面上看梁端。 |
| `postAlignGeometryCorrection`：寫入後重新取樣實際幾何，在 `maxGeometryCorrectionMm` 內補償凸出 | `unsupported`：只讀回 `level` 值 | 還沒做 | |
| 先 `dryRun`，目標樓板驗證通過才 `apply` | `direct`：預覽列出每支梁的目標樓板、依據與新舊高度，單次憑證套用 | 無 | `ModifyBeams` 沒有 dryRun，預覽是由讀取值計算。 |
| 校正案例：改選板邏輯後先 dry-run 指定的校正樑並確認樓板 ID | `discover`：由使用者指定一支梁先寫入，在剖面上確認 | 無 | 上游列的元素 ID 屬於該專案，不沿用。 |
| 套用後再跑一次 dry-run，完成狀態是處理過的樑 `PlannedCount = 0` 或只剩可接受的略過原因 | `approximate`：套用後讀回 `level`；重跑預覽時已對齊者計入 `unchanged`，流程沒有要求重跑 | 原因不明 | |
| 指令循序執行，每次指令一個 Transaction | `approximate`：每 100 支一批，每批一個復原步驟 | 軟體不同（Revit 的 Transaction；Archicad 以指令為復原步驟） | |
