---
type: Knowledge Entry
title: "梁頂貼齊樓板底（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
sources:
  - id: bim-beam-slab
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-slab-alignment.md
    title: "BIM_MCP_study 梁頂貼齊樓板底（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: beam-slab-alignment-archicad
description: "把一層樓的水平直梁調到梁頂貼齊其中點上下指定範圍內的樓板底：依斷面錨點換算梁頂、找出正確的樓板、預覽新舊高度，先校準一支梁再批次，寫入後讀回。使用者要降梁、梁貼樓板底時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [ifc-structural-review-archicad.md, write-preview-archicad.md]
  tags: [梁, 樓板, beam, slab, 對齊, 結構]
---

# 梁頂貼齊樓板底（Archicad）

## 對照

Revit 的起始／結束樓層偏移 → Archicad 梁的 `level`（參考線相對所屬樓層的高度）。Archicad 的水平梁兩端同高，所以只寫一個值；斜梁與垂直彎曲梁不處理。

## 高度換算

- 梁頂 = 所屬樓層標高 + level + 參考線到梁頂的距離。
- 參考線到梁頂：錨點在上緣（Top…）為 0；在中線（Center、Middle…）為梁高 / 2；在下緣（Bottom…）為梁高。讀不到錨點時假設上緣並附警告。
- 樓板頂 = 樓板所屬樓層標高 + level + offsetFromTop；樓板底 = 樓板頂 − 厚度。

這兩個換算是依 Tapir 欄位說明推定，實機驗證時要先確認。

## 找樓板

以梁中點做平面判斷：中點落在樓板輪廓內、不在挖空內，且樓板底與目前梁頂的差在 `max_gap_m`（預設 1 m）以內。有好幾片符合時取最接近的一片並附警告。

## 流程

1. 預覽：列出每支梁的舊 level、新 level、位移量、對應樓板；已貼齊的計入 unchanged。
2. **校準**：先只對一支梁（`beam_guids`）寫入，請使用者在 Archicad 剖面上確認貼齊。
3. 確認後批次寫入，逐筆檢查並讀回 level。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

**復原**：每 100 支梁送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 不做

- 不調整樓板、不改梁斷面。
- 熱連結內與不可編輯的梁列為 skipped。
