---
type: Knowledge Entry
title: "套管分類：穿梁、穿牆、穿板（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-sleeve-classification-protocol
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/sleeve-classification-protocol.md
    title: "BIM_MCP_study MEP 套管身分識別協議"
name: sleeve-classification-archicad
description: "判斷套管或開孔穿過的是梁、牆還是樓板，並處理貼牆、貼板與資料不足的情況。做穿梁檢討或開孔清單前讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-penetration-review-archicad.md, clash-detection-archicad.md]
  tags: [套管, 穿梁, 穿牆, 穿板, 開孔]
---

# 套管分類：穿梁、穿牆、穿板（Archicad）

## 判斷順序

1. **名稱與屬性**：元件 ID、圖層或自訂屬性寫明穿梁、穿牆、穿板（或 B.O.、W.O.、F.O.）時，先採用，再用幾何核對。
2. **方向**：中心軸接近垂直的，視為穿板。
3. **相交對象**：用 `check_collisions` 找出和它相交的梁、牆、樓板。
4. **長度**：套管長度和梁寬、牆厚或板厚相差 10 mm 以內，視為穿過該構件。

| 類型 | 方向 | 相交對象 | 長度 |
|---|---|---|---|
| 穿梁 | 水平 | 梁 | 約等於梁寬 |
| 穿牆 | 水平 | 牆 | 約等於牆厚 |
| 穿板 | 垂直 | 樓板 | 約等於板厚 |

## 容易判錯的情況

- **同時碰到梁和牆**：比對長度。和梁寬相符就是穿梁；不符就列為警告，寫明原因，不可直接刪掉。
- **只有管線、沒有套管元件**：能判斷穿過什麼，但沒有長度可比，標示為「依管線推定」。
- **名稱和幾何矛盾**：兩種結果都列出，請使用者決定。
- **梁在熱連結或其他檔案**：先確認碰撞檢查有沒有包含。工具預設排除熱連結時，要在報告寫明。

## 輸出

每個套管一列：ID、分類、依據（名稱、方向、相交、長度）、相交構件 ID、信心或警告。10 mm 是上游的預設容差，可依專案調整。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。

## 上游方法對照

