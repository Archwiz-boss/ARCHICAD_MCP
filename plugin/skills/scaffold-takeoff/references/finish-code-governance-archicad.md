---
type: Knowledge Entry
title: "粉刷材料代碼治理（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:35:26+08:00" }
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
  version: "1.1"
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

1. 使用者給對照表，例如 `{"F03": "F02"}`；只換完整代碼，`F031` 不會被 `F03` 換到。`+` 與其他分隔原樣保留，`F01+F03` 改成 `F01+F02`。每個代碼只換一次，往前遞補的對照表（`{"F03": "F02", "F04": "F03"}`）不會把換過的代碼再換一次。
   對照表的鍵要照屬性值裡的寫法：`W 03`、`W-03`、`W03`、`w3` 檢查時算同一個代碼，改號時是不同的鍵，沒列到的寫法不會改。沒改到的寫法可能和換過來的代碼併成同一個：值裡同時有 `W02` 與 `W 02`，用 `{"W02": "W01", "W03": "W02"}` 遞補後，沒改到的 `W 02` 和由 `W03` 換來的 `W02` 會算成同一個代碼。
   改號前要先看有沒有不同寫法。`check_finish_codes` 把不同寫法併成一項，看不出來；要用 `find_elements` 找出 Zone，再用 `get_element_table` 列出代碼屬性的原值，把每一種寫法都列進對照表。
2. 預覽使用 Tapir 的 dryRun，並只處理可編輯的 Zone。代碼讀不到的 Zone 不會改，列在 `unreadable`。
3. 寫入後讀回逐筆比對。
4. 材料表、圖例等其他地方的代碼不會跟著改，要提醒使用者。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 500 個值送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 上游方法對照

下表照上游 BIM_MCP_study `finish-schedule-governance.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `check_finish_codes`、`preview_finish_code_remap`／`apply_finish_code_remap` 的程式行為為準。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 1. 讀指定的 Revit 粉刷明細表（可多張），用欄位名稱對齊房號、房名、樓層與代碼欄 | `approximate`：直接讀 Zone 的屬性，可指定樓層；不讀 Interactive Schedule | 軟體不同（Revit 房間參數與明細表；本專案以 Zone 屬性為來源，見上方「對照」） | |
| 預設欄位：`樓板塗層`、`踢腳`、`牆面塗層`、`天花板塗層` | `discover`：由使用者給屬性名稱 | 軟體不同（Revit 房間參數；Archicad 使用者自訂屬性） | |
| 代碼語意：`F` 地坪、`B` 踢腳、`W` 牆面、`C` 天花，各綁一個欄位 | `approximate`：任何英文字首都依字首分組，不檢查字首與欄位是否相符 | 原因不明 | 踢腳欄誤填 `F01` 不會被指出。 |
| 多重代碼以 `+` 串接 | `direct`：`+` 串接視為多個代碼；另外也接受逗號、斜線、分號、頓號、空白 | 刻意改（上方「代碼格式」） | 改代碼時 `+` 原樣保留。 |
| 空白、`-`、未填值都視為沒有材料代碼 | `approximate`：空白與未填列 `missing`；`-` 列為格式錯誤 | 原因不明 | |
| 代碼正規化：trim、全形空白轉半形、保留原大小寫 | `approximate`：比對跳號時字首轉大寫、號碼取整數（`F1`、`F01`、`f01`、`W-01`、`W 01`、`W01` 併同） | 原因不明 | 只有檢查這樣併；改代碼是**原字串完全相同**才換，`{"W01":"W02"}` 不會改到 `W-01` 或 `W 01`。 |
| 回答中的房間數、代碼清單、差異清單都來自本 turn 的工具結果；工具不可用就停下，不憑記憶產生 | `direct` | 無 | 本專案同樣要求，見 `CLAUDE.md`「Tool call data honesty」。 |
| 2. 多個 Revit 專案逐一讀取後合併代碼集合 | `unsupported`：一次一個專案，沒有合併步驟 | 還沒做 | |
| 2. 跳號檢查只看代碼是否存在，不混入房間筆數 | `approximate`：列最小號到最大號之間的缺號，另外固定列每個代碼的 Zone 數 | 刻意改（上方「檢查」表：只用一次的代碼常是打錯） | 最小號之前的缺號（例如從 `F02` 起）不會列出。 |
| 2. 材料對照 CSV 中名稱空白的列代表要移除的空號 | `unsupported`：不讀 CSV | 還沒做 | |
| 3. 由材料表 CSV 建立重排映射：材料名稱不變、移除空號後依原順序往前遞補，只列有變的，輸出「舊 → 新」與材料名稱 | `discover`：對照表由使用者直接給；工具不讀材料表、不算映射、不顯示材料名稱 | 還沒做 | |
| 4. dry-run 檢查 `ChangedRooms`、`PlannedChanges`、`UnusedMappings`、缺參數與唯讀參數 | `approximate`：預覽列出新舊值、不可編輯的 Zone、讀不到的屬性與 dryRun 失敗；沒有未使用映射清單 | 還沒做 | 映射打錯時只是沒有列出，不會提示。 |
| 4. 只替換完整代碼（`F1` 不影響 `F11`），保留原順序，只換命中的代碼 | `direct`：對原值只掃描一次，每個完整代碼查一次對照表，分隔字元原樣保留；成鏈（`F03→F02`、`F02→F01`）與互換不會重複套用 | 無 | 離線測試。0.20.0 是逐一取代，成鏈或互換會寫錯。 |
| 4. 在單一 Transaction 中批次回寫 | `approximate`：每 500 個值一批，每批一個復原步驟 | 軟體不同（Revit 的 Transaction；Archicad 以指令為復原步驟） | |
| 4. 套用後重新讀取驗證 | `direct` | 無 | 逐筆讀回比對。 |
| 4. 重排映射不是冪等操作，同一套舊碼→新碼不可對已更新的模型重複執行 | `unsupported`：憑證只能用一次，但用同一份映射重新預覽再套用不會被擋，也沒有提醒 | 還沒做 | **使用者要注意**：套用過的映射不要再跑第二次。 |
| 5. 同步材料表對照 CSV（UTF-8、用結構化 parser、材料名稱是身份來源） | `unsupported` | 還沒做 | 使用者的 CSV 或材料表要自己改。 |
| 6. 同步 `AE-材料版` 族群（類型名稱、描述、類型標記、`@` 材質） | `unsupported` | 軟體不同（Revit 詳圖元件族群；Archicad 沒有對應，見上方「對照」） | 上游提醒：不要只依舊編號找類型後直接改代碼，先用材料名稱確認是同一材料。手動改時同樣適用。 |
| 7. 以粉刷比對 CSV 反查房間欄位，輸出值不一致、CSV 缺房間、模型缺房間 | `unsupported` | 還沒做 | |
| 輸出分為讀取來源、目前代碼（不列數量除非要求）、跳號、映射、dry-run、apply、比對差異 | `approximate`：工具回傳分組代碼、跳號、使用數、格式錯誤、缺漏、讀不到；回覆格式沒有規定 | 還沒做 | |
