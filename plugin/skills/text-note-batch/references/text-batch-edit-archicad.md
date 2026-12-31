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
    title: "Tapir Add-On for Archicad（GetDetailsOfElements、ModifyTexts、SetDetailsOfElements）"
name: text-batch-edit-archicad
description: "依內容搜尋 Archicad Text 元件，批次取代文字、平移位置，或兩者一起：先預覽、確認後寫入、逐筆讀回。含自動文字（autotext）的元件不改內容。預設只處理模型文字；圖冊與工作圖要逐頁指定。使用者要跨圖面統一修改附註、移動重複文字時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-numbering.md, element-query.md, write-preview-archicad.md, layout-book-archicad.md]
  tags: [text, 文字, 附註, 批次, replace, move, read-back]
---

# 文字批次修改與平移（Archicad）

## 對照

Revit TextNote → Archicad Text 元件（Tapir `TextDetails`：text、rawText、position、height）。Revit 版的「在多個 DraftingView 中」對應 Archicad 的樓層或整個專案，或使用者逐頁指定的工作圖（Worksheet）與圖冊頁（Layout）。沒有指定頁面時只處理模型中的 Text 元件。**標籤（Label）一律不處理**。

## 輸入

| 參數 | 說明 |
|---|---|
| search | 要找的文字，元件內容含它即入選 |
| replace | 選填；把 search 換成它 |
| move_dx_m、move_dy_m | 選填；平移量（公尺） |
| story | 選填；限定一層。不給就是整個專案每一層的模型文字 |
| case_sensitive | 預設不分大小寫 |
| layouts、worksheets | 選填；逐頁列出圖冊頁或工作圖，用編號、名稱、「編號 名稱」或 GUID。給了就只處理這些頁，見[指定圖冊頁或工作圖](#指定圖冊頁或工作圖) |

至少要給 replace 或平移量其中一個。

## 範圍

沒有指定 layouts 或 worksheets 時：

Archicad 依**最前面的視窗**列出元件。圖冊或工作圖在最前面時，列到的是那張圖上的文字，不是模型的文字。所以：

- 有沒有給 story，都要平面圖或 3D 視窗在最前面，否則預覽拒絕，不處理任何文字。
- 預覽回傳 `window`（讀取時最前面的視窗）與 `scope`（哪一層，或整個專案每一層），請使用者確認前要先講明。
- 預覽後換了視窗，套用會拒絕，要重新預覽。
- 工作圖、圖冊、剖面、細部圖等視窗裡的文字都不處理。

## 指定圖冊頁或工作圖

只有使用者明確說要改哪幾頁時才用。現況只有離線測試，寫入做法依 Tapir 3.2.0 原始碼整理，**待實機確認**。

**選頁**

- 每一頁都要列出來，沒有「全部圖冊」的寫法。找不到、同名有多個、種類不對、同一頁列兩次都拒絕，並列出候選；不可替使用者挑。
- 不可和 story 同時給，也不含任何模型文字。
- **主版（Master Layout）拒絕**：主版上的文字會出現在每一張套用它的圖紙，改一個字影響很多頁。請使用者在 Archicad 自己改。
- 任何視窗在最前面都可以，工具不切換視窗。
- 有一頁讀不到就整個拒絕，並指出是哪一頁。從沒開過的工作圖可能會這樣：先在 Archicad 開一次，再重新預覽。
- 需要 Tapir 3.2.0 以上，讀不到版本也拒絕。不指定頁面時，維持原本的最低版本。

**哪些文字不取代**

`ModifyTexts` 只作用在目前的資料庫，所以這裡改用 `SetDetailsOfElements`。它收到新內容時會把整個文字改成單一格式並關掉自動換行。因此下列文字不取代，列在 skipped，並依原因分開計數；一個文字可以有好幾個原因：

| 原因代碼 | 情況 |
|---|---|
| several_paragraphs | 多段落，或內容有換行 |
| word_wrap | 開啟自動換行 |
| local_formatting | 有一部分的筆、字型、粗斜體、底線、字高、刪除線或上下標和整個文字的設定不同 |
| width_or_spacing | 字寬或字距不是 100% |
| unreadable | 上面任何一個欄位讀不到。讀不到不能當成沒有設定 |
| autotext | 含自動文字，或新內容像自動文字（`<…>`） |
| hotlinked、not_editable | 熱連結內，或不可編輯（含隱藏圖層） |
| other_page | Archicad 說它屬於別的頁面 |

只平移時只送位置，取代內容才需要的格式檢查不影響平移。文字內容、位置或所屬頁面讀不到時，平移也會略過。取代的字串不可含換行。同時取代又平移時，被略過的文字兩樣都不做。

**縮排與定位點讀不到**：無法判斷要改的文字裡哪幾個有設定，不代表沒有設定；取代內容會把它們清掉。

**預覽**：回傳最前面是 `read_first`，每一句都要轉達給使用者，才能請他確認：範圍、能改幾筆、不能改幾筆與原因、縮排與定位點的提醒、平移單位。不能改的文字要請使用者在 Archicad 自己改，所以套用後那幾頁不一定全部改完。`pages` 列出每頁的種類、編號、名稱與筆數。

**單位**：圖冊頁的位置與平移量是紙面公尺，0.001 等於圖紙上 1 mm。工作圖是工作圖座標的公尺，不是紙面尺寸。

**套用**：重新讀取指定的頁面，頁面（資料庫、編號、名稱）、內容、位置、換行或格式有任何改變就拒絕。寫入後在同一頁逐筆讀回，內容、位置與格式都要符合。Archicad 回報成功但讀回沒變，一律算失敗。部分失敗時逐筆回報，不重試；要處理剩下的，請重新預覽並再次確認。

**復原次數不確定**：圖冊與工作圖上的文字會留下幾個復原步驟，沒有實測過。每次按復原前先看「編輯」選單的步驟名稱，退回後核對頁面。

出處（Tapir 3.2.0 原始碼）：`ElementCreationCommands.cpp` 的 `ModifyTextsCommand`、`AddTextStyleDetails`、`AddTextContent`、`BuildTextParagraphs`；`ElementCommands.cpp` 的 `GetElementsByTypeCommand`、`GetDetailsOfElementsCommand`、`SetDetailsOfElementsCommand`；`AddOnMain.cpp` 的指令說明。

## 規則

以下規則適用模型文字；指定頁面時，取代內容的條件以上一節為準。

1. **自動文字不改內容**：rawText 與 text 不同，代表元件含自動文字（例如 `<PROJECTNAME>`）。直接改顯示文字會把自動文字變成死文字，所以只平移、不取代，並列在 skipped。
2. **可編輯過濾**：熱連結內與不可編輯的元件列為 skipped。讀不到詳細資料、文字內容，或指定樓層時讀不到所在樓層的元件，也列為 skipped 並寫原因：不知道它符不符合搜尋條件，不能當成沒有這個文字。
3. **預覽**：`ModifyTexts` 沒有 dryRun，預覽由讀取算出，附單次 `plan_token`；套用只交連接埠與 `plan_token`，寫入前用預覽時的設定重算，和預覽不同就拒絕。專案前提、憑證規則與中斷處理見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)。
4. **取代內容會改掉格式**：`ModifyTexts` 收到新內容時，整段文字重寫。每個段落的縮排與定位點會清掉，對齊與行距改成整個文字的設定，個別字詞的筆、字型、粗體、字高等也改成整個文字的設定。自動換行的寬度會保留。只平移時不送內容，不影響格式。縮排與定位點 Tapir 讀不到，無法判斷哪幾筆有設定；預覽的 `note` 會寫這件事，並列出要改內容的文字裡有幾筆是多段落，確認前要轉達。出處：Tapir 3.2.0 原始碼 `ElementCreationCommands.cpp` 的 `ModifyTextsCommand::Execute`、`ApplyTextContent`、`BuildTextParagraphs`；待實機確認。
5. **寫入後讀回**：逐筆比對文字與位置，不符的列在 read_back_mismatch。

