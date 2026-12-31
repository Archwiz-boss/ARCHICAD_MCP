---
type: Knowledge Entry
title: "以 Zone 為基礎的數量計算"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-29T16:30:00Z" }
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
  version: "1.7"
  created: "2026-12-21"
  updated: "2026-12-31"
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
| 高度 | Zone 設定裡的高度。**不是量到的天花高度**，報告要寫明。內牆粉刷與室內施工架用的高度見下方「淨高」 |
| 邊界牆 | Zone 與牆的邊界關係，含每段牆貼著 Zone 的長度 |
| 邊界上的門窗 | 見下方「開口扣除」 |
| 警告 | 缺高度、沒有邊界牆、門窗缺尺寸、外框遇到弧邊等 |

全程保留完整精度，只在顯示時四捨五入。不要在相乘前先捨入，也不要用「面積 ÷ 周長」反推高度。

## 淨高：先問使用者

本專案主人的決定。內牆粉刷與室內施工架的高度，先請使用者給各室淨高；沒給的用 Zone 高度並註明。

- 用 `clear_heights_m` 指定（公尺），鍵是 Zone 的 GUID 或號碼。號碼重複時工具拒絕並列出候選；不存在或不在該層的 Zone、非正數或非有限的數值也拒絕。
- 每區回傳 `finish_height_m`（用了哪個高度）與 `finish_height_source`（使用者指定或 Zone 設定）。沒給淨高的 Zone 列在 `zones_without_clear_height`；採用粉刷或施工架數量前，一次問完這些 Zone，不逐間問。
- 給的淨高大於 Zone 高度時照樣計算，`warnings` 用一則列出這些 Zone、給的淨高與 Zone 高度，請使用者確認單位是公尺。Zone 高度讀不到時不比較，剛好等於不提醒。
- 淨高由地板完成面量起：Zone 底部偏移 + 地板厚度。這兩個欄位缺值時以 0 計算並附警告。
- 給了淨高的 Zone，邊界上的門窗只扣淨高以下的部分（圓形開口按圓的弓形面積計），實際扣除的面積在 `deducted_area_m2`。位置由牆底與窗台高度推算；缺窗台高度或牆底時算不出來，該區粉刷留空並附警告，不猜。
- 體積仍用 Zone 高度。上游的工項表沒有房間體積，沒有寫要不要改用淨高。
- 沒給淨高時，各數量的算法不變。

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

### 別層門窗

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

**回報方式**：`other_story_openings` 的樘數 `count` 是 0 以外的數字時，這些門窗因為本身或所在牆的樓層而沒有扣除，逐筆列出並附 `reason`，採用數量前先問使用者。`height_unknown` 不是 0 時，說明有這麼多樘別層門窗無法判斷。`wall_story_unknown` 不是 0 時，說明本層有這麼多樘門窗沒有 Zone、所在的牆又讀不到，所以不知道結果有沒有漏掉它們。`count` 是 null 或出現 `not_checked` 時，說明別層門窗沒有檢查並寫出原因，不可寫成 0 或「沒有」。

### 兩側是同一個 Zone 的門窗

Archicad 把兩側都回報為同一個 Zone 的門窗，另外列在 `same_zone_both_sides`，附 GUID、元件 ID、寬、高、面積與所屬 Zone，請使用者確認。清單最多 300 筆，總數看 `count`。

這份清單**不代表已經扣除**。`on_boundary` 只說明所在的牆是不是這個 Zone 的邊界牆；有沒有扣，要看工項和尺寸：

- `on_boundary` 為 false：都沒有扣。
- 門有寬度，踢腳才扣寬度；窗不扣踢腳。
- 寬、高都有，粉刷才扣面積。缺高的門只扣踢腳，寬、高都缺就完全沒扣。
- 該 Zone 的踢腳或粉刷留空時，那一項沒有算出數量，也就談不上扣除。

說某個開口已經扣除之前，先看該 Zone 的 `warnings`。

### 圓形開口與缺尺寸

圓形開口（圖庫元件名稱含「圓」、round、Ø）用 `π × 寬 × 高 ÷ 4`，不用 `寬 × 高`，否則多扣約 27%。缺寬或缺高的門窗不扣粉刷面積；門只要有寬度，踢腳照扣。兩種情況都列入警告。

## 工項算式

| 工項 | 算式 |
|---|---|
| 踢腳 | 周長 − 邊界上門的寬度合計 |
| 內牆粉刷 | 周長 × 淨高（沒給時用 Zone 高度） − 邊界上門窗淨高以下的面積合計 |
| 室內體積 | 面積 × Zone 高度 |
| 一般室內施工架 | 周長 × `finish_height_m` |
| 樓梯、電梯類室內裝修施工架 | 外框 X × 外框 Y × `finish_height_m` |

