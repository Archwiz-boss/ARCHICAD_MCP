---
type: Knowledge Entry
title: "偵煙探測器設置檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-smoke-detector
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/smoke-detector-check.md
    title: "BIM_MCP_study 偵煙探測器設置檢討（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: smoke-detector-check-archicad
description: "逐 Zone 統計偵煙探測器數量、依探測面積推算應設數量，並標出離邊界或出風口太近的探測器；輸出一律待核驗。使用者要檢討偵煙探測器設置時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [exterior-openings-review-archicad.md, zone-takeoff-archicad.md]
  tags: [消防, 偵煙, 探測器, smoke detector, pending]
---

# 偵煙探測器設置檢討資料（Archicad）

## 對照

Revit 的探測器族群 → Archicad 圖庫物件（Object），以元件名稱關鍵字辨識（預設「偵煙」、「探測器」、detector）；出風口同樣以關鍵字辨識。Revit Room → Zone。

## 方法

1. 讀取該層 Zone 多邊形與物件的放置點（origin）。
2. 探測器放置點落在 Zone 多邊形內（扣除挖空）即屬於該 Zone；不在任何 Zone 內的另外列出。
3. **探測面積**：應設數量 = ceil(Zone 面積 ÷ 每個探測器的探測面積)。探測面積依探測器種類與天花板高度由法規決定，**一律由使用者提供**，工具不預設。
4. **距邊界**：探測器到 Zone 邊界的最短距離小於設定值（預設 0.6 m）就標出。Zone 邊界代表牆面，不含梁。
5. **距出風口**：到最近出風口的水平距離小於設定值（預設 1.5 m）就標出。
6. 預設值只是常見的檢討值，使用前請以現行法規確認。

## 不檢查

- 梁下距離、區格劃分（需要梁與天花板幾何）。
- 天花板安裝高度。
- 任何「合格／不合格」結論；輸出狀態一律為待核驗。
