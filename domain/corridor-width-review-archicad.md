---
type: Knowledge Entry
title: "走廊淨寬檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-fable-5-2, at: "2026-12-29T00:00:00Z" }
sources:
  - id: bim-corridor-analysis-protocol
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/corridor-analysis-protocol.md
    title: "BIM_MCP_study 走廊防火分析與標註策略"
  - id: bim-building-code-tw
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/references/building-code-tw.md
    title: "BIM_MCP_study 台灣建築法規摘要（參考檔）"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: corridor-width-review-archicad
description: "用 Zone 多邊形量走廊各段的寬度，找出最窄處。適用 L 型、T 型與斜向走廊。使用者要檢查走廊寬度時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-code-lookup-tw.md, walking-distance-archicad.md, zone-takeoff-archicad.md]
  tags: [走廊, 淨寬, 避難, 走廊寬度]
---

# 走廊淨寬檢討資料（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 找走廊

依 Zone 名稱篩選：走廊、廊道、通道、Corridor。名稱沒有對到的動線空間，請使用者補充，不要自己猜。

## 量寬度

照上游的做法，有兩種量法，先用第一種，量不到才退用第二種。

### 方法 1：邊界線段（優先）

適用任意角度的走廊，包含斜向、L 型、T 型。上游記錄的精確度是 ±10mm。

1. 取 Zone 多邊形的所有邊。
2. 找出方向相差 5 度以內的平行邊。
3. 兩邊距離小於 100 mm 的，視為同一側牆的分段，排除。
4. 邊長小於寬度的，視為走廊的端部，排除。
5. 剩下的兩兩配對，投影有重疊才算同一段走廊。
6. 每段記錄寬度與位置，整條走廊取最小值。

圓弧走廊不適用以上配對，列為人工量測。

### 方法 2：外接方框（降級，只是估算）

取不到 Zone 邊界時（上游舉的例子：房間未封閉、未放置），可以退用外接方框：取 X、Y 兩個方向中較小的值當寬度。

- 上游寫明只適用垂直或水平的走廊。外接方框是對齊座標軸的矩形，斜向走廊會包進大量空白，上游寫「會嚴重錯誤（可能誤差 10 倍以上）」。
- 上游只寫了斜向走廊的限制。L 型、T 型走廊的外接方框同樣會包進走廊以外的範圍，用了要特別註明。
- 結果一定要標示量法：邊界線段標 `boundary_accurate`（精確計算），外接方框標 `bbox_estimate`（估算，不精確）。這兩個標示是上游的用字。報告裡估算值與精確量測分開列。

## 要扣除的東西

Zone 邊界到牆面為止。柱、消防箱、扶手、開啟的門扇、家具都可能減少有效寬度，Zone 邊界不一定反映。這些列為人工確認。

## 報告

每段列出寬度、位置、量法（`boundary_accurate` 或 `bbox_estimate`）。條文入口是第 92 條，寬度標準與兩側是否有居室、用途類組有關，由使用者確認適用哪一格。上游記錄的檢討值見下一節，須核驗。只列寬度、對照的數值與差額，不寫合格或不合格。

## 上游記錄的檢討值（須核驗）

以下數值照抄上游 BIM_MCP_study 的原文（2026-12-29 讀取，上游提交 `031580c`）。它們是上游記錄的檢討值，不是 AI 憑記憶寫的，也沒有對照現行條文。使用前由使用者核驗，並依[建築法規查證入口](building-code-lookup-tw.md)的記錄格式留下條號與查詢日期。

### 上游 Domain 的檢討值

出處：上游 `corridor-analysis-protocol.md`「核心邏輯」第 3 點，原文「檢查寬度是否符合建築技術規則（1.2m 與 1.6m 閥值）」。

- 1.2 m
- 1.6 m

上游沒有寫這兩個值各自適用哪一種情況。同檔的範例程式與「步驟 3：合規性檢查」用 1200 mm 當最小淨寬（原文「是否滿足最小淨寬 (例如 1200mm)」）。

上游的標示：沒有寫條號。該檔頁首的法規依據欄是空的，註記「TODO: 月小聚補法規條號或外部依據」。

### 上游參考檔的另一組數值

出處：上游 `references/building-code-tw.md`「3.1 走廊寬度」。

| 用途 | 兩側有居室 | 其他 |
|---|:---:|:---:|
| 住宅 | 1.2m | 0.9m |
| 辦公 | 1.6m | 1.2m |
| 學校 | 2.4m | 1.8m |
| 醫院 | 2.4m | 2.1m |

上游的標示：參考檔頁首寫「本文件僅供參考，實際法規以政府公告為準」，表內沒有寫條號。

### 兩組數值的關係

Domain 只寫 1.2 m 與 1.6 m 兩個值，沒有分用途；參考檔依用途與兩側是否有居室分成八格，數值從 0.9 m 到 2.4 m。上游沒有說明兩者怎麼對應。這裡兩組都列，不替它選；用哪一格由使用者決定，並寫在報告裡。

## 現在能做到哪裡

本 repo 沒有走廊寬度專用工具。本 repo 的工具只回傳面積等結果，不回傳多邊形座標，也不回傳外接方框。需要座標時，並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements`，或由使用者提供尺寸。取不到多邊形、但取得到這個 Zone 的外接方框時（由並行工具或使用者提供），照方法 2 估算並標示 `bbox_estimate`。兩者都沒有就停下來說明，不可推估。計算由 AI 依上述規則執行，並附上過程。

## 來源

改寫自 BIM_MCP_study 的同主題文件，Revit API 與 Revit 工具的部分已改成 Archicad 做法。外接方框的降級量法與數值照上游原文放回，沒有核對條文。原文連結在頁首的 `sources`。
