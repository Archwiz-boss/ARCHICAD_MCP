---
name: element-highlight-by-value
description: "依屬性值把 Archicad 元素暫時高亮上色：以 SI 單位分組、固定色盤、空值與讀取錯誤各自上色，回傳圖例。Revit 的 graphic override 上色在 Archicad 降級為暫時 Highlight，不改模型。參數上色、視覺化標記時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  references:
    - "BIM_MCP_study domain/element-coloring-workflow.md（Revit 版方法）"
    - "BIM_MCP_study domain/archicad-portability-matrix.md 第 4 節（降級為 Highlight 的判斷）"
  related: [element-query.md]
  tags: [highlight, coloring, 上色, 視覺化, property]
---

# 依屬性值高亮

## 方法

1. 用 `element-query` 取得元素 GUID 與要分組的屬性。
2. 以 **SI 單位**讀值後分組。不用畫面格式化字串：小數位來自專案設定，會把不同數值併成同一組。
3. 依數量由多到少配色（色盲友善的 8 色盤）。超過 8 組時，第 8 色合併為「其他」並列出被合併的值。
4. 空值、讀取錯誤各用固定顏色（淺灰、黑），不混入一般分組。
5. 回傳圖例給使用者。

## 邊界

- Highlight 是**暫時**的畫面效果，不寫入模型、不進存檔；需要永久上色時屬於 Graphic Override 規則，另案處理。
- `wireframe3D` 會把 3D 視窗中未高亮的元素轉為線框。
- 清除時呼叫清除工具（同時傳空的元素與顏色清單）。
- AC25 不支援非高亮元素顏色參數。
