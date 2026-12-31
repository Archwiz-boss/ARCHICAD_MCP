---
type: Knowledge Entry
title: "立面板件陣列（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:40:10+08:00" }
sources:
  - id: bim-facade
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/facade-generation.md
    title: "BIM_MCP_study 立面生成（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: facade-panels-archicad
description: "在一道直牆的一側，以造型（Morph）方塊建立格狀立面板件，可指定板寬、板高、間隙、離牆距離與重複的深度序列製造凹凸。先預覽、確認後建立、再確認元件存在。使用者要做立面板、格柵、凹凸立面時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [curtain-wall-pattern-archicad.md, write-preview-archicad.md]
  tags: [立面, facade, morph, 板件, 格柵]
---

# 立面板件陣列（Archicad）

## 對照與範圍

Revit 版以照片分析得出五種幾何（弧形板、斜切凹窗、傾斜板、圓角開口、平板）並以 DirectShape 建立。Archicad 版先做最常用、可預期的一種：**平板方塊陣列**，以造型工具建立，深度序列可做出凹凸。其他幾何留待之後。

照片分析（決定板寬、間隙、深度節奏）由 AI 與使用者在對話中完成，這個工具只負責把確定的參數變成模型。

## 幾何

- 牆的參考線起點 B、方向 u；所選一側（left／right，以起點往終點看）的外法向 n。
- 板件沿牆置中排列：欄數 = ⌊(牆長 + 間隙) ÷ (板寬 + 間隙)⌋，列數同理用高度。
- 每片板的角點 = B + u·沿牆位置 + n·離牆距離，高度從牆底起算；方塊 x 沿牆、y 向外（深度）、z 向上。
- 離牆距離從參考線量起，預設是所選一側的牆面再加 0.02 m；可自行指定。牆體在參考線的哪一側，由牆的 3D 範圍中心判斷。讀不到 3D 範圍時退回牆厚 + 0.02 m，並在預覽中警告。
- 深度序列依「列 × 欄數 + 欄」的順序循環。

## 關卡

`CreateMorphs` 沒有 dryRun；預覽附 plan_token。寫入後確認每個新元件存在且為造型。可指定造型最愛設定統一材料與圖層。變形體工具的預設圖層不存在時建立會失敗，這時指定 `layer_index`。兩者都在預覽時給。

## 需要 Tapir 3.2.0 以上

連到較舊的 Tapir，或讀不到版本時，預覽與套用都直接拒絕，不建立任何板件。版本只接受兩段到四段純數字，例如 3.2.0；帶後綴的版本（例如 3.2.0-beta）視為讀不到。依 Tapir 3.2.0 的發布說明與原始碼，先前版本建立 Morph 時旋轉方向相反，部分方向的牆會把板子放錯位置。3.2.0 已在 Archicad 28 實測 30 度牆與沿 Y 牆的兩側，位置正確；3.0.0、3.1.0 是依原始碼判斷，沒有實機測試。遇到拒絕時，請使用者更新 Tapir，不要改用其他方式硬建。

## 不做

- 不在牆上開洞、不避開窗戶；有窗的牆面請先縮小範圍（bottom／top）或分段處理。
- 弧牆、熱連結內的牆不處理。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：牆與其樓層、每片板的位置與尺寸（板寬、板高、間隙、深度、側別、離牆距離、上下範圍都算入）、方向、造型喜好設定（`favorite_name`）、圖層（`layer_index`）。

## 重複的板件

預覽會讀模型現有的造型（Morph），同位置的預設不建。預覽欄位、使用者點名照建的做法與套用時的拒絕，見 [同位置的重複元件](write-preview-archicad.md#同位置的重複元件)。

- **位置怎麼量**：以這道牆為準，取板件靠牆那一面下緣的中點（沿牆的位置、離牆距離、高度）。現有造型用實際頂點換算到同一道牆上再比，所以斜牆也適用。
- **同位置**：只有和牆對齊的方盒（頂點剛好是八個角，誤差 1 mm 以內）才判斷。相距 10 mm 以內算同位置。這是本專案自訂的值，取預設離牆距離 0.02 m 的一半，差一個離牆距離的板件不會被當成同位置。
- **同尺寸**：板寬、板高、深度各差 1 mm 以內；不符的列為「同位置、尺寸不同」。
- **只提醒、照建**：和現有方盒有部分體積重疊；剛好相貼的不列。
- **斜的或其他形狀的造型**：只比外框，外框碰到就列在 `overlaps` 並標 `by_outline`，照建。實體可能沒有真的碰到，要一併告訴使用者。
- **不看樓層與名稱**：高度是絕對高度，Archicad 又依板底高度決定造型的樓層，高處的板件可能屬於上一層。也不分是不是這個工具建的，同位置的造型都算。
- **讀不到的**：沒有 GUID，或任一個頂點讀不到、又不能從 3D 範圍確定離得遠的造型，計入 `unreadable_existing`。

**復原**：每 100 片送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 上游方法對照

下表照上游 BIM_MCP_study `facade-generation.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `preview_facade_panels`／`apply_facade_panels` 的程式行為為準。上方「對照與範圍」「不做」不重複。表中數值是上游記錄的檢討值（須核驗）。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 取得選中牆的長度、高度、起終點 | `direct`：以牆 GUID 讀參考線、高度、厚度 | 無 | |
| 五種幾何：弧形板、斜切凹窗、傾斜板、圓角開口、平板 | `approximate`：只有平板方塊 | 還沒做 | 見上方「對照與範圍」。 |
| 以 DirectShape 建立（不能排明細表，支援材料與圖形覆寫） | `approximate`：以 Morph 建立 | 軟體不同（Revit 的 DirectShape） | Morph 能否排表、統計，這次未查證。 |
| 單片建立：沿牆位置、高度、寬高深、板厚、偏移、顏色、名稱 | `unsupported`：只建格狀陣列 | 還沒做 | 可用 `bottom_m`、`top_m` 縮小範圍。 |
| 批次輸入 `panelTypes` 多種型號與每列的 `pattern` 字串（如 `ABABAB`） | `approximate`：單一板寬板高，只有深度依序循環 | 還沒做 | |
| `horizontalBandHeight`、`floorHeight`、分層（outer 等） | `unsupported` | 還沒做 | |
| 每種型號指定顏色與名稱 | `approximate`：以 Morph 喜好設定與圖層統一指定 | 還沒做 | |
| `offset`（距牆面偏移，上游範例 200 mm） | `approximate`：`face_offset_m` 從參考線量起，預設是所選側牆面外 0.02 m | 原因不明 | 兩邊的量測起點不同，不要直接抄數值。 |
| AI 分析立面照片得出參數 | `discover`：在對話中決定參數 | 刻意改（上方「對照與範圍」） | |
| 網頁預覽器（localhost:10002）微調排列模式後套用 | `approximate`：預覽回傳每片位置與尺寸，沒有圖形介面 | 刻意改（上方「對照與範圍」：分析與決定在對話完成） | |
| 超過 100 片建立可能較慢 | `direct`：每 100 片一批，上限 2000 片 | 無 | 100 是上游記錄的檢討值（須核驗）；上限是本專案設定。 |
| 只支援直線牆 | `direct`：弧牆與熱連結內的牆拒絕 | 無 | |
| 開口類幾何用布林運算 | `unsupported`：不開洞、不避開窗戶 | 還沒做 | 有窗的牆要自己分段。 |
