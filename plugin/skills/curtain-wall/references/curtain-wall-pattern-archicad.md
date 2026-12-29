---
type: Knowledge Entry
title: "帷幕牆面板排列（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
sources:
  - id: bim-cw
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/curtain-wall-pattern.md
    title: "BIM_MCP_study 帷幕牆面板配置（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: curtain-wall-pattern-archicad
description: "讀取 Archicad 帷幕牆的面板類別與面板網格，依重複的列×欄樣式指定面板類別：先預覽每格的新舊類別，確認後寫入，再讀回。使用者要設計帷幕牆面板排列時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [facade-panels-archicad.md, write-preview-archicad.md]
  tags: [帷幕牆, curtain wall, panel, 面板, 立面]
---

# 帷幕牆面板排列（Archicad）

## 對照

Revit 的帷幕面板類型 → Archicad 帷幕牆的面板類別（Panel Class，在該帷幕牆設定中定義，以編號 1、2、3… 識別）。Revit 版用網頁預覽樣式；Archicad 版以文字網格預覽，確認後直接套用。

## 網格

1. 取帷幕牆的子元件面板（隱藏或已刪除的面板略過）。
2. 以面板中心沿參考線的距離分欄、以高度分列（容差預設 0.05 m）；列從上往下數，欄從參考線起點數。
3. 多段帷幕牆的面板若對齊，會落在同一個網格。

## 樣式

- 樣式是列的清單，每列是面板類別名稱或編號，例如 `[["Glass","Glass","Solid"],["Solid"]]`。
- 第 r 列第 c 欄套用 `樣式[r mod 列數][c mod 該列長度]`；已是目標類別的格子計入 unchanged。
- 類別名稱必須是這道帷幕牆已有的面板類別；新增類別請在 Archicad 設定中先建立。

## 關卡

沒有 dryRun；預覽由讀取算出並附 plan_token，帷幕牆變了就拒絕寫入。熱連結內的帷幕牆不處理。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。

## 寫入路線

AC28 實測：對單片面板指定類別（`ModifyCurtainWallPanels`）時，Archicad 接受指令但不套用。所以改寫帷幕牆自己的樣式格（`ModifyCurtainWalls` 的 `cells`）：

1. 要求的排列剛好隨現有樣式單元重複時，只改單元內各格的面板類別。
2. 否則把樣式單元放大成整面牆，欄寬與列高沿用原本的尺寸，再逐格指定類別。
3. 寫入後 Archicad 會重建框與面板，GUID 可能改變，所以依**位置**讀回類別，並確認網格沒有移動。
4. 個別手動調整過的框或面板可能遺失，套用前要告訴使用者。
5. 沒有面板要改時，`note` 會說沒有寫入、不需要復原。Archicad 拒絕寫入，或結果不明時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）。沒有確認寫入、網格卻移動時，如果編輯選單上的復原步驟是這次的帷幕牆修改，按一次復原。以上幾種情況只有離線測試。

以下情況在預覽就擋下，請使用者在 Archicad 的帷幕牆編輯模式處理：讀不到樣式（例如用等分數量設定）、有斜框、有合併或刪除的格子、多段帷幕牆。

這條寫入路線在 AC28 實測通過，兩種做法的排列與框料數量都正確。之後用 Tapir 3.2.0 在一道 3 列 6 欄的單段直線帷幕牆再測一次：讀出的格子、預覽的片數與套用後的類別都逐格相符，按一次復原就回到原來的類別與設定；這次沒有核對框料數量。手動改過的框料、多段與弧形帷幕牆沒有測。
