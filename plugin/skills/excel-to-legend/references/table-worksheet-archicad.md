---
type: Knowledge Entry
title: "表格匯入為工作圖（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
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
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-30"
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
- 套用後讀回每個文字的錨點、座標與角度；任何一項不符就列在 `misplaced_texts`、不算成功。指定錨點與讀回比對目前只有離線測試。
- 字型、寬度係數、字元間距沿用文字工具預設，只影響文字長度；文字比欄寬長時會超出右邊格線。
- 寫入後回報實際建立的線條與文字數。
- 不指定 `layer_index` 時，線條與文字放在線工具、文字工具的預設圖層。這個圖層在工作圖裡可能是隱藏的，內容建立了卻看不到（AC28 實測）。工具會檢查可見性，落在隱藏圖層就不算成功。
- **復原退不掉工作圖本身。** 格線與文字各是一個復原步驟：有文字的表格按兩次復原，沒有文字的按一次，`note` 會寫次數。退回後會留下一張空的工作圖，要在 Archicad 手動刪除（Archicad 28 已實測）。
- 線與文字全部被拒絕，或結果不明時，`note` 會請使用者先檢查模型並看復原步驟名稱。只有其中一種被拒絕時，次數只算寫入的那一種，並補一句實際步驟可能更多。這是因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。以上只有離線測試。空的工作圖同樣要手動刪除。

## 不支援

- 合併儲存格、框線粗細與底色、文字自動換行。需要時請先在資料中拆列，或在 Archicad 內調整。儲存格內含換行的文字會由左下往上長，壓到上一列。
- 覆蓋既有工作圖（Revit 版的「覆蓋時還原視埠位置」）；這裡一律新建。
