---
type: Knowledge Entry
title: "牆面開口剖面批次建立（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
sources:
  - id: bim-wall-section
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/wall-section-batch/SKILL.md
    title: "BIM_MCP_study wall-section-batch skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（CreateSections、GetDetailsOfElements）"
name: wall-section-batch-archicad
description: "為一層樓有開口（門窗、套管）的直牆批次建立剖面：平行模式每道牆一個朝向牆面的剖面，垂直模式每個開口一個橫切剖面。先預覽座標與命名，確認後建立，再到專案對應表核對。使用者要批次建立套管剖面、牆面剖面時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [partition-takeoff-archicad.md, layout-book-archicad.md, write-preview-archicad.md]
  tags: [section, 剖面, 套管, 開口, wall, batch]
---

# 牆面開口剖面批次建立（Archicad）

## 範圍

- 一次一層樓；只處理**有宿主開口**的牆，可用開口元件名稱關鍵字（例如「套管」）或指定牆 GUID 縮小範圍。
- 只處理直牆。弧牆、梯形以外的多邊形牆、熱連結內的牆列為 skipped。

## 命名

先問使用者前綴與起始號碼，預設 `WS-01` 起。排序依牆的 Element ID，再依開口沿牆的位置。專案對應表已有同名剖面就列為名稱衝突，**有衝突不寫入**。

## 幾何

以牆的參考線為準：起點 B、單位方向 u、長度 L、厚度 t；左法向 n = (−u.y, u.x)。剖面看向剖面線（起點→終點）的左側。

| 模式 | 剖面線 | 深度 |
|---|---|---|
| 平行（預設） | 參考線右側距離 d = offset + t，自 B − u·margin 到 B + u·(L + margin) | d + t + margin |
| 垂直 | 通過開口中心 C = B + u·centerOffset，自 C − n·(t + margin) 到 C + n·(t + margin) | 開口寬 / 2 + margin |

平行模式多退一個牆厚，是因為參考線可能在牆的任一側或中心，這樣不論哪一種都在牆外。

垂直範圍限制在牆底以下與牆頂以上各 `height_margin_m`（預設 0.5 m），以專案零點為準。不限制時剖面會涵蓋整個模型的高度。這只限制剖面範圍；AC28 實測時，放到圖紙上的圖面高度沒有跟著變小，原因未查，需要時請在圖紙上裁切圖面。

## 關卡

- `CreateSections` 沒有 dryRun；預覽由讀取算出，附 plan_token。
- 單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。
- 寫入後逐筆檢查回傳，並到專案對應表確認每個剖面名稱都出現；沒出現的列為 read_back_missing。
- 每 50 個剖面送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原。Archicad 28、Tapir 3.2.0 實測，剖面本身的步驟數和 `note` 相符。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。
- 其他已安裝的附加元件可能在建立剖面後另外加上自己的復原步驟，這時要按的次數比 `note` 多，只有一批時也一樣。實測時就有另一個附加元件每批多加一步。只要有建立剖面，`note` 都會提醒這件事。按復原前先看「編輯」選單上的步驟名稱。

## 不做

- 不把剖面放上圖紙（用 `drawing-placement-archicad.md`）。
- 不設定剖面的標記樣式；沿用 Archicad 剖面工具的預設值。
