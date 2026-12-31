---
type: Knowledge Entry
title: "牆厚尺寸批次標註（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-auto-dimension
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/auto-dimension-workflow.md
    title: "BIM_MCP_study 自動標註（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（CreateWallThicknessDimensions）"
name: wall-thickness-dimension-archicad
description: "為一層樓的直牆批次建立關聯式牆厚尺寸：每道牆一個，放在參考線上指定比例位置，可套用尺寸最愛設定。先預覽、確認後建立、再讀回。使用者要自動標註牆厚時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [room-clear-dimension-archicad.md, wall-section-batch-archicad.md, write-preview-archicad.md]
  tags: [dimension, 尺寸, 標註, 牆厚, wall, batch]
---

# 牆厚尺寸批次標註（Archicad）

## 範圍與對照

Revit 版的自動標註含射線、外框、整批牆段等方法。Archicad 這一版先做最穩定的一種：Tapir `CreateWallThicknessDimensions` 建立的**關聯式牆厚尺寸**，牆改厚度時尺寸跟著變。房間淨寬、淨深另見 [房間淨寬、淨深標註](room-clear-dimension-archicad.md)；軸線串接尺寸留待之後。

## 方法

1. 讀取該層所有直牆（可指定牆 GUID）；弧牆與熱連結牆列為 skipped。
2. 每道牆一個尺寸：參考點在參考線上 `position_ratio`（預設 0.5，即中點），方向為牆的法向。
3. 可給尺寸最愛設定名稱（favorite_name）統一圖層、筆號與標記，在預覽時就要給。

4. 預覽列出每道牆的預期標註值 `expected_value_m`，套用後讀回比對，見下兩節。

## 複合牆標到核心厚度

Archicad 28、Tapir 3.2.0 實測：

- 單一材料牆的標註值等於牆厚，參考線在外側、中心、內側都一樣。
- 複合牆的標註值是**核心厚度，不是總厚**，參考線的六種位置都一樣。例如總厚 0.287 m、核心 0.100 m 的牆標成 0.100。兩個量測點落在核心的外側面與內側面。
- 這些標註讀回的複合牆標註設定是 `total: true`、`core: false`，量到的仍是核心。Tapir 把兩個量測點固定接在牆上編號 11 與 21，實測這兩點落在最外側與最內側核心的兩面。

尺寸線通過 `referencePoint`，方向與牆垂直，實測位置與預覽相符。

## 預期值與讀回核對（Archicad 28 已實測，例外另註明）

**預覽**：`thickness_m` 一律是總厚，`expected_value_m` 是預期的標註值，`expected_basis` 是依據。

| 牆 | 預期值 | `expected_basis` |
|---|---|---|
| 單一材料、直立 | 牆厚 | `wall_thickness` |
| 複合牆，只有一層標成核心 | 那一層的厚度，另列 `core_thickness_m` | `core_thickness` |
| 複合牆，核心有多層或厚度算不出來 | 不明 | `unknown` |
| 複雜斷面、斜牆等 | 不明 | `unknown` |

- 不明的牆在 Archicad 28 各試過少數幾道，工具仍標為不明，原因會寫「只在少數幾道牆試過，不當作核對依據」（回傳為英文）：
  - 多層核心，相鄰：標到各核心相加。
  - 多層核心，不相鄰：標到最外側核心到最內側核心，中間的層也算進去。
  - 沒有核心：標到總厚。
  - 複雜斷面：標到斷面的核心範圍。
  - 斜牆 80 度：單一材料標到牆厚除以 sin 80°，複合牆標到核心厚度除以 sin 80°；雙斜牆的數字不等於牆厚。
- 核心厚度算不出來的情形：讀不到構造層、沒有標成核心的層、各層相加不等於牆厚。
- 不明的牆不猜數字，原因寫在 `expected_unknown_reason` 與 `expected_note`；套用後一定是未核對。
- `summary` 有牆數、複合牆數與預期值不明的牆數，請使用者確認前要先說明。
- 牆的構造類型、斷面類型、複合結構與各構造層、預期值都綁進 `plan_token`；預覽後改變，會在寫入前拒絕。

**套用**：寫入後用 Tapir `GetDimensionData` 讀回每個標註的數字，和預期值相差超過 0.01 mm（`value_tolerance_m`）就是不同。

只有全部建立而且數字全部相符，`success` 才是 true。`status` 用一句話寫出是哪一種狀況。

| `verification` | 意思 |
|---|---|
| `checked` | 每道牆都建立了標註，讀回的數字都和預期值相符；只有這時 `success` 是 true |
| `mismatch` | 至少一個標註的數字和預期不同（`value_mismatch`），或標註不存在、類型不對 |
| `unverified` | 沒有發現不同，但有標註已建立、未核對（`value_not_checked`），或有牆沒建立標註（`write_failed`） |

