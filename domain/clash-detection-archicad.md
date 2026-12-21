---
type: Knowledge Entry
title: "碰撞檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-clash
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/mep-csa-clash-detection.md
    title: "BIM_MCP_study MEP vs CSA 碰撞偵測流程 SOP（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界 第 3 節 B"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetCollisions）"
name: clash-detection-archicad
description: "Archicad 兩組元件之間的碰撞檢查：依元件類型分組、可限定樓層、排除熱連結，只回報 GUID 配對與本體／淨空碰撞旗標，依柱＞梁＞樓板＞屋頂＞牆排序。使用者要查碰撞、干涉、管線穿梁穿牆時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-21"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md, archicad-terminology-map.md]
  tags: [clash, collision, 碰撞, 干涉, 穿梁, 穿牆, GetCollisions]
---

# 碰撞檢查（Archicad）

## 和 Revit 版的差別

Revit 版把管線抽成中心線、和結構實體求交，能算出穿透長度與出入口座標。Archicad 的 `GetCollisions` 只回答「這兩個元件有沒有碰到」，外加兩個旗標：

| 旗標 | 意思 |
|---|---|
| 本體碰撞 | 兩個元件的實體重疊 |
| 淨空碰撞 | 碰到的是元件的淨空區（例如設備的維修空間），本體不一定重疊 |

**所以本方法不估算穿透深度、體積或座標。** 需要那些數字時，要另外讀幾何，不在本條目範圍內。

## 步驟

1. **界定範圍（先問使用者）**：第一組與第二組各是哪些元件類型（例如梁、柱 對 牆、樓板；或管線類 對 結構類），要不要限定樓層，熱連結內的元件要不要算。
2. **取元件**：依類型列出兩組元件，讀樓層與 Element ID。不在指定樓層的、讀不到的，分開計數回報。
3. **熱連結預設排除**：熱連結內的元件屬於別的檔案，改不了，也常和主檔重複。只有使用者要求時才納入，並在報告標示。
4. **控制規模**：每組超過 3000 個元件時停止，請使用者縮小樓層或類型。第一組分批送出，第二組整組比對。
5. **容許值**：預設用 Tapir 的預設值。使用者指定體積容許值、表面檢查或表面容許值時，三個欄位要一起送（Tapir 規定給了就三個都要）。
6. **整理結果**：
   - 同一對元件只算一次（兩組有重疊類型時，A×B 與 B×A 是同一對；自己和自己不算）。
   - 依「柱 ＞ 梁 ＞ 樓板 ＞ 屋頂／薄殼 ＞ 牆」排序，同級中本體碰撞排在淨空碰撞前。
   - 統計各類型配對的數量，以及被撞最多次的元件。

## 輸出

- 總數、本體碰撞數、只有淨空碰撞的數量
- 類型配對統計（例如「Beam × Wall：12」）
- 碰撞配對清單：兩邊的類型、Element ID、GUID、旗標
- 被排除的元件數：其他樓層、熱連結、讀不到

## 判讀注意

- 樓板和牆、梁和柱在接合處常有建模上的正常重疊，這類結果數量多但不一定是問題。先看類型配對統計，再決定要細看哪一類。
- 碰撞結果只代表模型狀態，不代表施工時一定衝突，也不代表沒有回報的地方一定沒問題（例如元件放錯樓層或被排除）。
- 要在畫面上看到結果，可以把清單交給高亮工具（見 [element-highlight-by-value.md](element-highlight-by-value.md)），用完記得清除。
