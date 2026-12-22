---
type: Knowledge Entry
title: "方法流程圖與健檢"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-domain-flow-visualization
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/domain-flow-visualization.md
    title: "BIM_MCP_study Domain 流程圖像化方法"
name: workflow-diagram
description: "把 domain 的步驟畫成 GitHub 能直接顯示的 Mermaid 流程圖，並檢查有沒有無窮迴圈、死路與缺少的分支。寫完或修改 domain 後讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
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
