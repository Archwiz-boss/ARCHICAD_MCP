---
type: Knowledge Entry
title: "牆厚尺寸批次標註（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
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
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [wall-section-batch-archicad.md]
  tags: [dimension, 尺寸, 標註, 牆厚, wall, batch]
---

# 牆厚尺寸批次標註（Archicad）

## 範圍與對照

Revit 版的自動標註含射線、外框、整批牆段等方法。Archicad 這一版先做最穩定的一種：Tapir `CreateWallThicknessDimensions` 建立的**關聯式牆厚尺寸**，牆改厚度時尺寸跟著變。房間淨寬、軸線串接尺寸留待之後。

## 方法

1. 讀取該層所有直牆（可指定牆 GUID）；弧牆與熱連結牆列為 skipped。
2. 每道牆一個尺寸：參考點在參考線上 `position_ratio`（預設 0.5，即中點），方向為牆的法向。
3. 可給尺寸最愛設定名稱（favorite_name）統一圖層、筆號與標記，在預覽時就要給。

## 已知限制：複合牆標到核心厚度

Archicad 28、Tapir 3.2.0 實測：

- 單一材料牆的標註值等於牆厚，參考線在外側、中心、內側都一樣。
- 複合牆的標註值是**核心厚度，不是總厚**，參考線的六種位置都一樣。例如總厚 0.287 m、核心 0.100 m 的牆標成 0.100。兩個量測點落在核心的外側面與內側面。
- 預覽寫的 `thickness_m` 是總厚，和標註值不同。工具只核對標註有建立，不核對標註值，所以仍回報成功。
- 套用後請人工核對標註值，複合牆尤其要查。

尺寸線通過 `referencePoint`，方向與牆垂直，實測位置與預覽相符。

## 關卡

- 沒有 dryRun；預覽由讀取算出，附 plan_token。
- 若針對已標註的牆重新預覽並套用，仍會新增另一組尺寸，預覽前請先檢查既有標註。
- 寫入後逐筆確認新元件存在且類型為 Dimension。

## 只可套用一次的預覽（Archicad 28 已實測）

在已儲存且可辨識位置的專案預覽，請使用者確認後再套用。每份 `plan_token` 綁定伺服器行程、連接埠、專案、預覽方案與所有會影響結果的設定，開始派送前即消耗。設定要在預覽時就給；套用時和預覽不同，會在寫入前拒絕。

若逾時、寫入或讀回中斷，錯誤訊息會列出已確認寫入的數量與識別碼（最多 50 個，並註明省略幾個）、結果不明的是哪一批與幾個，以及還沒送出的數量（中斷時的回報只有離線測試）。結果不明的不能當成成功或失敗。先檢查模型，再重新預覽並請使用者確認。

**綁定的設定**：樓層、牆、每個尺寸的參考點（`position_ratio` 算入）、方向、牆厚、尺寸喜好設定（`favorite_name`）。

## 已知限制：不擋重複的尺寸標註

預覽之後、套用之前，如果別人在模型裡加了同樣的東西（同一道牆已多了尺寸標註），工具仍會照預覽套用，不會拒絕，結果會多出重複或重疊的尺寸標註。套用後請檢查模型；不要的可以在 Archicad 用復原退回。
