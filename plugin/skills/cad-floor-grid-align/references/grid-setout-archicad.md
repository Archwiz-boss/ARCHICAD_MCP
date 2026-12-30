---
type: Knowledge Entry
title: "軸線讀取與建立（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T01:38:00Z" }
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
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-31"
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

1. 先讀取既有軸線，避免重複建立。
2. 預覽每條軸線的起訖點與編號。
3. 確認後建立，讀回每條軸線的起點比對。

## 待實機確認

軸線符號的編號參數名稱依圖庫版本可能不同，要先查出來再寫入。Archicad 28 的「標準軸網標記」是 `AC_MarkerText_1`，實測寫入後讀回相符。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**樓層請寫明**：Archicad 28 實測，不指定樓層時軸線建在 index 0 的樓層，不是當時顯示的樓層。

**綁定的設定**：樓層、每條軸線的起訖點（跨距、原點、延伸長度都算入）、編號、`label_parameter`。

## 已知限制：不擋重複的軸線

同位置在預覽後已多了軸線時，套用仍會照預覽建立而不會拒絕，共通說明見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#重複套用不會被擋)。套用後請檢查模型；不要的可以在 Archicad 用復原退回。

全部軸線都被拒絕，或結果不明時，`note` 會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。這兩種情況只有離線測試。
