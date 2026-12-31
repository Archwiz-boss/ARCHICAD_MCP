---
type: Knowledge Entry
title: "模型品質總檢（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-qa
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/qa-review/SKILL.md
    title: "BIM_MCP_study qa-review skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: model-qa-archicad
description: "模型品質總檢與出圖前檢查：預設快速出圖（圖號、視圖沒上圖紙、門窗編號、房間名稱與編號），一般與詳細再加面積、粉刷代碼、內外牆、碰撞；彙整成待處理清單。使用者要做模型 QA、出圖前檢查時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [model-consistency-archicad.md, wall-interior-exterior-candidates.md, layout-book-archicad.md, clash-detection-archicad.md, finish-code-governance-archicad.md]
  tags: [QA, 品質檢查, model review, 總檢]
---

# 模型品質總檢（Archicad）

## 詳細程度

使用者沒說就直接用**快速出圖**，不先問（本專案主人 2026-12-31 決定）。回報時用一行說明用了哪一種，可以改成一般或詳細。使用者說過要哪一種就照用。

| 程度 | 查什麼 | 回報 |
|---|---|---|
| 快速出圖（預設） | 會影響出圖的：圖號重複或空白、視圖沒上圖紙、門窗編號重複、房間名稱或編號缺漏 | 每項一行，只列有問題的；明細要才給 |
| 一般 | 快速出圖，加上 Zone 面積定義、粉刷代碼、內外牆候選 | 每項一行 |
| 詳細 | 全部，含元件概況與碰撞 | 各項明細 |

哪些問題要「先修好再出圖」、哪些「只提醒」由使用者決定：沒說過就全部只提醒，在回報最後問一次；使用者說過就照用，同一案不重問。

不論哪一種，都要用一行交代沒查哪些、有幾筆讀不到或無法判定。簡短不等於把沒查的說成通過。這些規則只影響唯讀檢查的回報方式；寫入模型的預覽與確認規則不變。

## 流程

1. 依上表的程度逐項檢查：

| 項目 | 程度 | 工具 | 方法 |
|---|---|---|---|
| 圖號重複與空白 | 快速出圖起 | `get_layout_book` | `layout-book-archicad.md` |
| 視圖沒上圖紙、房間名稱與編號缺漏 | 快速出圖起 | `check_issue_readiness` | 本檔「出圖前缺漏」 |
| 門窗編號重複 | 快速出圖起 | `check_duplicate_marks`（本案已定的判定方式；沒有就先用 `types` 並講明） | `model-consistency-archicad.md` |
| Zone 面積定義不一致 | 一般起 | `check_zone_area_definitions` | `model-consistency-archicad.md` |
| 粉刷代碼 | 一般起 | `check_finish_codes`（代碼屬性本案沒定過才問） | `finish-code-governance-archicad.md` |
| 牆內外候選 | 一般起 | `check_wall_orientation`（逐樓層） | `wall-interior-exterior-candidates.md` |
| 元件概況 | 詳細 | `get_model_summary` | 看各類元件、各樓層、各圖層的數量 |
| 碰撞 | 詳細 | `check_collisions` | `clash-detection-archicad.md` |

2. **彙整**：列發現數；讀不到、未判定的資料另列，不算通過。GUID 明細要看再給。

## 出圖前缺漏

`check_issue_readiness` 查兩件事：

- **房間**：所有樓層的 Zone，名稱或編號空白列為缺漏；讀不到的另列，不算通過。
- **視圖**：視圖對應表的視圖，和圖紙、母圖上每個圖面的來源視圖比對（圖面元件記錄的 `sourceNavigatorItemId` 與連結類型）。
  - 有些視圖本來就不出圖（工作用平面、3D 視圖、核對用清單等），請使用者自己排除，可用 `exclude_view_keywords` 比對「ID 名稱」與資料夾。
  - 連到外部檔案或別的專案的圖面列在 `external_drawings`，不算任何視圖已放。
  - 有圖面讀不到來源、或有圖紙讀不到時，沒配到的視圖列在 `not_determined`：不知道放了沒有，不可當成沒放。
  - 圖面有本專案視圖的來源，卻沒有一張配得到視圖對應表時，沒配到的視圖全部列 `not_determined`；只有部分圖面配不到時結論照舊，但 `warnings` 寫明張數，這些視圖可能其實已經放了。
  - 圖冊子集的內容讀不到時（依子項目數判斷，空子集不算），沒配到的視圖列 `not_determined`；視圖對應表資料夾讀不到時，裡面的視圖沒有查。兩者都在 `warnings` 寫明是哪一個。

圖面來源的欄位依 Tapir 原始碼判斷，沒有實機讀過。

