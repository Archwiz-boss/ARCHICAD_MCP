---
type: Knowledge Entry
title: "建築材料檢視（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-material
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/batch-material/SKILL.md
    title: "BIM_MCP_study batch-material skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: building-material-review-archicad
description: "列出 Archicad 建築材料的編號、製造商、剖切材質、剖切填充、交接優先序與物理性質，並說明渲染白模在 Archicad 應改用圖形取代或 3D 樣式，而不是複製改色材料。使用者要檢視材料、做白模時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [library-part-inventory-archicad.md]
  tags: [材料, building material, surface, 白模, render]
---

# 建築材料檢視（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Material（含外觀與圖形） | 建築材料（Building Material）＋ 材質（Surface） |
| 複製材料改外觀色做白模 | 圖形取代規則或 3D 樣式，不改材料本身 |

## 為什麼不複製材料

Revit 版為了白模，會為每個類型複製一份材料再改外觀色。Archicad 的建築材料由所有使用它的元件共用，而且平面與剖面的填充也由它決定；複製後還要逐一換回元件，容易漏。Archicad 原生的圖形取代（Graphic Override）或 3D 樣式可以讓整個模型暫時顯示成白色，關掉就恢復，不動材料。

## 檢視內容

每個建築材料列出：編號、名稱、ID、製造商、剖切材質名稱、剖切填充、交接優先序、熱傳導係數、密度。可用名稱關鍵字篩選。

## 不做

- 不建立、不修改材料或材質。
- 不判斷材料是否符合綠建材；綠建材見 GM 系列條目。
