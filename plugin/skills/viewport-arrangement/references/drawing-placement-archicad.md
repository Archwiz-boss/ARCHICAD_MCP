---
type: Knowledge Entry
title: "視圖放上圖紙與排列（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T14:40:00+08:00" }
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
description: "把一組視圖依格狀排列放上一張 Archicad 圖紙：先預覽每個視圖的格位與座標，跳過被圖紙上原有的圖擋住的格子，確認後建立圖面（Drawing），再讀回並以內容範圍檢查重疊。使用者要把視圖放上圖紙、排列視埠時讀這份。"
metadata:
  version: "1.4"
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
| rows | 選填；共幾列。不給時列數剛好放得下全部視圖，沒有備用的格子 |
| cell_width_m、cell_height_m | 每格大小，**圖紙上的公尺**（0.3 = 300 mm） |
| origin_x_m、origin_y_m | 左下角起點，圖紙座標 |
| scale | 選填；相對來源視圖的縮放 |
| row_gap_m、column_gap_m | 格子和原有圖面的最小間距，圖紙公尺；預設列（上下）0.015、欄（左右）0.010，即 15 mm 與 10 mm（上游記錄的檢討值（須核驗）） |

## 排列規則

1. 格子固定，由左上往右、再往下排。沒有格子被擋住時，第 n 個視圖在第 `n // columns` 列、第 `n % columns` 格。
2. 位置是圖面的**左下角**：`x = origin_x + 格 × cell_width`，`y = origin_y + (總列數 − 1 − 列) × cell_height`。
3. 圖面大小要放上去之後才知道，所以預覽只能給格位。寫入後讀回每個圖面在圖紙上的範圍（圖面明細的 `bounds`，單位是圖紙公尺），新圖之間、新圖與圖紙上原有的圖都要比對；重疊就回報，請使用者加大格子重排（先復原或移走剛放的圖）。`GetDrawingContentBoxes` 回傳的是**模型座標**，不能用來判斷圖紙上的重疊（AC28 實測）。

## 避開圖紙上原有的圖

1. 預覽時先讀目標圖紙上每張原有圖面的範圍（`bounds`）。圖紙不必開在最前面。
2. 格子和任何一張原有圖面重疊，或左右距離小於 `column_gap_m`、同時上下距離小於 `row_gap_m`，就跳過，視圖改放下一格。剛好等於間距可以放；只扣掉座標的進位誤差 0.001 mm，其他再小的重疊或間距不足都算。這和上游把每張圖各膨脹半個間距再判斷的規則相同。
3. 跳過的格子列在 `skipped_cells`，寫明第幾列第幾格、被哪張圖（`blocked_by`：名稱、GUID、範圍）擋住。名稱取圖面的自訂名稱，沒有時取來源視圖的名稱；都讀不到就是空值，只能靠 GUID 與範圍辨認。
4. 格子用完還沒放的視圖列在 `unplaced`。工具不會疊上去，也不會新增列或圖紙；由使用者決定加大 `rows`、改格子或換一張圖紙，再重新預覽。`rows` 變大時，左下角起點不變，整個格子往上長。每一格都被擋住時，套用會拒絕。
5. **讀不到任何一張原有圖面的範圍、清單裡有圖面沒有 GUID，或 Archicad 沒有確認讀得到這張圖紙，就不發憑證**，並說明原因。理由：格位是依原有圖面算的，少一張就可能疊上去；若只列為「無法確認」，使用者會在不知道哪裡有圖的情況下確認寫入。補救方法簡單：在 Archicad 開啟該圖紙一次，切回平面圖後重新預覽。
6. 預覽後、套用前，圖紙上多了、移動了或刪除了圖面，以致被擋住的格子不同，或擋住某一格的圖面換了、多了或少了：拒絕，一張都不寫。原有的圖只在同一個被擋住的格子裡移動一點或改名，或變動沒有擋到任何要用的格子時，計畫不變，可以照原預覽套用。
7. 同一視圖已經在這張圖紙上時列在 `already_on_layout` 並提醒，由使用者決定要不要再放一張。

