---
type: Knowledge Entry
title: "視圖放上圖紙與排列（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-sheet
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/sheet-viewport-management.md
    title: "BIM_MCP_study 圖紙與視埠管理（Revit 版）"
  - id: bim-auto-layout
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/auto-sheet-layout.md
    title: "BIM_MCP_study 自動排版（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（CreateDrawings、GetDetailsOfElements）"
name: drawing-placement-archicad
description: "把一組視圖依格狀排列放上一張 Archicad 圖紙：先預覽每個視圖的格位與座標，確認後建立圖面（Drawing），再讀回並以內容範圍檢查重疊。使用者要把視圖放上圖紙、排列視埠時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [layout-book-archicad.md, write-preview-archicad.md]
  tags: [drawing, viewport, 視埠, 排版, layout, 圖紙]
---

# 視圖放上圖紙與排列（Archicad）

## 對照

Revit Viewport → Archicad 圖面（Drawing 元件），放在圖紙的資料庫中，來源是導覽器上的一個視圖。

## 輸入

| 參數 | 說明 |
|---|---|
| layout | 目標圖紙，標示方式見 `layout-book-archicad.md` |
| views | 依排列順序給的視圖標示 |
| columns | 每列幾格，預設 2 |
| cell_width_m、cell_height_m | 每格大小，**圖紙上的公尺**（0.3 = 300 mm） |
| origin_x_m、origin_y_m | 左下角起點，圖紙座標 |
| scale | 選填；相對來源視圖的縮放 |

## 排列規則

1. 由左上往右、再往下排，第 n 個視圖在第 `n // columns` 列、第 `n % columns` 格。
2. 位置是圖面的**左下角**：`x = origin_x + 格 × cell_width`，`y = origin_y + (總列數 − 1 − 列) × cell_height`。
3. 圖面大小要放上去之後才知道，所以預覽只能給格位。寫入後讀回每個圖面在圖紙上的範圍（圖面明細的 `bounds`，單位是圖紙公尺），新圖之間、新圖與圖紙上原有的圖都要比對；重疊就回報，請使用者加大格子重排。`GetDrawingContentBoxes` 回傳的是**模型座標**，不能用來判斷圖紙上的重疊（AC28 實測）。

## 關卡

- `CreateDrawings` 沒有 dryRun；預覽由導覽器讀取算出，附 plan_token，導覽器或設定變了就拒絕寫入。
- 若在新預覽中再次選擇已放置的視圖，套用會再新增一個圖面。
- 寫入後逐筆確認新元件存在且類型為 Drawing。
- 放圖會讓圖紙留在前景。工具結束前切回原本的平面圖或 3D 視窗，並回報目前的前景視窗；仍停在圖紙時，要先請使用者切回平面圖再查模型。

## 不做

- 不搬移既有圖面、不改圖面標題樣式。
- 不做 Revit 版的裝箱（bin packing）自動排版；格狀排列是可預期、可重現的替代方案。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：圖紙、視圖與順序、每個圖面的位置（欄數、格子大小、原點都算入）、縮放（`scale`）。

## 已知限制：不擋重複的圖面

預覽之後、套用之前，如果別人在同一張圖紙加了圖面（即使是同一個視圖、同一個位置），工具仍會照預覽套用而不會拒絕，共通說明見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#重複套用不會被擋)。套用後的重疊回報會比對圖紙上原有的圖面，包括預覽後才加的；但它只在寫入後回報，不會阻擋，也不會特別指出是同一個視圖，讀不到範圍的圖面則無法比對。套用後請檢查圖紙；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 50 個圖面送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 上游方法對照

