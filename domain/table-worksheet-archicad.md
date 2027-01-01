---
type: Knowledge Entry
title: "表格匯入為工作圖（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-excel-legend
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/excel-to-legend/SKILL.md
    title: "BIM_MCP_study excel-to-legend skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: table-worksheet-archicad
description: "把表格資料（例如由 AI 讀取的 Excel 工作表）畫進一張新的 Archicad 工作圖：格線用線條、內容用文字，欄寬與列高由使用者指定。先預覽、檢查名稱衝突、確認後建立。使用者要把 Excel 表格放進 Archicad 圖面時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [drawing-placement-archicad.md, layout-book-archicad.md, write-preview-archicad.md]
  tags: [Excel, 表格, worksheet, 工作圖, 圖例]
---

# 表格匯入為工作圖（Archicad）

## 對照

Revit 版把 Excel 匯入成 Drafting View，保留合併儲存格、框線、欄寬列高。Archicad 版建立一張新的工作圖（Worksheet），以線條畫格線、文字放內容，再用視圖上圖工具放到圖紙。

## 分工

- Excel 由 AI client 讀取（例如 openpyxl），整理成「列 × 欄」的文字陣列；數字請保留成使用者要顯示的格式。
- 這個工具只負責畫：欄寬、列高以模型公尺計，字高以 mm 計；表格左上角在原點。

## 關卡

- 預覽列出線條數、文字數、表格大小，以及同名或同 ID 的既有視圖；有衝突不建立。
- 單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)；復原退不掉工作圖本身，見下面。
- 每格文字以左下角為錨點（`LeftBottom`）放在儲存格左下、不旋轉，明確指定，不受文字工具預設影響。Archicad 28 實測時沒有指定錨點，文字工具預設是 `LeftTop`，每個字低一格。
- 套用後讀回每個文字的內容、錨點、座標與角度（直接從那張工作圖讀，不需要開在最前面）；任何一項不符就列在 `misplaced_texts`、不算成功。Archicad 沒給識別碼的線與文字列在 `unconfirmed`，不在新工作圖裡的列在 `not_in_worksheet`，都不算成功。建立工作圖的回覆若指向原本就有的圖，立刻停下，什麼都不畫。建立後、畫任何東西前，再用回覆的識別碼讀一次資料庫清單，名稱與 ID 都和這次要建立的相同才繼續；找不到、讀不到或不同就停下，並說明那張工作圖可能已經存在，請使用者到 Archicad 看（清單在某一類讀取失敗時會直接略過，不會報錯）。指定錨點與讀回比對目前只有離線測試。
- 字型、寬度係數、字元間距沿用文字工具預設，只影響文字長度；文字比欄寬長時會超出右邊格線。
- 寫入後回報實際建立的線條與文字數。
- 不指定 `layer_index` 時，線條與文字放在線工具、文字工具的預設圖層。這個圖層在工作圖裡可能是隱藏的，內容建立了卻看不到（AC28 實測）。工具會檢查可見性，落在隱藏圖層就不算成功。
- **復原退不掉工作圖本身。** 格線與文字各是一個復原步驟：有文字的表格按兩次復原，沒有文字的按一次，`note` 會寫次數。退回後會留下一張空的工作圖，要在 Archicad 手動刪除（Archicad 28 已實測）。
- 線與文字全部被拒絕，或結果不明時，`note` 會請使用者先檢查模型並看復原步驟名稱。只有其中一種被拒絕時，次數只算寫入的那一種，並補一句實際步驟可能更多。這是因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。以上只有離線測試。空的工作圖同樣要手動刪除。

## 不支援