- `value_not_checked` 收預期值不明的牆，以及讀不回數字的牆，並寫明原因。**已建立、未核對不算成功，但標註已經在模型裡**：列出這些牆與原因，請使用者在 Archicad 人工核對，不需要的可以復原。
- 同時有不同與未核對時，兩份清單都會列。
- 兩份清單各列最多 50 個，附總數與省略數；`created` 有每個標註的預期值與讀回值。
- 只有離線測試：讀回的數字不同、讀回失敗、標註讀不到或顯示自訂文字、複合結構讀不到或各層相加不等於牆厚。
- 數字不同或未核對的標註，工具不會刪除或修改；不要的可以在 Archicad 用復原退回，次數見下一點。不要對全部的牆再套用一次，已有標註的牆會多出一個；只對沒有建立標註的牆重新預覽。
- 工具每 50 道牆寫入一批，**超過 50 道時每 50 道是一個復原步驟**。例如 101 道要按 3 次復原才會全部退回，只按一次會留下前面幾批。超過一個步驟時，`note` 會寫要按幾次。整批被拒絕或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 關卡

- 沒有 dryRun；預覽由讀取算出，附 plan_token。
- 若針對已標註的牆重新預覽並套用，仍會新增另一組尺寸，預覽前請先檢查既有標註。
- 寫入後逐筆確認新元件存在且類型為 Dimension，再核對標註值（見上節）。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：樓層、牆、每個尺寸的參考點（`position_ratio` 算入）、方向、牆厚、尺寸喜好設定（`favorite_name`），以及牆的構造與預期標註值。

## 已知限制：不擋重複的尺寸標註

同一道牆在預覽後已多了尺寸標註時，套用仍會照預覽建立而不會拒絕，共通說明見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#重複套用不會被擋)。套用後請檢查模型；不要的可以在 Archicad 用復原退回，超過 50 道時要按多次。

## 上游方法對照

上游沒有牆厚標註的對應方法。`auto-dimension-workflow.md` 做的是「房間淨尺寸」的射線標註，不是牆厚。下表照該檔原文（2026-12-31 讀取，上游提交 `031580c`）列出它的步驟，以及本專案目前做到哪裡。房間淨尺寸的部分由 [房間淨寬、淨深標註](room-clear-dimension-archicad.md) 處理，逐步對照寫在該檔。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 核心目標：為機電（MEP）提供精確的空間淨尺寸（Net Clearance） | `approximate`（另一份） | 刻意改 | 見房間淨寬、淨深標註；只有離線測試。軸線串接尺寸留待之後。 |
| 適用場景：機電淨空間檢討、走廊寬度檢查（忽略裝飾材，直接標結構或完成面淨寬）、避難通道有效寬度 | `discover`（另一份） | 刻意改 | 標完成面或結構面每次由使用者選；工具只標尺寸，不判定寬度是否足夠。 |
| 取得房間中心點，向 X、Y 正負方向發射射線，偵測牆、柱的 reference，建立兩軸尺寸 | `approximate`（另一份） | 軟體不同 | 起點用 Zone 形心，用平面輪廓計算。 |
| 限制 1：`ReferenceIntersector` 要在 3D 視圖運作，尺寸標註要建在平面視圖 | `direct` 套用前切到該樓層平面圖建立標註；不需要 3D 視圖 | 軟體不同 | `ReferenceIntersector` 是 Revit API。本專案由牆的參考線算出參考點與方向，交給 Tapir `CreateWallThicknessDimensions`。 |
| 限制 2：房間中間有柱子會標到柱子（通常正是機電要的淨空） | `direct`（另一份） | 無 | |
| 限制 3：L 型或複雜房間射線打不到牆時，改多點射線或退回邊界盒法 | `approximate`（另一份） | 刻意改 | 由使用者給量測點；不做邊界盒法。 |
| （同一上游 skill `auto-dimension` 的 Wall-Batch：`per_wall` 牆長、`overall_bbox`、`chained`；本檔 `sources` 沒列） | `unsupported` | 還沒做 | |
| （上游沒有）每道直牆一個關聯式牆厚尺寸 | `direct` | 刻意改 | 出處：本檔「範圍與對照」（先做最穩定的一種）。弧牆、熱連結牆與非 `Straight` 幾何（含梯形牆）列為 skipped。`position_ratio`、尺寸最愛、預期值與讀回核對、每 50 道一批，都是本專案自己的做法。 |
