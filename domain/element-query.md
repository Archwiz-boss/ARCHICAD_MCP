---
type: Knowledge Entry
title: "元素查詢（Element Query）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-element-query
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/element-query-workflow.md
    title: "BIM_MCP_study 元素查詢工作流（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: element-query
description: "Archicad 元素查詢三階段協議（探索 → 對齊 → 擷取）：先找屬性、再確認範圍、最後分頁讀值。使用者要依類型、樓層、選取或屬性查元素、列表或統計時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [floor-level-ordering.md]
  tags: [element-query, property, 元素查詢, 屬性, Archicad, Tapir]
---

# 元素查詢（Element Query）

## 名詞對照

| Revit | Archicad | 說明 |
|---|---|---|
| Category | Element Type（Wall、Slab、Zone、Door、Window、Object…） | 類型名稱用英文 |
| Parameter | Property | 同名屬性可能分屬不同群組，用「群組/名稱」或 GUID 指定 |
| Level | Story | 以 story index 篩選，不以標高推算 |
| ElementId | GUID | 跨專案不通用 |

## 三階段

1. **探索**：`list_properties` 依關鍵字找屬性，記下 `ref`（群組/名稱）或 GUID。不要從名稱猜屬性。
2. **對齊**：`find_elements` 決定範圍。
   - 範圍只有三種：全案、指定樓層（`story_index`，由 `get_stories` 取得）、目前選取（`selection_only`）。
   - **選取為空時回傳空結果，不得自動擴大成全案。**
   - Tapir filter 之間是 AND。要寫入前一定加 `IsEditable`。
3. **擷取**：`get_element_table` 每次最多 200 個元素，超過就用 `find_elements` 的 `offset`／`limit` 分頁。

4. **視窗**：Archicad 依前景視窗列出元件。前景是剖面時，只會列出剖面看得到的少數元件，而且不報錯（AC28 實測：某層 124 道牆變成 0）。工具只接受平面圖或 3D 視窗在前景。

## 數值與單位

- 要計算或比較時用 `si_units=true`：回傳不受專案小數位與地區設定影響的 SI 數字字串（長度 m、面積 m²、體積 m³，角度為度）。
- 不開 SI 時回傳的是畫面上的格式化字串，小數位來自專案設定，**不同數值可能被顯示成同一個字串**，不可用來分組或加總。

## 錯誤與空值

- 讀不到的值以 `{"error": ...}` 保留在該格，**錯誤不是空值**，統計時分開計數。
- 已刪除或不屬於本專案的 GUID 計入 `unavailable_count`，不列為命中。

## 回報

每個 GUID、名稱、數量都必須來自本次工具回傳。回報時註明範圍（全案／樓層／選取）與是否分頁完畢。
