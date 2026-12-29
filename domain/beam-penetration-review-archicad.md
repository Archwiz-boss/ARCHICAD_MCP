---
type: Knowledge Entry
title: "穿梁套管檢討（Archicad）"
status: draft
generated: { by: codex, at: "2026-12-29T15:25:29Z" }
sources:
  - id: bim-beam-penetration-base
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-base.md
    title: "BIM_MCP_study 穿梁套管基礎規範"
  - id: bim-beam-penetration-rc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-rc.md
    title: "BIM_MCP_study RC 梁穿孔規則"
  - id: bim-beam-penetration-sc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-sc.md
    title: "BIM_MCP_study 鋼梁穿孔"
  - id: bim-beam-penetration-src
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-src.md
    title: "BIM_MCP_study SRC 梁穿孔"
  - id: bim-beam-penetration-algorithm
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/beam-penetration-algorithm.md
    title: "BIM_MCP_study 穿梁標註演算法"
name: beam-penetration-review-archicad
description: "檢討管線或套管穿過梁的位置與孔徑：先確認結構種類，再量距梁端、孔徑、上下淨距與相鄰孔距。使用者要檢查穿梁開孔時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [sleeve-classification-archicad.md, clash-detection-archicad.md]
  tags: [穿梁, 套管, 開孔, RC, 結構]
---

# 穿梁套管檢討（Archicad）

> **待核驗**：下面的數值是上游文件整理的檢查用預設值，不是法規條文，也不是結構設計。實際標準以本案結構技師的圖說與說明為準。

## 先確認

1. 梁是 RC、鋼梁還是 SRC。看不出來就問，不要套用 RC 的規則。
2. 哪些是大梁、哪些是小梁。
3. 梁深有沒有包含增打或面材。計算時用結構梁深。
4. 本案結構圖有沒有標準開孔圖。有的話以它為準。

## 找穿梁的位置

用 `check_collisions` 比對管線與梁，再依[套管分類](sleeve-classification-archicad.md)排除穿牆與穿板。

## RC 梁檢查值

H 是結構梁深，D 是孔的外徑，d 是孔**邊緣**到柱邊或相交梁邊緣的淨距。只適用圓孔，矩形孔直接交結構確認。

| 項目 | 大梁 | 小梁 |
|---|---|---|
| 梁端禁止開孔範圍 | d < 1.0H | d < 0.5H |
| 孔徑上限 | 1.0H ≤ d < 1.5H：H/4；d ≥ 1.5H：H/3 | d ≥ 0.5H：H/3 |
| 孔上緣到梁頂、孔下緣到梁底 | 不小於 H/3，且不小於 200 mm | 不小於 H/3，且不小於 150 mm |
| 相鄰兩孔的淨距 | 不小於兩孔徑之和 | 同左 |
| 孔到相交小梁邊緣 | 不小於小梁梁深的 0.5 倍 | 不適用 |

## 鋼梁與 SRC 梁

上游對這兩種梁的規則還沒有完成。檢討時只列出位置、孔徑與腹板關係，交給結構技師。下方保留上游草案記錄的檢討值供核驗。

## 量測要注意

- 距離量到邊緣，不量到中心。
- 梁端以柱面或相交梁的實際表面為準。梁有偏心時，用中心線加半寬推算會差好幾公分。
- 梁與牆相交時，Archicad 會依優先序裁切，讀到的幾何可能已經被切掉。以梁的設定斷面與參考線核對。

## 輸出

每個孔一列：梁 ID、孔 ID、大小梁、H、D、各項淨距、低於檢查值的項目。結論一律寫「待結構確認」。

## 上游方法對照

以下依 BIM_MCP_study 提交 `031580c` 的五份穿梁套管文件整理。表中的數值是**上游記錄的檢討值（須核驗）**，須以本案結構圖說與結構技師確認為準。

