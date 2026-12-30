---
type: Knowledge Entry
title: "梁頂貼齊樓板底（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:35:26+08:00" }
sources:
  - id: bim-beam-slab
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-slab-alignment.md
    title: "BIM_MCP_study 梁頂貼齊樓板底（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: beam-slab-alignment-archicad
description: "把一層樓的水平直梁調到梁頂貼齊其中點上下指定範圍內的樓板底：依斷面錨點換算梁頂、找出正確的樓板、預覽新舊高度，先校準一支梁再批次，寫入後讀回。使用者要降梁、梁貼樓板底時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [ifc-structural-review-archicad.md, write-preview-archicad.md]
  tags: [梁, 樓板, beam, slab, 對齊, 結構]
---

# 梁頂貼齊樓板底（Archicad）

## 對照

Revit 的起始／結束樓層偏移 → Archicad 梁的 `level`（參考線相對所屬樓層的高度）。Archicad 的水平梁兩端同高，所以只寫一個值；斜梁與垂直彎曲梁不處理。

## 高度換算

- 梁頂 = 所屬樓層標高 + level + 參考線到梁頂的距離。
- 參考線到梁頂：錨點在上緣（Top…）為 0；在中線（Center、Middle…）為梁高 / 2；在下緣（Bottom…）為梁高。讀不到錨點時假設上緣並附警告。
- 樓板頂 = 樓板所屬樓層標高 + level + offsetFromTop；樓板底 = 樓板頂 − 厚度。

這兩個換算是依 Tapir 欄位說明推定，實機驗證時要先確認。

## 找樓板

以梁中點做平面判斷：中點落在樓板輪廓內、不在挖空內，且樓板底與目前梁頂的差在 `max_gap_m`（預設 1 m）以內。有好幾片符合時取最接近的一片並附警告。

## 流程

1. 預覽：列出每支梁的舊 level、新 level、位移量、對應樓板；已貼齊的計入 unchanged。
2. **校準**：先只對一支梁（`beam_guids`）寫入，請使用者在 Archicad 剖面上確認貼齊。
3. 確認後批次寫入，逐筆檢查並讀回 level。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 100 支梁送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不調整樓板、不改梁斷面。
- 熱連結內與不可編輯的梁列為 skipped。

## 上游方法對照

