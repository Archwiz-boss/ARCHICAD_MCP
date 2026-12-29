---
type: Knowledge Entry
title: "穿梁套管檢討（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-beam-penetration-base
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-base.md
    title: "BIM_MCP_study 穿梁套管基礎規範"
  - id: bim-beam-penetration-rc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-rc.md
    title: "BIM_MCP_study RC 梁穿孔規則"
  - id: bim-beam-penetration-sc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-sc.md
    title: "BIM_MCP_study 鋼梁穿孔"
  - id: bim-beam-penetration-src
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-src.md
    title: "BIM_MCP_study SRC 梁穿孔"
  - id: bim-beam-penetration-algorithm
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-algorithm.md
    title: "BIM_MCP_study 穿梁標註演算法"
name: beam-penetration-review-archicad
description: "檢討管線或套管穿過梁的位置與孔徑：先確認結構種類，再量距梁端、孔徑、上下淨距與相鄰孔距。使用者要檢查穿梁開孔時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [sleeve-classification-archicad.md, clash-detection-archicad.md]
  tags: [穿梁, 套管, 開孔, RC, 結構]
---

# 穿梁套管檢討（Archicad）

> **待核驗**：下面的數值是上游文件整理的檢查用預設值，不是法規條文，也不是結構設計。實際標準以本案結構技師的圖說與說明為準。

## 先確認

1. 梁是 RC、鋼梁還是 SRC。看不出來就問，不要套用 RC 的規則。
2. 哪些是大梁、哪些是小梁。
3. 梁深有沒有包含增打或面材。計算時用結構梁深。
4. 本案結構圖有沒有標準開孔圖。有的話以它為準。

## 找穿梁的位置

用 `check_collisions` 比對管線與梁，再依[套管分類](sleeve-classification-archicad.md)排除穿牆與穿板。

## RC 梁檢查值

H 是結構梁深，D 是孔的外徑，d 是孔**邊緣**到柱邊或相交梁邊緣的淨距。只適用圓孔，矩形孔直接交結構確認。

| 項目 | 大梁 | 小梁 |
|---|---|---|
| 梁端禁止開孔範圍 | d < 1.0H | d < 0.5H |
| 孔徑上限 | d 在 1.0H 到 1.5H：H/4；1.5H 以上：H/3 | H/3 |
| 孔上緣到梁頂、孔下緣到梁底 | 不小於 H/3，且不小於 200 mm | 不小於 H/3，且不小於 150 mm |
| 相鄰兩孔的淨距 | 不小於兩孔徑之和 | 同左 |
| 孔到相交小梁邊緣 | 不小於小梁梁深的 0.5 倍 | 不適用 |

## 鋼梁與 SRC 梁

上游對這兩種梁的規則還沒有完成，本 repo 也不提供數值。只列出位置、孔徑與腹板關係，全部交給結構技師。

## 量測要注意

- 距離量到邊緣，不量到中心。
- 梁端以柱面或相交梁的實際表面為準。梁有偏心時，用中心線加半寬推算會差好幾公分。
- 梁與牆相交時，Archicad 會依優先序裁切，讀到的幾何可能已經被切掉。以梁的設定斷面與參考線核對。

## 輸出

每個孔一列：梁 ID、孔 ID、大小梁、H、D、各項淨距、低於檢查值的項目。結論一律寫「待結構確認」。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
