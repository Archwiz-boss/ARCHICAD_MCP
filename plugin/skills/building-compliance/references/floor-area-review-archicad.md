---
type: Knowledge Entry
title: "容積與樓地板面積檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-fable-5-2, at: "2026-12-29T00:00:00Z" }
sources:
  - id: bim-floor-area-review
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/floor-area-review.md
    title: "BIM_MCP_study 容積檢討流程"
  - id: bim-room-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/room-boundary.md
    title: "BIM_MCP_study 房間邊界計算"
  - id: bim-floor-area-from-filtered-schedules
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/floor-area-from-filtered-schedules.md
    title: "BIM_MCP_study 以篩選明細表為樓地板面積來源"
  - id: bim-building-code-tw
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/references/building-code-tw.md
    title: "BIM_MCP_study 台灣建築法規摘要（參考檔）"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: floor-area-review-archicad
description: "把 Archicad 的 Zone 面積整理成容積與樓地板面積檢討用的分類彙總：面積來源、邊界定義、篩選與分類、對帳。使用者要做容積檢討或核對樓地板面積時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-22"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-code-lookup-tw.md, permit-area-decomposition-archicad.md, floor-level-ordering.md, archicad-terminology-map.md]
  tags: [容積, 樓地板面積, 容積率, FAR, Zone]
---

# 容積與樓地板面積檢討資料（Archicad）

> **待核驗**：本方法只整理模型資料與檢討步驟，不判定合規。條文的數值與適用條件，以現行條文和主管機關的認定為準。查條文的入口見[建築法規查證入口](building-code-lookup-tw.md)。

## 先確定三件事

1. **面積來源只選一種。** Zone 面積、面積計算圖的分塊合計、互動明細表的合計，口徑都不同，不可混加。送審以計算圖與計算式為準，Zone 面積只適合前期估算與對帳。
2. **邊界算到哪裡。** Zone 可以抓牆內緣、牆心或參考線。外牆與分戶牆要算到哪裡，依審查口徑決定。用 `check_zone_area_definitions` 找出兩種面積不一致的 Zone。
3. **哪些面積計入。** 計入、免計、折減都是法規判斷。上游的做法是依 Zone 名稱或用途分成三類：主要空間計入 100%、陽台 50%、附屬空間 0%，見下方「上游記錄的檢討值」，須核驗。使用者另有分類表時用使用者的。報告要寫明用的是哪一張表、有沒有核驗過。

## 步驟

1. 用 `get_stories` 取得樓層，再逐層用 `get_zone_takeoff` 取得 Zone 面積。它提醒 Zone 重疊時，先處理重疊再加總，否則面積會重複計算。
2. 依分類表（上游的三類，或使用者提供的表）標示每個 Zone。沒有對到分類的列為「未分類」，不可默默歸類。
3. 逐層彙總：各類面積、各類的計入比例、未分類面積、Zone 數。
4. 照上游的算式計算：總樓地板面積 = Σ（計入容積的房間面積）；容積率 = 總樓地板面積 ÷ 基地面積 × 100%。基地面積由使用者提供，不從模型推測。
5. 與容積率上限比對。上限依基地的使用分區與地方規定而定，由使用者提供；上游記錄的常見標準見下方，須核驗。只列容積率、對照的上限與差額，不寫符合或超過。
6. 與計算圖或面積表對帳，逐層列出差額。差額要能說明原因。

本 repo 沒有容積專用工具。`get_zone_takeoff` 只回傳 Zone 面積，分類、乘上計入比例與加總由 AI 依上述步驟計算，並附上過程。

## 上游記錄的檢討值（須核驗）

以下數值照抄上游 BIM_MCP_study 的原文（2026-12-29 讀取，上游提交 `031580c`）。它們是上游記錄的檢討值，不是 AI 憑記憶寫的，也沒有對照現行條文。使用前由使用者核驗，並依[建築法規查證入口](building-code-lookup-tw.md)的記錄格式留下條號與查詢日期。

### 上游 Domain 的分類表

出處：上游 `floor-area-review.md`「步驟 3：分類房間」，原文「根據房間名稱或用途分類」。

