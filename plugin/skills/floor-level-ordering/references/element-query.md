---
type: Knowledge Entry
title: "元素查詢（Element Query）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-element-query
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/element-query-workflow.md
    title: "BIM_MCP_study 元素查詢工作流（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: element-query
description: "Archicad 元素查詢三階段協議（探索 → 對齊 → 擷取）：先找屬性、再確認範圍、最後分頁讀值。使用者要依類型、樓層、選取或屬性查元素、列表或統計時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [floor-level-ordering.md]
  tags: [element-query, property, 元素查詢, 屬性, Archicad, Tapir]
---

# 元素查詢（Element Query）

## 名詞對照

| Revit | Archicad | 說明 |
|---|---|---|
| Category | Element Type（Wall、Slab、Zone、Door、Window、Object…） | 類型名稱用英文 |
| Parameter | Property | 同名屬性可能分屬不同群組，用「群組/名稱」或 GUID 指定 |
| Level | Story | 以 story index 篩選，不以標高推算 |
| ElementId | GUID | 跨專案不通用 |

## 三階段

1. **探索**：`list_properties` 依關鍵字找屬性，記下 `ref`（群組/名稱）或 GUID。不要從名稱猜屬性。群組或名稱本身含「/」時照抄整段 `ref`；工具先找完全相同的 `ref`，再找只差前後空白的；仍對到多個屬性時會拒絕並列出 GUID，請改用 GUID。
2. **對齊**：`find_elements` 決定範圍。
   - 範圍只有三種：全案、指定樓層（`story_index`，用 `get_stories` 的 `index`，不是 `shown_number`）、目前選取（`selection_only`）。
   - **選取為空時回傳空結果，不得自動擴大成全案。**
   - Tapir filter 之間是 AND。要寫入前一定加 `IsEditable`。
3. **擷取**：`get_element_table` 每次最多 200 個元素，超過就用 `find_elements` 的 `offset`／`limit` 分頁。負的 `offset` 當成 0，過大的 `limit` 降到 200。

4. **視窗**：Archicad 依前景視窗列出元件。前景是剖面時，只會列出剖面看得到的少數元件，而且不報錯（AC28 實測：某層 124 道牆變成 0）。工具只接受平面圖或 3D 視窗在前景。

## 數值與單位

- 要計算或比較時用 `si_units=true`：回傳 SI 數字字串（長度 m、面積 m²、體積 m³，角度為**度**，不是弧度），不用專案的顯示格式。數字可能帶二進位捨入的尾數（例如 `29.999999999999996`），計算時照用，給人看時再取位數。
- 不開 SI 時回傳的是依專案「計算單位」格式化的字串，**不等於元件設定畫面**：那個畫面用「工作單位」，單位與小數位都可能不同。Archicad 28 實測：切換「工作單位」與「計算單位」，SI 的長度與角度都不變；面積與體積未實測。和畫面核對時，先把工具的公尺換算成工作單位。小數位來自專案設定，**不同數值可能被顯示成同一個字串**，不可用來分組或加總。
- 明細表裡的欄位不一定用同一種單位：計算值依「計算單位」，使用者輸入的基本參數依「尺寸標註」單位（[計算單位](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-25.htm)、[尺寸標註單位](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-24.htm)）。和明細表核對時，先確認那一欄用哪一種。
- 「計算單位」的體積單位選公制或英制，也會影響建築材料的密度（Density）與隱含碳（Embodied Carbon）所用的單位（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/140_UserInterfaceDialogBoxes/140_UserInterfaceDialogBoxes-25.htm)）。引用這兩個值時要連單位一起看；工具讀到的值會不會跟著變，未實測。
- 團隊專案的「工作單位」是個人設定，不會存到伺服器，同一個專案兩個人看到的格式可能不同。傾斜角這類核心資料的角度，在對話框裡固定用十進位度數顯示，不受角度單位設定影響（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/020_Configuration/020_Configuration-34.htm)）。
- 樓層數值只實測過公制的工作單位，英制未實測，見 [floor-level-ordering.md](floor-level-ordering.md)。
- 查詢工具不會說明一個值是使用者填的，還是沿用屬性的預設值。

## 錯誤與空值

一格有五種狀態，統計時分開計數：

| 回傳 | 意思 |
|---|---|
| 文字 | 有值 |
| `""` | 填了空白文字 |
| `{"undefined": true}` | 未定義：沒有人填過，或使用者主動設為未定義。兩者讀回來相同，分不出來 |
| `{"error": ..., "not_available": true}` | 屬性不適用於這個元件，通常由分類決定 |
| `{"error": ...}` | 屬性適用，但 Archicad 還沒算出值，或讀取失敗 |