## 原則

- 總檢只彙整，不修改模型；要修正時回到各項的寫入流程。
- 沒跑的項目要寫「未檢查」，不能省略。

## 上游方法對照

下表照上游 BIM_MCP_study `qa-review` Skill 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個檢查項目，以及本專案目前做到哪裡。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 1. 所有圖紙使用正確的編號格式（`[專業碼]-[類型][流水號]`） | `unsupported` | 還沒做 | 不檢查編號格式。 |
| 1. 沒有 `-1` 後綴的重複號碼 | `approximate` | 原因不明 | `get_layout_book` 只找完全相同的 ID。`A-101` 與 `A-101-1` 這類後綴不會被列出。 |
| 1. 圖紙名稱與內容一致 | `unsupported` | 還沒做 |  |
| 1. 所有視圖已放置到對應圖紙 | `approximate` | 刻意改（主人 2026-12-31 決定加這項） | `check_issue_readiness` 比對視圖對應表和圖面來源；只看有沒有放，不看放的圖紙對不對。 |
| 2. 所有詳圖圖頭參數已匹配 | `unsupported` | 還沒做 | Revit 詳圖圖頭在 Archicad 的對應做法未查證。 |
| 2. 沒有孤兒類型（零實例的類型） | `approximate` | 軟體不同（Revit 的類型 Type）；沒列入本流程的原因不明 | `get_library_part_usage` 可列出沒有被放置的圖庫元件（見 `library-part-inventory-archicad.md`），但上面的檢查表沒有路由到它。 |
| 2. 類型命名遵循 `{圖紙號碼}-{圖紙名稱}-{詳圖名稱}` | `unsupported` | 還沒做 |  |
| 3. 所有視圖已分配到圖紙或標記為工作視圖 | `approximate` | 軟體不同（Revit 可在視圖上標記；本工具沒有讀 Archicad 的對應標記） | 不出圖的視圖由使用者用關鍵字排除，不寫回模型。 |
| 3. 視圖樣版一致性套用 | `unsupported` | 軟體不同（Revit 的 View Template；本專案的 Skill 對照盤點記「View Template 無 1:1」） |  |
| 3. 沒有重複的視圖名稱 | `unsupported` | 還沒做 |  |
| 4. 防火時效參數已填入所有相關牆體 | `approximate` | 原因不明 | `fire-rating-review-archicad.md` 可以用高亮把沒填的牆分出來，本流程的檢查表沒有列入。 |
| 4. 房間名稱與編號完整 | `approximate` | 刻意改（主人 2026-12-31 決定加這項） | `check_issue_readiness` 列出名稱或編號空白的 Zone；不檢查內容是否合理，也查不到沒放 Zone 的房間。 |
| 4. 樓層指定正確 | `unsupported` | 還沒做 |  |
| 5. MCP 系統健康度：WebSocket 連線（port 8964）回應正常、已註冊工具都能正確回傳、Build 產物與原始碼版本一致 | `approximate` | 連線方式是軟體不同（Revit Add-in 的 WebSocket；本專案走 Archicad JSON API 與 Tapir）；後兩項原因不明 | 只有使用前的連線步驟（`list_archicad_instances`），沒有逐一試工具與比對版本。 |
| 6. 跨文件數字一致性：Skill／Domain／Tool 數量一致、`domain/*.md` 與總表雙向一致、網頁連結目標存在 | `unsupported` | 原因不明 | 上游由 repo 腳本自動檢查，屬於 repo 維護，不是模型檢查。 |
| 執行：依序查圖紙、詳圖元件、視圖、參數，產出合格／不合格摘要 | `approximate` | 原因不明 | 依三種詳細程度選項目；彙整發現數，GUID 要看才給，不給合格／不合格。讀不到的不算通過，沒跑的寫「未檢查」。 |
| Path Maintenance：改檔案路徑時確認交叉參照、觸發關鍵字表與 Skill 描述 | `unsupported` | 原因不明 | 屬於 repo 維護，本條目沒有列入。 |

上游依序查圖紙、詳圖元件、視圖、參數，沒有分詳細程度，也沒有區分先修或只提醒。本專案分三種程度、預設快速出圖，是主人 2026-12-31 決定（主人原話：「雖然目前核對的很細 但可能有時不要太過囉嗦 只是想快速出圖 可以跟用戶討論核對詳細程度跟阻擋程度」）。

本條目「流程」表裡的門窗編號重複、Zone 面積定義、牆內外候選、碰撞、粉刷代碼，以及 `get_model_summary` 概況，都不在上游 `qa-review` 的檢查表內，是本專案把其他方法串進來的。
