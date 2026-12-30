---
type: Knowledge Entry
title: "粉刷材料代碼治理（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
sources:
  - id: bim-finish
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/finish-schedule-governance.md
    title: "BIM_MCP_study 粉刷明細與材料代碼治理（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: finish-code-governance-archicad
description: "檢查 Zone 屬性中的粉刷材料代碼（F/B/W/C 等）：每個字首用了哪些代碼、跳號、各代碼用在幾個 Zone、格式錯誤與缺漏；必要時以預覽、確認、讀回的方式批次改代碼。使用者要整理粉刷明細、材料編號時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-takeoff-archicad.md, element-query.md, write-preview-archicad.md]
  tags: [粉刷, 材料代碼, finish schedule, zone, property]
---

# 粉刷材料代碼治理（Archicad）

## 對照

Revit 房間的粉刷參數 → Archicad Zone 的屬性（使用者自訂，例如「粉刷/地坪」、「粉刷/踢腳」、「粉刷/牆面」、「粉刷/天花」）。材料表族群在 Archicad 沒有對應，本方法只處理 Zone 上的代碼。

## 代碼格式

`<英文字首><數字>`，中間可以有一個 `-`、`_` 或空白（含全形空白），例如 `F01`、`W-12`、`W 12`。比對時 `W-01`、`W 01` 與 `W01` 視為同一個代碼 W01。

一個屬性值可放多個代碼。上游方法以 `+` 串接，所以 `W01+W02` 是兩個代碼。和上游不同的是，本工具另外接受逗號、斜線、分號、頓號與空白作分隔：Archicad 端的代碼放在使用者自訂的 Zone 屬性，是一般文字，沒有固定的填寫格式。夾在英文字首與數字之間的那一個空白屬於代碼本身，不分割：`W 12` 是一個代碼，`W01 W02` 是兩個。

## 檢查

| 項目 | 說明 |
|---|---|
| 已用代碼 | 依字首分組列出 |
| 跳號 | 字首內最小到最大號之間沒用到的號碼；跳號不一定是錯，交使用者判斷 |
| 使用數 | 每個代碼用在幾個 Zone，只用一次的代碼常是打錯。以 GUID 計數：號碼與名稱都相同的 Zone 分別計算，同一個 Zone 的多個屬性用到同一代碼只算一次 |
| 格式錯誤 | 不符合代碼格式的值，例如直接寫材料名稱 |
| 缺漏 | 屬性值為空或未定義的 Zone |
| 讀不到 | 屬性讀取錯誤或不適用的 Zone，不算缺漏；不適用的標 `not_available` |

## 改代碼

1. 使用者給對照表，例如 `{"F03": "F02"}`；只換完整代碼，`F031` 不會被 `F03` 換到。`+` 與其他分隔原樣保留，`F01+F03` 改成 `F01+F02`。每個代碼只換一次，往前遞補的對照表（`{"F03": "F02", "F04": "F03"}`）不會把兩個代碼併成一個。
   對照表的鍵要照屬性值裡的寫法：`W 12`、`W-12`、`W12` 檢查時算同一個代碼，改號時是三個不同的鍵。
2. 預覽使用 Tapir 的 dryRun，並只處理可編輯的 Zone。代碼讀不到的 Zone 不會改，列在 `unreadable`。
3. 寫入後讀回逐筆比對。
4. 材料表、圖例等其他地方的代碼不會跟著改，要提醒使用者。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 500 個值送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。
