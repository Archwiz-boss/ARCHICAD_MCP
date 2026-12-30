---
type: Knowledge Entry
title: "建築法規查證入口（台灣）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T13:35:00+08:00" }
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
  - id: law-fire-equipment
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0120029
    title: "全國法規資料庫：各類場所消防安全設備設置標準"
  - id: law-btr-equipment
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070117
    title: "全國法規資料庫：建築技術規則建築設備編"
name: building-code-lookup-tw
description: "台灣建築法規檢討時，先查哪一條、去哪裡查、怎麼記錄。任何法規檢討開始前，或要引用條文數值前讀這份。"
metadata:
  version: "1.4"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [floor-area-review-archicad.md, stair-review-archicad.md, walking-distance-archicad.md]
  tags: [建築法規, 建築技術規則, 查證, 容積, 防火, 避難]
---

# 建築法規查證入口（台灣）

## 用法

AI 不可憑記憶引用法規數值。

容積、防火時效、樓梯、走廊、房高、偵煙、外部開口（採光與排煙）、停車位、面積計算式、求積分割十份 Domain 和[名詞對照](archicad-terminology-map.md)第 4 節用現行條文（AI 於 2026-12-31 從官方網站抄錄，適用與否由建築師核對），上游 BIM_MCP_study 的數值照錄在各檔檔尾的「上游方法對照」。[外牆開口距離檢討資料](exterior-wall-opening-distance-archicad.md)另有對照第 45、110 條的「現行條文要點」。其他主題的 Domain 裡列的門檻數值仍是「上游記錄的檢討值」，照抄上游的 Domain 與參考檔（`references/building-code-tw.md`），沒有對照現行條文，一律須核驗。上游自己標「待查證」的地方、兩組數值互相衝突的地方，都照樣保留，不替上游選。

要引用數值時，先從下表找到條號，讀現行條文核對，並記下查詢日期。條文會修正，多數條文有但書與適用條件，Domain 裡抄錄的值不能取代查條文。還沒核對條文就引用上游的值時，寫明「上游記錄的檢討值，待核驗」與出處。

本文件只列條號，數值寫在各主題的 Domain。上游參考檔裡不屬於這些主題的表（材質防火等級、無障礙坡道與電梯）沒有收進來。

## 主題與條號

下表各列的條號主題於 2026-12-31 對照官方網站的條文，適用條件仍須核驗。條號未另註明者是建築技術規則建築設計施工編。

| 主題 | 先查 | 本 repo 的方法 |
|---|---|---|
| 天花板淨高 | 第 32 條；樓梯淨高第 35 條；停車樓層淨高第 62 條 | [Zone 高度批次調整](zone-height-batch-archicad.md) |
| 樓梯寬度、級高、級深、平台、淨高、扶手 | 第 33 至 36 條；安全梯第 97 條；直通樓梯總寬度第 98 條 | [樓梯檢討資料](stair-review-archicad.md) |
| 居室採光 | 第 41、42 條 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 居室通風 | 第 43 條 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 外牆開口與境界線 | 第 45 條 | [外牆開口距離檢討資料](exterior-wall-opening-distance-archicad.md) |
| 停車空間設置與尺寸 | 第 59 至 62 條；無障礙車位數量第 167-6 條、尺寸查無障礙設施設計規範第八章 | [停車位數量與尺寸檢討](parking-space-check-archicad.md) |
| 主要構造防火時效 | 第 69 條（是否防火構造）、第 70 條 | [防火時效檢討資料](fire-rating-review-archicad.md) |
| 防火區劃 | 第 79 至 81 條，11 層以上另查第 83 條；分戶牆第 86 條 | [防火時效檢討資料](fire-rating-review-archicad.md) |
| 走廊寬度 | 第 92 條；醫院另查醫療機構設置標準；無障礙通路走廊另查無障礙設施設計規範 204 | [走廊淨寬檢討資料](corridor-width-review-archicad.md) |
| 步行距離、直通樓梯 | 第 93 條；避難層第 94 條；重複步行距離第 95 條第 2 項；安全梯第 96 條 | [避難步行距離檢討資料](walking-distance-archicad.md) |
| 排煙設備 | 第 100、101 條；各類場所消防安全設備設置標準第 28、188 條。兩套並列 | [外部開口檢討資料](exterior-openings-review-archicad.md) |
| 防火間隔 | 第 110 條 | [外牆開口距離檢討資料](exterior-wall-opening-distance-archicad.md) |
| 容積率、容積總樓地板面積 | 第 160 至 162 條（只規定怎麼算）。上限另查基地的都市計畫書、土地使用分區管制要點與地區法規 | [容積與樓地板面積檢討資料](floor-area-review-archicad.md) |
| 無障礙設施 | 第 167 條、第 167-2 條起，另查建築物無障礙設施設計規範 | [樓梯檢討資料](stair-review-archicad.md) |
| 偵煙探測器設置 | 各類場所消防安全設備設置標準第 19、114 至 119、122 條；建築技術規則建築設備編第 68、70 條。兩套並列 | [偵煙探測器檢討資料](smoke-detector-check-archicad.md) |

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