## 室內施工架的分類

- **樓梯、電梯類**：Zone 名稱含 安全梯、無障礙梯、樓梯、電梯、貨梯、昇降機、升降機、客梯，用 長 × 寬 × 高。
- **一般**：其他 Zone，用 周長 × 高。`梯廳` 不是樓梯，照一般計。
- **排除**：名稱或號碼含 戶外平台／平臺、露台／露臺、陽台／陽臺、管道間、水箱。台、臺兩種寫法都要列（本專案主人確認沿用，可推翻）。
- **樓層排除**：FN、TF 整層排除，優先於名稱分類（FN 的電梯機坑也排除）。
- 高度用 `finish_height_m`：使用者給的淨高，沒給的用 Zone 高度並在報告寫明；使用者指定施工架高度時改用指定值。

室外施工架用人工描繪的外周長乘指定高度，不由 Zone 推算。

## 輸出

預設要說：

- 使用者要的工項合計，附單位（公尺、平方公尺、立方公尺）
- 高度來源與面積定義；沒給淨高的 Zone 有幾個，粉刷與施工架是暫用 Zone 高度
- 排除的 Zone 與原因、各種警告、讀不到與留空（沒算進合計）的數量、不在邊界上的門窗數量
- 有的話：重疊的 Zone、沒扣除的別層門窗、兩側是同一個 Zone 的門窗清單（依上面各節請使用者確認）

「看明細」才列（使用者要的就是表時直接給）：

- 逐區表：號碼、名稱、面積、周長、高度（含用了哪個高度與來源）、各工項數量與算式
- 樓層順序依 [floor-level-ordering.md](floor-level-ordering.md)

## 區域圖層要顯示

**區域**的圖層隱藏時，門窗的兩側會少掉該區域，Archicad 也不會報錯，門窗看起來就不屬於任何區域（AC28 實測）。工具會檢查區域圖層並在 `warnings` 提醒；看到提醒就先請使用者顯示區域圖層再重跑，不可直接使用數字。只隱藏牆、門、窗的圖層沒有影響，數量與顯示時相同（AC28 實測）。

區域邊界牆上有讀不到關係的門窗時，該區的踢腳與粉刷留空，不給偏大的數字，也不計入合計。

## 指定面積屬性時

面積屬性讀不到的 Zone，該欄會是錯誤，不是 0 也不是未填；`warnings` 寫出數量與原因（不適用，或適用但沒讀到），`unreadable.area_property` 是總數。Zone 多邊形的面積與合計不使用這個屬性，不受影響。

## 上游方法對照

下面兩張表照上游 BIM_MCP_study 的原文（2026-12-29 讀取，上游提交 `031580c`）列出每一節的規則，以及本專案目前做到哪裡。表中的數值照抄上游，是上游記錄的檢討值（須核驗）。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

### 踢腳、內牆粉刷與共通規則：上游 `quantity-takeoff-excel.md`

上游這份是多種工項的共通方法，沒有編步驟號，下表照它的章節順序。輕隔間、門檻、停車位在本專案另有條目（[partition-takeoff-archicad.md](partition-takeoff-archicad.md)、[opening-count-by-zone.md](opening-count-by-zone.md)、[parking-space-check-archicad.md](parking-space-check-archicad.md)），這裡不重複。

