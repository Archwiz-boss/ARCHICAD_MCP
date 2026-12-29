---
type: Knowledge Entry
title: "圖冊盤點與圖號檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-sheet
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/sheet-viewport-management.md
    title: "BIM_MCP_study 圖紙與視埠管理（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetNavigatorItemTree）"
name: layout-book-archicad
description: "讀取 Archicad 圖冊（Layout Book）的子集、圖紙與母圖，找出重複圖號與沒有圖號的圖紙，並列出可放上圖紙的視圖清單。使用者要盤點圖紙、檢查圖號、找視圖時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [drawing-placement-archicad.md, archicad-terminology-map.md]
  tags: [layout, 圖冊, 圖紙, 圖號, sheet, navigator]
---

# 圖冊盤點與圖號檢查（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Sheet | 圖紙（Layout），位於圖冊（Layout Book） |
| Sheet Number | 圖冊上名稱旁的 ID（navigator 的 uiId） |
| Titleblock | 母圖（Master Layout） |
| 圖紙分組參數 | 子集（Subset） |
| View | 視圖對應表（View Map）中的視圖，或專案對應表（Project Map）中的視點 |

## 方法

1. 以 `GetNavigatorItemTree` 讀取圖冊，依導覽器順序展開。
2. 圖紙（LayoutItem）記錄 ID、名稱、所屬子集路徑；子集（SubSetItem）與母圖分開列出。
3. **重複圖號**：同一個 ID 出現在兩張以上圖紙。Archicad 的自動編號一般不會重複，重複多半來自自訂編號，交使用者確認，不自動改號。
4. **沒有圖號**：ID 為空的圖紙，通常是設成不納入編號的封面或目錄。列出即可，不視為錯誤。
5. 視圖清單：預設讀視圖對應表（出圖用的已存視圖），也可改讀專案對應表；可用關鍵字篩 ID、名稱或資料夾。
6. 子集與資料夾的路徑不含導覽器最上層以專案命名的節點，關鍵字也不比對它。視圖對應表的專案資料夾和使用者的資料夾類型相同，只有當它是最上層唯一的項目時才略過；旁邊另有項目時保留在路徑中，以免漏掉使用者的資料夾。

## 標示方式

圖紙與視圖一律以「ID 名稱」標示，例如 `A-101 一層平面圖`。放置工具也接受這個格式；只給 ID 或只給名稱時，若對到不只一個就要求使用者改用完整標示。

## 不做

- 不改圖號、不重新排序圖冊（Revit 版的「自動修正圖號衝突」、「語義化重新排序」不在這一批）。
- 不讀母圖上的圖框欄位。
