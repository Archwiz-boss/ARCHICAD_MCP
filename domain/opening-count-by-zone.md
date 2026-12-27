---
type: Knowledge Entry
title: "門窗依區域統計（門檻開口）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-threshold
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/threshold-opening-takeoff.md
    title: "BIM_MCP_study 門檻開口統計（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetRelationsOfElements openingRelations）"
name: opening-count-by-zone
description: "依門窗兩側的 Zone 統計門、窗、天窗數量：套用區域與圖庫元件的排除規則後分組計數，供不鏽鋼門檻、機房門檻等算量使用。使用者要門檻數量、門窗統計、房間門數時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [archicad-terminology-map.md, element-query.md]
  tags: [door, window, threshold, 門檻, 門窗統計, opening, zone]
---

# 門窗依區域統計（門檻開口）

## 對照

| Revit | Archicad |
|---|---|
| 門的 FromRoom／ToRoom | 門窗的 `openingRelations` 兩側 Zone |
| 房間名稱／編號 | Zone 名稱／Zone 號碼 |
| 族群與類型、類型名稱 | 圖庫元件（Library Part）名稱 |
| 類型備註（當門編號用） | 沒有固定對應。可依圖庫元件、Element ID、寬度，或使用者指定的屬性分組 |

## 統計方法

1. 列出範圍內的門（或窗、天窗），可限定樓層。
2. 讀每樘門窗兩側的 Zone，再讀那些 Zone 的號碼與名稱。
3. **兩側都沒有 Zone 的不計入**，另列一份清單。它們多半是放在外牆、Zone 沒畫到、或位置錯誤，不是資料缺口。
4. **區域排除**：任一側 Zone 的號碼或名稱命中排除關鍵字，整樘排除，即使另一側有效。
5. **圖庫元件排除**：圖庫元件名稱命中排除關鍵字（例如鐵捲門），整樘排除。
6. 兩種排除互相獨立，任一命中即排除；排除清單附原因。
7. 只有一側有 Zone、且沒被排除的，照常計入，並回報這類的數量。
8. 剩下的依分組方式計數。
9. **各 Zone 的數量**：一樘開口在同一個 Zone 只算一次，門、窗、天窗規則相同。兩側是不同 Zone 時，兩個 Zone 各算一次，所以各 Zone 相加可能大於總數。同一個 Zone 以 GUID 判斷，不看名稱；號碼與名稱都相同的不同 Zone 分開列，並附 GUID。
10. **兩側都是同一個 Zone 的開口另外列出**（`same_zone_both_sides`），請使用者確認。可能是 Zone 邊界沒有把兩個房間分開，也可能這樘門窗本來就在房間裡面。Archicad 28 實測還有第三種：牆的另一側沒有 Zone，Archicad 仍回報兩側都是同一個 Zone，原因未查；所以這類開口不一定是室內門窗。這類開口照常計入總數與分組。被排除的開口不列入，只在排除清單。

第 9 點在 2026-12-28 改過：之前兩側是同一個 Zone 時，該 Zone 會算 2 樘。用舊結果比對時，Zone 的數量可能變少；總數、分組、寬度合計都沒有變。

## 關鍵字比對規則

- **英數關鍵字要有字詞邊界**：先把空白、`-`、`_` 等分隔符號換成空白再比對。`ups` 命中 `UPS room`、`ups-room`，但不能命中 `GROUPS ROOM`。
- **中日文關鍵字用子字串比對**：先刪掉分隔符號，`機房` 要能命中 `消防 機 房`。

## 分組方式

| 分組 | 用途 |
|---|---|
| 圖庫元件名稱（預設） | 看各種門的數量 |
| Element ID | 一樘一列 |
| 寬度（mm） | 門檻長度的前置資料 |
| 使用者指定的屬性 | 專案自訂的門編號。未填歸「(empty)」，讀不到或不適用歸「(unreadable)」並附警告，警告分別寫出兩者的數量 |

## 寬度與門檻長度

每組會附「開口寬度合計（公尺）」，這是門窗本身的寬度，**不是門檻長度**。門檻長度的來源（實際寬度、類型名稱的名目寬度、人工對照表）要先和使用者確認，確認前不計算長度。缺寬度的門窗另行計數。

「(empty)」「(unreadable)」「(no id)」「(no library part)」「(unnamed zone)」是工具的標籤。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。

## 輸出

- 規則摘要：排除關鍵字與分組方式
- 分組表：分組、數量、開口寬度合計
- 各 Zone 的門窗數
- 兩側是同一個 Zone 的開口：數量、GUID、元件 ID、圖庫元件名稱、所屬 Zone
- 排除清單（含原因）、兩側無 Zone 清單、單側數量、讀不到的數量

規則有變更時，在報告開頭用一句話說明目前生效的規則。

## 區域圖層要顯示

**區域**的圖層隱藏時，門窗的兩側會少掉該區域，Archicad 也不會報錯，門窗看起來就不屬於任何區域（AC28 實測）。工具會檢查區域圖層並在 `warnings` 提醒；看到提醒就先請使用者顯示區域圖層再重跑，不可直接使用數字。只隱藏牆、門、窗的圖層沒有影響，數量與顯示時相同（AC28 實測）。
