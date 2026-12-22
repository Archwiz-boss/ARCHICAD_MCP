---
type: Knowledge Entry
title: "送照面積計算式（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-permit-floor-area-formula
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/permit-floor-area-formula.md
    title: "BIM_MCP_study 送照樓板面積計算式"
name: permit-area-formula-archicad
description: "面積計算式怎麼寫、怎麼捨入、怎麼檢查有沒有過期。使用者要產生或核對樓地板面積計算式時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [permit-area-decomposition-archicad.md, floor-area-review-archicad.md, archicad-terminology-map.md]
  tags: [面積計算式, 送照, 樓地板面積, 捨入, 對帳]
---

# 送照面積計算式（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 現在能做到哪裡

本 repo 目前沒有產生或寫回計算式的專用工具。本 repo 的工具只回傳面積等結果，不回傳多邊形座標。需要座標時，並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements`，或由使用者提供尺寸；沒有座標就停下來說明，不可推估。要把計算式寫進圖面文字，走[文字批次修改](text-batch-edit-archicad.md)或[批次寫入閘門](guarded-batch-write-archicad.md)，都要先預覽。

## 算式

| 形狀 | 寫法 | 圖上要標的尺寸 |
|---|---|---|
| 矩形 | `(寬×高)` | 寬、高 |
| 三角形 | `((底×高)÷2)` | 底、高 |
| 梯形 | `((上底+下底)×高÷2)` | 上底、下底、高 |
| 弓形 | `((asin(弦長÷(半徑×2))×半徑²)-(弦長×(半徑-矢高)÷2))` | 弦長、半徑、矢高 |
| 半圓 | `(π×半徑²÷2)` | 半徑 |

弓形的 asin 用弧度計算，且只適用不超過半圓的弓形。不要用「弦長×矢高×2/3」，那是近似值，沒辦法對帳。

## 捨入

1. 邊長以公尺表示，先四捨五入到固定位數（上游檢核預設 3 位）。
2. 用捨入後的邊長相乘，每一塊的面積各自四捨五入（預設 2 位）。
3. 合計用捨入後的各塊面積相加，不用原值相加。
4. 用一般四捨五入，不用「四捨六入五成雙」。
5. 同一份圖說只用一種位數規則。

這樣審查人員拿計算機照圖上的數字按，就會得到圖上的答案。圖說與面積表都採用列式合計，不用軟體顯示的面積，兩者常差 0.01 m²。

## 檢查既有計算式

| 狀態 | 意義 |
|---|---|
| 正確 | 算式自洽、合計相符，每個長度在圖上都量得到 |
| 過期 | 合計和目前面積不符，通常是改圖後沒更新 |
| 長度改變 | 合計相符，但有長度在圖上已經量不到 |
| 不自洽 | 各項重算後不等於它自己寫的合計 |
| 無法判讀 | 格式不認得，列出原文，不跳過 |

- 一個範圍一條計算式。不同範圍即使同名也不合寫。
- 合計相符不代表正確，窄條改了幾公分時合計可能不變，所以要核對每個長度。
- 差額超過捨入能解釋的範圍時，回去查邊界，不要調整數字湊答案。

## 更新順序

先修面積線的破口與歪斜，再整理標籤位置，再更新計算式與編號，最後標尺寸與對帳。順序顛倒就要重做。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
