---
type: Knowledge Entry
title: "依屬性值高亮"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-element-coloring
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/element-coloring-workflow.md
    title: "BIM_MCP_study 元素上色工作流（Revit 版）"
  - id: bim-portability-matrix
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-portability-matrix.md
    title: "BIM_MCP_study Archicad 可攜性矩陣 第 4 節"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: element-highlight-by-value
description: "依屬性值把 Archicad 元素暫時高亮上色：以 SI 單位分組、固定色盤、空值與讀取錯誤各自上色，回傳圖例。Revit 的 graphic override 上色在 Archicad 降級為暫時 Highlight，不改模型。參數上色、視覺化標記時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [highlight, coloring, 上色, 視覺化, property]
---

# 依屬性值高亮

## 方法

1. 用 `element-query` 取得元素 GUID 與要分組的屬性。
2. 以 **SI 單位**讀值後分組。不用畫面格式化字串：小數位來自專案設定，會把不同數值併成同一組。
3. 依數量由多到少配色（色盲友善的 8 色盤）。超過 8 組時，第 8 色合併為「其他」並列出被合併的值。
4. 空白與未定義的值歸在「(empty)」用深紫（在白底平面圖上明顯，也和分組色分得開），讀取錯誤用黑色，不混入一般分組。使用者真的輸入 `<Undefined>` 這串字時算一般的值。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。原文字放在 `exact_value`。黑色那一列的 `not_available` 是其中屬性不適用的元件數。
5. 回傳圖例給使用者。有效數字 16 位以上的小數帶有二進位捨入尾數，圖例取 12 位有效數字（`1.2344999999999999` 顯示為 `1.2345`，`29999.999999999996` 顯示為 `30000`），原值放在 `exact_value`。極小的數字照原來的寫法顯示：原本是小數就是小數，原本是指數就是指數。合併成「其他」的值若有縮短，原值依同樣順序放在 `exact_values`。分組仍用原值；兩組顯示會相同時，圖例保留原值。

## 邊界

- Highlight 是**暫時**的畫面效果，不寫入模型、不進存檔；需要永久上色時屬於 Graphic Override 規則，另案處理。
- `wireframe3D` 會把 3D 視窗中未高亮的元素轉為線框。
- 清除時呼叫清除工具（同時傳空的元素與顏色清單）。
- AC25 不支援非高亮元素顏色參數。