改寫自 BIM_MCP_study 的同主題文件。條號對照是本專案整理的；上游參考檔的數值表放在各主題 Domain 的「上游方法對照」或上游值段落。原文連結在頁首的 `sources`。

## 上游方法對照

上游的 `domain/references/building-code-tw.md`（版本 1.1，2026-12-31 讀取，上游提交 `031580c`）是一份數值摘要表，沒有操作步驟。下表列出它的各節放到本專案哪裡；上游沒有「查哪一條、怎麼記錄」的方法。這份對照只比對文件；條文核對結果寫在各主題的 Domain。

上游頁首的警告：本文件僅供參考，實際法規以政府公告為準。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 一、1.1 使用分區容積率上限 | `approximate` 正文改列各地區現行值，上游原表照錄在 `floor-area-review-archicad.md`「上游方法對照」 | 刻意改 | 出處：本檔「用法」，本檔只列條號。 |
| 一、1.2 面積計算規則（計入、陽台折減、露台、機房、地下室、屋頂突出物） | `approximate` 同上 | 刻意改 | 出處同上。上游同一份資料與它的 Domain 有衝突，兩者都照錄，和現行條文的差異寫在該檔。 |
| 二、2.1 防火構造標準、2.2 防火區劃 | `approximate` 正文改列現行條文，上游原表照錄在 `fire-rating-review-archicad.md`「上游方法對照」 | 刻意改 | 出處同上。 |
| 二、2.3 材質防火等級 | `unsupported` 沒有收進來 | 刻意改 | 出處：本檔「用法」（不屬於這些主題）。 |
| 三、3.1 走廊寬度 | `approximate` 正文改列現行條文，上游原表照錄在 `corridor-width-review-archicad.md`「上游方法對照」 | 刻意改 | 出處：本檔「用法」。 |
| 三、3.2 樓梯寬度 | `approximate` 正文改列現行條文，上游原表照錄在 `stair-review-archicad.md`「上游方法對照」 | 刻意改 | 出處同上。 |
| 三、3.3 逃生距離（含自動灑水加成） | `approximate` 放在 `walking-distance-archicad.md` | 刻意改 | 出處同上。 |
| 四、4.1 坡道、4.2 電梯 | `unsupported` 沒有收進來 | 刻意改 | 出處：本檔「用法」。無障礙另查「建築物無障礙設施設計規範」。 |
| 五、參考法規清單 | `approximate` 本檔改列建築技術規則各主題條號與查證來源 | 刻意改 | 出處：本檔「主題與條號」「去哪裡查」。 |
| 由 `fire-safety-check`、`building-compliance`、`smoke-exhaust` 三個 skill 引用 | `approximate` 各 skill 引用自己主題的 Domain | 刻意改 | 出處：本檔「用法」，數值寫在各主題。 |
| （上游沒有）條號對照、HJPLUS 查證來源、引用數值的記錄格式 | `direct` | 刻意改 | 出處：本檔「來源」（條號對照是本專案整理的）。 |
