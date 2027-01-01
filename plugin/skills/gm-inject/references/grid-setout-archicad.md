---
type: Knowledge Entry
title: "軸線讀取與建立（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2027-01-01T00:00:00+08:00" }
sources:
  - id: bim-cad-grid
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/cad-floor-grid-align/SKILL.md
    title: "BIM_MCP_study cad-floor-grid-align skill（Revit 版）"
  - id: bim-grid-naming
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/dwg-floor-grid-align-import.md
    title: "BIM_MCP_study CAD 樓板、柱線與多視圖對位 SOP（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: grid-setout-archicad
description: "讀取 Archicad 軸線工具放置的軸線，並依跨距（公尺）與原點建立正交軸網：先預覽每條軸線位置與編號，確認後建立，再讀回核對。使用者要建立或檢查軸線、柱線時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2027-01-01"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-slab-alignment-archicad.md, write-preview-archicad.md]
  tags: [軸線, grid, 柱線, setting out]
---

# 軸線讀取與建立（Archicad）

## 對照與範圍

Revit 版從 CAD 圖層讀軸線再建立。Archicad 的 JSON API 與 Tapir 讀不到 DWG 內容，所以這一版改為：使用者給跨距（可由 CAD 圖量出），工具建立正交軸網。CAD 熱連結的放置與對位仍在 Archicad 內手動完成。

## 輸入

| 參數 | 說明 |
|---|---|
| story | 樓層名稱或 index，由使用者指定 |
| x_spacings_m | 由左到右各跨的寬度，產生 n+1 條直向軸線 |
| y_spacings_m | 由下到上各跨的寬度，產生 n+1 條橫向軸線 |
| 原點、延伸長度 | 軸線兩端各超出外圍軸線多少 |
| x_labels、y_labels | 自己指定的軸號，照原樣使用；不給就用下面的預設編號 |
| label_parameter | 軸線符號的 GDL 文字參數名稱；不給就不寫編號 |

## 預設軸號

- 直向軸線由左到右 `1`、`2`、`3`…；橫向軸線由下到上 `A`、`B`、`C`…。
- 字母略過 `I`、`O`（易與 1、0 混淆），只用 24 個字母：`H` 後接 `J`、`N` 後接 `P`。
- 超過 `Z` 接 `AA`，兩碼字母同樣不含 `I`、`O`（`AH` 後接 `AJ`、`AZ` 後接 `BA`）。
- 指定的 `x_labels`、`y_labels` 不受這些規則限制，工具不改。

上游另有讀 CAD 軸號、X／Y 對調、`X1`／`Y1`、前綴加流水號與同名加尾碼。Archicad 端讀不到 DWG 文字，`get_grids` 也不讀既有軸線的軸號，所以本版只做上面的數字／字母預設；其他編法用 `x_labels`、`y_labels` 指定，是否與既有軸號重複要在 Archicad 內檢查。

## 流程

1. 先讀取既有軸線；沒指定樓層就先問。
2. 預覽每條軸線的起訖點與編號，以及因為同位置已有而不建的軸線。
3. 確認後建立，讀回每條軸線的起點比對。

## 待實機確認

軸線符號的編號參數名稱依圖庫版本可能不同，要先查出來再寫入。Archicad 28 的「標準軸網標記」是 `AC_MarkerText_1`，實測寫入後讀回相符。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**樓層每次先問**：使用者沒指定樓層就問，不沿用、不代選，畫面上顯示的那層也一樣。`preview_create_grids` 沒給 `story` 時只回 `needs_choice` 與樓層清單（編號、名稱、標高，`shown_now` 標出顯示中的樓層），不發 `plan_token`。和其他缺項一次問完。樓層讀不到就照實說，不猜。只有離線測試。

**綁定的設定**：樓層、每條軸線的起訖點（跨距、原點、延伸長度都算入）、編號、`label_parameter`。

## 重複的軸線

