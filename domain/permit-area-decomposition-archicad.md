---
type: Knowledge Entry
title: "建照求積：外框分割與編號（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-permit-area-decomposition
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/permit-area-decomposition.md
    title: "BIM_MCP_study 建照求積：基地與建築面積分割"
  - id: bim-area-split-workflow
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/area-split-workflow.md
    title: "BIM_MCP_study 面積分割（建照面積計算圖）"
name: permit-area-decomposition-archicad
description: "把基地、建築面積或樓地板的外框，切成可以列式的矩形、三角形、梯形與弓形，並編號、標註、對帳的方法。使用者要做面積計算圖或求積圖時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [permit-area-formula-archicad.md, floor-area-review-archicad.md]
  tags: [面積計算圖, 求積, 面積分割, 切塊, 建照]
---

# 建照求積：外框分割與編號（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 現在能做到哪裡

這是方法規格，本 repo 目前沒有自動切塊的工具。本 repo 的工具只回傳面積等結果，不回傳多邊形座標。需要座標時，並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements`，或由使用者提供尺寸；沒有座標就停下來說明，不可推估。試算結果要由人核對後再畫進圖面。

## 1. 整理外框

1. 確認外框來源：Zone 多邊形、使用者畫的多段線或填充，或 CAD 線。使用者畫的優先。
2. 缺口、重疊線、自交、尖刺先列出來，補了哪裡要讓使用者看到。
3. 相鄰範圍共用的牆線要落在同一條線上，差幾公釐就會切出薄片。先對齊軸線或主要牆線，再切。
4. 去掉重複點與共線點，容差 1 mm。造成的面積變化要計入對帳。
5. 圓弧先換成弦，弓形另外成一塊：向外凸就加，向內凹就減。不要把圓弧打成很多段折線再切。

## 2. 分割

| 外框 | 建議切法 |
|---|---|
| 本身就是矩形、三角形或梯形 | 不切 |
| 都是直角 | 最少矩形 |
| 有斜邊 | 沿主方向在每個頂點切成條帶，得到矩形、直角三角形、梯形 |
| 很狹長或轉折多 | 先分段，再切條帶 |
| 接近矩形、缺角少 | 外接矩形減去缺角 |

- 水平與垂直兩個方向都試，選三角形少、細碎塊少、塊數少的。
- 主方向取最長的牆邊方向，斜向配置的建築先轉正再切，切完轉回。
- 窄塊（短邊小於 1 m）與長寬比過大的塊要標示出來。窄塊常是兩條線沒對齊，不一定是設計如此。
- 內部的挖空，用外框減挖空列式，或在分割時避開。
- 切法是建議。審查單位指定切法時，照審查單位的。

## 3. 編號與標註

- 編號由上到下、由左到右；分類不同時先依分類排。
- 第 n 號就是計算式的第 n 項。重新編號後，計算式、面積表、標題要一起更新。
- 算式出現的每個長度，圖上都要找得到對應的尺寸。相鄰兩塊共用的邊標一次即可。
- 編號、尺寸、面積標籤不可互相壓到，太小放不下就拉引線。

## 4. 對帳

| 檢查 | 建議門檻 |
|---|---|
| 各塊不重疊、不漏縫、不超出外框 | 三項分開檢查，不只比總和 |
| 各塊幾何面積合計與外框淨面積 | 差在 0.01 m² 以內 |
| 計算式合計與外框淨面積 | 差額要能用捨入解釋 |

門檻是上游文件的預設值，可依專案調整。計算式的寫法見[送照面積計算式](permit-area-formula-archicad.md)。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
