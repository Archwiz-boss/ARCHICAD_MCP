---
type: Knowledge Entry
title: "圖庫元件與屬性盤點（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-family
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/family-inventory-cleanup.md
    title: "BIM_MCP_study 族群盤點與清整（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: library-part-inventory-archicad
description: "盤點 Archicad 專案中放置的圖庫元件與數量、已載入但沒用到的圖庫元件，以及各類屬性（圖層、填充、材質、建築材料、複合結構等）中沒用到的項目；只列清單，不刪除。使用者要整理圖庫、清理沒用到的類型或屬性時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [model-qa-archicad.md, building-material-review-archicad.md]
  tags: [圖庫, library part, 屬性, attribute, purge, 盤點]
---

# 圖庫元件與屬性盤點（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Family / Type | 圖庫元件（Library Part）；同一元件的不同參數組合不是獨立類型 |
| 未使用類型 | 已載入但沒有任何元件以它放置的圖庫元件 |
| Purge Unused | 屬性管理員、刪除並取代（Delete and Replace） |

Revit 的「載入 vs 放置」雙軸，在 Archicad 對應為「已放置的元件名稱與數量」與「已載入但未使用」兩份清單。Archicad 沒有 Revit 的「合併重複類型」，相近元件要由使用者決定換用哪一個。

## 方法

1. **已放置**：讀取物件、門、窗、燈具、天窗，依圖庫元件名稱統計數量，並記錄有幾個在熱連結裡（熱連結內的元件不能在本專案換掉）。
2. **未使用**：Tapir 掃描平面、視圖與圖紙資料庫，列出沒有被放置的可放置元件。若回傳「清單不完整」，代表有資料庫讀不到，清單上的元件仍可能被用到。
3. **屬性**：列出每類屬性的總數、使用數與未使用清單；同時附上 Archicad 自己計算的使用數，兩者不同時要到 Archicad 確認。

## 清理

這個 repo 不提供刪除工具。刪除圖庫元件或屬性會影響所有引用它的元件與樣板，請使用者看過清單後在 Archicad 內處理。任何刪除前，至少確認：清單完整、沒有在熱連結或圖紙中使用、已備份專案。

## 上游方法對照

下表照上游 BIM_MCP_study `family-inventory-cleanup.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。名詞對照見上方「對照」，不重複。上游的前置檢查是破壞性動作前的硬性閘；本專案不刪除，但使用者在 Archicad 手動清理時仍應參考。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 目的：指定任一品類做盤點 → 提案 → 使用者裁決 → 執行 → 驗證 | `approximate` | 刻意改（上方「清理」：不提供刪除工具） | 做到盤點與提案為止。 |
| 雙軸：載入軸（逐族群列出存在的類型） | `approximate` | 軟體不同（Revit 的 Family／Type 兩層；Archicad 是圖庫元件） | 只列「已載入但沒有用到」的圖庫元件，沒有完整載入清單。 |
| 雙軸：放置軸（哪些類型有實例、幾個） | `approximate` | 原因不明 | 只計物件、門、窗、燈具、天窗；依圖庫元件名稱加總，可關鍵字篩。另列其中在熱連結裡的數量。 |
| 載入 − 放置 = 未使用（清除候選） | `approximate` | 軟體不同（由 Tapir 掃描各資料庫判定） | `unused_list_complete` 為 false 時，清單上的元件仍可能被用到。 |
| 鐵則：重複與名實不符一律以參數簽章判定，嚴禁只用名稱 | `unsupported` | 還沒做 | 不讀參數。只看清單上的名稱**不能**判定重複。 |
| 名實比對（名稱宣稱的尺寸 vs 實際參數，僅作提示） | `unsupported` | 還沒做 |  |
| ` N` 尾碼只是線索，要用簽章確認 | `unsupported` | 原因不明 | Archicad 是否有類似的去重尾碼未查證。 |
| 群聚：同樓層＋連號 Mark（只在有 Mark 的類別有效） | `unsupported` | 還沒做 |  |
| 前置 1：清單有上限、廣詞比對會跨類別污染；回報前比對筆數防截斷 | `approximate` | 原因不明 | 已放置、未使用清單各最多 300 筆，另回總數 `placed_libpart_count`、`unused_count`。 |
| 前置 2、3、5：刪類型前確認 0 實例；連帶刪除要先揭露；破壞性動作不可並行 | `unsupported` | 刻意改（上方「清理」） | 上游警告：刪有實例的類型會連帶刪掉實例且不回報。手動清理時要先確認。 |
| 前置 4、9：合併前逐型比對簽章，並註明比對涵蓋範圍 | `unsupported` | 還沒做 |  |
| 前置 6、7：告知可復原（接了其他動作後變難）；每批破壞前重抓基準 | `approximate` | 刻意改（上方「清理」） | 上方「清理」要求刪除前確認清單完整、沒在熱連結或圖紙使用、已備份。 |
| 前置 8、11：未知品類先查放置再查載入；聲明工具涵蓋不到的類別 | `approximate` | 原因不明 | 工具固定掃上述五類，其他工具放置的圖庫元件不在已放置清單。 |
| 前置 10：名稱與參數不符須人工裁決，可能是結構錯誤（斷面不足）而非命名問題 | `unsupported` | 還沒做 | 不比對參數。 |
| 前置 12：篩選字串要原樣複製並做正控，錯字會回假 0 | `approximate` | 原因不明 | 關鍵字是部分比對；沒有正控步驟。查到 0 筆時不可直接當成沒有。 |
| 範式 A：清除未使用類型（逐一驗 0 實例、逐一刪、重查實例數不變） | `unsupported` | 刻意改（上方「清理」） |  |
| 範式 B：合併重複類型（簽章等價 → 轉移實例 → 刪空類型） | `unsupported` | 刻意改（上方「清理」）；Archicad 沒有對應的合併功能見上方「對照」 |  |
| 閘點 G2–G4：提案後停下裁決、破壞批次前檢查、執行後重查並自評 | `approximate` | 刻意改（上方「清理」） | 提出清單後停下，由使用者處理；沒有執行後重查步驟。 |
| 缺口：單型改名（改名前確認無重名） | `unsupported` | 還沒做 |  |

屬性盤點（圖層、填充、材質、建築材料、複合結構等）是本專案加的，上游這份方法沒有。