| 上游的章節與規則 | 本專案現況 | 說明 |
|---|---|---|
| 目的：每個數字都能回答來源元素是什麼、為何屬於這個房間、計算式如何形成 | `direct` | 見上方「目的」；`get_zone_takeoff` 每個數量附算式欄與來源清單。 |
| 工項類別：踢腳（完成面周長 − 邊界開口寬）、內牆粉刷（完成面周長 × 淨高 − 邊界開口面積） | `approximate` | 算式相同；周長與淨高的來源不同，見下方「房間周長」與「淨高證據鏈」各列。上游從天花板與樓板量淨高（Revit 房間與天花板元件）；本專案由使用者給各室淨高，沒給的用 Zone 高度，原因是主人的決定。淨高以上的開口不扣。 |
| 工項類別：空間表更新（房號、名稱、Finish 周長、面積） | `approximate` | 工具回號碼、名稱、Zone 多邊形周長與面積；不寫入既有的空間表。 |
| 工項類別：天花、地坪（含基座）、RC 體積、門窗數量（樘）回填、塑膠防撞條、衛浴配件、放樣面積 | `unsupported` | 本專案沒有這些工項的工具或步驟。RC 體積的規則在上游另一份檔，這次沒有對照。 |
| 共通資料契約：逐房間的中間紀錄（邊界迴圈、邊界元素、周長、面積、粉刷代碼、實體天花面積、高度與高度來源、開口、警告）；開口與牆的紀錄 | `approximate` | 逐區紀錄有邊界牆、周長、面積、高度、邊界上的門窗與警告。沒有粉刷代碼與實體天花面積；高度來源只有一種。 |
| 房間周長 1、2、4：優先用完成面邊界；加總所有有效邊界迴圈；不得用中心線周長取代，中心線值只能當明確標記的備援 | `approximate` | 周長取 Zone 多邊形，含開孔邊。Zone 多邊形是不是完成面，取決於 Zone 的建立方式（牆內緣或參考線），工具不檢查，也沒有備援標記。 |
| 房間周長 3：保存每段邊界的元素，用來判斷門窗宿主是否在該房間的計算邊界上 | `direct` | 邊界牆與每段貼著 Zone 的長度都保留，見上方「開口扣除」。 |
| 開口扣除：輕隔間只扣宿主是本次計算牆的門窗，不得用最近牆、同樓層、座標或外框接近推定 | `direct` | 見 [partition-takeoff-archicad.md](partition-takeoff-archicad.md)。 |
| 開口扣除：踢腳與內牆粉刷只扣宿主牆在該房間邊界上的門窗；房間關係不足、宿主缺失或尺寸缺失者列入警告，不自動猜測 | `direct` | 見上方「開口扣除」的兩個條件。 |
| 開口扣除：開口名稱用門窗的類型名稱（例如 `D5a-120x220 cm`），不用族名稱、實例 Mark 或自行重組的名稱 | `approximate` | 工具回圖庫元件名稱與 Element ID；Archicad 沒有固定對應 Revit 類型名稱的欄位。 |
| 圓形開口：類型或族群名稱含「圓」、`round`、`Ø`、`r=數字`，或有「直徑」參數時判為圓形；面積 = π × 寬 × 高 ÷ 4，取到小數第 2 位 | `approximate` | 算式相同。判定只看圖庫元件名稱是否含「圓」、round、circle、circular、Ø；不認 `r=數字`，也不讀直徑參數。工具保留完整精度，不先取位。 |
| 淨高證據鏈 1、2：先找房間範圍內命中的實體天花板；淨高 = 天花板基準樓層標高 + 天花板高度偏移 − 房間基準標高 | `unsupported` | 工具不讀天花板元件。 |
| 淨高證據鏈 3：高度偏移不可用時，以天花板幾何底面或外框底面作備援，並標記來源 | `unsupported` | 同上。 |
| 淨高證據鏈 4：房間沒有實體天花板時，淨高 = 上層樓層標高 − 上層代表結構樓板厚度 − 房間基準標高 | `unsupported` | 工具不找 Zone 上方的樓板，也不讀樓板厚度。 |
| 淨高證據鏈 5：所有幾何來源都失敗時，才使用明確標記的房間設定高度 | `approximate` | 使用者給的淨高優先，否則用 Zone 設定高度，`finish_height_source` 標明來源。上游須先排除較優先的幾何來源；本專案沒有幾何來源（主人的決定：先問使用者）。 |
| 淨高：計算途中保留完整精度；不得在乘法前逐步四捨五入，也不得用「面積 ÷ 周長」反推淨高 | `direct` | 見上方「逐區基礎紀錄」。 |
| 淨高的其餘規則：多棟別要保留完整樓層身分；幾何比對用 `ProjectElevation`；淨高射線用乾淨的暫存 3D 視圖；以天花材料名稱判斷房間有無實體天花；上層樓板厚度依正上方位置取，不整層投票 | `unsupported` | 都是前四段證據的做法，本專案沒有對應步驟。高程基準與暫存 3D 視圖是 Revit 專用的做法。 |
| 挑高房間：逐段牆高（等效淨高）。沿完成面邊界逐段，往房內退 0.3 m 取 1～3 個取樣點；與全房淨高差 ≤ 0.30 m 或未命中者視為一致，差異組總長 < 1.0 m 視為雜訊；至少兩組不同高度才回傳等效淨高 = Σ（段長 × 段高）÷ 周長；等效淨高對齊 0.05 m | `unsupported` | 每個 Zone 只有一個高度。 |
| 輕隔間牆高是另一條規則，不要把房間淨高規則直接套到所有牆 | `direct` | 輕隔間的高度取牆本身的高度，見 [partition-takeoff-archicad.md](partition-takeoff-archicad.md)。 |
| 材料與代碼對應：踢腳讀房間 B 代碼、內牆粉刷讀 W 代碼，以 `+` 分割多值，空白與 `-` 視為無材料；欄位只建立實際使用的代碼；沒有踢腳或粉刷的房間仍要列出 | `unsupported` | 工具只給每個 Zone 的總量，不依代碼分欄。每個 Zone 都會列出。代碼的盤點見 [finish-code-governance-archicad.md](finish-code-governance-archicad.md)。 |
| 天花代碼的主從關係、混合天花與填滿範圍、地坪多施工層與基座 | `unsupported` | 本專案沒有天花與地坪數量。 |
| Excel 報表契約：明細保留公式；表尾加數量總計；更新既有活頁簿要先試跑、備份再寫入；欄位位址由欄名解析 | `approximate` | 本條目輸出逐區表、算式文字與合計，不建立 Excel。寫入既有活頁簿的方法在 [excel-workbook-update-archicad.md](excel-workbook-update-archicad.md)，這次沒有逐條對照。 |
| 新專案空白工項表 | `unsupported` | 本專案沒有這個步驟。 |
| 門窗數量回填（預算表「小計」的門窗工項） | `unsupported` | 本專案沒有這個步驟。 |
| 實作邊界：工具回傳應包含來源統計（邊界或備援、扣除與略過的開口）；沒有本回合的回讀資料，不得宣稱已計算 | `approximate` | 工具回不在邊界上的門窗、缺關係的門窗、缺尺寸的警告與沒算進合計的 Zone 數。高度來源只分使用者指定與 Zone 設定，沒有幾何來源統計。 |
| 交付驗證：抽查清單（內部隔牆的門不扣、有無天花板的淨高來源、所有房間都列出、Excel 錯誤值、略過與缺漏的數量、圓形開口、正上方樓板厚度、等效淨高、天花與地坪代碼、門窗回填等） | `approximate` | 本條目沒有抽查清單。工具輸出可以對到的有：不在邊界上的門窗清單、缺尺寸與缺關係的警告、圓形開口的算式欄。其餘項目對應的功能本專案沒有。 |

