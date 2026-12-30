---
type: Knowledge Entry
title: "碰撞檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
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
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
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

## 不會列出的情形

Archicad 用**套用過接合**的模型判斷碰撞。兩道交叉的牆，圖層交集群組相同時會自動接合，重疊的部分已經清掉，所以不算碰撞。Archicad 28、Tapir 3.2.0 實測：

| 兩道牆 | 結果 |
|---|---|
| 交叉，圖層交集群組相同 | 不列出，容許值調小也一樣 |
| 交叉，圖層交集群組不同 | 列出，本體碰撞 |
| 同一條線上重疊，圖層交集群組相同 | 列出，本體碰撞 |

- 「0 對」不代表沒有交叉的牆。要找交叉或畫重的牆，另外在平面圖或 3D 檢查。
- 這是 Archicad 的判斷方式，不是工具漏讀。工具的判斷沒有因此改變。
- 其他會自動接合或做實體運算的元件組合沒有逐一測過。
- 依 Tapir 3.2.0 的指令說明，不論前景是哪個視窗，都用平面圖的狀態計算，包含牆的接合與依優先度的切割（只實測過平面圖在前景）。

## 判讀注意

- 樓板和牆、梁和柱在接合處常有建模上的正常重疊，這類結果數量多但不一定是問題。先看類型配對統計，再決定要細看哪一類。
- 碰撞結果只代表模型狀態，不代表施工時一定衝突，也不代表沒有回報的地方一定沒問題（例如元件放錯樓層、被排除，或上面說的接合）。
- 要在畫面上看到結果，可以把清單交給高亮工具（見 [element-highlight-by-value.md](element-highlight-by-value.md)），用完記得清除。

## 上游方法對照

下表照上游 BIM_MCP_study `mep-csa-clash-detection.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。上游另一份 `archicad-adapter-boundary.md` 第 3 節 B 是上游自己對 Archicad 的降級決定，相關處一併註明。概念上的差別見上方「和 Revit 版的差別」，不重複。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 架構：以 CSA 為主模型連結 MEP；管線抽中心線、結構保持實體，線穿實體即碰撞（Curve-to-Solid） | `approximate` | 軟體不同（Revit 可取連結模型幾何自行求交；`GetCollisions` 只回 GUID 配對與旗標） | 兩組都依元件類型從目前專案取得，判斷交給 Archicad。 |
| 1.1 確認連結模型，記錄 LinkInstanceId | `approximate` | 軟體不同（Revit 的連結模型；Archicad 是熱連結） | 沒有連結清單步驟。熱連結內的元件預設排除。 |
| 上游 Archicad 邊界：第一版碰撞檢查不包含熱連結元件（當時指令看不出元件屬於哪個熱連結） | `approximate` | 刻意改（Skill 對照盤點 2a 補充：Tapir 3.0 的 `GetDetailsOfElements` 有 `hotlinkId`） | 預設排除，使用者要求 `include_hotlinked` 才納入。 |
| 1.2–1.3 偵察 MEP 品類、系統類型與管徑分佈 | `unsupported` | 還沒做 | 只讀元件類型、Element ID、樓層與熱連結，不讀系統與管徑。 |
| 1.4 確認 CSA 各品類數量 | `approximate` | 原因不明 | 結果回報兩組各自的數量與被排除數，沒有事前清點步驟。 |
| 2. 界定 MEP 品類與 CSA 對象 | `direct` | 無 | 使用者指定兩組元件類型。 |
| 2. 界定 MEP 系統（消防、冰水、排水）與最小管徑門檻（範例 ≥ 100 mm） | `unsupported` | 還沒做 | 上游記錄的檢討值（須核驗）。 |
| 2. 界定樓層範圍（全部／1F–5F） | `approximate` | 原因不明 | 只能全部或單一樓層，依元件的始位樓層判斷；跨樓層的牆、柱只算在始位樓層。 |
| 3.1 `detect_clashes`：BoundingBox 粗篩、最多 1000 筆 | `approximate` | 原因不明 | 每組上限 3000 個元件，第一組每 200 個一批；總數全部計算，清單預設回 200 筆、最多 500 筆。上游的值為上游記錄的檢討值（須核驗）。 |
| 3.1 回傳 MEP 的系統、管徑、類型，CSA 的類別、類型、厚度 | `approximate` | 原因不明 | 只回元件類型、Element ID、GUID。 |
| 3.1 回傳入口／出口座標、貫穿長度、方向向量、截面積、佔用體積 | `unsupported` | 軟體不同（`GetCollisions` 不回幾何） | 本方法不估算。 |
| 3.1 依系統、依結構類型分組統計 | `approximate` | 原因不明 | 有類型配對統計 `by_type_pair` 與被撞最多的元件 `most_hit`。 |
| 4.1 統計摘要：總碰撞數、涉及管線數、涉及結構數 | `approximate` | 原因不明 | 有總數、本體與淨空數；沒有涉及元件數的摘要欄。 |
| 4.2 系統熱點分析 | `unsupported` | 還沒做 | 不讀系統。 |
| 4.3 嚴重度排序：柱 > 樑 > 板 > 牆 | `direct` | 無 | 同一順序；本專案另把屋頂、薄殼排在板與牆之間，其他類型（如物件、管線類）排在最後。 |
| 4.4 貫穿深度 > 500 mm 特別標示 | `unsupported` | 軟體不同（沒有深度資料） | 上游記錄的檢討值（須核驗）。 |
| 5.1 依 CSA 類別上色：柱紅 (255,80,80)、樑橘 (255,165,0)、板黃 (255,220,0)、牆藍 (70,130,255)；另有依系統、依嚴重程度 | `unsupported` | 還沒做 | `highlight_elements_by_value` 只能依屬性值配固定色盤，不能依碰撞結果上色。 |
| 5.2 匯出 CSV／報表（序號、系統、管徑、類別、厚度、貫穿長度、座標、兩邊 ID） | `unsupported` | 還沒做 |  |
| 5.3 逐筆選取並跳轉到碰撞位置 | `unsupported` | 還沒做 |  |
| 注意：大型模型（500+ 管 × 200+ 牆）建議開粗篩 | `approximate` | 原因不明 | 改用每組 3000 個上限，超過就停下請使用者縮小範圍。上游記錄的檢討值（須核驗）。 |
| 注意：連結模型座標自動套用 Transform；BEP 須用原點到原點 | `unsupported` | 軟體不同（熱連結的放置方式） | 沒有座標校核步驟。熱連結放置錯位時本方法不會發現。 |
| 排除範圍：不含管件（Fittings）碰撞與 MEP 內部碰撞 | `approximate` | 原因不明 | 工具不自動排除；使用者指定的類型就是檢查範圍，兩組給同類型時會檢查彼此。 |
| 後續：碰撞報表用於套管放樣清單 | `approximate` | 原因不明 | 沒有報表匯出；套管與穿梁另見 `sleeve-classification-archicad.md`、`beam-penetration-review-archicad.md`。 |
| 上游 Archicad 邊界：`settings` 一旦給定，體積容許值、表面檢查、表面容許值三者必填（`0.001`／`false`／`0.001`） | `direct` | 無 | 給任一項就三項一起送。上游記錄的檢討值（須核驗）。 |

Archicad 的接合會讓交叉的牆不列出（見上方「不會列出的情形」），這是上游 Revit 方法沒有寫到的限制。
