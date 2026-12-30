---
type: Knowledge Entry
title: "帷幕牆面板排列（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:40:10+08:00" }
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
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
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

## 上游方法對照

下表照上游 BIM_MCP_study `curtain-wall-pattern.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `get_curtain_wall_panels`、`preview_curtain_panel_pattern`／`apply_curtain_panel_pattern` 的程式行為為準。上方「## 對照」不重複。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 取得選取中帷幕牆的格線與面板 | `direct`：以帷幕牆 GUID 讀子元件面板 | 無 | 隱藏與已刪除的面板略過。熱連結內的不處理寫入。 |
| 格線轉成列、欄索引：列 0 在最上方，欄 0 在最左側 | `approximate`：列從上往下，欄從參考線起點起算 | 原因不明 | 從哪一側看決定起點是左或右，確認前看預覽網格。容差 `tol_m` 0.05 m。 |
| V 格線定欄、U 格線定列 | `direct`：以面板中心的位置分欄分列 | 無 | |
| 列出專案所有帷幕面板類型 | `approximate`：只列這道帷幕牆已有的面板類別 | 軟體不同（Revit 面板類型是專案層級；Archicad 面板類別定義在帷幕牆設定裡） | |
| 依顏色與名稱建立新面板類型與材料（`CW_PNL_[描述]_[序號]`）；同名時更新顏色、不重複建立 | `unsupported`：新類別在 Archicad 設定中先建立 | 還沒做 | |
| 用網頁預覽器設計（offset、stripe、checkerboard、random 等模式與色彩主題） | `approximate`：以重複的列×欄樣式指定，回傳文字網格 | 刻意改（上方「對照」） | 錯位、隨機等排列要自己寫成樣式列。 |
| 依二維矩陣逐片 `ChangePanelType` | `approximate`：改寫帷幕牆自己的樣式格 | 軟體不同（Archicad 28 不套用單片面板的類別，見上方「寫入路線」） | 面板 GUID 可能改變；手動調整過的框或面板可能遺失，套用前要告訴使用者。 |
| 所有更改在 Transaction 中執行 | `direct`：一次寫入、一個復原步驟 | 無 | |
| 嵌入式牆等系統面板可能換不了，記在 `FailedPanels`、其餘照換 | `approximate`：格位缺可見面板（合併、空、刪除）、有斜框、讀不到樣式、多段帷幕牆，**整道牆**擋下 | 軟體不同（寫入路線改的是整道牆的樣式） | 多段帷幕牆只能讀取，不能由工具改寫。 |
| 本檔沒有寫入前重新比對與讀回的步驟 | `direct`：單次憑證，套用前重讀，依位置讀回類別與網格 | 無 | 本專案多做的部分。 |
