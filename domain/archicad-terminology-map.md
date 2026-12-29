---
type: Knowledge Entry
title: "Revit → Archicad 名詞與資料對照"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-terminology-map
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-terminology-map.md
    title: "BIM_MCP_study Archicad 名詞與資料對照（AC28 實測）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: archicad-terminology-map
description: "Revit 名詞對應到 Archicad 的說法、資料由哪一套系統擁有、數值的單位基準，以及 Zone 面積能用在哪裡。把 Revit 的 Skill 或需求轉成 Archicad 做法、或要讀 Archicad 數值做計算時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md, model-consistency-archicad.md, zone-numbering.md]
  tags: [terminology, mapping, units, property, zone-area, 名詞對照, 單位, 面積]
---

# Revit → Archicad 名詞與資料對照

本條目改寫自 BIM_MCP_study 的同名檔案，實測數字都是上游在 AC28 的紀錄，本 repo 尚未在實機重現。工具名稱改成本 repo 的 MCP 工具。

## 1. 核心名詞

| Revit | Archicad | 對應程度 | 注意 |
|---|---|---|---|
| `ElementId` | Element GUID | **不可互換** | 格式不同，不可跨軟體傳遞、比較或混在同一份資料裡。不同 Archicad 執行個體（port）的 GUID 也不可混用。 |
| Category | Element Type ／ Classification | 近似 | Element Type 決定能呼叫哪些指令；Classification 是另一套語意分類。 |
| Room | Zone | 近似 | 邊界計算、標籤與分類邏輯都不同。兩邊的面積都不是法規面積，見第 4 節。 |
| Level | Story | 近似 | 樓層歸屬與高程行為不同。名稱排序見 [floor-level-ordering.md](floor-level-ordering.md)。 |
| Family | Library Part ／ 工具原生元件 | **無 1:1** | 先問使用者要的是幾何、可重用內容，還是分類，不要去找 Family 容器。 |
| Parameter | Property ／ Attribute ／ GDL 參數 | **無 1:1** | 先確認資料由哪一套系統擁有，見第 2 節。 |
| Material | Building Material ＋ Surface | **無 1:1** | 結構組成與外觀是兩種不同的 Attribute。 |
| Revit Link | Hotlink Module | 近似 | 熱連結內元素的歸屬不一定查得到。 |
| View | View Map 項目 ／ Saved View | 近似 | 分清楚「當下的視窗」與「存起來的視圖設定」。 |
| Sheet | Layout | 近似 | 走 Layout Book。 |
| Title Block | Master Layout 內容 | 近似 | Layout 套用 Master Layout，不是圖框 Family 的實例。 |
| View Template | Saved View 的設定組合 | **無 1:1** | 圖層組合、模型視圖選項、圖形覆寫、整修狀態、比例是分開設定的。 |

## 2. 資料歸屬：先問「誰擁有這筆資料」

Revit 把元件資料幾乎都收進參數。Archicad 拆成四套系統，各用不同指令查。**查錯系統會拿到空結果，空結果看起來就像資料不存在。**

| 系統 | 存放內容 |
|---|---|
| Property | 元件層級的值，分內建與自訂 |
| Classification | 元件被歸入的分類體系 |
| Attribute | 專案層級的具名資源：圖層、線型、填充、複合結構、表面、斷面、畫筆組、Zone 類別、建築材料等 |
| Library Part 參數 | 物件、門、窗、燈具的 GDL 參數 |

三條 Revit 沒有的規則：

1. **Property 能不能用，由元件的分類決定。** 專案裡有這個 property，元件上仍可能不適用，讀回來是空值。上游實測：把門窗群組的面積 property 讀在 Zone 上，回傳空值，回應中沒有欄位區分「沒有值」和「不適用」。空值不可當 0，也不可直接報成缺資料。Archicad 28 實測可以分辨未定義、空白與不適用，做法見 [element-query.md](element-query.md) 的「錯誤與空值」。
2. **不要手打 property 名稱。** 先用 `list_properties` 依關鍵字找到定義，再用 `get_element_table` 讀值。內建 property 用 `BuiltIn:<非在地化名稱>` 指定，不受介面語言影響。
3. **單一指令回錯，不等於 property 不存在。** 上游實測同一批 property，一支指令回「不支援此屬性定義」，另一支能完整解析。

