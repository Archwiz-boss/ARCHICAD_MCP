---
type: Knowledge Entry
title: "軸線讀取與建立（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-cad-grid
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/cad-floor-grid-align/SKILL.md
    title: "BIM_MCP_study cad-floor-grid-align skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: grid-setout-archicad
description: "讀取 Archicad 軸線工具放置的軸線，並依跨距（公尺）與原點建立正交軸網：先預覽每條軸線位置與編號，確認後建立，再讀回核對。使用者要建立或檢查軸線、柱線時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-slab-alignment-archicad.md]
  tags: [軸線, grid, 柱線, setting out]
---

# 軸線讀取與建立（Archicad）

## 對照與範圍

Revit 版從 CAD 圖層讀軸線再建立。Archicad 的 JSON API 與 Tapir 讀不到 DWG 內容，所以這一版改為：使用者給跨距（可由 CAD 圖量出），工具建立正交軸網。CAD 熱連結的放置與對位仍在 Archicad 內手動完成。

## 輸入

| 參數 | 說明 |
|---|---|
| x_spacings_m | 由左到右各跨的寬度，產生 n+1 條直向軸線 |
| y_spacings_m | 由下到上各跨的寬度，產生 n+1 條橫向軸線 |
| 原點、延伸長度 | 軸線兩端各超出外圍軸線多少 |
| 編號 | 預設直向 1、2、3…，橫向 A、B、C… |
| label_parameter | 軸線符號的 GDL 文字參數名稱；不給就不寫編號 |

## 流程

1. 先讀取既有軸線，避免重複建立。
2. 預覽每條軸線的起訖點與編號。
3. 確認後建立，讀回每條軸線的起點比對。

## 待實機確認

軸線符號的編號參數名稱依圖庫版本可能不同，要先查出來再寫入。Archicad 28 的「標準軸網標記」是 `AC_MarkerText_1`，實測寫入後讀回相符。

## 只可套用一次的預覽（Archicad 28 已實測）

在已儲存且可辨識位置的專案預覽，請使用者確認後再套用。每份 `plan_token` 綁定伺服器行程、連接埠、專案、預覽方案與所有會影響結果的設定，開始派送前即消耗。設定要在預覽時就給；套用只交連接埠與 `plan_token`，另外再附設定會被拒絕，要改設定就重新預覽。

若逾時、寫入或讀回中斷，錯誤訊息會列出已確認寫入的數量與識別碼（最多 50 個，並註明省略幾個）、結果不明的是哪一批與幾個，以及還沒送出的數量（中斷時的回報只有離線測試）。結果不明的不能當成成功或失敗。先檢查模型，再重新預覽並請使用者確認。

**樓層請寫明**：Archicad 28 實測，不指定樓層時軸線建在 index 0 的樓層，不是當時顯示的樓層。

**綁定的設定**：樓層、每條軸線的起訖點（跨距、原點、延伸長度都算入）、編號、`label_parameter`。

## 已知限制：不擋重複的軸線

預覽之後、套用之前，如果別人在模型裡加了同樣的東西（同位置已多了軸線），工具仍會照預覽套用，不會拒絕，結果會多出重複或重疊的軸線。套用後請檢查模型；不要的可以在 Archicad 用復原退回。

全部軸線都被拒絕，或結果不明時，`note` 會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。這兩種情況只有離線測試。
