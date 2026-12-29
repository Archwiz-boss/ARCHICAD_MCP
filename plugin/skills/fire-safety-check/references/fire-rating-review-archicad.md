---
type: Knowledge Entry
title: "防火時效檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-fable-5-2, at: "2026-12-29T00:00:00Z" }
sources:
  - id: bim-fire-rating-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/fire-rating-check.md
    title: "BIM_MCP_study 防火等級檢查流程"
  - id: bim-building-code-tw
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/references/building-code-tw.md
    title: "BIM_MCP_study 台灣建築法規摘要（參考檔）"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: fire-rating-review-archicad
description: "盤點牆、樓板、門窗的防火時效屬性，找出沒填、格式不一致與需要人工核對的元件。使用者要檢查防火時效或防火區劃時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-29"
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
3. 需要的時效對照哪一張表。上游記錄了依建築類型的對照表，見下方「上游記錄的檢討值」，須核驗後才能當依據。專案另有對照表（元件類型、部位、樓層、時效）時，由使用者提供。報告要寫明用的是哪一張表、有沒有核驗過。

## 步驟

1. 用 `find_elements` 取得牆、柱、梁、樓板、門、窗。
2. 用 `get_element_table` 讀防火時效、樓層、圖層與元件 ID。
3. 分成四組：有值、空白、格式不認得、沒有這個屬性。
4. 依建築用途，和選定的對照表比對（上游記錄的表，或使用者提供的表），列出低於該表數值的元件。上游 Domain 的表只有外牆與內牆兩欄，參考檔的表另有樑柱一欄；表上沒有對應欄位的元件（樓板、門窗等）只盤點、不比對，除非使用者另給對照表。
5. 用 `highlight_elements_by_value` 依屬性值暫時高亮，方便看出區劃線有沒有斷。

## 上游記錄的檢討值（須核驗）

以下數值照抄上游 BIM_MCP_study 的原文（2026-12-29 讀取，上游提交 `031580c`）。它們是上游記錄的檢討值，不是 AI 憑記憶寫的，也沒有對照現行條文。使用前由使用者核驗，並依[建築法規查證入口](building-code-lookup-tw.md)的記錄格式留下條號與查詢日期。

### 上游 Domain 的對照表

出處：上游 `fire-rating-check.md`「步驟 4：比對法規標準」，原文「根據建築用途判斷防火時效要求」。

| 建築類型 | 外牆防火時效 | 內牆防火時效 |
|---|:---:|:---:|
| 住宅（6層以下） | 1 小時 | 30 分鐘 |
| 住宅（7層以上） | 2 小時 | 1 小時 |
| 辦公大樓 | 2 小時 | 1 小時 |
| 商場 | 2 小時 | 1 小時 |

上游的標示：這張表沒有寫條號。該檔頁首的法規依據欄是空的，註記「TODO: 月小聚補法規條號或外部依據」。

### 上游參考檔的另一組數值

上游在同一步驟寫「參考 `domain/references/building-code-tw.md` 取得詳細標準」。該參考檔的表如下。

出處：上游 `references/building-code-tw.md`「2.1 建築物防火構造標準」。

| 樓層數 | 主要構造 | 外牆 | 樑柱 |
|:---:|:---:|:---:|:---:|
| 1~3層 | 一般構造 | 30分鐘 | 30分鐘 |
| 4~6層 | 耐火構造 | 1小時 | 1小時 |
| 7~14層 | 耐火構造 | 2小時 | 2小時 |
| 15層以上 | 耐火構造 | 3小時 | 3小時 |

出處：同檔「2.2 防火區劃」。

| 區劃類型 | 面積限制 | 防火時效 |
|---|:---:|:---:|
| 水平區劃 | 1,500㎡ | 1小時 |
| 垂直區劃 | 每3層 | 1小時 |
| 特殊區劃 | 視用途 | 2小時 |

上游的標示：參考檔頁首寫「本文件僅供參考，實際法規以政府公告為準」，表內沒有寫條號。

### 兩組數值不一致的地方

兩張表的分法不同：Domain 的表依建築類型，參考檔的表依樓層數。同一棟建築可能查到不同的值，例如 3 層的住宅，外牆在 Domain 的表是 1 小時，在參考檔的表是 30 分鐘。上游沒有說以哪一張為準。這裡兩張都列，不替它選；用哪一張由使用者決定，並寫在報告裡。

## 一定要人工看的

- 區劃牆是否連續到上層樓板，天花板內有沒有斷開。
- 區劃牆上的門窗是否為防火門窗。
- 管線穿越區劃的地方有沒有防火填塞。
- 樓梯間、電梯間、管道間的垂直區劃。
- 屬性有填，不代表實際構造有相應的證明文件。

## 條文入口

主要構造的防火時效查第 70 條，防火區劃從第 79 條查起，11 層以上另查第 83 條。

## 報告

列出各組數量、空白與格式錯誤的元件清單、低於對照表的元件清單，以及上面的人工確認項目。寫明對照的是哪一張表、該表是否已由使用者核驗。不寫合格或不合格。

## 來源

改寫自 BIM_MCP_study 的同主題文件，Revit API 與 Revit 工具的部分已改成 Archicad 做法。對照表與數值照上游原文放回，沒有核對條文。原文連結在頁首的 `sources`。
