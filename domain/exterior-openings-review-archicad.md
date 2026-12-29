---
type: Knowledge Entry
title: "外部開口檢討資料：採光與排煙（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-daylight
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/daylight-area-check.md
    title: "BIM_MCP_study 居室採光面積檢討流程"
  - id: bim-smoke
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/smoke-exhaust-review.md
    title: "BIM_MCP_study 排煙檢討"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（openingRelations、zoneRelations）"
name: exterior-openings-review-archicad
description: "從 Archicad 取得各 Zone 的外部門窗證據，供居室採光與排煙有效開口的設計檢討：哪些開口算外部、怎麼判斷、面積與高度帶怎麼算，以及為什麼結果一律是待核驗資料而不是合規結論。使用者要檢討採光、排煙窗、無窗居室時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [wall-interior-exterior-candidates.md, zone-takeoff-archicad.md, archicad-terminology-map.md]
  tags: [daylight, smoke exhaust, 採光, 排煙, 無窗居室, regulation, pending]
---

# 外部開口檢討資料：採光與排煙（Archicad）

## 邊界（先讀）

本方法**只取得資料**，不判定合規。比率、適用用途、豁免、要用哪一種面積，都要依適用法源與專業人員核驗。結果的狀態一律是「待核驗」，報告中不可寫「符合法規」。

## 什麼算外部開口

Archicad 的牆沒有可靠的「外牆」屬性。本方法用兩個訊號判斷：

1. 開口所在的牆，沿線的 Zone 都在同一側，不論有幾個（見 [wall-interior-exterior-candidates.md](wall-interior-exterior-candidates.md)）；
2. 開口兩側只有一側有 Zone。

| 兩個訊號 | 結果 |
|---|---|
| 都成立 | 外部開口候選 |
| 只成立一個 | 不確定，列出但標示 |
| 都不成立 | 內部開口，不列入，只計數 |

Archicad 把兩側都回報為同一個 Zone 的開口，判斷條件不變，在該 Zone 最多只算一次面積，並另外列在 `same_zone_both_sides`，附 GUID、寬、高、面積與所屬 Zone，請使用者確認。清單最多 300 筆，總數看 `count`。

這份清單**不代表已經計入**。`skipped_as_interior` 只說明上表的篩選結果：true 是歸為內部開口，沒有計入；false 是留在候選，有沒有計入還要看尺寸和高度帶：

- 缺寬或缺高：開口面積沒有計入，高度帶面積留空。
- 尺寸完整但在高度帶外：計入開口面積，高度帶面積是 0。
- 缺窗台高度、牆底，或牆在另一樓層而缺樓層標高：該開口的高度帶面積留空並附警告。
- 讀不到 Zone 頂部標高，或讀到的不是明確的有限數值（例如 NaN、含逗號的 `1,000`）：這個 Zone 的頂部與各開口的高度帶面積都留空並附警告。

只要有一樘算不出來，整區的 `band_area_m2` 與 `band_ratio` 就留空，表示未知，**不是 0**。算得出來的部分另外放在 `band_area_known_m2`，`band_openings_unknown` 是算不出來的樘數；報告要寫明只算了部分。

開口依自己的始位樓層篩選。可能漏算的開口不計入，另外列在 `other_story_openings` 並附警告，請使用者確認。`reason` 說明原因：

- `related_zone`：始位樓層是別層，但 Archicad 把它關聯到這一層的 Zone。
- `reaches_zone_height`：始位樓層是別層，高度伸進這一層 Zone 的高度範圍超過 0.01 m。這裡只比高度，沒有比平面位置，所以也可能列出和這些 Zone 無關的開口。
- `no_zone_relation`：始位樓層是這一層，所在的牆屬於別層，而且兩側都沒有 Zone。常見原因是牆只在自己的始位樓層顯示。

Zone 的高度範圍由底部偏移到 Archicad 顯示的頂部標高，和下方「高度帶」用同一個頂部。讀不到頂部標高時，改用「底部偏移 + 高度」：確定伸進這個範圍的仍列入；在這個範圍以上、上限以下的無法確定。上限取較高的一個：上方最近的樓層線，或「底部偏移 + 高度 + 地板厚度」（地板厚度讀得到且大於 0 時才用）。這裡有一個假設：頂部讀不到時，假設 Zone 頂部不會超過這個上限，所以超過上限的別層開口不列入，也不計數。上方沒有樓層，或樓層標高讀不到時，不設上限：確定伸進「底部偏移 + 高度」的仍列入，這個範圍以上的都算無法確定。Zone 高度也缺時沒有確定範圍，底部以上的都算無法確定。Zone 缺底部偏移時以 0 計算並附警告。