### 梁穿孔檢核基礎協議（`beam-penetration-base.md`）

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| §1.1 梁類型判斷 | `discover` | 需查梁的材質與斷面，並確認梁上柱的位置。碰撞工具只回傳元件類型與配對，無法分辨 RC、SC、SRC 或標記 `SPECIAL_CHECK`。 |
| §1.2 梁地位判斷 | `discover` | 要有梁端與結構柱的連接資料才能依上游「任一端連柱為大梁、兩端均未連柱為小梁」分類。 |
| §1.3 開孔元件識別 | `discover` | 先確認套管在本案的元件類型與長度欄位，並取得梁寬。上游以長度與梁寬差在 ±10 mm 內視為完全貫穿，短超過 10 mm 當一般碰撞，長超過 10 mm 仍視為穿梁並警告。碰撞配對不做這項判定。 |
| §1.4 排除規範 | `approximate` | 依[套管分類](sleeve-classification-archicad.md)分開掃描梁、牆與板的碰撞，再整理候選。工具不會自動排除穿牆套管，也不能證明同一套管確實貫穿梁；上游只在確定貫穿且使用者要求時重複檢核。 |
| §2 數據一致性檢核 | `discover` | 梁的參考樓層與套管樓層須相同。`check_collisions` 可先按同一 `floorIndex` 篩兩組，也可不指定樓層找候選，但不回傳每對樓層或標示衝突；須另查碰撞雙方的原始樓層欄位，確認本案對應後逐對核對。 |
| §3 檢核輸出規範 | `approximate` | 逐孔列出量測值及低於檢查值的項目，一律待結構確認；工具沒有上游的 `PASS`／`FAIL`／`WARNING`／`SPECIAL_CHECK` 判定或修正座標。 |
| §4 Phase 1 環境偵察與對齊 | `approximate` | `check_collisions` 可選擇納入熱連結元件並找元件對；沒有連結模型辨識、套管欄位探查與貫穿掃描的一體流程。 |
| §4 Phase 2 深度規則檢核 | `unsupported` | 沒有 `analyze_beam_penetration` 對應工具，無法自動逐孔量測及套用各材質的規則。 |
| §4 Phase 3 結果標記 | `approximate` | 可用已存在的屬性暫時高亮，沒有依逐孔判定結果自動紅綠標記的流程。 |
| §4 Phase 3 自動尺寸標註 | `unsupported` | 沒有量到套管外緣、柱面或相交梁面的自動標註。基礎協議此處舉孔心為例，RC 規則 §1 與標註演算法則以套管外緣為準，見上方「量測要注意」。 |
| §4 Phase 3 異常匯報 | `approximate` | 可依上方「輸出」整理低於檢查值的項目，修正方向由結構技師確認，沒有自動產出違規摘要與建議的工具。 |

### RC 混凝土梁穿孔規則（`beam-penetration-rc.md`）

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| §1 幾何限制與計算基準 | `discover` | 需取得圓孔外緣、梁寬、柱面與相交梁的實體邊緣；矩形孔交結構確認。碰撞結果沒有長度、貫穿深度或進出點，無法依套管長度小於梁寬超過 10 mm 或套管中心偏離判斷貼牆／貼板情況。實體端面演算法見下表。 |
| §2 水平淨距離檢核 | `discover` | 取得實際孔緣、梁深、梁端及相交小梁物理邊緣後，依上方 RC 梁檢查值人工比對大梁、小梁及接頭限制。 |
| §3 垂直淨距離檢核 | `discover` | 需先確認梁頂增打厚度並扣除，取得結構梁深、梁頂與梁底，再量上、下孔緣淨距。 |
| §4 相鄰套管淨距離檢核 | `discover` | 需取得同梁相鄰兩孔的中心投影距離及孔徑；中心距減兩半徑後，與兩孔徑之和比對。 |

### SC、SRC 梁穿孔規則（`beam-penetration-sc.md`、`beam-penetration-src.md`）

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| SC §1 腹板開孔基本原則 | `unsupported` | 上游記錄：孔在腹板中心區域，不得切斷翼板，D ≤ 0.6 × d_w。這裡沒有腹板、翼板幾何的穿孔檢核；上游規則尚不完整，待使用者補充。 |
| SC §2 距離與間距（待補充） | `unsupported` | 上游記錄：接頭距離 ≥ 1.0H、孔中心距 ≥ 3D。這裡沒有鋼梁專用檢核，交結構技師確認。 |
| SRC §1 鋼骨避讓原則 | `unsupported` | 上游記錄：不得碰撞內部鋼骨，靠近翼板 5 cm 以內標記 `SPECIAL_CHECK`。碰撞配對沒有包覆內鋼骨的翼板幾何或距離。 |
| SRC §2 檢核邏輯（待補充） | `unsupported` | 上游尚未提供邏輯，待使用者補充。 |

### 幾何接合與實體邊緣判定（`beam-penetration-algorithm.md`）

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| 步驟一：處理大梁本身的端點 | `unsupported` | 沒有逐面取法向量、以內積 `dot > 0.8` 過濾並在兩端找最近截斷面的工具。 |
| 步驟二：處理套管節點 | `discover` | 需先取得套管中心、孔徑及梁中心線，才能依投影扣加半徑取得兩側孔緣。 |
| 步驟三：處理正交梁節點 | `unsupported` | 沒有把相交梁實體全部頂點投影至主梁中心線、取極值定物理邊緣的工具，含熱連結亦同。 |
| 步驟四：一維降維的排隊畫線法 | `unsupported` | 沒有按各節點中心距離排序、對相鄰節點的左右緣成對畫尺寸線的工具。 |

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。
