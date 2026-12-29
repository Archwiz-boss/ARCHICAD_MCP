---
type: Knowledge Entry
title: "高牆索引（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-tall-partition
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/tall-partition-index-workflow.md
    title: "BIM_MCP_study 高牆索引工作流（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: tall-partition-index-archicad
description: "找出一層樓高於門檻（預設 6 m）的牆，可依 Element ID 或屬性關鍵字篩選，排除邊界上有管道間、樓梯間等 Zone 的牆，列出牆與相鄰 Zone，供結構回饋索引圖使用。使用者要找高牆、高隔間時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [partition-takeoff-archicad.md, element-highlight-by-value.md]
  tags: [高牆, 隔間, tall partition, 結構回饋]
---

# 高牆索引（Archicad）

## 方法

1. 讀取該層的牆，高度取牆本身的高度設定（連結到上層樓的牆回傳計算後的高度）。
2. 留下高度 ≥ 門檻的牆。門檻預設 6 m，依結構回饋需求調整。
3. 篩選：給了關鍵字時，只留 Element ID（或指定屬性值）符合的牆，例如 `TYPE`。屬性讀不到的牆無法判斷，另列在 `property_unreadable`，不算排除。
4. 排除：牆的邊界 Zone 名稱或號碼符合排除關鍵字（例如管道間、樓梯間、電梯間）就排除。
5. 輸出每道牆的 GUID、ID、高度、長度與相鄰 Zone，以及受影響的 Zone 清單。

## 標示

Revit 版以藍色房間與紅色牆線標示。Archicad 用 `highlight_elements_by_value` 暫時高亮這些 GUID；高亮不改模型，關掉即恢復。

## 注意

- 牆類型篩選依 Element ID 或屬性，不依 Revit 的類型名稱。
- 不改模型、不建立索引圖面。