下表照上游 BIM_MCP_study `sheet-viewport-management.md` 與 `auto-sheet-layout.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

上游自己標明的驗證狀態：`create_sheet_with_views`、`set_viewport_title_position` 由貢獻者收編，維護者尚未在實機驗證（標題移動另有一次實測）；自動排版有部分修正尚未重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| `get_all_sheets`：查詢所有圖紙 | `direct` `get_layout_book` | 無 | 圖號、重號與未編號見 [layout-book-archicad.md](layout-book-archicad.md)。 |
| `get_titleblocks`、`create_sheets`：查圖框並批次建立空白圖紙（圖號必須唯一） | `unsupported` 不建立圖紙，目標圖紙要先存在 | 還沒做 | |
| `auto_renumber_sheets`：解決 `-1` 插入後綴、補跳號、依括號語意排序；區塊斷點門檻 `50`、語意分段差距 `3`（上游記錄的檢討值（須核驗））；目標號碼衝突就中止 | `unsupported` | 還沒做 | |
| `get_viewport_map`：查視圖放在哪張圖紙上 | `unsupported` | 還沒做 | |
| `create_sheet_with_views`：新建一張圖紙並放視圖，可照範本圖紙沿用圖框、參數、視埠類型與位置；可 `dryRun` | `unsupported` 只能把視圖放到既有圖紙；沒有範本沿用 | 還沒做 | 沒有範本時，上游把視圖在圖框內排成格狀並留右側 `20%` 給標題欄，讀不到圖框時以 A3 估計（上游記錄的檢討值（須核驗））；本專案的格位完全由使用者給的欄數、格子大小與原點決定，不讀母圖。 |
| `centerMm`：以視埠中心的圖紙座標（mm）指定位置 | `approximate` 位置是圖面左下角，圖紙公尺 | 原因不明 | |
| `set_viewport_title_position`、`move_viewport_titles`：讀取或移動視埠標題 | `unsupported` 不改圖面標題樣式 | 刻意改 | 出處：本檔「不做」。 |
| `position_viewports_on_sheet`：批次移動已在圖紙上的視埠 | `unsupported` 不搬移既有圖面 | 刻意改 | 出處：本檔「不做」。 |
| 一個視圖只能放在一張圖紙；已放置或不能放的視圖略過並說明原因 | `approximate` 再放同一視圖會多一個圖面，不略過、不提醒是哪一張 | 軟體不同 | 上游記載 Revit 不允許同一視圖放兩次（`Viewport.CanAddViewToSheet`）；Archicad 端可重複放置，見本檔「關卡」。 |
| 建立前先 `dryRun` 給使用者確認（`create_sheet_with_views` 建議、非強制） | `direct` 一定要先預覽，套用只接受單次 `plan_token` | 刻意改 | 本專案寫入工具的共同規則，見 [write-preview-archicad.md](write-preview-archicad.md)。 |
| 排版邊界：使用者在圖紙上用細部線畫出可用範圍 | `approximate` 由使用者給欄數、格子大小與原點 | 刻意改 | 出處：本檔「不做」（不做 bin packing 自動排版，改用可預期、可重現的格狀排列）。工具不檢查是否超出圖紙或母圖可用範圍。 |
| 先暫放視圖量「視埠框 ∪ 標題框」的真實佔用範圍（measure-then-pack），再膨脹列距 `15` mm、欄距 `10` mm（上游記錄的檢討值（須核驗）） | `unsupported` 放置前不量大小；寫入後讀回圖面 `bounds` 檢查重疊 | 刻意改 | 出處：本檔「不做」。重疊只回報，不自動重排。`bounds` 是否包含圖面標題，未查證。 |
| MaxRects（BSSF）多排序二維裝箱，跨圖紙嚴格照剖面編號連續，裝不下就開新圖紙並自動命名編號 | `unsupported` 依使用者給的順序由左上往右下排在一張圖紙上 | 刻意改 | 出處：本檔「不做」。 |
| 第一張圖紙上的既有視埠視為已佔用空間 | `approximate` 不避開既有圖面，寫入後才比對重疊並回報 | 刻意改 | 出處：本檔「排列規則」與「不擋重複的圖面」。 |
| 最後一張圖紙填充率 `< 50%` 時與前一張重新平衡（上游記錄的檢討值（須核驗）） | `unsupported` | 刻意改 | 屬裝箱自動排版的一部分，出處同上。 |
| 視圖大於可用區域就跳過並回報 | `unsupported` 不檢查大小，照格位放置 | 刻意改 | 同上；大到超出格子時，寫入後的重疊回報可能抓到，超出圖紙不會回報。 |
| 剖面標記的 id 不是剖面視圖的 id，要依名稱對應出視圖 | `direct` 視圖以導覽器項目的名稱或 ID 指定 | 軟體不同 | Archicad 從導覽器取視圖，沒有這個轉換。 |
| 放置完成後回報建立的圖紙與視埠 | `direct` 回報 `created`、`write_failed`、`read_back_mismatch`、`overlaps`、前景視窗 | 無 | |
