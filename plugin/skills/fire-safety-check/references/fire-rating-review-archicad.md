---
type: Knowledge Entry
title: "防火時效檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-fire-rating-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/fire-rating-check.md
    title: "BIM_MCP_study 防火等級檢查流程"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: fire-rating-review-archicad
description: "盤點牆、樓板、門窗的防火時效屬性，找出沒填、格式不一致與需要人工核對的元件。使用者要檢查防火時效或防火區劃時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-code-lookup-tw.md, element-query.md, element-highlight-by-value.md]
  tags: [防火時效, 防火區劃, 防火門, 防火牆]
---

# 防火時效檢討資料（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 先確認

1. 防火時效記在哪個屬性。用 `list_properties` 查，專案常同時有內建與自訂屬性。
2. 數值的寫法：小時或分鐘，例如「1」「60」「1hr」。寫法不一致就先列出來，不要自動換算後當成正確。
3. 需要的時效由誰提供。請使用者給對照表（元件類型、部位、樓層、時效），不要用「住宅幾層就是幾小時」這種簡化表。

## 步驟

1. 用 `find_elements` 取得牆、柱、梁、樓板、門、窗。
2. 用 `get_element_table` 讀防火時效、樓層、圖層與元件 ID。
3. 分成四組：有值、空白、格式不認得、沒有這個屬性。
4. 和使用者的對照表比對，列出低於要求值的元件。
5. 用 `highlight_elements_by_value` 依屬性值暫時高亮，方便看出區劃線有沒有斷。

## 一定要人工看的

- 區劃牆是否連續到上層樓板，天花板內有沒有斷開。
- 區劃牆上的門窗是否為防火門窗。
- 管線穿越區劃的地方有沒有防火填塞。
- 樓梯間、電梯間、管道間的垂直區劃。
- 屬性有填，不代表實際構造有相應的證明文件。

## 條文入口

主要構造的防火時效查第 70 條，防火區劃從第 79 條查起，11 層以上另查第 83 條。

## 報告

列出各組數量、空白與格式錯誤的元件清單、低於對照表的元件清單，以及上面的人工確認項目。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
