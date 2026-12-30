---
type: Knowledge Entry
title: "圖冊盤點與圖號檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-sheet
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/sheet-viewport-management.md
    title: "BIM_MCP_study 圖紙與視埠管理（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetNavigatorItemTree）"
name: layout-book-archicad
description: "讀取 Archicad 圖冊（Layout Book）的子集、圖紙與母圖，找出重複圖號與沒有圖號的圖紙，並列出可放上圖紙的視圖清單。使用者要盤點圖紙、檢查圖號、找視圖時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [drawing-placement-archicad.md, archicad-terminology-map.md]
  tags: [layout, 圖冊, 圖紙, 圖號, sheet, navigator]
---

# 圖冊盤點與圖號檢查（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Sheet | 圖紙（Layout），位於圖冊（Layout Book） |
| Sheet Number | 圖冊上名稱旁的 ID（navigator 的 uiId） |
| Titleblock | 母圖（Master Layout） |
| 圖紙分組參數 | 子集（Subset） |
| View | 視圖對應表（View Map）中的視圖，或專案對應表（Project Map）中的視點 |

## 方法

1. 以 `GetNavigatorItemTree` 讀取圖冊，依導覽器順序展開。
2. 圖紙（LayoutItem）記錄 ID、名稱、所屬子集路徑；子集（SubSetItem）與母圖分開列出。
3. **重複圖號**：同一個 ID 出現在兩張以上圖紙。Archicad 的自動編號一般不會重複，重複多半來自自訂編號，交使用者確認，不自動改號。
4. **沒有圖號**：ID 為空的圖紙，通常是設成不納入編號的封面或目錄。列出即可，不視為錯誤。
5. 視圖清單：預設讀視圖對應表（出圖用的已存視圖），也可改讀專案對應表；可用關鍵字篩 ID、名稱或資料夾。
6. 子集與資料夾的路徑不含導覽器最上層以專案命名的節點，關鍵字也不比對它。視圖對應表的專案資料夾和使用者的資料夾類型相同，只有當它是最上層唯一的項目時才略過；旁邊另有項目時保留在路徑中，以免漏掉使用者的資料夾。

## 標示方式

圖紙與視圖一律以「ID 名稱」標示，例如 `A-101 一層平面圖`。放置工具也接受這個格式；只給 ID 或只給名稱時，若對到不只一個就要求使用者改用完整標示。

## 不做

- 不改圖號、不重新排序圖冊（Revit 版的「自動修正圖號衝突」、「語義化重新排序」不在這一批）。
- 不讀母圖上的圖框欄位。

## 上游方法對照

下表照上游 BIM_MCP_study `sheet-viewport-management.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。名詞對照見上方「對照」，不重複。把視圖放上圖紙另見 `drawing-placement-archicad.md`。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| `get_all_sheets`：列出全部圖紙的 ID、圖號、圖名 | `direct` | 無 | `get_layout_book`，另含子集路徑與母圖名稱。 |
| `get_titleblocks`：查可用圖框類型 | `approximate` | 軟體不同（Revit 的 Titleblock 族群；Archicad 是母圖） | 只列母圖名稱。 |
| `create_sheets`：批次建立圖紙；圖號不可重複，先查現有圖號 | `unsupported` | 還沒做 |  |
| `auto_renumber_sheets`：解決 `-N` 插入後綴、補跳號（區塊斷點門檻預設 50）、撞號即中止、依括號語意排序（目標編號差距 > 3 分開）、兩階段改名 | `unsupported` | 還沒做（上方「不做」：不在這一批） | 上游記錄的檢討值（須核驗）。上游另有例外：母號不存在且尾碼位數不長於後綴時，`-N` 不視為插入後綴（如 `A2-01`）；不同區間的同名圖紙不互換。 |
| `get_viewport_map`：查視埠、視圖與圖紙的對應 | `unsupported` | 還沒做 | `get_layout_book` 不列圖紙上的圖面。 |
| 編號規範建議 `[專業代碼]-[圖紙類別][流水號]`（4 碼保留前導零） | `unsupported` | 還沒做 | 不檢查格式。 |
| 流程 1：批次建立前檢查編號重複 | `unsupported` | 還沒做 |  |
| 流程 2：稽核圖紙清單，檢查 `-1` 後綴並修正 | `approximate` | 原因不明 | 只列完全相同的重複 ID 與沒有 ID 的圖紙；後綴不偵測，也不修正。 |
| Q1：圖號重複時 Revit 會讓建立失敗 | `approximate` | 軟體不同（Revit 圖號強制唯一；Archicad 自訂編號可能重複，未查證） | 本專案多做一步找出重複圖號，交使用者確認。 |
| Q2：查某視圖放在哪張圖紙 | `unsupported` | 還沒做 |  |
| Q3：用 Revit 內建重新編號或另開發工具 | `unsupported` | 還沒做 |  |
| `create_sheet_with_views`：新建圖紙並放視圖；可照範本圖紙抄圖框、參數、視埠位置；支援 `dryRun`；單一交易失敗整體回滾（上游註明維護者尚未在實機驗證） | `approximate` | 還沒做 | 本專案只能把視圖放到**既有**圖紙並排成格狀，先預覽再確認；不新建圖紙、不抄範本。 |
| 限制：一個視圖只能放在一張圖紙 | `approximate` | 軟體不同（Revit 視埠的限制） | 放置工具不擋重複放置；同一視圖再放一次會多一個圖面。 |
| `set_viewport_title_position`：讀取或移動單一視埠標題（沒有標題時回錯誤，不假裝成功） | `unsupported` | 還沒做 |  |
| `position_viewports_on_sheet`、`move_viewport_titles`：批次移動視埠與標題 | `unsupported` | 還沒做 |  |
| 待實作／改進：批次改號、複製圖紙、編號格式驗證、建議下一個可用編號、圖紙模板 | `unsupported` | 還沒做 | 上游自己也尚未實作。 |

`list_views` 一次最多回 200 個視圖，超過時 `truncated` 為 true，要用關鍵字縮小。
