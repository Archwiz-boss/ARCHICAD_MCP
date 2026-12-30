---
type: Knowledge Entry
title: "以 Archicad 數量回寫既有 Excel（方法）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:40:10+08:00" }
sources:
  - id: bim-excel-update
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/revit-excel-workbook-update/SKILL.md
    title: "BIM_MCP_study revit-excel-workbook-update skill（Revit 版）"
name: excel-workbook-update-archicad
description: "把 Archicad 算量工具的結果寫回使用者既有的估算 Excel：先檢查活頁簿結構與欄位位址，dry-run 預覽、保護公式、備份、標示變動、讀回驗證小計。資料來源換成本 repo 的算量工具，活頁簿端方法沿用上游。使用者要更新自己的估算表時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-takeoff-archicad.md, partition-takeoff-archicad.md]
  tags: [Excel, 回寫, 算量, workbook, dry-run]
---

# 以 Archicad 數量回寫既有 Excel（方法）

## 分工

| 端 | 內容 | 來源 |
|---|---|---|
| 資料端 | 數量與算式 | 本 repo 的 `get_zone_takeoff`、`get_wall_takeoff`、`count_openings_by_zone` 等 |
| 活頁簿端 | 結構檢查、預覽、寫入、驗證 | 沿用上游 revit-excel-workbook-update 的方法，與 BIM 軟體無關 |

## 步驟

1. **合約檢查**：確認工作表、表頭列、每個欄位的位址；哪些欄是公式，哪些可寫。
2. **對應**：Archicad 的資料（Zone 號碼、樓層、牆 ID）對到 Excel 的列；對不到的列出來，不猜。
3. **dry-run**：列出每格的舊值、新值，公式格一律不寫。
4. **備份**：寫入前另存一份帶時間戳的備份。
5. **寫入與標示**：只寫值，變動的格子加上標示（例如底色或備註欄）。
6. **讀回**：重新開檔讀回，比對寫入值與小計。

## 公式與欄位

- 數量欄如果本來就是公式，不可直接覆寫。預覽要顯示公式全文，由使用者決定。
- 使用者手填的算式（例如 `=10+4`）視為輸入值。結果相符就保留，不符才列出舊算式與新值。
- 用欄位名稱與列標籤定位，寫入前才換成儲存格位址。標籤找到兩個以上就停止，不要取第一個。
- 沒有錯誤值不代表公式正確。插入列之後，合計範圍可能少算最後一列，所以要核對每個合計的起訖列。
- 預覽到確認之間，檔案可能被改過。寫入前重新讀一次目標列與公式。
- 對不到的列、模型有而表裡沒有的項目，分開列出，不自動新增或刪除。
- 任一步失敗就用備份還原，並保留備份檔。

## 注意

- 數量的單位與捨入依 Excel 欄位要求；計算過程保持完整精度，只在寫入時捨入。
- Archicad 的 Zone 面積不是送審面積，寫入前確認欄位的面積定義。
- 這一份是方法，沒有對應的 MCP 工具；Excel 讀寫由 AI client 在本機完成。

## 上游方法對照

