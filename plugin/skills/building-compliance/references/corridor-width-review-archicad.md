---
type: Knowledge Entry
title: "走廊淨寬檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-corridor-analysis-protocol
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/corridor-analysis-protocol.md
    title: "BIM_MCP_study 走廊防火分析與標註策略"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: corridor-width-review-archicad
description: "用 Zone 多邊形量走廊各段的寬度，找出最窄處。適用 L 型、T 型與斜向走廊。使用者要檢查走廊寬度時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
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

不要用外接方框的短邊當寬度，斜向或 L 型走廊會錯很多。

1. 取 Zone 多邊形的所有邊。
2. 找出方向相差 5 度以內的平行邊。
3. 兩邊距離小於 100 mm 的，視為同一側牆的分段，排除。
4. 邊長小於寬度的，視為走廊的端部，排除。
5. 剩下的兩兩配對，投影有重疊才算同一段走廊。
6. 每段記錄寬度與位置，整條走廊取最小值。

圓弧走廊不適用以上配對，列為人工量測。

## 要扣除的東西

Zone 邊界到牆面為止。柱、消防箱、扶手、開啟的門扇、家具都可能減少有效寬度，Zone 邊界不一定反映。這些列為人工確認。

## 報告

每段列出寬度、位置、量法。條文入口是第 92 條，寬度標準與兩側是否有居室、用途類組有關，由使用者確認適用哪一格。

## 現在能做到哪裡

本 repo 沒有走廊寬度專用工具。本 repo 的工具只回傳面積等結果，不回傳多邊形座標。需要座標時，並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements`，或由使用者提供尺寸；沒有座標就停下來說明，不可推估。配對計算由 AI 依上述規則執行，並附上過程。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
