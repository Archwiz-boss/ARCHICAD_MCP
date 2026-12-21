---
type: Principle
title: "Lessons Learned（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-lessons
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/lessons.md
    title: "BIM_MCP_study Lessons Learned"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
name: lessons
description: "做對的規則：Archicad 工作流中已確認有效的做法，append-only。設計新工具或除錯前讀，實機驗證後補新條目。"
---

# Lessons Learned（Archicad）

Append-only，不修改既有條目。格式比照上游[^bim-lessons]。前三條來自上游 AC28 實測[^bim-adapter-boundary]；第四條起是本 repo 建置時的決定，尚待實機確認。

## [AL-001] 寫入要過兩道關卡

寫入前 `IsEditable` 過濾、寫入後逐筆 `executionResults` 加 read-back。兩道都要，任何一道單獨都會放過「假成功」。

## [AL-002] 批次關係優先於逐筆幾何

需要「誰圍著誰」時，先找能批次回傳關係的指令（`GetRelationsOfElements`），不要逐一呼叫重幾何指令。

## [AL-003] 同名屬性先證明是鏡像再互換

不同群組的同名屬性（例如兩個「區域號碼」）可能指向同一份資料，也可能不是。用讀取比對確認後才互換使用。

## [AL-004] 預覽要用原生 dryRun，不要自己模擬（待實機確認）

Tapir 3.0 的 dryRun 會做真實寫入的所有檢查並回傳每筆的舊值與新值。自己模擬只能檢查到我們想得到的條件。

## [AL-005] 預覽與寫入之間用 plan token 綁定（待實機確認）

寫入時重算計畫並比對雜湊，模型在預覽後被改動就拒絕。使用者確認的內容與實際寫入的內容必須是同一份。

## [AL-006] 錯誤逐格保留，不轉成空值（待實機確認）

表格輸出把讀不到的格子保留為 `{"error": ...}`。空值、錯誤、零是三種不同的狀態，統計時分開計數。