下表照上游 BIM_MCP_study `revit-excel-workbook-update` skill 與它指定要讀的 `revit-excel-workbook-update.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本條目寫到哪裡。本專案沒有寫 Excel 的 MCP 工具，活頁簿端由 AI client 在本機完成。表中數值是上游記錄的檢討值（須核驗）。

上方「分工」寫活頁簿端「沿用上游方法」。實際上本條目只寫了摘要，下表標 `unsupported` 的項目沒有寫進本條目；要照做請讀上游原文。

「本專案現況」的用語：`direct` 本條目已寫、可照做；`approximate` 只寫了一部分或做法不同；`discover` 要先探索模型或由使用者提供資料；`unsupported` 本條目沒有寫。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。這一份的活頁簿規則和 Revit、Archicad 的差異無關。

上游有、本條目沒有收的內容，查不到是不是刻意刪減的紀錄，原因寫「原因不明」。

| 上游的步驟或規則 | 本專案現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 取數用 Revit 工具（房間、完成面、開口、明細表） | `direct`：改用 `get_zone_takeoff`、`get_wall_takeoff`、`count_openings_by_zone` 等 | 刻意改（上方「分工」） | |
| 寫入端：skill 寫沒有 MCP 工具；domain 寫有實驗性 `update_excel_cells`（只處理 `.xlsx`、未經 Revit 實機驗證） | `discover`：沒有工具 | 還沒做 | 上游兩份文件說法不一致。 |
| 檢查活頁簿合約：工作表、標籤欄、輸入欄、倍數欄、公式欄、小計分頁、隱藏列、人工維護欄 | `approximate`：列工作表、表頭列、欄位址、公式欄 | 原因不明 | 沒有提小計分頁、隱藏列、倍數欄。 |
| 一次讀整張 used range 比對標籤，**不要用 `Range.Find`**（看不到公式算出的文字） | `unsupported` | 原因不明 | |
| 來源邊界：不可把指定的明細表換成類別全收；以元件 ID 去重、連結模型另計；保留完整樓層名稱 | `unsupported` | 原因不明 | Archicad 側同樣要注意熱連結與樓層名稱。 |
| 分類要可重現，無法判定的放 warnings，不塞到最接近的類型；單位只換一次；慣例性的規則做成使用者選項 | `unsupported` | 原因不明 | |
| 對不到、重複命中一律停止，不取第一個 | `direct` | 無 | |
| 模型有而工項表沒有的類型列「不在工項表」，表裡有而模型沒有的列出、不靜默刪除 | `direct`：分開列出，不自動新增或刪除 | 無 | |
| dry-run 列舊值→新值、實際公式、阻擋原因；未解決 warnings 要明講；是／否對話框不算預覽 | `approximate`：列舊值→新值與公式 | 原因不明 | |
| 唯讀活頁簿拒絕寫入；寫前時間戳備份並**驗證備份有效** | `approximate`：有時間戳備份，沒有唯讀與備份驗證 | 原因不明 | |
| 只寫輸入格；手填常數算式相符就保留 | `direct` | 無 | |
| 數量格是公式時：只有來源與形狀審查過、加入白名單才保留公式寫其他輸入格；白名單失敗擋寫入、不擋預覽 | `approximate`：公式格不寫，預覽顯示全文由使用者決定 | 原因不明 | 沒有白名單。 |
| 寫入前重新讀目標列、公式與保護狀態 | `approximate`：重讀目標列與公式，沒有保護狀態 | 原因不明 | |
| 欄位位址治理：公式由欄位名稱在最後一刻解析，不手寫欄字母與欄號，加靜態掃描 | `approximate`：用欄位名稱與列標籤定位 | 原因不明 | 沒有靜態掃描。插欄後手寫字母會靜默讀到隔壁欄。 |
| 合計要核對本欄、第一筆、最後一筆；掃整本的跨分頁參照；彙總用整欄 `SUMIFS` | `approximate`：只要求核對合計起訖列 | 原因不明 | |
| 回讀公式要先做 Excel 正規化再比（`=0.90+0.60` 會存成 `=0.9+0.6`） | `unsupported` | 原因不明 | 不正規化會誤判失敗並整批還原。 |
| 寫前後整本比對、標示值或公式有變的格（含被連帶改的合計），清除只清自己標的 | `approximate`：變動格加底色或備註 | 原因不明 | |
| 一次更新只開一次 Excel；`.xls` 函式引數 30 個、公式長度上限 | `unsupported` | 原因不明 | |
| 寫後不得新增 `#REF!`、`#VALUE!`、`#NAME?`、`#DIV/0!`；原本就有錯誤只能說「前後相同」 | `unsupported`：只提醒沒有錯誤值不代表正確 | 原因不明 | |
| 失敗由備份自動還原並保留備份 | `direct` | 無 | |
| 就地更新引擎：區塊內插刪列與補公式、整區塊刪除的安全條件、同號異名警示、不安全就只回報 | `unsupported`：不自動新增或刪除列 | 原因不明 | 上游警告：開口合計原為 `=0` 時只填尺寸會完全沒扣減且沒有警示。手動處理時要檢查。 |
| 一次性修活頁簿 SOP：副本演練、備份驗雜湊、開檔守門、錯誤格前後數量、小計逐項核對 | `unsupported` | 原因不明 | |
| 驗證階梯（單元測試、突變測試、輸出比對、副本 COM 演練、實機）與 skill 另加的接線、位址掃描、共用程式檢查 | `unsupported` | 原因不明 | 這些針對「寫成工具」的情境；本專案沒有工具。回報時沒做的要明說。 |
| 未解決且可能影響數量的 warnings，不能宣稱完成 | `unsupported` | 原因不明 | |