- 合併儲存格、框線粗細與底色、文字自動換行。需要時請先在資料中拆列，或在 Archicad 內調整。儲存格內含換行的文字會由左下往上長，壓到上一列。
- 覆蓋既有工作圖（Revit 版的「覆蓋時還原視埠位置」）；這裡一律新建。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/excel-to-legend/SKILL.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 一站式 `import_excel_to_drafting_views`：讀 Excel、建 view、畫線寫字 | `approximate` Excel 由 AI client 讀取，工具只負責畫 | 刻意改 | 出處：本檔「分工」。 |
| 依列印範圍裁切；沒有列印範圍時用 Python 補上並**存回原檔**，再重新匯入 | `discover` 範圍由讀檔的一方決定；工具不讀檔也不改檔 | 刻意改 | 出處同上。上游的做法會修改使用者的 Excel。 |
| `sheets` 可一次匯入多張工作表，`namingPattern` 命名 | `unsupported` 一次畫一張工作圖，名稱與 ID 由呼叫端給 | 還沒做 | |
| 建立 Drafting View（不需 seed） | `direct` 建立新的工作圖（Worksheet） | 軟體不同 | Drafting View 在 Archicad 最接近工作圖，見本檔「對照」。 |
| `overwrite`：同名 view 刪除重建 | `unsupported` 名稱或 ID 衝突就不建立 | 刻意改 | 出處：本檔「不支援」，一律新建。 |
| 覆蓋時自動還原各圖紙上的 viewport 位置 | `unsupported` | 刻意改 | 出處同上。 |
| 欄寬、列高讀 Excel 原值並換算：字元 `(chars × 7 + 5) × 25.4 / 96`、點 `× 25.4 / 72`，再乘 `EXCEL_SCALE = 0.92`；下限 `3.8` mm（上游記錄的檢討值（須核驗）） | `approximate` 呼叫端直接給各欄寬與列高（模型公尺），工具不換算 | 刻意改 | 出處：本檔「分工」。 |
| 每列高度各自沿用 Excel | `unsupported` 全表只有一個列高 | 原因不明 | |
| `VIEW_SCALE = 1`（紙面 mm 等於模型 mm） | `approximate` 尺寸以模型公尺給，工具不設定工作圖比例 | 原因不明 | 圖紙上的實際大小要看工作圖比例，未查證。 |
| `TEXT_SIZE_MM = 2.3`、行高 `TEXT_SIZE_MM × 1.4`（上游記錄的檢討值（須核驗）） | `approximate` `text_height_mm` 預設 2.5，可改 | 原因不明 | |
| 依合併儲存格畫框線（跳過合併內部邊） | `unsupported` 一律畫完整格線，不支援合併儲存格 | 還沒做 | 本檔「不支援」。 |
| 框線一律 `<Thin Lines>`；要保留粗細、底色或字型改走手動模式 | `approximate` 線條用線工具的預設，不能指定粗細或底色 | 原因不明 | 可用 `layer_index` 指定圖層。 |
| 長文字在儲存格內換行（`Width = 合併欄寬`，不扣 padding） | `unsupported` 超出欄寬的文字會越過右邊格線 | 還沒做 | |
| 換行後列高自動補足 | `unsupported` | 還沒做 | 儲存格內含換行的文字由左下往上長，壓到上一列。 |
| CJK 字寬估算（CJK 約等於字高，ASCII 約 `0.55` 倍；上游記錄的檢討值（須核驗）） | `unsupported` 不估字寬，也不提醒超出 | 還沒做 | |
| 文字水平置中、垂直置中 | `approximate` 左下對齊（`LeftBottom`），內距為列高的 0.2 倍 | 原因不明 | 明確指定錨點是為了避免文字工具預設造成位移（本檔「關卡」），靠左下而不置中沒有紀錄。 |
| 匯入前把 `\r\n` 正規化為 `\n`（`TextNote.Create` 會丟錯） | `discover` 工具不做正規化 | 原因不明 | 含 CR 的字串在 Archicad 的結果未查證。 |
| 公式值要用 `GetFormattedString()`，避免浮點尾數 | `discover` 由讀檔的一方保留顯示格式，工具不檢查 | 刻意改 | 出處：本檔「分工」。 |
| 需要 Legend View（可在多張圖紙重複放置）時走手動模式 | `approximate` 工作圖用 `drawing-placement-archicad.md` 放到圖紙，可重複放置 | 軟體不同 | |
| 匯入後詢問是否縮放表格寬度（`scale_drafting_view_width`，例如 `0.9`） | `unsupported` 要改欄寬須重畫一張 | 還沒做 | |
| 直接匯入，沒有預覽步驟 | `direct` 一定要先預覽，套用只接受單次 `plan_token` | 刻意改 | 本專案寫入工具的共同規則，見 `write-preview-archicad.md`。 |
| 單一 Transaction；大量匯入時 client 端可能逾時，要看 log，不要重複呼叫 | `approximate` 格線與文字各一個復原步驟，工作圖本身退不掉；結果不明時先檢查模型 | 軟體不同 | 見本檔「關卡」與 `write-preview-archicad.md`「寫入中斷與結果不明」節。 |
| （上游沒有）檢查內容是否落在隱藏圖層、讀回文字錨點與座標 | `direct` | 刻意改 | 出處：本檔「關卡」（AC28 實測過隱藏圖層與文字低一格的問題）。 |
