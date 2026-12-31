---
type: Knowledge Entry
title: "牆的內外候選判定"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-wall-check
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/wall-check.md
    title: "BIM_MCP_study 牆方向檢查（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界 第 3 節 C"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: wall-interior-exterior-candidates
description: "以 Zone 邊界關係判定 Archicad 牆的內牆／外牆／部分是外牆候選：兩側都有室內 Zone 為內牆候選、只有一側為外牆候選、只有一段單側的另列部分是外牆，陽台露台的 Zone 視為室外，沒有 Zone 界定另列。只產出候選、不翻轉牆。檢查牆內外側、外牆清單時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [wall, orientation, 內外牆, zone, wallParts]
---

# 牆的內外候選判定

## 方法

1. 取指定樓層的 Zone 與牆（以元素歸屬 story 判斷）。
2. 對 Zone 批次讀取邊界關係（每批 50 個），取 `wallParts`：哪一段牆構成這個 Zone 的哪一條邊。
3. 對每一段 `wallParts`，在該段牆的兩側各取幾個點，看哪一側落在 Zone 多邊形內，得到「牆 → 有 Zone 的側」：
   - 名稱含「陽台、陽臺、露台、露臺」的 Zone 當成**室外**（本專案主人 2026-12-31 決定；可用 `outdoor_zone_keywords` 調整），不算任何一側；回報要列出哪些 Zone 被當成室外。
   - 兩側都有室內 Zone → **內牆候選**
   - 直牆兩側都有室內 Zone，但有一段只有一側有 → 另列**部分是外牆**，附對外長度與占牆長比例。連續長度未達 0.5 m 的不算（隔間牆在兩室之間留下的缺口；本專案自己的值，可用 `min_exterior_part_m` 調整）。兩側都沒有 Zone 的段落不計。缺起訖距離或判不出側別而算不出時，寫**無法判斷**。
   - 只有一側有 Zone，不論幾個 → **外牆候選**。一道外牆常跨過好幾個房間，只數 Zone 會誤判成內牆（AC28 實測）。
   - 0 個 → **無 Zone 界定**

弧牆、多邊形牆判斷不出側別時，退回用室內 Zone 數量判斷，並列在 `side_not_determined`。只被室外 Zone 界定的牆（例如陽台外緣的女兒牆）另列 `only_outdoor_zones`。

## 路線選擇

- 走邊界關係（可批次）。**不要**逐一呼叫 Zone 邊界幾何指令：AC28 實測同一 GUID 首次成功後重複呼叫持續逾時。

## 回報規則

- 一律稱「候選」，不宣稱正確／錯誤，**不自動翻轉任何牆**。
- 「無 Zone 界定」與外牆分開回報，不可當成外牆；常見原因是該區域沒有放 Zone。
- 「讀不到關係」與「有關係但沒有 wallParts」分開回報。
- 回報被引用到但不在該樓層的牆數量（正常應為 0）。
- 外牆候選要再判斷內外側方向時，屬於下一步（讀牆的參考線與翻轉狀態），本檔不涵蓋。

## 上游方法對照

下表照上游 BIM_MCP_study `wall-check.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。上游 `archicad-adapter-boundary.md` 第 3 節 C 是上游自己對 Archicad 的路線決定，相關處一併註明。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 目的：查出內外方向顛倒的牆（影響 Exterior／Interior 面標記、飾面錯側、容積邊界判斷） | `unsupported` | 還沒做 | 本條目只分內外牆候選，不檢查牆的方向。「沒有列出問題」不代表方向正確。 |
| Step 1 `classify_walls(level)`：逐樓層區分內牆與外牆 | `approximate` | 刻意改（走上游 Archicad 邊界建議的路線，細項見下三列） | `check_wall_orientation` 逐樓層執行。上游分內、外兩類；本專案另分「部分是外牆」，並把陽台、露台的 Zone 當室外，因為長牆常一段對室內一段對室外、陽台與室內之間的牆是外牆（主人決定）。 |
| 判斷：牆的 Function 參數 | `unsupported` | 原因不明 | Archicad 元件有可設定的 Position（室內／室外），不是軟體沒有（[Graphisoft 說明](https://help.graphisoft.com/AC/27/INT/_AC27_Help/121_IFC/121_IFC-3.htm)）；本工具沒有讀它。 |
| 判斷：牆是否接觸建築外皮 | `approximate` | 刻意改（上游 Archicad 邊界建議走 Zone 的 `wallParts` 關係） | 改用 Zone 在牆的哪一側；沒放 Zone 的區域判不出來。 |
| 判斷：牆的類型名稱 | `unsupported` | 原因不明 | Archicad 沒有牆類型；也沒有改用複合結構名稱等屬性。 |
| 上游 Archicad 邊界：2 個以上 Zone 界定為內牆候選、1 個為外牆候選、0 個為無判定 | `approximate` | 刻意改（CHANGELOG 0.17.0 與上方「方法」：只數 Zone 會把跨多間房的外牆誤判成內牆，AC28 實測） | 改看 Zone 在牆的哪一側；判不出側別時才用數量。 |
| Step 2 `check_wall_orientation`：判定外牆方向，回傳正確／可能錯誤／不確定 | `unsupported` | 還沒做 | 本專案同名工具做的是內外牆分類，不是方向檢查。 |
| 判斷方向：從 Exterior 側發射射線 | `unsupported` | 還沒做 |  |
| 判斷方向：Exterior 側不應該有房間 | `unsupported` | 還沒做 | Zone 側別已經算出，但沒有和牆的翻轉狀態比對。 |
| 判斷方向：Bounding Box，外牆 Exterior 側應朝建築外部 | `unsupported` | 還沒做 |  |
| Step 3 上色：綠＝正確、紅＝可能錯誤、黃＝需人工確認、藍＝內牆 | `unsupported` | 還沒做 | 高亮工具只能依屬性值分色，不能依本工具的分組上色。 |
| 上游 Archicad 邊界：只標候選、不自動翻轉牆；「無 Zone 界定」與「沒有 `wallParts`」分開回報 | `direct` | 無 | 見上方「回報規則」。 |
| 上游 Archicad 邊界：不要逐一呼叫 Zone 邊界幾何指令 | `direct` | 無 | 走關係路線，每批 50 個 Zone。 |

### 本檔和程式不一致的地方

- 「方法」寫：判斷不出側別的牆退回用 Zone 數量判斷，並列在 `side_not_determined`。程式只把**2 個以上 Zone** 的這類牆列入；只有 1 個 Zone 的弧牆或多邊形牆直接列為外牆候選，不在 `side_not_determined` 裡。
- 檔頭 `description` 仍寫「兩個以上 Zone 界定為內牆候選、一個為外牆候選」，程式與「方法」是依側別判斷。