| 類型 | 計入容積 | 範例 |
|---|:---:|---|
| 主要空間 | 100% | 住宅、辦公、商業 |
| 陽台 | 50% | 露台、陽台 |
| 附屬空間 | 0% | 機房、樓梯間、電梯間 |

出處：同檔「步驟 5：法規比對」，原文「常見標準」。

- 住宅區：容積率 ≤ 300%
- 商業區：容積率 ≤ 600%
- 工業區：容積率 ≤ 200%

出處：同檔「注意事項」，照錄。

1. 陽台面積：依法規可能只計入 50%，需確認當地規定
2. 地下室：通常不計入容積，但需檢查法規
3. 機械層：高度超過一定標準可能需計入
4. 樓梯間：各層重複計算或只算一次，依法規而定

上游的標示：分類表與常見標準都沒有寫條號。該檔頁首的法規依據欄是空的，註記「TODO: 月小聚補法規條號或外部依據」。注意事項第 1 點寫「需確認當地規定」。

### 上游參考檔的另一組數值

上游在步驟 5 寫「參考 `domain/references/building-code-tw.md` 中的容積率規定」。該參考檔的表如下。

出處：上游 `references/building-code-tw.md`「1.1 使用分區容積率上限」。

| 使用分區 | 容積率上限 | 備註 |
|---|:---:|---|
| 第一種住宅區 | 60% | 低密度 |
| 第二種住宅區 | 120% | 中低密度 |
| 第三種住宅區 | 225% | 中密度 |
| 第三之一種住宅區 | 300% | 中高密度 |
| 第四種住宅區 | 300% | 高密度 |
| 商業區 | 560~630% | 依地區而異 |
| 工業區 | 210% | 一般工業 |

出處：同檔「1.2 面積計算規則」。

| 項目 | 計入容積 | 說明 |
|---|:---:|---|
| 一般室內空間 | 100% | 客廳、臥室、辦公室 |
| 陽台 | 50% | 有條件計入 |
| 露台 | 0% | 不計入 |
| 機房 | 0% | 電梯機房、空調機房 |
| 樓梯間 | 特殊 | 依法規計算 |
| 地下室 | 0% | 一般不計入 |
| 屋頂突出物 | 特殊 | 超過標準需計入 |

上游的標示：參考檔頁首寫「本文件僅供參考，實際法規以政府公告為準」，表內沒有寫條號。

### 兩組數值不一致的地方

- 容積率上限：Domain 寫住宅區 300%、商業區 600%、工業區 200%；參考檔把住宅區分成五種（60% 到 300%），商業區寫 560~630%，工業區寫 210%。
- 露台：Domain 把露台放在「陽台 50%」的範例裡；參考檔寫露台 0%。
- 樓梯間：Domain 放在「附屬空間 0%」；參考檔寫「特殊，依法規計算」。

上游沒有說以哪一組為準。這裡兩組都列，不替它選；用哪一組由使用者決定，並寫在報告裡。

## 從明細表取數的規則

- 使用者已經篩選好的明細表，就是使用者認定的範圍。先讀它的篩選條件，不要重新掃描全部元件加總。
- 同一個元件被兩張表列到，只算一次。
- 樓層名稱先依[樓層排序通則](floor-level-ordering.md)解析。`B-1F` 可能是 B 棟一層，不可直接去掉橫線當成地下一層。
- 對不到樓層或取不到面積的項目要列出來，不可漏算。
- 車道等另外計算的範圍，獨立成一組，不併入同一層的樓地板。

## 捨入

面積先逐項四捨五入再加總，規則見[名詞與資料對照](archicad-terminology-map.md)的面積捨入一節。

和 Archicad 明細表的合計核對時，先看明細表的設定。Archicad 28 預設用顯示值加總（先捨入再加），也可以改用精確值加總，合計可能因此不同（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-26.htm)）。這只用來說明差額，不改上面的捨入規則。

## 來源

改寫自 BIM_MCP_study 的同主題文件，Revit API 與 Revit 工具的部分已改成 Archicad 做法。分類表與數值照上游原文放回，沒有核對條文。原文連結在頁首的 `sources`。
