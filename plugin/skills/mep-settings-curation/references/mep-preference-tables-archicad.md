---
type: Knowledge Entry
title: "MEP 尺寸偏好表盤點（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-mep-settings
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/mep-mechanical-settings.md
    title: "BIM_MCP_study MEP 設定盤點（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: mep-preference-tables-archicad
description: "讀取 Archicad MEP 偏好設定中的管線、風管、線架尺寸表，列出每張表的尺寸（mm）、重複尺寸與無效列；只盤點，不修改。使用者要盤點管徑、風管尺寸表時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [library-part-inventory-archicad.md]
  tags: [MEP, 管徑, 風管, preference table, 尺寸表]
---

# MEP 尺寸偏好表盤點（Archicad）

## 對照

Revit 的 Mechanical Settings（Segments and Sizes、Duct Sizes）→ Archicad 的 MEP 偏好設定（MEP Preferences）中的段落偏好表。Archicad 27 起由 Tapir 讀取；欄位依版本略有不同。

## 方法

1. 依領域（Piping 管線、Ventilation 風管、CableCarrier 線架）讀取偏好表。
2. 每張圓形斷面表列出尺寸（公尺換算為 mm）、是否可編輯、重複尺寸與 Archicad 標示為無效的列。
3. 風管的矩形表與線架表先列出張數。

## 尚未做

- 模型實際用了哪些尺寸（Revit 版的「這個尺寸有沒有人在用」）。要等 MEP 元件尺寸的讀取方式在實機確認後再加。
- 新增或刪除尺寸。Revit 版刪除前一定先做用量掃描；在用量掃描完成前，這個 repo 不提供刪除。
