---
type: Knowledge Entry
title: "以 Zone 為基礎的數量計算"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-qto
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/quantity-takeoff-excel.md
    title: "BIM_MCP_study 數量計算 Excel 共通方法（Revit 版）"
  - id: bim-scaffold
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/scaffold-takeoff.md
    title: "BIM_MCP_study 施工架算量（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetDetailsOfElements、GetRelationsOfElements）"
name: zone-takeoff-archicad
description: "以 Archicad Zone 為基礎的數量計算共通方法：逐區保留來源、周長、面積、高度、邊界牆與邊界上的門窗，推出踢腳、內牆粉刷、室內施工架，每個數字都附算式與來源。使用者要算踢腳、粉刷、空間表、室內施工架時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [archicad-terminology-map.md, opening-count-by-zone.md, partition-takeoff-archicad.md, floor-level-ordering.md]
  tags: [takeoff, 數量計算, 踢腳, 內牆粉刷, 施工架, zone, perimeter]
---

# 以 Zone 為基礎的數量計算

## 目的

重點不是把數字填進表格，而是讓每個數字都回答三件事：來源元件是什麼、為什麼屬於這個 Zone、算式怎麼來的。

## 逐區基礎紀錄

每個 Zone 先建一筆可稽核的紀錄，再推算各工項：

| 欄位 | 來源 |
|---|---|
| 號碼、名稱、樓層 | Zone 本身 |
| 面積、周長 | Zone 多邊形：含弧邊、扣除開孔；周長包含開孔邊 |
| 外框尺寸（X、Y） | 多邊形頂點的範圍 |
| 高度 | Zone 設定裡的高度。**不是量到的天花高度**，報告要寫明 |
| 邊界牆 | Zone 與牆的邊界關係，含每段牆貼著 Zone 的長度 |
| 邊界上的門窗 | 見下方「開口扣除」 |
| 警告 | 缺高度、沒有邊界牆、門窗缺尺寸、外框遇到弧邊等 |

全程保留完整精度，只在顯示時四捨五入。不要在相乘前先捨入，也不要用「面積 ÷ 周長」反推高度。

## 面積要先選定定義

Zone 多邊形的面積是幾何面積。Archicad 另有計算面積、被測量的面積等屬性，彼此可能不同（見 [archicad-terminology-map.md](archicad-terminology-map.md) 第 4 節）。需要用 Archicad 的面積屬性時，同時讀出來並列；加總前先確定用哪一個，並在報告中寫明。

Archicad 28 的 Zone 設定列出 Measured、Measured Net、Reduced、Calculated 四種面積，計算口徑不同，數字本來就可能不同（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/150_UserInterfaceToolSettings/150_UserInterfaceToolSettings-7.htm)）。Zone 偏好設定也會影響這些面積，見下方；它和工具的開口扣除是兩回事。

四種面積的差別（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/060_ElementParameters/060_ElementParameters-31.htm)）：

- **Measured**：Zone 多邊形的總面積；Zone 延伸到牆的參考線時，會含到參考線為止的牆。
- **Measured Net**：不含邊界牆，也不含 Zone 裡設為 Zone Boundary 的構件。
- **Reduced**：Measured Net 再依 Zone 偏好設定扣除牆、柱、填充與低天花板。
- **Calculated**：Reduced 再依 Zone 設定裡的 Reduce by 百分比扣減。

面積對不上時，請使用者先看 Zone 設定的面積計算面板：Area Subtraction 分開列出牆／帷幕牆／柱、填充、低天花板各扣了多少，只能看不能改。用參考線方式建立的 Zone 另有 Gross／Net 選項，它只改平面圖上的多邊形顯示，不改面積（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/150_UserInterfaceToolSettings/150_UserInterfaceToolSettings-7.htm)）。

核對時一併確認 Zone 偏好設定（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-27.htm)）：