別層開口缺高度、窗台高度、牆底或樓層標高，或因為缺 Zone 頂部標高而無法確定時，樘數記在 `height_unknown` 並附警告。

始位樓層是這一層、兩側都沒有 Zone，而所在的牆讀不到的開口，無法判斷是不是 `no_zone_relation`，樘數記在 `wall_story_unknown` 並附警告。

Zone 本身讀不到時，不知道屬於哪一層，結果沒有它，別層開口也沒有和它比對；數量記在 `unreadable.zones` 並附警告。

開口本身讀不到時，不知道屬於哪一層，結果與這份清單都沒有它；樘數記在 `unreadable.openings` 並附警告。

這份清單只是提醒。它需要的資料讀取失敗，或因為 Zone 讀不到而沒有任何 Zone 可以比對時，開口面積等主要結果照常提供，`other_story_openings` 的樘數與清單留空（不是 0），`not_checked` 與警告寫明原因。Zone 頂部標高讀取失敗時，仍依上述方式判斷並附警告。Zone 是否在隱藏圖層的檢查讀取失敗時，也只附警告。

開口兩側都沒有 Zone 的不列入面積，樘數記在 `openings_without_zone`。帷幕牆板與天窗目前不在範圍內，要另行處理。

## 面積

- **開口面積** = 寬 × 高（標稱尺寸）。這不是玻璃面積，也不是可開啟面積；需要時要另外取得並標示來源。
- **比率** = 外部開口面積合計 ÷ Zone 多邊形面積。面積定義要和法源要求的一致，不一致時另外說明。
- 有指定法定比率時，回報「低於指定值」的旗標，仍是待核驗資料。

## 高度帶（排煙用）

排煙檢討常只計天花板下某個高度帶內的開口。本方法以 Zone 頂部代替天花板：

- Zone 頂部 = Archicad 內建屬性「相對於始位樓層的頂部標高」（`General_TopElevationToHomeStory`），已包含地板厚度
- 開口底部 = 所在牆的始位樓層標高 + 牆的底部偏移 + 窗台高度 − 這一層的標高
- 兩者都以這一層的標高為 0。牆和 Zone 的始位樓層不同時，用 Archicad 的樓層標高換算；缺標高就留空。這項換算只在公制專案實測，英制專案未實測
- 高度帶內面積 = 寬 × 開口與「Zone 頂部往下指定距離」區間的重疊高度

Zone 高度由地板完成面量起，不含地板厚度。只用「底部偏移 + 高度」會低估頂部，差距等於地板厚度，高度帶也跟著偏低。頂部標高已在 Archicad 28 用 3D 範圍核對。

窗台高度由牆底量起，這點已在 Archicad 28 用六種直牆窗戶案例核對：錨定方式（窗台或窗楣，對牆底、牆頂或樓層）、牆底與牆高改變之後，以及牆的始位樓層比 Zone 低一層的情況，都和專案標高換算的結果相同。Archicad 介面可以選擇不同的錨點，畫面上的數值不一定由牆底量起。門、斜牆與牆頂連結上一樓層的牆，沒有做這項核對。

Zone 頂部不一定等於實際天花，報告要寫明這個假設。

## 上游記錄的檢討值（須核驗）

BIM_MCP_study 的方法曾使用：住宅居室採光面積不小於樓地板面積 1/8；排煙以天花板下 80 cm 內的有效開口檢討。這些只是設計檢討的輸入值，使用前要核對現行條文與專案條件。

## 輸出

- 每個 Zone：號碼、名稱、面積、外部開口清單（含判斷依據）、開口面積合計、比率、高度帶面積與比率、警告
- 兩側是同一個 Zone 的開口清單
- 始位樓層不同而沒有計入的開口
- 被略過的內部開口數、讀不到的數量
- 狀態：待核驗

## 區域圖層要顯示

**區域**的圖層隱藏時，門窗的兩側會少掉該區域，Archicad 也不會報錯，門窗看起來就不屬於任何區域（AC28 實測）。工具會檢查區域圖層並在 `warnings` 提醒；看到提醒就先請使用者顯示區域圖層再重跑，不可直接使用數字。只隱藏牆、門、窗的圖層沒有影響，數量與顯示時相同（AC28 實測）。
