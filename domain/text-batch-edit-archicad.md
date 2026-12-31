---
type: Knowledge Entry
title: "文字批次修改與平移（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T01:15:42+08:00" }
sources:
  - id: bim-text-note
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/text-note-batch/SKILL.md
    title: "BIM_MCP_study text-note-batch skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetDetailsOfElements、ModifyTexts）"
name: text-batch-edit-archicad
description: "依內容搜尋 Archicad Text 元件，批次取代文字、平移位置，或兩者一起：先預覽、確認後寫入、逐筆讀回。含自動文字（autotext）的元件不改內容。使用者要跨圖面統一修改附註、移動重複文字時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-numbering.md, element-query.md, write-preview-archicad.md]
  tags: [text, 文字, 附註, 批次, replace, move, read-back]
---

# 文字批次修改與平移（Archicad）

## 對照

Revit TextNote → Archicad Text 元件（Tapir `TextDetails`：text、rawText、position、height）。Revit 版的「在多個 DraftingView 中」對應 Archicad 的樓層或整個專案；Tapir 讀到的是模型中的 Text 元件，**不含圖冊（Layout）上的文字與標籤（Label）**。

## 輸入

| 參數 | 說明 |
|---|---|
| search | 要找的文字，元件內容含它即入選 |
| replace | 選填；把 search 換成它 |
| move_dx_m、move_dy_m | 選填；平移量（公尺） |
| story | 選填；限定一層。不給就是整個專案每一層的模型文字 |
| case_sensitive | 預設不分大小寫 |

至少要給 replace 或平移量其中一個。

## 範圍

Archicad 依**最前面的視窗**列出元件。圖冊或工作圖在最前面時，列到的是那張圖上的文字，不是模型的文字。所以：

- 有沒有給 story，都要平面圖或 3D 視窗在最前面，否則預覽拒絕，不處理任何文字。
- 預覽回傳 `window`（讀取時最前面的視窗）與 `scope`（哪一層，或整個專案每一層），請使用者確認前要先講明。
- 預覽後換了視窗，套用會拒絕，要重新預覽。
- 工作圖、圖冊、剖面、細部圖等視窗裡的文字，這支工具都不處理。

## 規則

1. **自動文字不改內容**：rawText 與 text 不同，代表元件含自動文字（例如 `<PROJECTNAME>`）。直接改顯示文字會把自動文字變成死文字，所以只平移、不取代，並列在 skipped。
2. **可編輯過濾**：熱連結內與不可編輯的元件列為 skipped。讀不到詳細資料、文字內容，或指定樓層時讀不到所在樓層的元件，也列為 skipped 並寫原因：不知道它符不符合搜尋條件，不能當成沒有這個文字。
3. **預覽**：`ModifyTexts` 沒有 dryRun，預覽由讀取算出，附單次 `plan_token`；套用只交連接埠與 `plan_token`，寫入前用預覽時的設定重算，和預覽不同就拒絕。專案前提、憑證規則與中斷處理見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)。
4. **取代內容會改掉格式**：`ModifyTexts` 收到新內容時，整段文字重寫。每個段落的縮排與定位點會清掉，對齊與行距改成整個文字的設定，個別字詞的筆、字型、粗體、字高等也改成整個文字的設定。自動換行的寬度會保留。只平移時不送內容，不影響格式。縮排與定位點 Tapir 讀不到，無法判斷哪幾筆有設定；預覽的 `note` 會寫這件事，並列出要改內容的文字裡有幾筆是多段落，確認前要轉達。出處：Tapir 3.2.0 原始碼 `ElementCreationCommands.cpp` 的 `ModifyTextsCommand::Execute`、`ApplyTextContent`、`BuildTextParagraphs`；待實機確認。
5. **寫入後讀回**：逐筆比對文字與位置，不符的列在 read_back_mismatch。

## 輸出

範圍：`window`、`scope`。每筆：GUID、舊文字、新文字、舊位置、新位置；skipped 與原因；寫入後 attempted、write_failed、read_back_mismatch、success。

**復原**：每 100 個文字送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不改字型、字高、樣式。
- 不處理圖冊與標籤上的文字。
- 不支援正規表示式；search 一律當純文字。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/text-note-batch/SKILL.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 依文字子字串搜尋 TextNote，批次平移（`move_text_notes_in_views`） | `direct` `preview_text_edits` 與 `apply_text_edits`，對象是 Text 元件 | 無 | 標籤（Label）不處理。 |
| Step 1：從截圖或描述擷取獨特的子字串 | `direct` `search` | 無 | |
| `textMatch` 必填，不分大小寫 | `direct` `search` 必填，預設不分大小寫 | 無 | 另有 `case_sensitive`。 |
| 搜尋對象是 DraftingView 裡的文字 | `unsupported` 最接近的是工作圖（Worksheet），工具不處理；工具處理的是模型文字 | 軟體不同 | Revit 的 DraftingView 在 Archicad 沒有同名概念。給 `story` 時限該層，不給時是整個專案每一層的模型文字；都要平面圖或 3D 視窗在最前面，工作圖與圖冊不處理。 |
| 預設範圍是所有 DraftingView（不含 template），一次處理 | `unsupported` 不處理工作圖 | 還沒做 | Tapir 的 `GetElementsByType` 有 `databases` 參數，本專案沒有用。 |
| `viewNames` 限定要搜尋的 view（選填） | `unsupported` 只能用 `story` 限定範圍 | 還沒做 | |
| `deltaXMm`、`deltaYMm`：正值為右、上，預設 `0`，單位 mm | `direct` `move_dx_m`、`move_dy_m`，單位 m | 軟體不同 | Tapir 的座標以公尺表示。 |
| Step 2：`dryRun` 預覽（預設 `false`） | `direct` 一定要先預覽，套用只接受單次 `plan_token` | 刻意改 | 本專案寫入工具的共同規則，見 `write-preview-archicad.md`。 |
| 位移都是 `0` 時：非 dry-run 回報錯誤（dry-run 可以只搜尋） | `approximate` 沒給 `replace` 也沒給位移時，預覽就拒絕，不能只搜尋 | 原因不明 | |
| 每個 view 一個 Transaction，可個別 Undo | `approximate` 每 100 個文字一批，每批是一個復原步驟 | 軟體不同 | Revit 的 Transaction 沒有對應，見 `write-preview-archicad.md`「分批寫入與復原」節。 |
| （上游沒有）取代文字內容 | `direct` `replace`；含自動文字的元件不改內容，只能平移 | 原因不明 | 查不到加入取代功能的理由。自動文字（autotext）是 Archicad 的概念。 |
| （上游沒有）寫入前略過熱連結與不可編輯元件，寫入後逐筆讀回 | `direct` | 刻意改 | 出處：上游 `archicad-adapter-boundary.md` 第 3 節 E 的兩道寫入關卡。讀不到的文字列在 `skipped`。 |