只檢查圖面，不檢查圖框、標題欄、母圖上的內容，也不檢查格子是否超出圖紙；原點與格子大小仍由使用者決定。新圖面的實際大小放上去才知道，比格子大時仍可能重疊，所以寫入後用同一個判斷再查一次：真的重疊列在 `overlaps`；新圖和其他圖沒有重疊、但間距少於設定值列在 `too_close`。新圖彼此只查重疊，間距由格子大小決定。

## 關卡

- `CreateDrawings` 沒有 dryRun；預覽由導覽器與原有圖面讀取算出，附 plan_token，導覽器或被擋住的格子變了就拒絕寫入。
- 若在新預覽中再次選擇已放置的視圖，預覽會提醒；使用者仍要放時，套用會再新增一個圖面。
- 寫入後逐筆確認新元件存在、類型為 Drawing、在目標圖紙上，而且來源是預覽的那個視圖。Archicad 沒有回報來源時列在 `source_not_reported`，請使用者看一眼，不算失敗。
- **`success` 的意思**：計畫裡的圖面全部建立，讀回也沒有要人看的地方。有圖面被拒絕、讀不到範圍（含原有的圖）、來源是別的視圖、和其他圖重疊或間距不足，或寫入後無法重讀整張圖紙，都是 false。false 不代表沒寫入：`created` 是已寫入的，`needs_review` 是要人看的圖面與原因，工具不會自動退回。
- 預覽已列出、使用者也確認過的「沒有空格放不下」（`unplaced`）不會讓 `success` 變成 false；套用結果開頭的 `summary` 直接寫放了幾張、還有幾張沒放，回報時先講這一句。顯示成別的視圖的圖面不算放好，另外寫幾張；寫入後無法重讀整張圖紙時，只寫 Archicad 回報建立幾張、沒能核對。`created` 照舊列出全部寫入紀錄。
- 放圖會讓圖紙留在前景。工具結束前切回原本的平面圖或 3D 視窗，並回報目前的前景視窗；仍停在圖紙時，要先請使用者切回平面圖再查模型。

## 不做

- 不搬移既有圖面、不改圖面標題樣式。
- 不做 Revit 版的裝箱（bin packing）自動排版；格狀排列是可預期、可重現的替代方案。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：圖紙、視圖與順序、每個圖面的位置（欄數、列數、格子大小、原點都算入）、縮放（`scale`）、間距、跳過的格子與擋住它的是哪幾張圖面（不含確切位置與名稱）。

## 已知限制：寫入當下與寫入後

套用前會重讀圖紙上的圖面，新加的圖擋到要用的格子就拒絕（見上面「避開圖紙上原有的圖」）。仍有兩種情況擋不住：重讀之後、寫入完成之前才加上的圖面；以及新圖面比格子大，超出格子後壓到別的圖。這兩種只在寫入後回報重疊，不會阻擋。寫入後會重讀整張圖紙的全部圖面，不只查預覽時的那些；套用途中別人加進來的圖列在 `added_during_apply`，一起比對。那次重讀失敗時，原因寫在 `layout_not_reread`，只比對已知的圖面，不算成功。套用後請檢查圖紙；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 50 個圖面送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 上游方法對照

