---
type: Principle
title: "工具能力邊界（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-tool-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/tool-capability-boundary.md
    title: "BIM_MCP_study MCP 工具能力邊界定義表"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: tool-capability-boundary
description: "Archicad 官方 JSON API 與 Tapir 能做與不能做的事、已知陷阱與降級方式。判斷一個需求在 Archicad 做不做得到、或工具結果看起來怪怪的時候讀。"
---

# 工具能力邊界（Archicad）

編號 A 開頭，與上游 Revit 側的 L 編號[^bim-tool-boundary]區隔。每條標明證據來源；「上游實測」指 BIM_MCP_study 在 AC28 的紀錄[^bim-adapter-boundary]，「規格」指 Tapir 指令說明[^tapir]，尚未在本 repo 實機重現。

### A1：寫入回報成功不等於有寫入（上游實測）

屬性寫入的失敗只出現在逐筆 `executionResults`，整體呼叫不報錯。鎖定樓層上 105 個 Zone 回報成功、實際 0 個改動。**處理**：寫入前用 `IsEditable` 過濾，寫入後逐筆檢查並 read-back。

### A2：屬性「可編輯」≠ 元素現在可寫（上游實測）

`propertyIsEditable` 說的是屬性定義。元素是否可寫只看 `IsEditable` filter（鎖定、Teamwork 未保留、熱連結都會掉出）。

### A3：格式化字串會合併不同數值（上游實測）

預設讀回的是依專案小數位格式化的字串。**處理**：計算、分組、比較一律用 `useSIUnits`。

### A4：Zone 邊界幾何指令不適合批次（上游實測）

逐一呼叫 Zone 邊界幾何，同一 GUID 首次成功後持續逾時。**處理**：用 `GetRelationsOfElements` 的 `wallParts` 批次取得邊界關係。

### A5：Zone 有多種面積與周長（上游實測）

「計算面積」與「被測量的面積」常不一致（一個專案 42 個 Zone 中 36 個）。加總前必須先確定用哪一個，且 Zone 面積不得作為送審依據。

### A6：dryRun 只有部分指令支援（規格）

Tapir 3.0 的 `SetPropertyValuesOfElements` 有 `dryRun`；`ModifyZones` 沒有。需要預覽的寫入優先走有 `dryRun` 的路線；Tapir 忽略 `dryRun` 時（舊版）必須停止。

### A7：版本差異（規格）

Tapir 有 92 個指令的說明提到版本限制，例如 Story 的 `ifcId` 在 AC28 起才有、Highlight 的非高亮顏色在 AC25 被忽略。新工具要在 AC25–29 分別確認。

### A8：Highlight 是暫態（規格）

`HighlightElements` 不寫入模型、不進存檔。需要永久上色時屬於 Graphic Override 規則，另案處理。

### A9：沒有改專案單位的入口（規格盤點）

官方 JSON API 與 Tapir 都沒有修改專案單位的指令；Revit 的 `set-project-units` 不轉譯。

### A10：熱連結元素的歸屬（上游實測）

碰撞與關係查詢中，熱連結元素不一定回傳可對應的 GUID 歸屬。涉及熱連結的工作流要先設計排除規則。