- **門窗凹入**：門與窗可以分別啟用，門檻有最小深度與最小面積；兩個門檻都使用時，才需要選 AND 或 OR。凹入如何影響面積，兩個官方頁的說法不同：[Zones Preferences](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-27.htm) 說符合條件的門或窗凹入會計入 Zone；[Zone Tool Settings](https://help.graphisoft.com/AC/28/INT/_AC28_Help/150_UserInterfaceToolSettings/150_UserInterfaceToolSettings-7.htm) 的 Reduced Area 段說依同一偏好扣除牆凹入（wall recesses）。哪些面積欄位會增減、工具讀到的值會不會跟著變，都未實測。
- **牆、帷幕牆、柱**：超過最小面積才扣，並可設定扣除百分比。只對 Relation to Zones 設為 Reduce Zone Area Only 或 Subtract from Zones 的構件有效；設為 Zone Boundary 的構件在 Measured Net 就已經排除。
- **低天花板**：最多設兩個高度界線，各有自己的扣除百分比。

改過 Zone 的計算設定後，請使用者先在 Archicad 執行 Design > Update Zones，再核對面積（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/040_ElementsVB/040_ElementsVB-145.htm)）。更新前後工具讀到的值是否不同，還沒有實測。

移動牆之類的設計修改後，自動建立的 Zone 也不會自己調整，同樣要執行 Update Zones。手動建立的 Zone、圖層鎖定的 Zone，以及邊界不再封閉的 Zone 無法更新，Update Zones 視窗會標示出來，要先處理再採用數字（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/040_ElementsVB/040_ElementsVB-147.htm)）。

## Zone 不可重疊

同一個位置有兩個 Zone 時，兩個都會計入，合計就會偏大。工具會提醒並列出每一對的共用面積、各自的高度與面積。先請使用者確認哪一個是多出來的，刪除或排除後再採用合計。兩個 Zone 名稱相同時，關鍵字無法只排除其中一個，要先在 Archicad 改名或刪除。高度和同樓層其他 Zone 不同，常是線索，但不可自行決定刪哪一個。相鄰的 Zone 只重疊一點點邊緣時不列。

## 開口扣除：先證明宿主

一樘門窗只有同時符合兩個條件，才從某個 Zone 扣除：

1. 它的兩側 Zone 之一是這個 Zone；
2. 它所在的牆是這個 Zone 的邊界牆。

只符合第一項的（例如門開在 Zone 內部的隔間牆上），列在「不在邊界上的門窗」，不扣除。不可用距離最近、同樓層或座標接近來推定歸屬。

同一樘門窗在同一個 Zone 只扣一次。兩側是不同 Zone 時，各自依上面兩個條件扣除。

因為樓層而可能漏扣的門窗不會扣除，另外列在 `other_story_openings` 並附警告，採用數量前先請使用者確認。`reason` 說明原因：

- `related_zone`：始位樓層是別層，但 Archicad 把它關聯到這一層的 Zone。
- `reaches_zone_height`：始位樓層是別層，高度伸進這一層 Zone 的高度範圍超過 0.01 m。這裡只比高度，沒有比平面位置。
- `no_zone_relation`：始位樓層是這一層，所在的牆屬於別層，而且兩側都沒有 Zone。

Zone 的高度範圍由底部偏移到 Archicad 顯示的頂部標高（含地板厚度）。讀不到頂部標高時，改用「底部偏移 + 高度」：確定伸進這個範圍的仍列入；在這個範圍以上、上限以下的無法確定。上限取較高的一個：上方最近的樓層線，或「底部偏移 + 高度 + 地板厚度」（地板厚度讀得到且大於 0 時才用）。這裡有一個假設：頂部讀不到時，假設 Zone 頂部不會超過這個上限，所以超過上限的別層門窗不列入，也不計數。上方沒有樓層，或樓層標高讀不到時，不設上限：確定伸進「底部偏移 + 高度」的仍列入，這個範圍以上的都算無法確定。Zone 高度也缺時沒有確定範圍，底部以上的都算無法確定。Zone 缺底部偏移時以 0 計算並附警告。這個判斷只用在提醒，不影響踢腳、粉刷與體積。

別層門窗缺高度、窗台高度、牆底或樓層標高，或因為缺 Zone 頂部標高而無法確定時，樘數記在 `height_unknown` 並附警告。跨樓層的高度用 Archicad 的樓層標高換算，只在公制專案實測，英制專案未實測。

始位樓層是這一層、兩側都沒有 Zone，而所在的牆讀不到的門窗，無法判斷是不是 `no_zone_relation`，樘數記在 `wall_story_unknown` 並附警告。

