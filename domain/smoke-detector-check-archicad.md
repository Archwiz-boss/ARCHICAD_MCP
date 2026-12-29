---
type: Knowledge Entry
title: "偵煙探測器設置檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-fable-5-2, at: "2026-12-29T00:00:00Z" }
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
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-29"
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
3. **探測面積**：應設數量 = ceil(Zone 面積 ÷ 每個探測器的探測面積)。探測面積依探測器種類與天花板高度由法規決定。上游記錄的值見下方「上游記錄的檢討值」，須核驗。工具不預設這個值，執行時由使用者確認後給。
4. **距邊界**：探測器到 Zone 邊界的最短距離小於設定值（預設 0.6 m）就標出。Zone 邊界代表牆面，不含梁。
5. **距出風口**：到最近出風口的水平距離小於設定值（預設 1.5 m）就標出。
6. 0.6 m 與 1.5 m 這兩個預設值來自上游的條件 2（距牆壁或樑 ≥ 600 mm）與條件 1（距出風口 ≥ 1.5 m），同樣須核驗，使用前請以現行法規確認。

## 上游記錄的檢討值（須核驗）

以下數值照抄上游 BIM_MCP_study 的原文（2026-12-29 讀取，上游提交 `031580c`）。它們是上游記錄的檢討值，不是 AI 憑記憶寫的，也沒有對照現行條文。使用前由使用者核驗。

出處：上游 `smoke-detector-check.md`「條件 5：探測器負責面積 ≤ 有效探測範圍」。

| 天花板高度 | 每個探測器最大面積 |
|---|---|
| < 4 m | 150 ㎡ |
| ≥ 4 m | 75 ㎡ |

上游的量測方式：空間總面積 ÷ 探測器數量（同一空間／防火區劃內），平均負責面積超過上表就標示。

上游列的法規依據（同檔「法規依據」，照錄，沒有核對）：

- 消防法施行細則 附表五：探測器設置規定
- 建築技術規則 §127（天花板高度限制）

上游的標示：這份上游文件沒有標「待查證」，表內也沒有寫條號的項、款。

### 工具目前怎麼算，和上游差在哪裡

- 算式等價：上游比「面積 ÷ 探測器數量」有沒有超過最大面積，工具算「ceil(面積 ÷ 探測面積)」再和現有數量比。Zone 內有探測器時，兩種算法的結果相同。
- 上游依每個房間的天花板高度選 150 ㎡ 或 75 ㎡。`check_detectors_by_zone` 不讀天花板高度，一次執行只收一個 `coverage_area_m2`，套用到該層所有 Zone。同一層有 4 m 以上與未滿 4 m 兩種天花板高度時，由使用者分辨哪些 Zone 用哪個值，分次執行。Zone 高度不是量到的天花板高度，不能直接拿來判斷。

## 不檢查

- 梁下距離、區格劃分（需要梁與天花板幾何）。
- 天花板安裝高度。
- 任何「合格／不合格」結論；輸出狀態一律為待核驗。
