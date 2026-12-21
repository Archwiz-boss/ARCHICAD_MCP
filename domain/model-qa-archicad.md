---
type: Knowledge Entry
title: "模型品質總檢（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-qa
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/qa-review/SKILL.md
    title: "BIM_MCP_study qa-review skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: model-qa-archicad
description: "模型品質總檢的流程：先看元件數量概況，再依項目路由到已有的檢查工具（門窗編號、Zone 面積、圖號、牆內外、碰撞、粉刷代碼），最後彙整成一份待處理清單。使用者要做模型 QA、出圖前檢查時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [model-consistency-archicad.md, layout-book-archicad.md, clash-detection-archicad.md, finish-code-governance-archicad.md]
  tags: [QA, 品質檢查, model review, 總檢]
---

# 模型品質總檢（Archicad）

## 流程

1. **概況**：`get_model_summary` 看各類元件、各樓層、各圖層的數量，先抓明顯異常（某層沒有 Zone、某圖層異常多）。
2. **逐項檢查**，依使用者選的項目：

| 項目 | 工具 | 方法 |
|---|---|---|
| 門窗編號重複 | `check_duplicate_marks` | `model-consistency-archicad.md` |
| Zone 面積定義不一致 | `check_zone_area_definitions` | 同上 |
| 圖號重複與缺漏 | `get_layout_book` | `layout-book-archicad.md` |
| 牆內外候選 | `check_wall_orientation` | `wall-interior-exterior-candidates.md` |
| 碰撞 | `check_collisions` | `clash-detection-archicad.md` |
| 粉刷代碼 | `check_finish_codes` | `finish-code-governance-archicad.md` |

3. **彙整**：每項列出發現數與前幾筆 GUID；讀不到的資料另列，不算通過。

## 原則

- 總檢只彙整，不修改模型；要修正時回到各項的寫入流程。
- 沒跑的項目要寫「未檢查」，不能省略。