- Tapir 用 `<Undefined>` 這串字表示未定義（Archicad 28 實測），使用者也可能真的輸入同一串字。工具遇到 `<...>` 的值時，會另外查 Archicad 記錄的狀態，不靠字串猜；查不到狀態時，只有這些格子回錯誤，其他格照常回傳。
- 讀不到的值以 `{"error": ...}` 保留在該格，**錯誤不是空值**，統計時分開計數。數量、篩選與檢查類工具也一樣：讀不到的歸「(unreadable)」或另外列出，並在 `warnings` 提醒，不算進「(empty)」。警告會分別寫出「不適用」與「適用但沒讀到」的數量；兩者的錯誤文字相同，只能靠 `not_available` 分辨（Archicad 28 實測）。
- 「(empty)」「(unreadable)」是工具的標籤。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。
- 屬性群組的名稱可以用 `BuiltIn:` 開頭（Archicad 28 實測可以建立）。照抄 `list_properties` 的 `ref` 就能讀到；不含「/」的 `BuiltIn:<名稱>` 仍指內建屬性。
- 已刪除或不屬於本專案的 GUID 計入 `unavailable_count`，不列為命中。

## 回報

每個 GUID、名稱、數量都必須來自本次工具回傳。回報時註明範圍（全案／樓層／選取）與是否分頁完畢。

## 上游方法對照

下表照上游 BIM_MCP_study `element-query-workflow.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡；另列上游 `archicad-adapter-boundary.md` 的查詢規則。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 實例參數（Instance，如 Mark）與類型參數（Type，如 Type Mark）是兩個查詢層級，混淆是零結果最常見的原因 | `approximate` 只有「元件上的屬性」一層 | 軟體不同 | Revit 的 Family 與 Type 在 Archicad 沒有一對一的對應（上游 `archicad-terminology-map.md`）。 |
| 步驟 1 `get_active_schema`：目前視圖或模型各類別的元素數量 | `direct` `get_model_summary`（依類型、樓層、圖層） | 無 | 要在平面圖或 3D 視窗。 |
| 步驟 2 `get_category_fields`：列出特定類別的所有欄位 | `approximate` `list_properties` 依關鍵字列全專案的屬性定義，不分元件類型 | 原因不明 | 某個屬性不適用某元件時，讀值才知道（`not_available`）。 |
| 步驟 3：判斷查實例或類型參數，無法確定就兩者都試 | `approximate` 用 `list_properties` 確認是哪個屬性，不從名稱猜 | 軟體不同 | |
| 步驟 4 `query_elements_with_filter`：依 equals、contains、greater、less 等條件查 | `approximate` `find_elements` 只能依類型、Tapir filter、樓層、選取；屬性值條件要讀值後自己篩 | 還沒做 | |
| 步驟 5 `get_element_info`：查單一元素所有詳細屬性 | `approximate` `get_element_table` 只讀指定的屬性 | 還沒做 | |
| 混淆欄位表：「某型號」查 Type Mark、「某個元素的編號」查 Mark | `discover` 先確認事務所把型號與個別編號放在哪個屬性（常見是元素 ID） | 軟體不同 | |
| 房間號碼與名稱是房間專用欄位 | `direct` 對象是 Zone 的號碼與名稱 | 無 | |
| 標籤上顯示的值可能是 Type Mark 或 Mark，要確認 Tag 設定後才能定 | `discover` 由使用者確認標籤顯示哪個屬性；工具不讀標籤設定 | 原因不明 | |
| 零結果排查：Mark → Type Mark → Comments → 是否連結模型元素、樓層或視圖範圍 | `unsupported` 本檔沒有這條排查路徑 | 還沒做 | 相關限制見本檔第 4 點（前景視窗）。熱連結元件與樓層範圍同樣要檢查。 |
| 常見類別與關鍵參數表（窗、門、牆、柱、樓梯、房間） | `unsupported` 沒有對照表，用 `list_properties` 探索 | 還沒做 | |
| 跨版本：查詢流程相同；Revit 2025 以後 `ElementId` 為 `long` | `direct` 以 GUID 識別，各版本流程相同 | 軟體不同 | |
| （邊界文件）分頁沒走完，不能下「查不到所以不存在」的結論 | `direct` 回傳 `total` 與 `next_offset`，回報註明是否分頁完畢 | 無 | `get_element_table` 每次最多 200 個。 |
| （邊界文件）Revit `ElementId` 與 Archicad GUID 不互通 | `direct` | 無 | GUID 跨專案不通用。 |
| （上游沒有）SI 單位與五種空值、錯誤狀態 | `direct` | 刻意改 | 出處：本檔「數值與單位」「錯誤與空值」（多項為 AC28 實測）。 |
| （上游沒有）選取為空回傳空結果，不擴大成全案 | `direct` | 刻意改 | 出處：本檔「三階段」第 2 點。 |
| （上游沒有）只接受平面圖或 3D 視窗在前景 | `direct` | 軟體不同 | Archicad 依前景視窗列出元件，見本檔第 4 點。 |