下表照上游 BIM_MCP_study `sheet-viewport-management.md` 與 `auto-sheet-layout.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

上游自己標明的驗證狀態：`create_sheet_with_views`、`set_viewport_title_position` 由貢獻者收編，維護者尚未在實機驗證（標題移動另有一次實測）；自動排版有部分修正尚未重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| `get_all_sheets`：查詢所有圖紙 | `direct` `get_layout_book` | 無 | 圖號、重號與未編號見 `layout-book-archicad.md`。 |
| `get_titleblocks`、`create_sheets`：查圖框並批次建立空白圖紙（圖號必須唯一） | `unsupported` 不建立圖紙，目標圖紙要先存在 | 還沒做 | |
| `auto_renumber_sheets`：解決 `-1` 插入後綴、補跳號、依括號語意排序；區塊斷點門檻 `50`、語意分段差距 `3`（上游記錄的檢討值（須核驗））；目標號碼衝突就中止 | `unsupported` | 還沒做 | |
| `get_viewport_map`：查視圖放在哪張圖紙上 | `unsupported` | 還沒做 | |
| `create_sheet_with_views`：新建一張圖紙並放視圖，可照範本圖紙沿用圖框、參數、視埠類型與位置；可 `dryRun` | `unsupported` 只能把視圖放到既有圖紙；沒有範本沿用 | 還沒做 | 沒有範本時，上游把視圖在圖框內排成格狀並留右側 `20%` 給標題欄，讀不到圖框時以 A3 估計（上游記錄的檢討值（須核驗））；本專案的格位完全由使用者給的欄數、格子大小與原點決定，不讀母圖。 |
| `centerMm`：以視埠中心的圖紙座標（mm）指定位置 | `approximate` 位置是圖面左下角，圖紙公尺 | 原因不明 | |
| `set_viewport_title_position`、`move_viewport_titles`：讀取或移動視埠標題 | `unsupported` 不改圖面標題樣式 | 刻意改 | 出處：本檔「不做」。 |
| `position_viewports_on_sheet`：批次移動已在圖紙上的視埠 | `unsupported` 不搬移既有圖面 | 刻意改 | 出處：本檔「不做」。 |
| 一個視圖只能放在一張圖紙；已放置或不能放的視圖略過並說明原因 | `approximate` 同一視圖已在目標圖紙上時提醒並列出是哪幾張圖面，不略過；沒有檢查其他圖紙 | 軟體不同 | 上游記載 Revit 不允許同一視圖放兩次（`Viewport.CanAddViewToSheet`）；Archicad 端可重複放置，見本檔「關卡」。 |
| 建立前先 `dryRun` 給使用者確認（`create_sheet_with_views` 建議、非強制） | `direct` 一定要先預覽，套用只接受單次 `plan_token` | 刻意改 | 本專案寫入工具的共同規則，見 `write-preview-archicad.md`。 |
| 排版邊界：使用者在圖紙上用細部線畫出可用範圍 | `approximate` 由使用者給欄數、格子大小與原點 | 刻意改 | 出處：本檔「不做」（不做 bin packing 自動排版，改用可預期、可重現的格狀排列）。工具不檢查是否超出圖紙或母圖可用範圍。 |
| 先暫放視圖量「視埠框 ∪ 標題框」的真實佔用範圍（measure-then-pack），再膨脹列距 `15` mm、欄距 `10` mm（上游記錄的檢討值（須核驗）） | `approximate` 放置前不量新視圖的大小；列距 `15` mm、欄距 `10` mm 用在格子與原有圖面之間，可調；寫入後讀回圖面 `bounds` 檢查重疊 | 刻意改 | 出處：本檔「不做」。新圖彼此的間距由格子大小決定，不另外加列距與欄距。重疊只回報，不自動重排。`bounds` 是否包含圖面標題，未查證。 |
| MaxRects（BSSF）多排序二維裝箱，跨圖紙嚴格照剖面編號連續，裝不下就開新圖紙並自動命名編號 | `unsupported` 依使用者給的順序由左上往右下排在一張圖紙上；放不下的列在 `unplaced`，不開新圖紙 | 刻意改 | 出處：本檔「不做」與「避開圖紙上原有的圖」。 |
| 第一張圖紙上的既有視埠視為已佔用空間（視埠框 ∪ 標題框，各向外膨脹半個間距） | `approximate` 原有圖面擋住的格子整格跳過，間距相同；用圖面的 `bounds`，是否包含標題未查證 | 刻意改 | 出處：本檔「避開圖紙上原有的圖」。上游切割剩餘空間再裝箱，本專案維持固定格子。 |
| 最後一張圖紙填充率 `< 50%` 時與前一張重新平衡（上游記錄的檢討值（須核驗）） | `unsupported` | 刻意改 | 屬裝箱自動排版的一部分，出處同上。 |
| 視圖大於可用區域就跳過並回報 | `unsupported` 不檢查大小，照格位放置 | 刻意改 | 同上；大到超出格子時，寫入後的重疊回報可能抓到，超出圖紙不會回報。 |
| 剖面標記的 id 不是剖面視圖的 id，要依名稱對應出視圖 | `direct` 視圖以導覽器項目的名稱或 ID 指定 | 軟體不同 | Archicad 從導覽器取視圖，沒有這個轉換。 |
| 放置完成後回報建立的圖紙與視埠 | `direct` 回報 `created`、`write_failed`、`read_back_mismatch`、`overlaps`、前景視窗 | 無 | |
