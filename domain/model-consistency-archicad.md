---
type: Knowledge Entry
title: "模型一致性檢查（第一批）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-model-consistency
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/model-consistency-checks/SKILL.md
    title: "BIM_MCP_study 模型一致性檢查 skill（Revit 版）"
  - id: bim-terminology-map
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-terminology-map.md
    title: "BIM_MCP_study Archicad 名詞對照 第 4 節"
name: model-consistency-archicad
description: "Archicad 模型一致性唯讀檢查（第一批）：同類型門窗編號重複、Zone 兩種面積定義不一致。只報告不修改。模型稽核、門窗編號重複、面積定義不一致時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [consistency, 一致性, 門窗編號, 重複, zone area]
---

# 模型一致性檢查（第一批）

## 1. 門窗編號重複

- 預設檢查 Door、Window，屬性預設為元素 ID（內建 `General_ElementID`），可改用專案自訂的編號屬性。
- **只比對同一類型內**：門與窗同號不報。
- 以原始字串比對（去頭尾空白），不轉 SI。
- 空編號、讀取錯誤分開列出，不算重複。空編號包含空白文字與未定義：好幾樘門都沒填編號，不是編號重複。

## 2. Zone 面積定義不一致

- 比對每個 Zone 的兩個面積屬性（預設「計算面積」與「被測量的面積」），差異超過容差（預設 0.01 m²）即列出。
- AC28 實測一個專案中 42 個 Zone 有 36 個不一致（例如 49.95 對 53.34）。兩個欄位的計算口徑不同，數字不同不一定是建模錯誤（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/150_UserInterfaceToolSettings/150_UserInterfaceToolSettings-7.htm)）。請使用者確認邊界、扣除設定、Zone 是否已更新，以及要採用哪個欄位；確認前不要拿來加總。
- 任一邊沒有數字的 Zone 列在 `unreadable`，不算一致。`not_available` 寫明哪一邊的屬性不適用於這個 Zone；沒列在 `not_available` 的那一邊仍可能是有效數字，只是以文字回傳（例如 `"5"`）；`null` 是沒填；其他文字可能是模型裡的值，也可能是未計算或讀取失敗的錯誤訊息，沒有欄位標明是哪一種，不確定時到 Archicad 查看該 Zone。
- 預設的兩個內建屬性（`BuiltIn:Zone_CalculatedArea`、`BuiltIn:Zone_MeasuredArea`）在 Archicad 28 可以使用，其他版本尚未確認；名稱不被接受時，用 `list_properties` 找出屬性後改傳 GUID。
- 這兩個屬性和 Archicad 畫面上各種面積的對應，還沒有用手畫、內緣、參考線三種方式建立的 Zone 逐一核對。

## 邊界

- 只報告，不修改。
- **Zone 面積不得作為建照送審的面積依據**，只能用於初期量體檢核。

## 尚未納入（後續批次）

牆未貼附樓板、同類群組偏移不一致、車位重疊。
