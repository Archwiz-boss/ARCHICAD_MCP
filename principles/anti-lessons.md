---
type: Principle
title: "Anti-Lessons（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-anti-lessons
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/anti-lessons.md
    title: "BIM_MCP_study Anti-Lessons"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
name: anti-lessons
description: "負面教材：Archicad 工作流中「看起來對、其實不能用」的資料與結果長什麼樣、怎麼識破。append-only，去識別化。看到可疑的綠燈或漂亮的數字時讀。"
---

# Anti-Lessons（Archicad）

鏡像 [lessons](lessons.md)：那邊記正確規則，這裡記錯誤本身的長相。Append-only，所有條目去識別化。格式比照上游[^bim-anti-lessons]。

## [AN-001] 「五個批次全部成功、耗時 1.1 秒」

**長相**：寫入工具回報每批都成功、速度很快。**真相**：目標樓層鎖定，一筆都沒寫進去[^bim-adapter-boundary]。**識破**：快得不合理就懷疑；看逐筆結果；read-back。

## [AN-002] 兩個不同的面積被顯示成同一個數字

**長相**：分組後某一組數量特別多。**真相**：格式化字串只保留兩位小數，不同數值被併成同一組。**識破**：分組或比較前改用 SI 單位讀值。

## [AN-003] 覆蓋率 94.6% 的牆內外判定

**長相**：絕大多數牆都有判定。**真相**：剩下 5.4% 是「沒有 Zone 界定」，不是外牆。把它們算進外牆，外牆清單就會多出一批假外牆。**識破**：三類分開報；看「無判定」的牆位在哪裡（通常是沒放 Zone 的區域）。

## [AN-004] 「MCP 連得上」

**長相**：列得出專案、讀得到元素，看起來整條路都通了。**真相**：只證明連線可用，不證明任何工作流跑對過。**識破**：驗證等級只看逐支工具的實機驗收紀錄。

## [AN-005] 選取為空時回傳全案

**長相**：使用者說「查我選的牆」，結果列出整個專案的牆。**真相**：工具在選取為空時默默擴大範圍。**識破**：選取範圍的查詢必須回報 scope；空選取應回傳 0 並說明。
