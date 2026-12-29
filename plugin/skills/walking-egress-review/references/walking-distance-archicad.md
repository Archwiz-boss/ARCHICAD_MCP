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
  version: "1.5"
  created: "2026-12-21"
  updated: "2026-12-22"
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
2. **門**：門中心 = 所屬牆參考線起點 + 方向 × 沿牆位置；在門的寬度內、垂直於牆的方向上，把跨過牆厚的格子設為可走。兩個 Zone 的邊界若貼在一起，跨過牆參考線的移動仍然只能從門通過。牆端停在另一道牆的牆面時，阻擋範圍延伸過那道牆的厚度。
3. **出口**：名稱符合樓梯關鍵字的 Zone（預設樓梯、梯間、安全梯）全部格子；通往樓梯 Zone 的門；只有一側有 Zone 的門（視為戶外門）；元件名稱符合出口關鍵字的門。
   路徑的終點是門所在的那條線。門前的格子不算已到出口，否則距離會少算。
   門以外的通道（空門洞、缺口、矮牆旁）由使用者用 `passages` 給牆上的位置與寬度；通往室外的另外標 `exit`。這是使用者的假設，工具不檢查模型在那裡有沒有開口，報告要寫明。通道只打通所在的那道牆，不會打通旁邊的隔間。每個門或通道只連接它兩側的 Zone，包含 Archicad 關聯的 Zone，以及門寬範圍內緊貼牆面的 Zone；路徑不能從一個門走到牆外，再沿外牆走進隔壁的門；前後兩層牆上相對的門例外。Zone 互相重疊時視為同一個空間，並列出重疊的 Zone；重疊會讓面積重複計算，請先確認是否為刻意。用開口工具做的開口只計數、不自動當成通道：讀開口尺寸的指令要 Archicad 29，舊版無法判斷它是不是走得過去。
4. **距離**：從所有出口同時向外做最短路徑（8 方向移動，斜向不得切過牆角）。每個 Zone 取格子中最大的距離即最不利點。
5. 給了上限就列出超過的量；沒有路徑的 Zone 標示出來。沒有任何門碰到的 Zone 另外說明：管道間是正常的，大空間則多半漏了通道，要補 `passages` 再算。店面的落地門常用「窗」建模，所以會列出這些 Zone 窗台高為 0 的窗；是不是出入口由建築師判斷，不自動當成出口。

## 精度

- 格子預設 0.25 m；8 方向移動在斜向路徑上會比真實直線略長。
- 結果另加一格對角線（`grid_allowance_m`），抵銷格子中心的捨入。整體取向是寧可多算，不可少算。
- 弧牆與多邊形牆不會阻擋路徑；Zone 沒有貼在一起時不受影響。
- 不考慮家具、走廊有效寬度、法規特定的量測規則（例如從居室最遠點量到樓梯口的哪一點）。
- 上限與適用條件依建築技術規則與使用類別而定，由使用者提供；輸出狀態一律為待核驗。

## 不做

- 不在模型中繪製路徑或建立明細表（Revit 版的視覺化與排版）；最遠點座標可用來人工標示。
