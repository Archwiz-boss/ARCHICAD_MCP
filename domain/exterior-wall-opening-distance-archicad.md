---
type: Knowledge Entry
title: "外牆開口距離檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-exterior-wall-opening-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/exterior-wall-opening-check.md
    title: "BIM_MCP_study 外牆開口檢討工作流程"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: exterior-wall-opening-distance-archicad
description: "計算外牆門窗到基地境界線與鄰棟的水平距離，供外牆開口與防火間隔檢討。使用者要檢查開窗距離或防火間隔時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [exterior-openings-review-archicad.md, building-code-lookup-tw.md, fire-rating-review-archicad.md]
  tags: [外牆開口, 境界線, 防火間隔, 鄰棟間隔, 開窗]
---

# 外牆開口距離檢討資料（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 需要的資料

1. **外部開口**：用 `get_exterior_openings_by_zone` 取得候選，判斷依據見[外部開口檢討資料](exterior-openings-review-archicad.md)。`same_zone_both_sides` 是另外供確認的清單，不是候選清單。
2. **基地境界線**：請使用者指定是哪一條多段線或圖層。模型裡常有好幾條相近的線，不可自動挑。
3. **同一基地的其他建築物**：在同一個檔案或熱連結裡，由使用者確認。
4. **鄰接狀況**：哪一側臨道路或永久性空地、寬度多少，由使用者提供。

## 計算

- 距離從**開口最近的邊**量到境界線，不是從開口中心量。上游文件用中心點，會低估大開口的風險，本方法改用最近點。
- 境界線是折線，取到每一段的最短距離，再取最小值。
- 陽臺、雨遮等突出物另外量，不能只量牆。
- 鄰棟之間要分兩種：兩側都有開口，與只有一側有開口。
- 居室的開口面積合計另列，部分例外規定會用到。

## 條文入口

| 檢討 | 條文 | 要對照的欄位 |
|---|---|---|
| 外牆開口與境界線、鄰棟開口 | 第 45 條 | 距離、開口材料、用途 |
| 防火間隔 | 第 110 條 | 距離、外牆時效、開口的防火設備、開口面積 |

## 報告

每個開口一列：元件 ID、所在 Zone、面積、到境界線的最短距離、對應的線段、到鄰棟的距離、待確認事項。沒有境界線資料時，停在開口清單，不推算距離。

## 現在能做到哪裡

工具能提供外部開口候選與面積。到境界線的距離沒有專用工具。本 repo 的工具只回傳面積等結果，不回傳多邊形座標。需要座標時，並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements`，或由使用者提供尺寸；沒有座標就停下來說明，不可推估。有座標時由 AI 計算，並附上過程。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
