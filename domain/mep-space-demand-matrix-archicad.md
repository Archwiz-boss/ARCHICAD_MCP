---
type: Knowledge Entry
title: "機電空間需求矩陣（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-mep-space-demand-matrix
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/mep-space-demand-matrix.md
    title: "BIM_MCP_study MEP 空間需求矩陣"
name: mep-space-demand-matrix-archicad
description: "前期用 Zone 清單整理各空間的機電需求，再推算容量與機房空間，並記錄每個數字的來源與狀態。使用者在規劃或基本設計階段談機電需求時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-takeoff-archicad.md, mep-preference-tables-archicad.md, building-code-lookup-tw.md]
  tags: [機電, 空間需求, 機房面積, MEP, 前期規劃, 容量]
---

# 機電空間需求矩陣（Archicad）

> **待核驗**：本方法管理需求與假設，不取代機電技師的計算。法定通風量等數值要查建築技術規則建築設備編與用戶用電設備裝置規則的現行條文。

## 五個原則

1. **先算容量，再談配置。** 順序是需求、容量、空間、配置。
2. **需求不能直接相加。** 要經過同時使用率、餘裕、備援。不同性質的排氣不可合併。
3. **機房放不下，不可以偷偷把容量改小。** 可以改系統、位置、數量，或由業主決定降低標準，並留下紀錄。
4. **每個數字都有狀態**：`Confirmed`（已確認）、`Provisional`（暫定假設）、`Derived`（由其他案推估）、`RFI`（待回覆）。
5. **判斷要有決策者。** 填不出決策者，表示這件事還沒有人有資格決定。AI 填的只能標「教學假設」或「暫定」。

## Archicad 的對應

Revit 有 Room 與 Space 兩種元件，Archicad 只有 Zone。需求欄位可以用自訂屬性放在 Zone 上，或放在外部表格，以 Zone 編號對應。Archicad 不會自動計算實際送風量，實際值要另外彙總。

## 步驟

1. 用 `get_zone_takeoff` 取得編號、名稱、樓層、面積、高度。前期沒有天花板時，用體積推算的換氣次數會偏低，要寫明高度假設。
2. 替每個 Zone 標上一種以上的角色，並記錄依據（名稱推測、模型、文件、已確認）：

    | 角色 | 意思 | 例子 |
    |---|---|---|
    | `DEMAND` | 產生需求 | 辦公室、廚房 |
    | `SUPPLY` | 放設備 | 電氣室、空調機房、水箱 |
    | `DISTRIB` | 讓管線通過 | 管道間、天花內、管廊 |
    | `CONSTRAINT` | 限制配置 | 防火區劃、淨高受限、搬入路徑 |

    這是工作分類法，不是法規分類。
3. 逐 Zone 填需求：送風、外氣、排氣、冷量、電力、給水、排水，每格都有來源與狀態。
4. 彙總並轉成容量：分區彙總、同時使用率、餘裕、備援、設計容量。運轉、設計、備援、預留四個數字分開寫。
5. **決定系統型式**，再談機房大小。同一個容量，分離式和冰水主機需要的機房差很多。沒寫系統型式的機房面積結論不成立。
6. 和 `SUPPLY`、`DISTRIB` 的 Zone 比較。放不下就回報，列出選項與影響。
7. 建築改圖後，依變更的內容重算受影響的項目，並記錄版本與理由。

## 天花高度怎麼來

天花高度 = 樓層高度 − 結構深度 − 天花內需要的淨空。機電要提出的是「天花內需要多少淨空」，不是建議一個天花高度。

## 核對

- 總計要用另一種方法重算一次，不可以拿同一張表的數字驗算自己。
- 「0」與「還沒填」要分得出來。
- 系統流量要和端點需求加總比對，才抓得到漏接的端點。
- 比較方案時，先問用來判斷的量會不會隨假設改變。例如需不需要貫通的豎井，比風管塞不塞得下更可靠。

## 不適用

細部設計的管線走向與碰撞，見[碰撞檢查](clash-detection-archicad.md)。以製程設備為主的廠房，需求跟著設備走，不跟面積走，要另外建資料。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
