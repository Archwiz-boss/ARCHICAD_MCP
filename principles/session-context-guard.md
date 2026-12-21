---
type: Principle
title: "Session 防呆：狀態重新錨定（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-session-guard
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/session-context-guard.md
    title: "BIM_MCP_study Session Context Guard"
name: session-context-guard
description: "每次操作 Archicad 前要重新確認的狀態：port、專案、樓層、選取、屬性 GUID。多專案同開、跨輪對話、寫入前讀這份。"
---

# Session 防呆：狀態重新錨定（Archicad）

沿用上游的三級上下文機制[^bim-session-guard]，Archicad 的錨點如下。

## 錨點與重新查詢方式

| 狀態 | 為什麼會變 | 本輪重新確認 |
|---|---|---|
| port | 使用者關掉又開 Archicad、同時開多個專案，port 會改 | `list_archicad_instances` |
| 專案 | 同一個 port 換了專案 | `list_archicad_instances` 的專案名稱 |
| 樓層 | 樓層增刪後 index 會位移 | `get_stories`，用名稱解析而不是沿用舊 index |
| 選取 | 使用者在畫面上隨時改 | `find_elements(selection_only=true)` |
| 屬性 GUID | 跨專案不同；同名屬性可能有多個 | `list_properties` |
| 元素 GUID | 刪除後失效；跨專案不通用 | 重新查詢，不沿用上一輪 |

## 規則

1. **寫入前一律重新錨定**：確認 port 對應的專案名稱與使用者說的一致，再預覽。
2. **多個專案同時開著時，不猜**：請使用者指定。
3. **預覽與寫入之間模型可能被改**：寫入工具以預覽的 plan token 比對，不符就重新預覽。
4. **查詢失敗重試一次**，仍失敗就停止並回報，不用舊資料頂替。
5. 回報時說明資料是哪個專案、哪個樓層、什麼時候讀的。
