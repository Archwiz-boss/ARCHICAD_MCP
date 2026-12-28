---
type: Knowledge Entry
title: "樓層排序通則（Archicad Story）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-floor-level-ordering
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/floor-level-ordering.md
    title: "BIM_MCP_study 樓層排序通則 v1.0"
name: floor-level-ordering
description: "Archicad Story 名稱的棟別判別、樓層記號解析與排序通則（基礎 FN/BS → 地下 → 地上與夾層 → 屋突 → 未解析），並核對名稱順序與 Archicad story index 是否一致。報表依樓層排列、10F 排在 2F 前面、判別 B-1F 與 B1F 時使用。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-numbering.md]
  tags: [樓層, 排序, story, 棟別, B1F, RF, 夾層, FN, floor-order]
---

# 樓層排序通則（Archicad Story）

解析與排序規則**完全沿用** BIM_MCP_study 的 `floor-level-ordering.md`，本檔只補 Archicad 差異。規則摘要：

1. 名稱開頭為「1～2 碼英文字母＋`-`」即為棟別前綴（`B-1F` 是 B 棟地上 1F，`B-B1F` 才是 B 棟地下 1F）。
2. 樓層記號：`FN`、`BS` 基礎；`B<n>F` 地下；`<n>F` 地上；`<n>MF` 夾層（數值 n+0.5）；`R<n>F` 屋突；`RF` 屋突頂層；其他未解析。
3. 排序鍵 `(類別, 數值)`，數值排序不得字串排序；多棟時樓層優先，再依棟別。
4. 選用前處理：中文數字、`地下一層`、`屋突一層`、`<n>層`、`屋頂`、`<n>FL`、`R<n>` 轉成標準記號；純數字一律維持未解析。

## Archicad 差異

- Archicad 的 Story 本身有 **index**（由下而上的固定順序）與標高。報表樓層順序以名稱解析為準，但工具同時回報**名稱順序是否與 story index 順序一致**；不一致通常代表樓層命名錯誤，須請使用者確認，不自行更正。
- **index 和畫面上的樓層序號可能差 1。** 樓層設定開啟「跳過 0」時，Archicad 畫面把 index 0 顯示為 1，往上依序加 1；地下層不變。`get_stories` 的 `index` 是其他工具要的 `story_index`，`shown_number` 才是畫面上看到的數字，`archicad_skips_zero` 說明專案是否開啟這個設定；Archicad 沒有回報時是 `null`，地面層以上的 `shown_number` 也是 `null`，這時只說樓層名稱，不說序號。使用者說「第 3 層」時，先用名稱確認是哪一層，再傳 `index`。
- **標高與層高以公尺回傳。** Archicad 28 實測，工作單位設為公釐、公分、公尺時，`get_stories` 的 `level_m`、`height_m` 都是同樣的公尺數值；英制單位未實測。Archicad 樓層設定畫面依專案的「工作單位」顯示（例如 `4.2` 顯示為 `4200` 公釐或 `420.0` 公分）。核對時先看專案的工作單位，換算後再比，不要把 `4.2` 和 `4200` 當成不一致。
- **改樓層高度和改標高，影響不同。** 在 Archicad 28 的樓層設定改高度，會帶動其他樓層的標高（地面以上往上推，地下往下推）；改標高只移動那一層，相鄰樓層的高度跟著變（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-33.htm)）。
- **本專案的工具不新增、刪除或修改樓層。** 使用者自己在 Archicad 新增、刪除樓層或改樓層高度時，整個復原紀錄會被清空，之前的寫入就不能再用 Ctrl+Z 退回；刪除樓層也會刪掉以它為始位樓層的元件（來源同上）。
- 指定樓層時可用 index、完整名稱或可唯一對應的別名（例如 `1樓` 對到 `1F`）。多棟專案中 `1F` 同時對到 `A-1F`、`B-1F` 屬多義，必須請使用者指定。
- 元素的樓層一律用元素本身的歸屬 story（`floorIndex`），不以標高推算。

## 驗證

- `FN → BS → B5F → B1F → 1F → 2F → 2MF → 3F → 10F → R1F → R2F → RF → 未解析`。
- `B-1F` 與 `B1F` 不合併；`A-1F` 與 `B-1F` 保留兩列。
- 跳過 0 時：B1F 為 index -1／序號 -1，1F 為 0／1，2F 為 1／2；沒有跳過時兩者相同。
- `地下一層` → `B1F`；`屋頂詳圖` 不轉；`R-1F` 是 R 棟地上 1F。
