---
type: Knowledge Entry
title: "圖庫元件與屬性盤點（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-family
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/family-inventory-cleanup.md
    title: "BIM_MCP_study 族群盤點與清整（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: library-part-inventory-archicad
description: "盤點 Archicad 專案中放置的圖庫元件與數量、已載入但沒用到的圖庫元件，以及各類屬性（圖層、填充、材質、建築材料、複合結構等）中沒用到的項目；只列清單，不刪除。使用者要整理圖庫、清理沒用到的類型或屬性時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [model-qa-archicad.md, building-material-review-archicad.md]
  tags: [圖庫, library part, 屬性, attribute, purge, 盤點]
---

# 圖庫元件與屬性盤點（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Family / Type | 圖庫元件（Library Part）；同一元件的不同參數組合不是獨立類型 |
| 未使用類型 | 已載入但沒有任何元件以它放置的圖庫元件 |
| Purge Unused | 屬性管理員、刪除並取代（Delete and Replace） |

Revit 的「載入 vs 放置」雙軸，在 Archicad 對應為「已放置的元件名稱與數量」與「已載入但未使用」兩份清單。Archicad 沒有 Revit 的「合併重複類型」，相近元件要由使用者決定換用哪一個。

## 方法

1. **已放置**：讀取物件、門、窗、燈具、天窗，依圖庫元件名稱統計數量，並記錄有幾個在熱連結裡（熱連結內的元件不能在本專案換掉）。
2. **未使用**：Tapir 掃描平面、視圖與圖紙資料庫，列出沒有被放置的可放置元件。若回傳「清單不完整」，代表有資料庫讀不到，清單上的元件仍可能被用到。
3. **屬性**：列出每類屬性的總數、使用數與未使用清單；同時附上 Archicad 自己計算的使用數，兩者不同時要到 Archicad 確認。

## 清理

這個 repo 不提供刪除工具。刪除圖庫元件或屬性會影響所有引用它的元件與樣板，請使用者看過清單後在 Archicad 內處理。任何刪除前，至少確認：清單完整、沒有在熱連結或圖紙中使用、已備份專案。
