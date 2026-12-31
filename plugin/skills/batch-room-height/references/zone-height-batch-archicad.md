---
type: Knowledge Entry
title: "Zone 高度批次調整（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T01:20:00+08:00" }
sources:
  - id: bim-room-height
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/room-height-limit.md
    title: "BIM_MCP_study 房間高度上限（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetDetailsOfElements、ModifyZones）"
  - id: law-btr-design
    resource: https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115
    title: "全國法規資料庫：建築技術規則建築設計施工編"
name: zone-height-batch-archicad
description: "依 Zone 名稱或號碼關鍵字分組，批次設定一層樓 Zone 的高度：先由讀取模型算出預覽，確認後才寫，寫完逐筆讀回核對。使用者要批次改房高、統一 Zone 高度時讀這份。"
metadata:
  version: "1.4"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-numbering.md, zone-takeoff-archicad.md, floor-level-ordering.md, building-code-lookup-tw.md, write-preview-archicad.md]
  tags: [zone, height, 房間高度, 批次, write, read-back]
---

# Zone 高度批次調整（Archicad）

## 對照

Revit Room 的 Upper Limit + Limit Offset → Archicad Zone 的高度（height）與頂部連結樓層（relativeTopStory）。Archicad 的 Zone 高度是 Zone 幾何的高度，**不是量測到的天花板高度**。

## 輸入

| 參數 | 說明 |
|---|---|
| 樓層 | 一次一層，解析規則見 `floor-level-ordering.md` |
| 規則 | 依序排列的 `{keywords, height_m}`；Zone 號碼或名稱含任一關鍵字即符合，**第一條符合的規則勝出** |
| 預設高度 | 選填；沒有任何規則符合的 Zone 套用它。不給就不動 |

關鍵字比對：英數字關鍵字需完整字詞，中日韓文字以子字串比對（同 `opening-count-by-zone.md`）。

## 頂部連結樓層

Tapir 的 `ModifyZones` 寫入高度時，會把 Zone 的頂部連結改成「不連結」（relativeTopStory = 0）。原本連結到上層樓的 Zone，寫入後就不再跟著樓高變動。預覽必須逐筆列出這類 Zone 的警告，讓使用者決定是否接受。

## 兩道強制關卡

沿用 `zone-numbering.md`：

1. **寫入前**：只處理可編輯的 Zone。熱連結內、鎖定圖層、Teamwork 未保留的 Zone 列為 skipped，不得硬寫。
2. **寫入後**：逐筆檢查執行結果，並且一定要讀回高度比對。

## 預覽與確認

`ModifyZones` 沒有 dryRun，所以預覽是**讀取模型後算出的計畫**，本身不碰模型。預覽附單次 `plan_token`，套用只交連接埠與 `plan_token`（專案前提、憑證規則與中斷處理見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)）；寫入前用預覽時記下的設定重算計畫，和預覽不同就拒絕寫入，代表模型在預覽後變過，要重新預覽給使用者看。

## 輸出

- 預設：樓層、要改的數量（依舊高度 → 新高度與規則分組）、頂部連結會被解除的 Zone 逐區列號碼名稱。
- 「看明細」才列：每個要改的 Zone 的號碼名稱、舊高度、新高度、套用的規則。
- unchanged：高度已經等於目標值的數量。
- skipped 與原因。
- 寫入後：attempted、write_failed、read_back_mismatch、success。

## 現行條文（查詢日期 2026-12-31）

條文是 AI 從官方網站節錄，適用與否由建築師核對。條號是建築技術規則建築設計施工編（民國 115 年 2 月 23 日修正）。這些值只供使用者對照，工具不檢查、不當預設值。

