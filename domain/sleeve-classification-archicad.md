---
type: Knowledge Entry
title: "套管分類：穿梁、穿牆、穿板（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-sleeve-classification-protocol
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/sleeve-classification-protocol.md
    title: "BIM_MCP_study MEP 套管身分識別協議"
name: sleeve-classification-archicad
description: "判斷套管或開孔穿過的是梁、牆還是樓板，並處理貼牆、貼板與資料不足的情況。做穿梁檢討或開孔清單前讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-penetration-review-archicad.md, clash-detection-archicad.md]
  tags: [套管, 穿梁, 穿牆, 穿板, 開孔]
---

# 套管分類：穿梁、穿牆、穿板（Archicad）

## 判斷順序

1. **名稱與屬性**：元件 ID、圖層或自訂屬性寫明穿梁、穿牆、穿板（或 B.O.、W.O.、F.O.）時，先採用，再用幾何核對。
2. **方向**：中心軸接近垂直的，視為穿板。
3. **相交對象**：用 `check_collisions` 找出和它相交的梁、牆、樓板。
4. **長度**：套管長度和梁寬、牆厚或板厚相差 10 mm 以內，視為穿過該構件。

| 類型 | 方向 | 相交對象 | 長度 |
|---|---|---|---|
| 穿梁 | 水平 | 梁 | 約等於梁寬 |
| 穿牆 | 水平 | 牆 | 約等於牆厚 |
| 穿板 | 垂直 | 樓板 | 約等於板厚 |

## 容易判錯的情況

- **同時碰到梁和牆**：比對長度。和梁寬相符就是穿梁；不符就列為警告，寫明原因，不可直接刪掉。
- **只有管線、沒有套管元件**：能判斷穿過什麼，但沒有長度可比，標示為「依管線推定」。
- **名稱和幾何矛盾**：兩種結果都列出，請使用者決定。
- **梁在熱連結或其他檔案**：先確認碰撞檢查有沒有包含。工具預設排除熱連結時，要在報告寫明。

## 輸出

每個套管一列：ID、分類、依據（名稱、方向、相交、長度）、相交構件 ID、信心或警告。10 mm 是上游的預設容差，可依專案調整。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
