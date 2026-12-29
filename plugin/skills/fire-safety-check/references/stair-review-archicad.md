---
type: Knowledge Entry
title: "樓梯檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-stair-compliance-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/stair-compliance-check.md
    title: "BIM_MCP_study 全樓梯法規檢討流程"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: stair-review-archicad
description: "整理一般樓梯與無障礙樓梯檢討需要的資料：先問用途、再分類、量淨寬與級高級深、列出要人工確認的項目。使用者要檢查樓梯時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-code-lookup-tw.md, walking-distance-archicad.md, element-query.md]
  tags: [樓梯, 無障礙樓梯, 級高, 級深, 淨寬, 淨高]
---

# 樓梯檢討資料（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 開始前先問

缺任何一項就先問使用者，不要先跑檢查：

1. 建築用途類組，以及全棟單一用途或混合用途。
2. 居室樓地板面積是否達到條文的門檻，資料從哪裡來。
3. 哪些是無障礙樓梯，用什麼區分（元件 ID、分類、屬性或圖層）。
4. 檢查範圍：全專案，或目前選取的樓梯。

用白話問，一次問一兩題。混合用途時依每座樓梯服務的範圍分別檢討。使用者要求全部用最嚴格的標準時，另列一欄標示「加嚴檢核」，不取代法規檢討。

## 取得資料

1. 用 `find_elements` 找出 Stair，再用 `list_properties` 查專案裡可用的樓梯屬性，用 `get_element_table` 讀值。屬性名稱不要用猜的。
2. 一座多層樓梯可能由好幾個元件組成。依分類與樓層把它們歸成同一組，歸不起來就列為人工確認。
3. 讀不到的值留空並列出，不可用預設值代替。

## 檢討項目

| 項目 | 條文入口 | 資料怎麼來 |
|---|---|---|
| 淨寬 | 第 33 條 | 實際可通行的寬度，扣除扶手與突出物。元件設定的寬度只能參考 |
| 級高、級深 | 第 33 條 | 樓梯屬性，抽一座在剖面核對 |
| 平台位置與深度 | 第 34 條 | 樓梯屬性加人工確認 |
| 垂直淨高 | 第 35 條 | 剖面量測，梯段下、中、上至少三點 |
| 扶手 | 第 36 條 | 人工確認 |
| 防火門迴轉範圍 | 查現行條文 | 平面人工確認 |
| 無障礙樓梯 | 第 167 條起與無障礙設施設計規範 | 級高級深用屬性，扶手、警示設施與平台人工確認 |

## 報告

- 分開列出一般樓梯、無障礙樓梯、未分類。
- 每個數值寫明來源：屬性、量測或使用者提供。
- 欄位分成「模型值」「條文值（含條號與查詢日期）」「差額」「需人工確認的原因」。
- 需要在模型標示時，用 `highlight_elements_by_value` 暫時高亮，不改元件。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
