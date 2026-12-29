---
type: Knowledge Entry
title: "建築法規查證入口（台灣）"
status: draft
generated: { by: codex, at: "2026-12-29T15:25:29Z" }
sources:
  - id: bim-building-code-tw
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/references/building-code-tw.md
    title: "BIM_MCP_study 台灣建築法規重點整理"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
  - id: hjplus
    resource: https://github.com/h30190/HJPLUS_Taiwan_Architect_KB
    title: "HJPLUS 台灣建築師知識庫"
name: building-code-lookup-tw
description: "台灣建築法規檢討時，先查哪一條、去哪裡查、怎麼記錄。任何法規檢討開始前，或要引用條文數值前讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [floor-area-review-archicad.md, stair-review-archicad.md, walking-distance-archicad.md]
  tags: [建築法規, 建築技術規則, 查證, 容積, 防火, 避難]
---

# 建築法規查證入口（台灣）

## 用法

AI 不可憑記憶引用法規數值。

各主題的 Domain 裡列有門檻數值與對照表。這些數值照抄上游 BIM_MCP_study 的 Domain 與它的參考檔（`references/building-code-tw.md`），是「上游記錄的檢討值」，不是 AI 憑記憶寫的，也沒有對照現行條文，一律須核驗。上游自己標「待查證」的地方、兩組數值互相衝突的地方，都照樣保留，不替上游選。

要引用數值時，先從下表找到條號，讀現行條文核對，並記下查詢日期。條文會修正，多數條文有但書與適用條件，上游記錄的值不能取代查條文。還沒核對條文就引用時，寫明「上游記錄的檢討值，待核驗」與出處。

本文件只列條號，數值寫在各主題的 Domain。上游參考檔裡不屬於這些主題的表（材質防火等級、無障礙坡道與電梯）沒有收進來。

## 主題與條號

建築設計施工編各列的條號主題於 2026-12-22 依全國法規資料庫核對過，適用條件仍須核驗。偵煙探測器一列引用上游 `smoke-detector-check.md`（提交 `031580c`）列的法源，須核驗條號、篇章及適用性。

| 主題 | 先查 | 本 repo 的方法 |
|---|---|---|
| 天花板淨高 | 第 32 條 | [Zone 高度批次調整](zone-height-batch-archicad.md) |
| 樓梯寬度、級高、級深、平台、淨高、扶手 | 第 33 至 36 條 | [樓梯檢討資料](stair-review-archicad.md) |
| 居室採光 | 第 41 條 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 居室通風 | 第 43 條 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 外牆開口與境界線 | 第 45 條 | [外牆開口距離檢討資料](exterior-wall-opening-distance-archicad.md) |
| 停車空間設置與尺寸 | 第 59、60 條 | [停車位數量與尺寸檢討](parking-space-check-archicad.md) |
| 主要構造防火時效 | 第 70 條 | [防火時效檢討資料](fire-rating-review-archicad.md) |
| 防火區劃 | 第 79 條起，11 層以上另查第 83 條 | [防火時效檢討資料](fire-rating-review-archicad.md) |
| 走廊寬度 | 第 92 條 | [走廊淨寬檢討資料](corridor-width-review-archicad.md) |
| 步行距離、直通樓梯 | 第 93 條 | [避難步行距離檢討資料](walking-distance-archicad.md) |
| 排煙設備構造 | 第 101 條 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 防火間隔 | 第 110 條 | [外牆開口距離檢討資料](exterior-wall-opening-distance-archicad.md) |
| 容積率、容積總樓地板面積 | 第 161、162 條 | [容積與樓地板面積檢討資料](floor-area-review-archicad.md) |
| 無障礙設施 | 第 167 條起，另查建築物無障礙設施設計規範 | [樓梯檢討資料](stair-review-archicad.md) |
| 偵煙探測器設置 | 上游列「消防法施行細則 附表五」與「建築技術規則 §127（天花板高度限制）」，須核驗 | [偵煙探測器檢討資料](smoke-detector-check-archicad.md) |

都市計畫、土地使用分區管制與地方自治條例可能更嚴格，要另外查。

## 去哪裡查

1. **條文正本**：[全國法規資料庫，建築設計施工編](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115)。
2. **實務整理**：[HJPLUS 台灣建築師知識庫](https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/)，由台灣建築從業人員共同維護。常用分類：
    - [建築法規](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB/tree/main/raw/建築法規)
    - [建築執照](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB/tree/main/raw/建築執照)
    - [建築顧問方法論](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB/tree/main/raw/建築顧問方法論)：法源位階、時效查證、什麼時候要函詢
3. **解釋函與地方規定**：主管機關網站。

HJPLUS 的內容採 CC BY-SA 4.0，也聲明不保證正確。引用時註明出處，最後仍回到條文正本核對。

## 記錄格式

每一個引用的數值都要留下：條號（含項、款）、條文文字、查詢日期、適用理由、判斷的人。缺一項就標成「待核驗」。

## 來源

改寫自 BIM_MCP_study 的同主題文件。條號對照是本專案整理的；上游參考檔的數值表放在各主題的 Domain，沒有核對條文。原文連結在頁首的 `sources`。