Zone 本身讀不到時，不知道屬於哪一層，結果沒有它，別層門窗也沒有和它比對；數量記在 `unreadable.zones` 並附警告。

門窗本身讀不到時，不知道屬於哪一層，結果與這份清單都沒有它；樘數記在 `unreadable.openings` 並附警告。

這份清單只是提醒。它需要的資料讀取失敗，或因為 Zone 讀不到而沒有任何 Zone 可以比對時，數量照常提供，`other_story_openings` 的樘數與清單留空（不是 0），`not_checked` 與警告寫明原因；這時不可當作沒有漏扣。Zone 頂部標高讀取失敗時，仍依上述方式判斷並附警告。Zone 是否在隱藏圖層的檢查讀取失敗時，也只附警告。

Archicad 把兩側都回報為同一個 Zone 的門窗，另外列在 `same_zone_both_sides`，附 GUID、寬、高、面積與所屬 Zone，請使用者確認。清單最多 300 筆，總數看 `count`。

這份清單**不代表已經扣除**。`on_boundary` 只說明所在的牆是不是這個 Zone 的邊界牆；有沒有扣，要看工項和尺寸：

- `on_boundary` 為 false：都沒有扣。
- 門有寬度，踢腳才扣寬度；窗不扣踢腳。
- 寬、高都有，粉刷才扣面積。缺高的門只扣踢腳，寬、高都缺就完全沒扣。
- 該 Zone 的踢腳或粉刷留空時，那一項沒有算出數量，也就談不上扣除。

圓形開口（圖庫元件名稱含「圓」、round、Ø）用 `π × 寬 × 高 ÷ 4`，不用 `寬 × 高`，否則多扣約 27%。缺寬或缺高的門窗不扣粉刷面積；門只要有寬度，踢腳照扣。兩種情況都列入警告。

## 工項算式

| 工項 | 算式 |
|---|---|
| 踢腳 | 周長 − 邊界上門的寬度合計 |
| 內牆粉刷 | 周長 × 高度 − 邊界上門窗的面積合計 |
| 室內體積 | 面積 × 高度 |
| 一般室內施工架 | 周長 × 高度 |
| 樓梯、電梯類室內裝修施工架 | 外框 X × 外框 Y × 高度 |

## 室內施工架的分類

- **樓梯、電梯類**：Zone 名稱含 安全梯、無障礙梯、樓梯、電梯、貨梯、昇降機、升降機、客梯，用 長 × 寬 × 高。
- **一般**：其他 Zone，用 周長 × 高。`梯廳` 不是樓梯，照一般計。
- **排除**：名稱或號碼含 戶外平台／平臺、露台／露臺、陽台／陽臺、管道間、水箱。台、臺兩種寫法都要列。
- **樓層排除**：FN、TF 整層排除，優先於名稱分類（FN 的電梯機坑也排除）。
- 高度用 Zone 高度時要在報告寫明；使用者指定施工架高度時改用指定值。

室外施工架用人工描繪的外周長乘指定高度，不由 Zone 推算。

## 輸出

- 逐區表：號碼、名稱、面積、周長、高度、各工項數量與算式
- 每個數字的單位（公尺、平方公尺、立方公尺）
- 排除的 Zone 與原因、各種警告
- 兩側是同一個 Zone 的門窗清單
- 樓層順序依 [floor-level-ordering.md](floor-level-ordering.md)

## 區域圖層要顯示

**區域**的圖層隱藏時，門窗的兩側會少掉該區域，Archicad 也不會報錯，門窗看起來就不屬於任何區域（AC28 實測）。工具會檢查區域圖層並在 `warnings` 提醒；看到提醒就先請使用者顯示區域圖層再重跑，不可直接使用數字。只隱藏牆、門、窗的圖層沒有影響，數量與顯示時相同（AC28 實測）。

區域邊界牆上有讀不到關係的門窗時，該區的踢腳與粉刷留空，不給偏大的數字，也不計入合計。

## 指定面積屬性時

面積屬性讀不到的 Zone，該欄會是錯誤，不是 0 也不是未填；`warnings` 寫出數量與原因（不適用，或適用但沒讀到），`unreadable.area_property` 是總數。Zone 多邊形的面積與合計不使用這個屬性，不受影響。