預覽會讀同一樓層現有的軸線，同位置的預設不建。預覽欄位、使用者點名照建的做法與套用時的拒絕，見 [同位置的重複元件](write-preview-archicad.md#同位置的重複元件)。

- **同位置**：兩端點各相距 5 mm 以內，方向相反也算。5 mm 取自上游合併同一條軸線的距離，是上游記錄的檢討值（須核驗）。
- **只提醒、照建**：和現有軸線在同一直線上重疊、但長短不同。只在端點相接的不列。
- **軸號不比**：讀不到現有軸線的軸號，所以同位置、軸號不同也算重複。
- **別的樓層不比**：現有軸線在別的樓層時不列。
- **隱藏圖層**：依 Tapir 原始碼判斷，隱藏圖層上的軸線也會讀到，沒有實機確認。Tapir 自己讀失敗的軸線會直接略過、不回報，這種算不出數量。

全部軸線都被拒絕，或結果不明時，`note` 會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。這兩種情況只有離線測試。

## 上游方法對照

下表照上游 BIM_MCP_study `cad-floor-grid-align` skill 與它指定要讀的 `dwg-floor-grid-align-import.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `get_grids`、`preview_create_grids`／`apply_create_grids` 的程式行為為準。上游文件註明其中數值皆為建議預設值（單批校準、非通則）。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。下表的「刻意改（對照與範圍）」指本文件上方「對照與範圍」一節的紀錄。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 開工前確認視圖、專案、樓層與既有軸線名稱 | `approximate`：讀得到既有軸線的位置、長度、角度與樓層，讀不到軸號 | 還沒做 | 軸號在軸線符號的 GDL 參數裡，`get_grids` 不讀。 |
| 連結 CAD 到平面視圖；依檔名樓層代碼批次連結，以使用者給的錨點與兩條軸號平移 | `unsupported`：CAD 熱連結的放置與對位在 Archicad 手動完成 | 刻意改（對照與範圍） | |
| 由 CAD 軸線圖層建軸線：列候選圖層由使用者選、合併打斷的共線段、`minLengthMm` 預設 3000（文件方法用 1000） | `unsupported`：改由使用者給跨距（`discover`） | 刻意改（對照與範圍） | 紀錄的理由是 JSON API 與 Tapir 讀不到 DWG 內容；DXF 檔本專案讀得到（建柱、建梁用），但沒有由 DXF 建軸線。3000、1000 mm 是上游記錄的檢討值（須核驗）。 |
| 兩端延伸 `extendMm` 預設 0 | `approximate`：`extension_m` 預設 2 m | 原因不明 | 0 是上游記錄的檢討值（須核驗）。 |
| 分方向（夾角 ≤ 0.5°）、併線（5 mm，工具約 10 mm）、旋轉柱網與斜向軸線 | `unsupported`：只建沿模型 X、Y 的正交軸網 | 還沒做 | 數值為上游記錄的檢討值（須核驗）。旋轉的圖，跨距建出來會和牆柱對不上。 |
| 讀 CAD 軸號文字配給軸線（端點 3000 mm 內），並用「不同軸且不重複」偵測圖層選錯 | `discover`：由使用者給 `x_labels`、`y_labels` | 刻意改（對照與範圍） | |
| 自動命名：直向由左到右、橫向由下到上，一向數字、另一向字母 | `direct`：直向 1、2、3…，橫向 A、B、C… | 無 | 要對調或自訂時給 `x_labels`、`y_labels`。 |
| 新建軸線的字母**略過 I、O**（只用 24 個字母，`H` 後接 `J`、`N` 後接 `P`），超過 `Z` 接 `AA`，兩碼同樣不含 I、O | `direct`：預設字母照此規則 | 無 | 離線測試。指定的 `y_labels` 照原樣使用。既有軸線的「重編軸號」在上游是另一套規則。 |
| 其他命名規則：`X1`／`Y1`（斜向 `S1`）、前綴＋流水號 | `discover`：由使用者把整組名稱放進 `x_labels`、`y_labels` | 還沒做 | |
| 同批重名加 `'`；專案已有同名加 ` (2)`，確認前列出；預覽可改名、取消勾選 | `unsupported`：不檢查重名 | 還沒做 | |
| 與既有軸線共線重疊者略過，同名者不建立，逐筆回報 | `approximate`：同位置的預設不建並逐筆列出；共線但長短不同的照建，只提醒；不檢查同名 | 刻意改（上方「重複的軸線」） | 使用者可點名照建。讀不到既有軸號，同名的部分還沒做。只有離線測試。 |
| 座標對齊：剪貼簿來源圖可把最左直軸與最下橫軸的交點移到原點 | `approximate`：原點由 `origin_x_m`、`origin_y_m` 指定 | 刻意改（對照與範圍） | |
| 泡泡端依 CAD 泡泡位置決定，建立後讀回再決定顯示哪端（工具預設上方／右方） | `approximate`：直向由下往上、橫向由左往右建立，不控制符號顯示端 | 還沒做 | Archicad 軸線符號實際顯示在哪一端，未查證。 |
| 先預覽、確認後建立，指令循序執行 | `direct` | 無 | 單次預覽憑證。 |
| 單條失敗只回滾該條，其餘照建，逐條列原因 | `direct`：逐筆回報失敗 | 無 | 依 Tapir 原始碼判斷，被拒絕的項目仍可能已改動（見上方說明）。 |
| 建立後讀回名稱與座標，逐條和預覽比對 | `approximate`：只比對起點，不比終點與軸號 | 原因不明 | |
| 建立後可釘選 | `unsupported` | 還沒做 | |
| 由本層牆柱輪廓聯集建樓板外框（不直接描 CAD 外圍線），依打 X 標記與樓梯圖層挖空；已有樓板要提示會疊一片，不自動刪 | `unsupported` | 還沒做 | 上游的工具也只建外框、不挖開口。 |
| 多視圖自動對位：軸號投票＋軸距比對，只做平移；CAD 旋轉（差 > 0.05°）就拒絕；等距網格有歧義時回報、不放置、不猜 | `unsupported`：在 Archicad 手動對位 | 刻意改（對照與範圍） | 上游的兩個警告手動做時同樣適用：旋轉的圖要先轉正，等距網格要靠軸號確認。0.05° 是上游記錄的檢討值（須核驗）。 |
| CAD 端選取範圍經剪貼簿清單交給模型端（上游註明目前無對應工具） | `unsupported` | 無 | 兩邊都沒有工具。 |
