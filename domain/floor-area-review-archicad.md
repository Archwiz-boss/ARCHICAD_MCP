---
type: Knowledge Entry
title: "容積與樓地板面積檢討資料（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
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
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: floor-area-review-archicad
description: "把 Archicad 的 Zone 面積整理成容積與樓地板面積檢討用的分類彙總：面積來源、邊界定義、篩選與分類、對帳。使用者要做容積檢討或核對樓地板面積時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-23"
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
3. **哪些面積計入。** 計入、免計、折減都是法規判斷，由使用者提供分類表。陽臺、梯廳、機電空間各有上限與條件，不可用一個固定比例代替。

## 步驟

1. 用 `get_stories` 取得樓層，再逐層用 `get_zone_takeoff` 取得 Zone 面積。它提醒 Zone 重疊時，先處理重疊再加總，否則面積會重複計算。
2. 依使用者的分類表標示每個 Zone。沒有對到分類的列為「未分類」，不可默默歸類。
3. 逐層彙總：各類面積、未分類面積、Zone 數。
4. 容積率 = 使用者確認計入的面積 ÷ 使用者提供的基地面積。基地面積不從模型推測。
5. 與計算圖或面積表對帳，逐層列出差額。差額要能說明原因。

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

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
