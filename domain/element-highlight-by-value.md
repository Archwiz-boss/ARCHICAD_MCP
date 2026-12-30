---
type: Knowledge Entry
title: "依屬性值高亮"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-element-coloring
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/element-coloring-workflow.md
    title: "BIM_MCP_study 元素上色工作流（Revit 版）"
  - id: bim-portability-matrix
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-portability-matrix.md
    title: "BIM_MCP_study Archicad 可攜性矩陣 第 4 節"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: element-highlight-by-value
description: "依屬性值把 Archicad 元素暫時高亮上色：以 SI 單位分組、固定色盤、空值與讀取錯誤各自上色，回傳圖例。Revit 的 graphic override 上色在 Archicad 降級為暫時 Highlight，不改模型。參數上色、視覺化標記時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [highlight, coloring, 上色, 視覺化, property]
---

# 依屬性值高亮

## 方法

1. 用 `element-query` 取得元素 GUID 與要分組的屬性。
2. 以 **SI 單位**讀值後分組。不用畫面格式化字串：小數位來自專案設定，會把不同數值併成同一組。
3. 依數量由多到少配色（色盲友善的 8 色盤）。超過 8 組時，第 8 色合併為「其他」並列出被合併的值。
4. 空白與未定義的值歸在「(empty)」用深紫（在白底平面圖上明顯，也和分組色分得開），讀取錯誤用黑色，不混入一般分組。使用者真的輸入 `<Undefined>` 這串字時算一般的值。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。原文字放在 `exact_value`。黑色那一列的 `not_available` 是其中屬性不適用的元件數。
5. 回傳圖例給使用者。有效數字 16 位以上的小數帶有二進位捨入尾數，圖例取 12 位有效數字（`1.2344999999999999` 顯示為 `1.2345`，`29999.999999999996` 顯示為 `30000`），原值放在 `exact_value`。極小的數字照原來的寫法顯示：原本是小數就是小數，原本是指數就是指數。合併成「其他」的值若有縮短，原值依同樣順序放在 `exact_values`。分組仍用原值；兩組顯示會相同時，圖例保留原值。

## 邊界

- Highlight 是**暫時**的畫面效果，不寫入模型、不進存檔；需要永久上色時屬於 Graphic Override 規則，另案處理。
- `wireframe3D` 會把 3D 視窗中未高亮的元素轉為線框。
- 清除時呼叫清除工具（同時傳空的元素與顏色清單）。
- AC25 不支援非高亮元素顏色參數。

## 上游方法對照

下表照上游 BIM_MCP_study `element-coloring-workflow.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。上游 `archicad-adapter-boundary.md` 第 3 節 A 是上游自己對 Archicad 的降級決定，相關處一併註明。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 一步一步執行並與使用者討論，每步完成後等確認 | `approximate` | 原因不明 | Skill 選好屬性就直接上色；高亮是暫時的，沒有逐步確認。 |
| 確認視圖類型：平面用切割樣式、立面／剖面用表面樣式 | `unsupported` | 軟體不同（Revit 可逐視圖覆寫元素的切割與表面樣式；Tapir 的高亮是暫時效果，沒有視圖與樣式參數） | Archicad 的永久上色是圖形取代規則組合，套在視圖上（[Graphisoft 說明](https://help.graphisoft.com/AC/27/INT/_AC27_Help/050_ViewsVB/050_ViewsVB-139.htm)）；本工具沒有用它。 |
| 確認分類參數的確切名稱 | `direct` | 無 | 先用 `list_properties` 選屬性。 |
| 與使用者討論每個參數值的顏色 | `approximate` | 原因不明 | 固定 8 色盤，依數量自動配色，使用者不能指定顏色。 |
| 步驟 1：清除舊顏色 | `direct` | 無 | `clear_highlight`。 |
| 步驟 2 與 5：上色前取消牆柱接合、完成後恢復 | `unsupported` | 原因不明 | 沒有對應步驟。Archicad 高亮是否受接合影響未查證。 |
| 步驟 3–4：牆依參數上色，柱子上黑色 (30,30,30) | `approximate` | 原因不明 | 不能依元件類型另指定顏色。注意本專案的黑色代表「讀取錯誤」，和上游的柱子意思不同。 |
| 顏色範例（防火防煙性能）：2 綠 (0,180,0)、1 黃 (255,255,0)、空紫 (200,0,200) | `approximate` | 刻意改（CHANGELOG 0.20.0：空值由淺灰改為深紫） | 空值與未定義用深紫 (85,0,119)，其他值用固定色盤。上游範例為上游記錄的檢討值（須核驗）。 |
| 所有操作只影響目前視圖 | `approximate` | 軟體不同（Revit 覆寫綁視圖；Tapir 高亮不指定視圖） | 在其他視窗的顯示範圍未查證。 |
| 操作可逆 | `direct` | 無 | 不寫入模型。 |
| 修改 C# 後重新啟動 Revit | `unsupported` | 軟體不同（Revit Add-in 開發步驟） | 不需要對應。 |
| 法規 FAIL 染色（牆上的限制）：取違規清單去重 `wallId`，Fail 紅、Warning 黃、PASS 不染，明確指定 viewId | `unsupported` | 刻意改（Skill 對照盤點 2c：法規工具輸出一律待核驗、不下合格判定） | 只能依屬性值上色。 |
| 法規 FAIL 染色（房間屬性的限制）：不要直接染 Room（靜默無效果），改染 FAIL 房開口的宿主牆，或用 Color Scheme | `unsupported` | 還沒做 | 沒有「房間 → 宿主牆」代染流程。Archicad 對 Zone 高亮的實際效果未查證，不可假設看得到。 |
| 染色前先讀對應的法規方法，判斷限制在牆還是房間 | `unsupported` | 還沒做 | 本方法沒有這一步。 |
| 上游 Archicad 邊界：只做暫時高亮，不宣稱寫入圖層或視圖 | `direct` | 無 | 見上方「邊界」。 |
| 上游 Archicad 邊界：`wireframe3D` 會把未高亮元素轉線框且軟體內關不掉；下高亮要同時告知如何清除 | `direct` | 無 | 預設不開線框；工具回覆與 Skill 都提示 `clear_highlight`。 |
| 上游 Archicad 邊界：依格式化字串分組會把不同數值併成一組 | `direct` | 刻意改（上方「方法」第 2 點，改用 SI 單位讀值） | 已避開這個風險。 |

一次最多 5000 個元件；超過 8 組時第 8 色合併為「其他」，這兩點是本專案的限制，上游沒有。