### 施工架：上游 `scaffold-takeoff.md`

| 上游的章節與規則 | 本專案現況 | 說明 |
|---|---|---|
| 室外施工架：人工周長流程。使用者用詳圖線或填滿範圍描出外部施工架範圍，以工具量周長；明確提供施工架高度時才換算為面積 | `discover` | 本專案沒有量取描繪線段周長的工具。外周長與高度由使用者提供，不由 Zone 推算。 |
| 與地下室外牆防水毯的周長共用：防水毯面積 = Σ（各地下層外部周長 × 該層樓層高度或防水高度）；各層外框不同時分層取得；`FN` 不列入分層高度計算 | `unsupported` | 本專案沒有防水毯面積的步驟。 |
| 室內施工架分類：施工架（含防護設施）用於一般室內房間，公式 周長 × 高；周長採完成面位置的房間邊界周長 | `approximate` | 算式相同。周長是 Zone 多邊形周長，是否等於完成面周長取決於 Zone 的建立方式。 |
| 室內施工架分類：室內裝修施工架用於樓梯／電梯相關房間。觸發字詞：安全梯、無障礙梯、樓梯、電梯、貨梯、昇降機、升降機、客梯；公式 長 × 寬 × 高；長與寬用房間邊界範圍；有提供施工架高度就直接使用，沒有時工具可能改用房間外框高度，報告必須寫清楚這個假設 | `approximate` | 字詞與算式相同，分類由讀表的人依名稱做，不是工具。差異：沒給高度時用 Zone 設定高度；外框尺寸只用多邊形頂點，遇到弧邊會附警告。 |
| 排除規則：房間名稱或編號含 戶外平台、戶外平臺、露臺、露台、陽台、陽臺、管道間、水箱 時排除；排除樓層 `FN`、`TF`；樓層排除優先於房間名稱分類 | `direct` | 見上方「室內施工架的分類」；字詞以 `exclude_zone_keywords` 傳入。 |
| 分類備註：`梯廳` 不等於 `樓梯`；`陽台` 與 `陽臺` 同時列入；`客梯` 視為電梯相關關鍵字 | `direct` | 同上。 |
| Tool 輸出語意：m、m²、m³ 的輸出分開處理，不直接加總 | `direct` | 見上方「輸出」，每個數字附單位。 |
| 檢查清單：確認用正式施工架高度或房間外框高度；確認 `FN`、`TF` 已排除；確認排除字詞含「台」與「臺」；回報時顯示公式；室外周長與防水毯兩項 | `approximate` | 本條目沒有獨立的檢查清單。前四項已寫在上方規則；室外周長與防水毯見本表前兩列。 |
