---
type: Knowledge Entry
title: "避難步行距離檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-egress
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/walking-egress-review.md
    title: "BIM_MCP_study 避難步行距離檢討（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: walking-distance-archicad
description: "以網格最短路徑估算一層樓每個 Zone 內最遠點經門走到最近出口（樓梯間、通往樓梯間或戶外的門）的步行距離，列出最遠點與超過上限的量；輸出一律待核驗。使用者要檢討避難步行距離時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [exterior-openings-review-archicad.md, zone-takeoff-archicad.md]
  tags: [避難, 步行距離, egress, 逃生, pending]
---

# 避難步行距離檢討資料（Archicad）

## 對照

Revit 版以 Revit 路徑分析計算房間最不利點到樓梯的路徑，並畫在圖上。Archicad 沒有直接的路徑工具，這個版本用網格近似：

## 方法

1. **可走範圍**：Zone 多邊形內的網格（扣除挖空）。Zone 之間隔著牆，只能經由門連通。
2. **門**：門中心 = 所屬牆參考線起點 + 方向 × 沿牆位置；在門的寬度內、垂直於牆的方向上，把跨過牆厚的格子設為可走。
3. **出口**：名稱符合樓梯關鍵字的 Zone（預設樓梯、梯間、安全梯）全部格子；通往樓梯 Zone 的門；只有一側有 Zone 的門（視為戶外門）；元件名稱符合出口關鍵字的門。
4. **距離**：從所有出口同時向外做最短路徑（8 方向移動，斜向不得切過牆角）。每個 Zone 取格子中最大的距離即最不利點。
5. 給了上限就列出超過的量；沒有路徑的 Zone 標示出來，通常是門或 Zone 邊界有問題。

## 精度

- 格子預設 0.25 m，每次轉彎約有一格誤差；8 方向移動在斜向路徑上會比真實直線略長。
- 不考慮家具、走廊有效寬度、法規特定的量測規則（例如從居室最遠點量到樓梯口的哪一點）。
- 上限與適用條件依建築技術規則與使用類別而定，由使用者提供；輸出狀態一律為待核驗。

## 不做

- 不在模型中繪製路徑或建立明細表（Revit 版的視覺化與排版）；最遠點座標可用來人工標示。