## 輸出

範圍：`window`、`scope`；指定頁面時改為 `read_first`、`summary`、`pages`。每筆：GUID、舊文字、新文字、舊位置、新位置；skipped 與原因；寫入後 attempted、write_failed、read_back_mismatch、success。

**復原**（模型文字）：每 100 個文字送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不改字型、字高、樣式。
- 不處理標籤、主版上的文字；圖冊頁與工作圖只處理使用者逐頁指定的。
- 不支援正規表示式；search 一律當純文字。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/text-note-batch/SKILL.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 依文字子字串搜尋 TextNote，批次平移（`move_text_notes_in_views`） | `direct` `preview_text_edits` 與 `apply_text_edits`，對象是 Text 元件 | 無 | 標籤（Label）不處理。 |
| Step 1：從截圖或描述擷取獨特的子字串 | `direct` `search` | 無 | |
| `textMatch` 必填，不分大小寫 | `direct` `search` 必填，預設不分大小寫 | 無 | 另有 `case_sensitive`。 |
| 搜尋對象是 DraftingView 裡的文字 | `approximate` 最接近的是工作圖（Worksheet），用 `worksheets` 逐頁指定；圖冊頁用 `layouts` | 軟體不同 | Revit 的 DraftingView 在 Archicad 沒有同名概念。不指定頁面時處理模型文字：給 `story` 時限該層，不給時是整個專案每一層，都要平面圖或 3D 視窗在最前面。指定頁面只有離線測試。 |
| 預設範圍是所有 DraftingView（不含 template），一次處理 | `unsupported` 沒有「全部工作圖」或「全部圖冊」 | 刻意改 | 要改哪幾頁由使用者逐頁列出，避免悄悄改到沒想到的頁。 |
| `viewNames` 限定要搜尋的 view（選填） | `direct` `layouts`、`worksheets`，可用編號、名稱或 GUID | 無 | 模型文字另有 `story`。 |
| `deltaXMm`、`deltaYMm`：正值為右、上，預設 `0`，單位 mm | `direct` `move_dx_m`、`move_dy_m`，單位 m | 軟體不同 | Tapir 的座標以公尺表示。 |
| Step 2：`dryRun` 預覽（預設 `false`） | `direct` 一定要先預覽，套用只接受單次 `plan_token` | 刻意改 | 本專案寫入工具的共同規則，見 `write-preview-archicad.md`。 |
| 位移都是 `0` 時：非 dry-run 回報錯誤（dry-run 可以只搜尋） | `approximate` 沒給 `replace` 也沒給位移時，預覽就拒絕，不能只搜尋 | 原因不明 | |
| 每個 view 一個 Transaction，可個別 Undo | `approximate` 每 100 個文字一批，每批是一個復原步驟 | 軟體不同 | Revit 的 Transaction 沒有對應，見 `write-preview-archicad.md`「分批寫入與復原」節。 |
| （上游沒有）取代文字內容 | `direct` `replace`；含自動文字的元件不改內容，只能平移 | 原因不明 | 查不到加入取代功能的理由。自動文字（autotext）是 Archicad 的概念。 |
| （上游沒有）寫入前略過熱連結與不可編輯元件，寫入後逐筆讀回 | `direct` | 刻意改 | 出處：上游 `archicad-adapter-boundary.md` 第 3 節 E 的兩道寫入關卡。讀不到的文字列在 `skipped`。 |
