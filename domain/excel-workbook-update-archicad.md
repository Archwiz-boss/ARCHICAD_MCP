---
type: Knowledge Entry
title: "以 Archicad 數量回寫既有 Excel（方法）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-excel-update
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/revit-excel-workbook-update/SKILL.md
    title: "BIM_MCP_study revit-excel-workbook-update skill（Revit 版）"
name: excel-workbook-update-archicad
description: "把 Archicad 算量工具的結果寫回使用者既有的估算 Excel：先檢查活頁簿結構與欄位位址，dry-run 預覽、保護公式、備份、標示變動、讀回驗證小計。資料來源換成本 repo 的算量工具，活頁簿端方法沿用上游。使用者要更新自己的估算表時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-takeoff-archicad.md, partition-takeoff-archicad.md]
  tags: [Excel, 回寫, 算量, workbook, dry-run]
---

# 以 Archicad 數量回寫既有 Excel（方法）

## 分工

| 端 | 內容 | 來源 |
|---|---|---|
| 資料端 | 數量與算式 | 本 repo 的 `get_zone_takeoff`、`get_wall_takeoff`、`count_openings_by_zone` 等 |
| 活頁簿端 | 結構檢查、預覽、寫入、驗證 | 沿用上游 revit-excel-workbook-update 的方法，與 BIM 軟體無關 |

## 步驟

1. **合約檢查**：確認工作表、表頭列、每個欄位的位址；哪些欄是公式，哪些可寫。
2. **對應**：Archicad 的資料（Zone 號碼、樓層、牆 ID）對到 Excel 的列；對不到的列出來，不猜。
3. **dry-run**：列出每格的舊值、新值，公式格一律不寫。
4. **備份**：寫入前另存一份帶時間戳的備份。
5. **寫入與標示**：只寫值，變動的格子加上標示（例如底色或備註欄）。
6. **讀回**：重新開檔讀回，比對寫入值與小計。

## 注意

- 數量的單位與捨入依 Excel 欄位要求；計算過程保持完整精度，只在寫入時捨入。
- Archicad 的 Zone 面積不是送審面積，寫入前確認欄位的面積定義。
- 這一份是方法，沒有對應的 MCP 工具；Excel 讀寫由 AI client 在本機完成。
