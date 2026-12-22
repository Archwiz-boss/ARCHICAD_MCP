---
type: Knowledge Entry
title: "結構圖與模型逐層比對（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-archicad-structural-dwg-sync
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-structural-dwg-sync.md
    title: "BIM_MCP_study Archicad 結構 DWG/DXF 逐層同步與檢核"
name: structural-dxf-compare-archicad
description: "新版結構 DXF 和既有 Archicad 柱梁板逐層比對，列出新增、移除、位置與尺寸改變，預設只出報表。收到新版結構圖時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [dxf-column-beam-import-archicad.md, ifc-structural-review-archicad.md, model-consistency-archicad.md]
  tags: [結構圖, 版次比對, DXF, 柱, 梁]
---

# 結構圖與模型逐層比對（Archicad）

## 和翻模的差別

[DXF 柱梁翻模](dxf-column-beam-import-archicad.md)是第一次把圖變成模型。這份是模型已經有了，收到新版結構圖時找出差異。預設不改模型。

## 開始前

1. 一次只比一層，樓層由使用者確認，不從圖面排版猜。
2. 記錄圖檔名稱、版次、日期與圖層。
3. 確認單位：讀 DXF 的單位設定，再用圖上的已知尺寸核對。不確定就停下來問。
4. 用至少兩個控制點（例如軸線交點）對位。圖面可能旋轉時用三個。對位誤差超過 5 mm 就停止。

## 比對

1. 圖面端用 `read_dxf_columns`、`read_dxf_beams` 讀取；模型端用 `find_elements` 列出元件，位置與尺寸要並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements` 讀取。樓板目前沒有讀 DXF 的工具，人工核對。
2. 兩邊都換成公釐、同一個座標再比較。原始值要保留，不可只留取整後的值。
3. 有柱號、梁號就先用編號配對，再用位置。一個對到多個候選時列為「不明」，不要自動選最近的。
4. 梁兩端點互換，視為同一條梁。

| 結果 | 條件 |
|---|---|
| 新增、移除 | 只有一邊有 |
| 位置改變 | 平面距離差超過 5 mm |
| 尺寸改變 | 寬或深差超過 5 mm |
| 高程改變 | 高程差另外列，不混進平面距離 |
| 沒有改變 | 都在容許值內 |
| 不明 | 多個候選或資料不足 |

5 mm 是上游的初始檢查門檻，不是結構允收公差。

## 報告與後續

- 報告寫明圖檔、版次、樓層、單位、對位誤差、忽略的圖層與推定的欄位。
- 使用者確認差異後，再決定手動修改，或分批走[批次寫入閘門](guarded-batch-write-archicad.md)。
- 元件 ID 可能重複，不要當成唯一識別，用 GUID 對應。
- 結果可用於協調與內部檢查，不可用於結構分析、簽證或施工放樣。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