下表照上游 BIM_MCP_study `sleeve-classification-protocol.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案沒有套管分類的專用工具，做法是 AI 組合 `find_elements`、`get_element_table` 與 `check_collisions`；屬離線比對，沒有在 Archicad 重測。穿梁法規檢討的對照見 [beam-penetration-review-archicad.md](beam-penetration-review-archicad.md)。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 依放置方向、碰撞關係、長度與主體匹配三個維度權重評分 | `approximate` 依固定順序判斷（名稱、方向、相交、長度），沒有權重分數 | 原因不明 | |
| 方向：中心線 Z 約等於 `0` 為水平（穿梁或穿牆），Z 約等於 `±1` 為垂直（穿板） | `discover` 由使用者或屬性判斷「接近垂直」 | 還沒做 | 沒有工具讀套管中心軸向量。 |
| 第四防線：Z 向量 `> 0.8` 一律判定穿板（上游記錄的檢討值（須核驗）） | `discover` 「接近垂直」沒有門檻值 | 原因不明 | |
| 碰撞優先順序：梁、牆、板，且長度匹配 | `approximate` `check_collisions` 回傳 GUID 對與實體、淨空兩種旗標，優先順序由 AI 套用 | 軟體不同 | 上游 `archicad-adapter-boundary.md`：Archicad 的碰撞只給 GUID 對與布林值。 |
| 長度匹配：套管長度與主體厚度（梁寬）相差 `±10` mm 以內（上游記錄的檢討值（須核驗）） | `discover` 10 mm 照用；套管長度、梁寬要由屬性讀或使用者提供 | 還沒做 | 本檔寫可依專案調整。 |
| 最高優先：掃描 `開口類型`、`備註`、`描述` 的關鍵字。排除：`W.O.`、`Wall`、`穿牆`、`F.O.`、`Floor`、`穿板`、`穿地板`；保留：`B.O.`、`Beam`、`穿梁` | `approximate` 看元件 ID、圖層或自訂屬性的穿梁、穿牆、穿板字樣，先採用再用幾何核對 | 原因不明 | 上游列出的 `Wall`、`Floor`、`穿地板` 等完整字詞本檔沒有寫全。 |
| 長度不符時的排除：垂直者判穿板；與牆、板相交且長度不符梁寬者判穿牆或穿板 | `approximate` 依方向與長度表分類 | 原因不明 | |
| 第一防線：套管有 `Host` 且類別是牆或樓板就直接排除 | `unsupported` 不看宿主 | 原因不明 | Archicad 各類套管元件的宿主資訊可否讀到，未查證。 |
| 第二防線：沒有宿主時，取套管 Solid 與所有連結模型（STR、ARC）的牆、板做實體交集，有重疊就排除 | `approximate` `check_collisions`；熱連結預設不包含，要在報告寫明 | 軟體不同 | 上游 `archicad-adapter-boundary.md` 記載 Archicad 無法判定元素屬於哪個熱連結，第一版碰撞不含熱連結。可傳 `include_hotlinked` 納入。 |
| 第三防線：長度與梁寬誤差 `> 10` mm 就不具穿梁身分（`IsExcluded`） | `approximate` 列為警告 | 原因不明 | |
| 套管只與牆或板相交、沒穿梁：直接排除，不回傳、不標註 | `approximate` 仍分類列出（穿牆、穿板） | 原因不明 | 本檔的輸出是每個套管一列。 |
| 同時碰梁與牆、板：不可直接排除，交長度比對；不符就標 `EXCLUDED_WARNING`，從圖面標註剔除，但明細與報告保留並註明原因 | `approximate` 不符列為警告、寫明原因、不可直接刪掉 | 還沒做 | 沒有建立與剔除圖面標註的部分；明細與報告保留的要求相同。 |
| 實體碰撞強制化：嚴禁只用中心線偵測 | `direct` `check_collisions` 是 Archicad 的元件碰撞偵測 | 無 | 淨空旗標不等於實體碰撞。 |
| 碰撞要涵蓋所有連結模型的牆、板 | `approximate` 熱連結預設排除，可指定納入；其他檔案不在範圍內 | 軟體不同 | |
| 零容忍：仍有穿牆、穿板嫌疑的套管標 `UNIDENTIFIED` 交人工複核，不得直接標 PASS | `approximate` 名稱和幾何矛盾時兩種結果並列請使用者決定；本檔沒有 `UNIDENTIFIED` 這個狀態 | 原因不明 | |
| 平面圖標記 `● PASS`（綠）、`● FAIL`（紅），排除項不標 | `unsupported` 不在圖面建立標註 | 還沒做 | |
| 穿透長度比：多品類相交時，比各品類內穿透段長度與厚度 | `unsupported` 碰撞結果沒有長度 | 軟體不同 | 出處同上游邊界文件（不提供穿透深度與座標）。 |
| 向量對齊：穿梁長軸接近垂直梁中心線，穿板接近平行 Z 軸 | `discover` 沒有工具讀向量 | 還沒做 | |
| 直接由 Solid 量套管物理長度，不只依欄位數值 | `discover` 長度依屬性或使用者提供 | 還沒做 | |
| 幾何先行，參數校驗；兩者矛盾以幾何為準並標 `Metadata Mismatch` | `approximate` 名稱優先、再用幾何核對；矛盾時兩種都列、由使用者決定 | 原因不明 | 上游本身 2.1 節（關鍵字最高優先）和第 4 節（矛盾以幾何為準）寫法不一致；本檔不替它選，見「容易判錯的情況」。 |
| 長度欄位用語義搜尋鎖定，不預設參數名稱 | `discover` 用 `list_properties` 找，和使用者確認 | 無 | |
| （上游沒有）只有管線、沒有套管元件時依管線推定 | `direct` | 原因不明 | |