| 對象 | 條件與最小淨高 | 條號 |
|---|---|---|
| 天花板 | 學校教室 3 m 以上 | [第 32 條](https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0070115&flno=32)第 1 款 |
| 天花板 | 其他居室及浴廁 2.1 m 以上；天花板高低不同時至少一半以上大於 2.1 m，最低處不得小於 1.7 m | 第 32 條第 2 款 |
| 樓梯 | 級面最外緣至天花板、梁底或上層樓梯底的垂直淨空 190 cm 以上 | [第 35 條](https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0070115&flno=35) |
| 停車空間 | 樓層淨高 2.1 m 以上 | [第 62 條](https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0070115&flno=62)第 3 款 |
| 機械停車位 | 淨高 1.8 m 以上；不供乘車人進出使用部分 1.6 m 以上 | [第 60 條](https://law.moj.gov.tw/LawClass/LawSingle.aspx?pcode=D0070115&flno=60) |

走廊淨高在本編沒有查到一般規定；屬無障礙通路走廊時，[建築物無障礙設施設計規範](https://glrs.moi.gov.tw/LawContent.aspx?id=GL000734) 204.2.3 是 190 cm 以上。

使用時注意：

- 上表是淨高。Zone 高度是 Zone 幾何的高度，不是量到的天花板淨高，不能直接拿 Zone 高度和這張表比。
- 工具不拿這張表檢查，也不把它當預設值。`preview_zone_heights` 與 `apply_zone_heights` 只照使用者給的規則寫入高度。

## 待建築師判斷

- Zone 高度在案子裡代表什麼（結構樓高、天花板淨高或其他）。條文不規定模型參數。
- 建議高度要不要在批次改高度前逐項提醒。

## 上游方法對照

下表照上游 BIM_MCP_study `room-height-limit.md` 的原文（2026-12-29 讀取，上游提交 `031580c`）列出每一節，以及本專案目前做到哪裡。上游的建議高度表（原標題「法規建議高度（台灣建技規）」）逐列照錄在表後段；它是上游記錄的檢討值（須核驗），正文不用，改用「現行條文」。上游自己的標示：該檔頁首的法規依據欄是空的，註記「TODO: 月小聚補法規建議值出處」。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明（檢討數值的列表示步驟照做、數值改用現行條文）；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

| 上游的步驟 | 本專案現況 | 說明 |
|---|---|---|
| 房間高度相關參數：放置樓層、底部偏移、頂部參考樓層（Upper Limit）、頂部偏移（Limit Offset） | `approximate` | Archicad 對應的是 Zone 的高度與頂部連結樓層，見上方「對照」。工具只寫高度。 |
| 房間高度計算公式：房高 =（頂部樓層標高 − 放置樓層標高）+ 頂部偏移 − 底部偏移；把頂部參考樓層設成放置樓層、頂部偏移設為目標房高，就能用一個參數控制房高 | `approximate` | 工具直接寫 Zone 的高度（公尺）。寫入後頂部連結變成「不連結」，效果相當於上游的「一個參數控制房高」；不能指定頂部連結樓層。 |
| 為什麼改房間上限不等於改樓層：不動樓層標高，不影響樓板、牆、梁、柱的幾何，只影響房間的三維邊界 | `direct` | 工具只改 Zone 的高度，不改樓層、底部偏移或其他元件。 |
| 連帶影響：體積直接變動；排煙有效帶（天花板下 80 cm）的計算會跟著變；部分工具的牆與天花板面積統計可能改變；平面面積不變；樓板與天花板實體完全不變 | `approximate` | 本專案同樣受影響的有：`get_zone_takeoff` 的體積用 Zone 高度，沒給淨高的 Zone 其內牆粉刷與室內施工架也用 Zone 高度；`get_exterior_openings_by_zone` 的高度帶用 Zone 頂部。預覽不會提醒這些連帶影響，改完高度後這些結果要重跑。 |
| 法規建議高度（居室、浴室／廚房、樓梯平台／走廊、停車位的最小淨高） | `unsupported` | 工具不拿這張表檢查，也不當預設值；Zone 高度不是量到的淨高。原表照錄在下方。 |
| 常見誤區：頂部偏移設成 0 會讓房間高度與體積變成 0；負值偏移會產生異常的房間；頂部參考樓層低於放置樓層時高度為負；套用到未封閉的房間（面積為 0） | `approximate` | 工具拒絕 0 或負的高度。不能指定頂部樓層，所以沒有第三種情況。工具不依面積過濾 Zone。 |
| 批次修改流程 1、2：確認可選的樓層範圍；盤點房間（名稱、編號、面積） | `direct` | 用 `get_stories` 確認樓層；`preview_zone_heights` 列出每個要改的 Zone 的號碼名稱與舊高度。 |
| 批次修改流程 3：依名稱或部門分組展示 | `approximate` | 以號碼或名稱的關鍵字規則分組，第一條符合的規則勝出；沒有依部門分組。 |
| 批次修改流程 4：使用者確認每組的目標高度、是否指定頂部樓層、是否限定樓層 | `approximate` | 預覽後由使用者確認才寫入。一次一層；不能指定頂部樓層。 |
| 批次修改流程 5：單一交易寫入頂部參考樓層與頂部偏移 | `approximate` | 寫入 Zone 高度，每 100 個 Zone 一批；寫入前核對預覽憑證，寫入後讀回比對。 |
| 批次修改流程 6：結果回報，並提示按一次復原可整批還原 | `approximate` | 回報寫入、失敗與讀回不符的數量。超過一批時要按多次復原，見下方「不做」的復原說明。 |
| 群組內房間的處理策略：進入群組編輯模式只改一個實例，同類型的其他實例自動同步；交易上註冊警告處理器 | `unsupported` | 這是 Revit 群組的做法。本專案對熱連結內的 Zone 一律略過，不寫入。 |
| 面積為 0（未封閉）的房間仍需批次統一，不要用「面積 > 0」過濾 | `direct` | 工具不依面積過濾，該樓層符合規則的 Zone 都列入。 |
| 建議高度表原文：「居室｜2.1 m｜建技規 §36」 | `approximate` | 差異原因：刻意改（改以現行條文為主）。應是第 32 條（第 36 條是樓梯扶手）。學校教室要 3 m，用 2.1 m **偏寬**。 |
| 建議高度表原文：「浴室/廚房｜2.0 m｜建技規 §36」 | `approximate` | 差異原因：刻意改（改以現行條文為主）。浴廁與廚房（居室）是 2.1 m。**偏寬**，條號也不對。 |
| 建議高度表原文：「樓梯平台/走廊｜2.1 m｜建技規 §33」 | `approximate` | 差異原因：刻意改（改以現行條文為主）。第 33 條沒有高度；樓梯淨高是第 35 條 190 cm（上游偏嚴）。走廊淨高本編沒有查到。 |
| 建議高度表原文：「停車位｜2.1 m｜建技規 §60-1」 | `approximate` | 差異原因：刻意改（改以現行條文為主）。2.1 m 相符，條號應是第 62 條第 3 款；機械停車另依第 60 條。 |
| 表下提醒原文：「這是淨高最低值；實際 Room 的 Limit Offset 需考慮天花板厚度與梁底深度，通常設定為結構樓高（例 3.0~3.6 m），再由天花板元素壓低可見淨高。」 | `discover` | 3.0~3.6 m 是上游舉的建模例子，不是條文值。Zone 高度代表什麼由建築師決定。 |

## 不做

- 不改 Zone 底部偏移或所在樓層。
- 不推算天花板高度；要淨高請另外量測。
- 寫入不是原子性的，失敗時請使用者在 Archicad 復原。
- **復原**：每 100 個 Zone 送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。
