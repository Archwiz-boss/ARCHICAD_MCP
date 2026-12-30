---
type: Knowledge Entry
title: "方法流程圖與健檢"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-domain-flow-visualization
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/domain-flow-visualization.md
    title: "BIM_MCP_study Domain 流程圖像化方法"
name: workflow-diagram
description: "把 domain 的步驟畫成 GitHub 能直接顯示的 Mermaid 流程圖，並檢查有沒有無窮迴圈、死路與缺少的分支。寫完或修改 domain 後讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [guarded-batch-write-archicad.md]
  tags: [流程圖, Mermaid, 健檢, 文件]
---

# 方法流程圖與健檢

## 先談三件事

1. 用一句話說出主流程：輸入、動作、輸出。
2. 哪裡有迴圈或分支。
3. 圖給誰看。自己檢查就畫詳細，放在說明文件就畫精簡。

## 健檢

| 檢查 | 標準 |
|---|---|
| 無窮迴圈 | 每個迴圈都有一定會發生的結束條件 |
| 死路 | 每一步都走得到終點，沒有孤立的步驟 |
| 終點 | 完成、中止、沒有事可做，三種都走得到 |
| 分支 | 每個判斷的「是」與「否」都有下一步 |
| 前置條件 | 流程依賴的資料有寫明從哪裡來 |
| 中途失敗 | 寫入到一半失敗時，知道哪些已經改了、怎麼還原 |

畫圖的目的是找出流程的漏洞。健檢發現的問題，要回頭改方法的文字，不是只改圖。

## 選圖

| 內容 | 圖 |
|---|---|
| 步驟與判斷 | `flowchart` |
| 人、AI、Archicad 之間的往返 | `sequenceDiagram` |
| 狀態變化 | `stateDiagram-v2` |
| 資料之間的關係 | `erDiagram` |

只用 GitHub 原生支援的圖。一張圖超過約 15 個節點就拆開。

## 例子：寫入流程

```mermaid
flowchart TD
  A[連線並確認專案] --> B[產生預覽]
  B --> C{使用者確認?}
  C -- 否 --> Z[結束，模型沒有改變]
  C -- 是 --> D[寫入]
  D --> E{讀回相符?}
  E -- 是 --> F[回報完成]
  E -- 否 --> G[列出不符的元件，由使用者決定是否復原]
```

知識站目前會把 Mermaid 顯示成文字，在 GitHub 上看才是圖。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。

## 上游方法對照

下表照上游 BIM_MCP_study `domain-flow-visualization.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。這份方法只處理文件，上游是 Revit 專案的 repo 流程，和建模軟體本身關係很小。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 目標是 GitHub 原生 fence；不用 zenUML（改 `sequenceDiagram`）、`architecture-beta`、`C4*` 等 | `approximate` | 原因不明 | 只寫「只用 GitHub 原生支援的圖」，沒有列可用與避免清單。 |
| flowchart 一律由 `mermaid_from_spec.py` 依 spec 產生，禁止手寫 | `unsupported` | 刻意改（Skill 對照盤點：`domain-diagram` 屬上游 repo 流程，不轉） | 本 repo 沒有這支腳本，flowchart 手寫。 |
| 健檢項 1–4 由腳本自動偵測 | `unsupported` | 刻意改（同上） | 六項全部人工檢查。 |
| 步驟 a：主流程一句話、有無迴圈分支、圖給誰看 | `direct` | 無 |  |
| 步驟 b：無窮迴圈、死路／不可達、終點覆蓋、決策完備、前置缺口、原子性 | `direct` | 無 | 原子性在本條目寫成「中途失敗知道改了哪些、怎麼還原」。 |
| 步驟 c 選型：flowchart、state、sequence、class／er、mindmap、timeline／gantt | `approximate` | 原因不明 | 只列 flowchart、sequence、state、er 四種。 |
| 最小語法速查（四種圖） | `approximate` | 原因不明 | 只給一個 flowchart 例子。 |
| 配色：不帶 theme；需要時只用 `classDef` 語意色（綠正常結束、紅中止、藍決策） | `unsupported` | 原因不明 | 沒寫配色規則。 |
| 圖放在流程章節下的 `mermaid` fence，不貼圖片 | `approximate` | 原因不明 | 例子用 fence，沒有明寫這條慣例。 |
| 圖之後接「流程健檢結論」短文 | `unsupported` | 原因不明 |  |
| 圖揭露邏輯漏洞時先修 domain 文字 | `direct` | 無 |  |
| HTML 簡報另用 dark theme | `unsupported` | 原因不明 | 本專案知識站目前把 Mermaid 顯示成文字。 |

「一張圖超過約 15 個節點就拆開」是本條目加的，上游沒有。
