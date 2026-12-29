---
type: Knowledge Entry
title: "輕隔間牆數量計算（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-partition
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/revit-partition-takeoff.md
    title: "BIM_MCP_study 輕隔間牆數量計算（Revit 版）"
  - id: bim-qto
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/quantity-takeoff-excel.md
    title: "BIM_MCP_study 數量計算 Excel 共通方法"
name: partition-takeoff-archicad
description: "Archicad 輕隔間牆數量：依使用者指定的屬性與關鍵字挑出輕隔間牆，逐道計算長度、高度、面積，扣除宿主是這道牆的門窗，再依類型分組。使用者要算輕隔間、隔間牆面積時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-takeoff-archicad.md, archicad-terminology-map.md, element-query.md]
  tags: [partition, 輕隔間, wall, takeoff, 牆面積, 開口扣除]
---

# 輕隔間牆數量計算（Archicad）

## 怎麼認出輕隔間牆

Revit 版靠牆類型名稱含 `TYPE`。Archicad 沒有牆類型，常見做法是用複合結構名稱、建築材料、分類或自訂屬性區分。**先和使用者確認專案用哪個屬性、什麼關鍵字**，再開始算：

1. 用屬性查詢找到那個屬性（例如複合結構名稱、分類）。
2. 設定納入關鍵字（例如 `TYPE`、`輕隔間`）與排除關鍵字（例如 `RC`）。
3. 分組通常用同一個屬性，讓每種隔間各自加總。

熱連結內的牆一律不算。

屬性**讀不到或不適用**的牆不是未填：有納入關鍵字時列入排除清單並寫明原因；只有排除關鍵字時保留並附警告；分組時歸「(unreadable)」，和「(empty)」分開。看到這類警告要先查原因，再使用合計；警告分別寫出不適用與沒讀到的數量。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。

## 每道牆的算式

| 欄位 | 算法 |
|---|---|
| 長度 | 牆的參考線長度，弧牆用弧長。**不是任一面的長度**，牆兩面與交接處的差異要在報告說明 |
| 高度 | 牆設定的高度 |
| 毛面積 | 長度 × 高度 |
| 開口面積 | 宿主是這道牆的門窗：寬 × 高；圓形開口 π × 寬 × 高 ÷ 4 |
| 淨面積 | 毛面積 − 開口面積 |

**開口只認宿主。** 門窗的所在牆就是這道牆才扣；同一個房間裡、但開在別道牆上的門不扣。不可用距離或座標推定。

多邊形牆等算不出長度的，列入警告並不計入合計。缺尺寸的門窗不扣，列入警告。

和 Archicad 明細表核對時，先確認明細表用的是不是 Conditional（條件式）欄位。這種欄位只扣除大於門檻的孔洞，門檻分兩種設定：列元件時，依元件類型（例如牆、樓板）；列構件時，依構件所用建材的分類，不是依建材名稱（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-26.htm)）；這裡的算法沒有門檻，兩邊的淨面積可能不同。

## 輸出

- 逐道牆：ID、分組、長度、高度、毛面積、開口、淨面積、警告
- 分組合計：道數、長度、毛面積、開口面積、淨面積、未完成的道數
- 被排除的牆與原因（熱連結、不符關鍵字）
- 單位一律公尺、平方公尺，完整精度，顯示時才四捨五入

需要「依房間」整理時，配合 [zone-takeoff-archicad.md](zone-takeoff-archicad.md) 的邊界牆清單，用牆的 GUID 對應，不用座標。
