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
description: "模型品質總檢的流程：先看元件數量概況，再依項目路由到已有的檢查工具（門窗編號、Zone 面積、圖號、牆內外、碰撞、粉刷代碼），最後彙整成一份待處理清單。使用者要做模型 QA、出圖前檢查時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [model-consistency-archicad.md, layout-book-archicad.md, clash-detection-archicad.md, finish-code-governance-archicad.md]
  tags: [QA, 品質檢查, model review, 總檢]
---

# 模型品質總檢（Archicad）

## 流程

1. **概況**：`get_model_summary` 看各類元件、各樓層、各圖層的數量，先抓明顯異常（某層沒有 Zone、某圖層異常多）。
2. **逐項檢查**。預設**快速出圖**，不先問：概況、門窗編號、Zone 面積定義、圖號，回報時用一行說明用了哪一種、沒查哪些、可以改成詳細。使用者要詳細總檢才依需求加其他項目：

| 項目 | 工具 | 方法 |
|---|---|---|
| 門窗編號重複 | `check_duplicate_marks`（本案已定的判定方式；沒有就先用 `types` 並講明） | `model-consistency-archicad.md` |
| Zone 面積定義不一致 | `check_zone_area_definitions` | 同上 |
| 圖號重複與缺漏 | `get_layout_book` | `layout-book-archicad.md` |
| 牆內外候選 | `check_wall_orientation` | `wall-interior-exterior-candidates.md` |
| 碰撞 | `check_collisions` | `clash-detection-archicad.md` |
| 粉刷代碼 | `check_finish_codes` | `finish-code-governance-archicad.md` |

3. **彙整**：每項列出發現數；讀不到、未判定的資料另列，不算通過。GUID 明細要看再給。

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
| 1. 所有視圖已放置到對應圖紙 | `unsupported` | 還沒做 | `list_views` 列視圖，`get_layout_book` 列圖紙，兩者沒有交叉比對。 |
| 2. 所有詳圖圖頭參數已匹配 | `unsupported` | 還沒做 | Revit 詳圖圖頭在 Archicad 的對應做法未查證。 |
| 2. 沒有孤兒類型（零實例的類型） | `approximate` | 軟體不同（Revit 的類型 Type）；沒列入本流程的原因不明 | `get_library_part_usage` 可列出沒有被放置的圖庫元件（見 `library-part-inventory-archicad.md`），但上面的檢查表沒有路由到它。 |
| 2. 類型命名遵循 `{圖紙號碼}-{圖紙名稱}-{詳圖名稱}` | `unsupported` | 還沒做 |  |
| 3. 所有視圖已分配到圖紙或標記為工作視圖 | `unsupported` | 還沒做 |  |
| 3. 視圖樣版一致性套用 | `unsupported` | 軟體不同（Revit 的 View Template；本專案的 Skill 對照盤點記「View Template 無 1:1」） |  |
| 3. 沒有重複的視圖名稱 | `unsupported` | 還沒做 |  |
| 4. 防火時效參數已填入所有相關牆體 | `approximate` | 原因不明 | `fire-rating-review-archicad.md` 可以用高亮把沒填的牆分出來，本流程的檢查表沒有列入。 |
| 4. 房間名稱與編號完整 | `unsupported` | 還沒做 | `check_zone_area_definitions` 只比兩個面積屬性，不看名稱與編號。 |
| 4. 樓層指定正確 | `unsupported` | 還沒做 |  |
| 5. MCP 系統健康度：WebSocket 連線（port 8964）回應正常、已註冊工具都能正確回傳、Build 產物與原始碼版本一致 | `approximate` | 連線方式是軟體不同（Revit Add-in 的 WebSocket；本專案走 Archicad JSON API 與 Tapir）；後兩項原因不明 | 只有使用前的連線步驟（`list_archicad_instances`），沒有逐一試工具與比對版本。 |
| 6. 跨文件數字一致性：Skill／Domain／Tool 數量一致、`domain/*.md` 與總表雙向一致、網頁連結目標存在 | `unsupported` | 原因不明 | 上游由 repo 腳本自動檢查，屬於 repo 維護，不是模型檢查。 |
| 執行：依序查圖紙、詳圖元件、視圖、參數，產出合格／不合格摘要 | `approximate` | 原因不明 | 由使用者選項目；彙整發現數與 GUID，不給合格／不合格。讀不到的不算通過，沒跑的寫「未檢查」。 |
| Path Maintenance：改檔案路徑時確認交叉參照、觸發關鍵字表與 Skill 描述 | `unsupported` | 原因不明 | 屬於 repo 維護，本條目沒有列入。 |

上表「執行」列寫的「由使用者選項目」只適用詳細總檢；快速出圖直接做固定四項（本專案主人 2026-12-31 決定）。

本條目「流程」表裡的門窗編號重複、Zone 面積定義、牆內外候選、碰撞、粉刷代碼，以及開頭的 `get_model_summary` 概況，都不在上游 `qa-review` 的檢查表內，是本專案把其他方法串進來的。
