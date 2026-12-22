---
type: Knowledge Entry
title: "圖說 PDF 新舊版比對（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-pdf-drawing-diff-revision-cloud
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/pdf-drawing-diff-revision-cloud.md
    title: "BIM_MCP_study 圖說 PDF 差異比對與修訂雲"
name: pdf-drawing-diff-archicad
description: "比對兩版圖說 PDF，找出每張圖改了哪裡，並對應到 Archicad 圖冊的圖紙。使用者要找圖面變更或準備修訂標示時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [layout-book-archicad.md, drawing-placement-archicad.md]
  tags: [PDF, 圖面比對, 修訂, 變更, 圖紙]
---

# 圖說 PDF 新舊版比對（Archicad）

## 適用範圍

| 輸入 | 可不可以 |
|---|---|
| 兩份由 CAD 或 BIM 輸出的向量 PDF | 可以 |
| 掃描或圖片 PDF | 不行。要明確說「掃描檔，無法比對」，不可以說「沒有差異」 |

## 現在能做到哪裡

本 repo 沒有 PDF 比對工具，也沒有自動畫修訂雲的工具。AI client 在本機可以執行程式時，依本方法比對並產出清單；標示由使用者在 Archicad 用「變更管理」或標記工具完成。

## 1. 配對圖紙

1. 從標題欄讀圖號與圖名。先找「圖號」「DWG NO.」這類標籤，再取旁邊的值。
2. 圖號、圖名都要唯一才自動配對。對不到的列出候選，請使用者指定。
3. 用 `get_layout_book` 核對 Archicad 圖冊的圖號與圖名。
4. 新增與刪除的圖紙獨立列出。
5. 兩版紙張大小或比例不同時，先換算再比，並加上警告。

## 2. 比對

直接比文字與線條的座標，比轉成圖片再比更準確。先處理三種假差異：

1. **微小位移**：座標先對齊到約 0.5 pt 的格子，並用偏移半格的格子再比一次。
2. **整張平移**：用兩版都只出現一次的文字當基準，取位移的中位數。先平移，再對齊格子。
3. **零散的差異**：距離近的合成一區。區域太大時，從最大的空隙切開，不要整張圖圈成一區。

還要排除標題欄的版次與日期、舊圖上原有的修訂雲。旋轉過的頁面，文字與線條要換到同一個方向再比。

## 3. 校準

每個新專案先拿一兩張圖試跑。同時回報兩版的圖元總數，讓使用者判斷是真的大改還是假差異。使用者確認前，不要跑整套圖。

## 4. 報告

每張圖列出：圖號、圖名、改變的區域數、區域位置、文字的舊值與新值、是否整張大改。文字改變通常最重要，排在前面。整張都變了就直接說整張重看，不要硬圈幾個區域。

程式只能說哪裡不一樣，不能判斷影響。影響由使用者或另外的檢討說明。使用 PyMuPDF 時注意它是 AGPL 或商業授權。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
