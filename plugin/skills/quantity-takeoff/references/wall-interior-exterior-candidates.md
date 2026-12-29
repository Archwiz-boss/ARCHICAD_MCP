---
type: Knowledge Entry
title: "牆的內外候選判定"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-wall-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/wall-check.md
    title: "BIM_MCP_study 牆方向檢查（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界 第 3 節 C"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: wall-interior-exterior-candidates
description: "以 Zone 邊界關係判定 Archicad 牆的內牆／外牆候選：被兩個以上 Zone 界定為內牆候選、一個為外牆候選、沒有 Zone 界定另列。只產出候選、不翻轉牆。檢查牆內外側、外牆清單時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [wall, orientation, 內外牆, zone, wallParts]
---

# 牆的內外候選判定

## 方法

1. 取指定樓層的 Zone 與牆（以元素歸屬 story 判斷）。
2. 對 Zone 批次讀取邊界關係（每批 50 個），取 `wallParts`：哪一段牆構成這個 Zone 的哪一條邊。
3. 對每一段 `wallParts`，在該段牆的兩側各取幾個點，看哪一側落在 Zone 多邊形內，得到「牆 → 有 Zone 的側」：
   - 兩側都有 Zone → **內牆候選**
   - 只有一側有 Zone，不論幾個 → **外牆候選**。一道外牆常跨過好幾個房間，只數 Zone 會誤判成內牆（AC28 實測）。
   - 0 個 → **無 Zone 界定**

弧牆、多邊形牆判斷不出側別時，退回用 Zone 數量判斷，並列在 `side_not_determined`。長牆只有部分長度是內牆時，整道列為內牆候選。

## 路線選擇

- 走邊界關係（可批次）。**不要**逐一呼叫 Zone 邊界幾何指令：AC28 實測同一 GUID 首次成功後重複呼叫持續逾時。

## 回報規則

- 一律稱「候選」，不宣稱正確／錯誤，**不自動翻轉任何牆**。
- 「無 Zone 界定」與外牆分開回報，不可當成外牆；常見原因是該區域沒有放 Zone。
- 「讀不到關係」與「有關係但沒有 wallParts」分開回報。
- 回報被引用到但不在該樓層的牆數量（正常應為 0）。
- 外牆候選要再判斷內外側方向時，屬於下一步（讀牆的參考線與翻轉狀態），本檔不涵蓋。
