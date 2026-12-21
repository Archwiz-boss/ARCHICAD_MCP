---
type: Knowledge Entry
title: "牆厚尺寸批次標註（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-auto-dimension
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/auto-dimension-workflow.md
    title: "BIM_MCP_study 自動標註（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（CreateWallThicknessDimensions）"
name: wall-thickness-dimension-archicad
description: "為一層樓的直牆批次建立關聯式牆厚尺寸：每道牆一個，放在參考線上指定比例位置，可套用尺寸最愛設定。先預覽、確認後建立、再讀回。使用者要自動標註牆厚時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [wall-section-batch-archicad.md]
  tags: [dimension, 尺寸, 標註, 牆厚, wall, batch]
---

# 牆厚尺寸批次標註（Archicad）

## 範圍與對照

Revit 版的自動標註含射線、外框、整批牆段等方法。Archicad 這一版先做最穩定的一種：Tapir `CreateWallThicknessDimensions` 建立的**關聯式牆厚尺寸**，牆改厚度時尺寸跟著變。房間淨寬、軸線串接尺寸留待之後。

## 方法

1. 讀取該層所有直牆（可指定牆 GUID）；弧牆與熱連結牆列為 skipped。
2. 每道牆一個尺寸：參考點在參考線上 `position_ratio`（預設 0.5，即中點），方向為牆的法向。
3. 可給尺寸最愛設定名稱（favorite_name）統一圖層、筆號與標記。

## 待實機確認

`referencePoint` 與 `direction` 的意義是依 Tapir 參數名稱推定（尺寸線通過的點、尺寸線方向），尚未在實機上確認。實機驗證時要先對一道牆試做，確認尺寸位置正確再批次。

## 關卡

- 沒有 dryRun；預覽由讀取算出，附 plan_token。
- 重複執行會在同一道牆上多一個尺寸；預覽提醒。
- 寫入後逐筆確認新元件存在且類型為 Dimension。
