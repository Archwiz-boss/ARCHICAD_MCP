---
type: Knowledge Entry
title: "IFC 結構元件檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-ifc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/ifc-structural-sync.md
    title: "BIM_MCP_study IFC 結構同步（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: ifc-structural-review-archicad
description: "統計 Archicad 模型中各工具與 IFC 結構類型的對應，找出以結構 IFC 類型輸出、卻不是對應原生工具的元件（例如以物件匯入的梁），作為改建原生梁柱前的清單。使用者要檢查 IFC 匯入的結構、梁柱同步時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-slab-alignment-archicad.md]
  tags: [IFC, 結構, 梁, 柱, 匯入]
---

# IFC 結構元件檢查（Archicad）

## 對照

Revit 版把 IFC 匯入的結構構件重建成原生結構構架與結構柱。Archicad 匯入 IFC 時多半已轉成原生梁、柱、樓板，但對應不到的會變成物件（Object）或造型（Morph）。所以 Archicad 版先做檢查：哪些元件以結構 IFC 類型輸出，卻不是對應的原生工具。

## 方法

1. 讀取物件、造型、梁、柱、樓板、牆的 IFC 類型（`GetIFCTypeOfElements`）。
2. 依「Archicad 工具 × IFC 類型」計數，例如梁 × IfcBeam、物件 × IfcBeam。
3. 原生工具與 IFC 類型不對應的列為候選，例如物件 × IfcBeam、造型 × IfcColumn。

## 後續

重建候選元件為原生梁柱需要讀取幾何並建立新元件，屬於寫入，要另外設計預覽與確認，這一版不做。候選清單可用 `highlight_elements_by_value` 標示給使用者看。
