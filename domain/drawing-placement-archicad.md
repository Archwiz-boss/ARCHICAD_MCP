---
type: Knowledge Entry
title: "視圖放上圖紙與排列（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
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
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [layout-book-archicad.md]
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

## 只可套用一次的預覽（Archicad 28 已實測）

在已儲存且可辨識位置的專案預覽，請使用者確認後再套用。每份 `plan_token` 綁定伺服器行程、連接埠、專案、預覽方案與所有會影響結果的設定，開始派送前即消耗。設定要在預覽時就給；套用只交連接埠與 `plan_token`，另外再附設定會被拒絕，要改設定就重新預覽。

若逾時、寫入或讀回中斷，錯誤訊息會列出已確認寫入的數量與識別碼（最多 50 個，並註明省略幾個）、結果不明的是哪一批與幾個，以及還沒送出的數量（中斷時的回報只有離線測試）。結果不明的不能當成成功或失敗。先檢查模型，再重新預覽並請使用者確認。

**綁定的設定**：圖紙、視圖與順序、每個圖面的位置（欄數、格子大小、原點都算入）、縮放（`scale`）。

## 已知限制：不擋重複的圖面

預覽之後、套用之前，如果別人在同一張圖紙加了圖面，即使是同一個視圖、同一個位置，工具仍會照預覽套用，不會拒絕，結果會多出重複或重疊的圖面。套用後的重疊回報會比對圖紙上原有的圖面，包括預覽後才加的；但它只在寫入後回報，不會阻擋，也不會特別指出是同一個視圖，讀不到範圍的圖面則無法比對。套用後請檢查圖紙；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 50 個圖面送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批都沒有寫入的不算，但有寫入的批次又有整批被拒絕時，會補一句：通常不留復原步驟，仍可能已經改動，實際步驟可能更多；沒有東西要寫時，`note` 會說不需要復原；每一筆都被拒絕時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；有整批結果不明時，會說可能還有復原步驟。以上幾種情況只有離線測試。