## 3. 數值與單位 ⚠️ 會靜默算錯

Archicad 的數值有兩種回傳方式：

| 方式 | 回傳內容 | 單位 |
|---|---|---|
| 顯示字串（預設） | 依專案「計算單位」格式化的字串，可能帶單位符號，小數位數來自專案設定。不等於元件設定畫面，那裡用的是工作單位 | 專案計算單位 |
| SI 數值（Tapir `useSIUnits`） | 公尺、平方公尺、立方公尺；**角度是度，不是弧度**（Archicad 28 實測） | 長度、面積、體積為 SI |

上游實測：同一個 Zone 的面積 property 宣告型別是 Real，預設回傳卻是 `'3.46'` 這種字串；同一面牆的傾斜角，幾何層回 `1.570796327`（弧度），屬性層回 `"90°"`。角度要看來源：屬性值用度，元件幾何（`GetDetailsOfElements`）與有型別的屬性讀值（`GetTypedPropertyValuesOfElements`）用弧度。

規則：

- **計算、分組、比較一律用 SI 數值。** 本 repo 的 `get_element_table`、上色與一致性檢查都預設帶 `useSIUnits`。顯示字串只拿來給人看。
- **不可把顯示字串當數字運算或分組。** 兩個不同的值可能格式化成同一個字串而被併成一組。
- **BIM_MCP_study 的算量方法多以 mm 計算。** 把 Archicad 的公尺值直接代進那些公式會差 1000 倍，而且不會有任何錯誤訊息。
- **Archicad 的「工作單位」是第三種設定**，用在對話框與輸入時的顯示。Archicad 28 實測，切換它不會改變 SI 的長度與角度，也不會改變公制下的樓層公尺數值；面積、體積與英制樓層未實測。同一個長度在畫面上可能是公釐、API 回公尺，角度的小數位也可能不同，核對時先換算。使用者說「我的專案是公分」通常是指它。
- **離開本層的每一個數字都要附單位。** 沒有單位的數字不算證據。

## 4. Zone 面積能用在哪 ⚠️ 讀得到 ≠ 可以用

這條邊界是建築專業判斷，不是 API 限制，越界時不會有錯誤訊息。

**建模約定要先定好。** Zone 算總面積還是淨面積、邊界抓牆心還是完成面、含不含柱，都要在建模時統一。Archicad 同時有好幾個像「面積」的屬性（計算面積、被測量的面積、縮小面積…），上游實測同一個 Zone 一個是 `'49.95'`、另一個是 `'53.34'`，一個專案 42 個 Zone 中有 36 個不一致。這些欄位的計算口徑不同，數字不同不一定是建模錯誤；但要用哪一個，必須在建模時就約定好，不要等到做報表才挑。用 `check_zone_area_definitions` 先找出不一致，見 [model-consistency-archicad.md](model-consistency-archicad.md)。

**可以用在：** 初步規劃時大致判斷容積、建蔽率是否明顯超出法規值。

**不可以用在：**

- 建照申請的面積依據。送審面積要用面積單線圖與計算式逐項證明，不能拿模型的 Zone 面積代替。
- 直接當容積率、建蔽率的結果。那兩者各有計入、折減、免計的規則，不等於 Zone 面積加總。
- 把「初步判斷沒有超過」寫成「符合法規」。

### 面積的捨入：先逐項四捨五入，再加總

這條規則和使用哪套軟體無關：

1. 面積單線圖的長度取圖面上顯示的長度，以公尺標示，至少三位小數。
2. 一個形狀一條計算式，結果為平方公尺。
3. 每條計算式的結果**各自**四捨五入到小數點後兩位。
4. 再把各項的顯示值加總。

不可把原值直接加總，結果會和依規範做的面積計算表對不上。SI 數值的高精度在這裡不是優點。

### 輸出 Zone 面積時必須載明

用的是哪一個面積屬性、Zone 的建模約定、這份數字的適用範圍。缺一項，下游就可能把它當成它不是的東西使用。
