---
type: Knowledge Entry
title: "高牆索引（Archicad）"
status: draft
generated: { by: codex, at: "2026-12-29T15:25:29Z" }
sources:
  - id: bim-tall-partition
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/tall-partition-index-workflow.md
    title: "BIM_MCP_study 高牆索引工作流（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: tall-partition-index-archicad
description: "找出一層樓高於門檻（預設 6 m）的牆，可依 Element ID 或屬性關鍵字篩選，把管道間、樓梯間等 Zone 從受影響房間清單拿掉，列出牆與相鄰 Zone，供結構回饋索引圖使用。使用者要找高牆、高隔間時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [partition-takeoff-archicad.md, element-highlight-by-value.md]
  tags: [高牆, 隔間, tall partition, 結構回饋]
---

# 高牆索引（Archicad）

## 方法

1. 讀取該層的牆，高度取牆本身的高度設定（連結到上層樓的牆回傳計算後的高度）。
2. 留下高度 ≥ 門檻的牆。門檻預設 6 m，依結構回饋需求調整。
3. 篩選：給了關鍵字時，只留 Element ID（或指定屬性值）符合的牆，例如 `TYPE`。屬性讀不到的牆無法判斷，另列在 `property_unreadable`，不算排除。
4. 排除房間：相鄰 Zone 名稱或號碼符合排除關鍵字（例如管道間、樓梯間、電梯間）時，牆仍列出，只把命中的 Zone 從受影響房間清單拿掉，並寫明拿掉了哪些（每道牆的 `excluded_zones`、整體的 `removed_zones`）。相鄰 Zone 全部命中的牆另列在 `walls_only_excluded_zones`。
5. 輸出每道牆的 GUID、ID、高度、長度與相鄰 Zone，以及受影響的 Zone 清單。

門檻預設 6 m，含剛好等於 6 m 的牆（本專案主人的決定）。

## 標示

Revit 版以藍色房間與紅色牆線標示。Archicad 用 `highlight_elements_by_value` 暫時高亮這些 GUID；高亮不改模型，關掉即恢復。

## 注意

- 牆類型篩選依 Element ID 或屬性，不依 Revit 的類型名稱。
- 不改模型、不建立索引圖面。

## 上游方法對照

下表照上游 BIM_MCP_study `tall-partition-index-workflow.md` 的原文（2026-12-29 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。上游的範圍取自一個實作專案；它註明使用者指定其他樓層或排除條件時以當次需求為準。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| 交付成果：受高牆影響的房間以藍色標示、高於 6 m 的 TYPE 輕隔間牆以紅色標示；所有標示只落在複製後的交付視圖上，原始索引圖保持乾淨 | `unsupported` | 本專案不建立索引圖面，只輸出清單，並可暫時高亮，見上方「標示」。 |
| 適用範圍：牆類型條件是類型名稱包含 `TYPE` | `discover` | Archicad 沒有牆類型。用哪個屬性與關鍵字先和使用者確認；`find_tall_walls` 預設比對 Element ID，可改為指定的屬性。 |
| 適用範圍：高度門檻是高於 `6000` mm | `approximate` | 預設門檻 6 m。工具留下高度 ≥ 門檻的牆，含剛好等於門檻的牆；上游寫「高於」。 |
| 適用範圍：排除房間名稱 `管道間`、`樓梯間`、`電梯間` | `approximate` | 以 `exclude_zone_keywords` 傳入，比對相鄰 Zone 的名稱與號碼。上游排除的是房間；本專案只把命中的房間從清單拿掉，牆仍列出，全部命中的牆另列，避免另一側房間失去這道牆或牆無聲消失（主人的決定）。工具沒有預設排除字詞。 |
| 適用範圍：排除牆類型名稱 `Type-F 岩棉庫板`、`Type-F 岩棉庫板(柱封版)` | `unsupported` | 工具的牆關鍵字只有「納入」，沒有牆的排除關鍵字。要排除的牆只能在結果裡人工剔除。 |
| 1. 分析房間與牆（上游工具 `analyze_tall_partition_rooms`）：房間只要含有符合條件的高牆就列入；同一面高牆被兩個房間共同持有時，兩邊房間都列入；不可因牆位於兩房之間就漏掉其中一間 | `direct` | 每道牆列出所有相鄰的 Zone，受影響的 Zone 清單包含兩側。 |
| 1. 判定原則：房間高度可用自房間底部向上打射線到樓板底的方式判斷 | `unsupported` | 工具不量房間高度，只讀牆本身的高度。 |
| 2. 輸出 CSV：欄位用繁體中文並保留元素編號。房間 CSV 至少含樓層、房間名稱、房間編號、房間元素編號、關聯牆的元素編號、房間射線高度或判定高度；牆 CSV 至少含樓層、牆元素編號、牆類型名稱、牆高度（mm）、兩側房間、關聯房間的元素編號 | `approximate` | 工具回每道牆的 GUID、ID、高度、長度與相鄰 Zone 的標籤，以及受影響 Zone 的標籤清單；不輸出 CSV。Zone 只有號碼與名稱，沒有 GUID 與房間高度。 |
| 3. 複製視圖：以含詳圖的方式複製來源索引圖，不用從屬視圖，不把生成的填滿畫到原始來源視圖，新視圖名稱要明確 | `unsupported` | 本專案沒有複製視圖的工具。 |
| 4. 以藍色填滿房間：只在複製後的交付視圖上，以房間邊界建立填滿範圍（顏色 R 0、G 92、B 255，透明度 65），並加標記方便重跑時清理 | `unsupported` | 本專案不建立填充。 |
| 5. 以紅色標示牆：最終交付圖優先使用位於最上層的紅色詳圖線，不修改模型牆本體 | `approximate` | 用 `highlight_elements_by_value` 暫時高亮這些牆；高亮不是圖面上的線，關掉就消失。 |
| QA 檢核表：原始索引圖不殘留藍色填滿；交付視圖有預期數量的藍色房間；紅線顯示在藍色填滿上方；CSV 的房間數量與藍色區域數量對得上；CSV 的牆 ID 與紅線對得上；排除牆型不出現在最終成果；排除房間不被誤納入 | `unsupported` | 前五項檢核的是交付圖面，本專案不產出。排除牆型做不到，見上方。排除房間可從結果清單核對。 |
| 與既有功能的邊界：要數量、牆面積時用輕隔間算量；要結構檢討的高牆索引時用本流程；只要依參數上色時用元素上色 | `direct` | 數量見 [partition-takeoff-archicad.md](partition-takeoff-archicad.md)，上色見 [element-highlight-by-value.md](element-highlight-by-value.md)。 |