下表照上游 BIM_MCP_study `beam-slab-alignment.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `preview_beam_slab_alignment`／`apply_beam_slab_alignment` 的程式行為為準。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 適用對象：模型中已存在的原生 StructuralFraming 樑；IFC 或連結模型的轉換不在此流程 | `direct`：指定樓層的 Beam 元件，可用 `beam_guids` 限定 | 無 | 熱連結內與不可編輯的梁列為 `skipped`。`beam_guids` 裡不在該樓層的 GUID 會被直接略過，不會回報。 |
| 寫入目標：起始樓層偏移、結束樓層偏移兩個例證參數；不為此建立新參數 | `approximate`：只寫梁的 `level` 一個值 | 軟體不同（Revit 樑兩端各有樓層偏移參數；Archicad 梁以參考線的 `level` 表示高度） | 見上方「對照」。 |
| 兩端偏移可以分別寫入（斜樑） | `unsupported`：斜梁與垂直彎曲梁列為 `skipped` | 還沒做 | |
| 偏移量直接代表高度調整 | `approximate`：先依斷面錨點把梁頂換算成參考線高度；讀不到錨點時假設上緣並附警告 | 軟體不同（Archicad 梁的斷面錨點） | 換算依 Tapir 欄位說明推定，實機要先確認（見「高度換算」）。 |
| 樓板候選只取結構樓板：名稱含 `樓板` 或以 `RC_` 開頭；排除完成面、包板、面板與其他非結構樓板，除非使用者明確指定 | `unsupported`：拿全部樓層的所有 Slab 當候選，不看名稱、圖層或結構用途 | 還沒做 | 完成面、鋪面類的 Slab 可能被選中。讀不到的 Slab 只計入 `unreadable` 數量，正確的那片讀不到時可能改選別片。Roof、Mesh、Shell 不在候選內。 |
| 沿樑的 LocationCurve 取樣（`beamSampleCount` 9，兩端內縮），`requireBothEnds` 兩端都要命中 | `approximate`：只取起訖點連線的中點一個點 | 還沒做 | 9 是上游記錄的檢討值（須核驗）。跨兩片樓板的梁只看中點那一片。 |
| 弧形樑沿實際 LocationCurve 取樣 | `unsupported`：仍取起訖點的弦中點，平面弧形梁不會被擋下，也沒有警告 | 還沒做 | 弦中點可能不在梁上，會查到錯的樓板。弧形梁請用 `beam_guids` 排除。 |
| 搜尋距離 `maxSearchDistanceMm` 3000 內收集樓板底命中 | `approximate`：搜尋範圍與位移上限共用 `max_gap_m`（預設 1 m） | 原因不明 | 3000 mm 是上游記錄的檢討值（須核驗）。 |
| 依樓板分組，以命中數最多者為主要覆蓋；組內取樓板底相對自身樓層偏移最低者，再比面積大、距離短。上游明寫正確樓板**不是最近的命中**，也不是面積最大的樓板 | `approximate`：取樓板底與目前梁頂**最接近**的一片；有多片符合時附警告 | 原因不明 | 與上游的規則相反之處。上游另有警告：不得悄悄把選板規則切回 nearest-floor 或整個模型最大面積。結構板上方另有完成面板時，本專案容易選到較近的那片。 |
| 起點與終點共用同一片目標樓板，避免端點分裂 | `direct`：一支梁只寫一個值 | 無 | |
| 斜板或形狀編輯樓板：以取樣點所在三角面內插 Z；不得用整體 bounding box 或平均高程 | `unsupported`：樓板底＝樓層標高＋`level`＋`offsetFromTop`−厚度，一片只有一個高度 | 還沒做 | Archicad 的 Slab 能不能傾斜、斜屋面類元件怎麼讀，未查證。 |
| `toleranceMm` 5 內視為已貼齊 | `approximate`：差值在 0.000001 m 以內才算 `unchanged`，讀回容差 0.1 mm | 原因不明 | 5 mm 是上游記錄的檢討值（須核驗）。差 1 mm 的梁本專案也會移動。 |
| `maxDeltaMm` 1000 作為位移安全上限；診斷時可暫時提高，未經使用者確認不套用大幅位移 | `direct`：超出 `max_gap_m`（預設 1 m）的梁不移動，可由使用者改值 | 無 | 1000 mm 是上游記錄的檢討值（須核驗）。位移量等於樓板底與梁頂的差，所以 `max_gap_m` 同時是位移上限。 |
| `alignWhenTopAboveFloorBottom`：梁頂高於樓板底就要降，即使還沒超過樓板頂 | `direct`：只要高度不同就移 | 無 | |
| 本流程以降梁為題；梁頂低於樓板底時是否上移，上游文件沒有寫明 | `approximate`：範圍內的梁低於樓板底時會往上移 | 原因不明 | 預覽的 `shift_m` 正值表示上移，確認前要看。 |
| `disallowJoinsBeforeAlign`：套用前取消樑兩端接合；dry-run 不改接合 | `unsupported` | 還沒做 | Archicad 梁接合是否影響結果、Tapir 有無對應指令，未查證。 |
| `postAlignGeometryCorrection`：寫入後重新取樣實際幾何，在 `maxGeometryCorrectionMm` 內補償凸出 | `unsupported`：只讀回 `level` 值 | 還沒做 | |
| 先 `dryRun`，目標樓板驗證通過才 `apply` | `direct`：預覽列出每支梁的目標樓板與新舊高度，單次憑證套用 | 無 | `ModifyBeams` 沒有 dryRun，預覽是由讀取值計算。 |
| 校正案例：改選板邏輯後先 dry-run 指定的校正樑並確認樓板 ID | `discover`：由使用者指定一支梁先寫入，在剖面上確認 | 無 | 上游列的元素 ID 屬於該專案，不沿用。 |
| 套用後再跑一次 dry-run，完成狀態是處理過的樑 `PlannedCount = 0` 或只剩可接受的略過原因 | `approximate`：套用後讀回 `level`；重跑預覽時已貼齊者計入 `unchanged`，流程沒有要求重跑 | 原因不明 | |
| 指令循序執行，每次指令一個 Transaction | `approximate`：每 100 支一批，每批一個復原步驟 | 軟體不同（Revit 的 Transaction；Archicad 以指令為復原步驟） | |
