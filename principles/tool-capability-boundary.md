---
type: Principle
title: "工具能力邊界（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-tool-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/tool-capability-boundary.md
    title: "BIM_MCP_study MCP 工具能力邊界定義表"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界（AC28 實測）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: tool-capability-boundary
description: "Archicad 官方 JSON API 與 Tapir 能做與不能做的事、已知陷阱與降級方式。判斷一個需求在 Archicad 做不做得到、或工具結果看起來怪怪的時候讀。"
---

# 工具能力邊界（Archicad）

編號 A 開頭，與上游 Revit 側的 L 編號[^bim-tool-boundary]區隔。每條標明證據來源；「上游實測」指 BIM_MCP_study 在 AC28 的紀錄[^bim-adapter-boundary]，「規格」指 Tapir 指令說明[^tapir]，尚未在本 repo 實機重現；「AC28 實測」指本 repo 在 Archicad 28（Windows）的測試，未註明日期的是 2026-12-22。

### A1：寫入回報成功不等於有寫入（上游實測）

屬性寫入的失敗只出現在逐筆 `executionResults`，整體呼叫不報錯。鎖定樓層上 105 個 Zone 回報成功、實際 0 個改動。**處理**：寫入前用 `IsEditable` 過濾，寫入後逐筆檢查並 read-back。

### A2：屬性「可編輯」≠ 元素現在可寫（上游實測）

`propertyIsEditable` 說的是屬性定義。元素是否可寫只看 `IsEditable` filter（鎖定、Teamwork 未保留、熱連結都會掉出）。

### A3：格式化字串會合併不同數值（上游實測）

預設讀回的是依專案小數位格式化的字串。**處理**：計算、分組、比較一律用 `useSIUnits`。

### A4：Zone 邊界幾何指令不適合批次（上游實測）

逐一呼叫 Zone 邊界幾何，同一 GUID 首次成功後持續逾時。**處理**：用 `GetRelationsOfElements` 的 `wallParts` 批次取得邊界關係。

### A5：Zone 有多種面積與周長（上游實測）

「計算面積」與「被測量的面積」常不一致（一個專案 42 個 Zone 中 36 個）。加總前必須先確定用哪一個，且 Zone 面積不得作為送審依據。

### A6：dryRun 只有部分指令支援（規格）

Tapir 3.0 的 `SetPropertyValuesOfElements` 有 `dryRun`；`ModifyZones` 沒有。需要預覽的寫入優先走有 `dryRun` 的路線；Tapir 忽略 `dryRun` 時（舊版）必須停止。

### A7：版本差異（規格）

Tapir 有 92 個指令的說明提到版本限制，例如 Story 的 `ifcId` 在 AC28 起才有、Highlight 的非高亮顏色在 AC25 被忽略。新工具要在 AC25–29 分別確認。

### A8：Highlight 是暫態（規格）

`HighlightElements` 不寫入模型、不進存檔。需要永久上色時屬於 Graphic Override 規則，另案處理。

### A9：沒有改專案單位的入口（規格盤點）

官方 JSON API 與 Tapir 都沒有修改專案單位的指令；Revit 的 `set-project-units` 不轉譯。

### A10：熱連結元素的歸屬（上游實測）

碰撞與關係查詢中，熱連結元素不一定回傳可對應的 GUID 歸屬。涉及熱連結的工作流要先設計排除規則。

### A11：大量請求後 Tapir 可能停止回應（上游實測）

短時間內大量列舉與關係查詢後，曾出現找不到任何 Archicad 的情況，但 Archicad 仍在執行、port 仍在監聽。這和「沒裝 Tapir」「沒開 Archicad」從回應上分不出來。**處理**：停止重試，回報「無法確認執行個體狀態」；結束殘留的 server 行程、等幾分鐘再試。不要記成某個指令做不到。工具設計上用批次（每批 500 個元素、每批 50 個 Zone）並避免重複查詢。

### A12：Highlight 的線框副作用（規格）

`HighlightElements` 可以把 3D 視窗中沒被高亮的元素切成線框，看起來像整個模型壞掉。這是 Tapir 疊加的暫時狀態，Archicad 的 3D 樣式與模型視圖選項裡關不掉。**處理**：本 repo 不開線框；任何會高亮的流程都要在同一次互動告訴使用者用 `clear_highlight` 清除，或流程結束時自動清除。

### A13：空結果不等於不存在（上游實測）

property 不適用於某元件時讀回空值，回應中沒有欄位區分「沒有值」和「不適用」；分頁沒走完就下結論，會誤判「專案裡沒有這個屬性」。**處理**：空值不當 0；任何「查不到所以做不到」的結論，要先確認查的系統對（Property、Classification、Attribute、Library Part 參數，見 domain `archicad-terminology-map.md`）、範圍對、清單完整。

### A14：帷幕牆單片面板不能指定類別（AC28 實測）

`ModifyCurtainWallPanels` 在 AC28 對每片面板都回報「Archicad accepted the change but did not apply the panel class」，平面與 3D 視窗結果相同，原因未確定。**處理**：改寫帷幕牆的樣式格，見 domain `curtain-wall-pattern-archicad.md`；這條路線在 AC28 實測通過。

### A15：元件清單依前景視窗而變（AC28 實測）

`GetElementsByType` 在剖面視窗只列出剖面中的元件，沒有錯誤。平面圖與 3D 視窗正常。圖紙與工作圖未測，工具一併擋下。

### A16：隱藏的區域沒有關係（AC28 實測）

區域的圖層隱藏時，`GetRelationsOfElements` 回傳的門窗兩側會少掉它。牆與門窗隱藏則沒有影響。用 `IsVisibleByLayer` 檢查區域後警告。

### A17：屬性寫入只收文字（AC28 實測）

`SetPropertyValuesOfElements` 的值一律是文字，數字與是／否直接送會被拒絕。讀回時是／否為 `True`／`False`，數字依顯示小數位捨入。

### A18：隱藏圖層的元件讀成不可編輯（AC28 實測）

`IsEditable` 過濾會排除隱藏圖層上的元件。回報略過原因時要分開說明，否則使用者會去找鎖定或 Teamwork 保留的問題。

### A19：圖層狀態依視窗而定（AC28 實測）

`ModifyLayers` 只改前景視窗的狀態，工作圖與平面圖互不影響。

### A20：讀不到開口工具的尺寸（規格）

`GetOpeningDetails` 要 Archicad 29。舊版只能列出開口元件，不能判斷它能不能通行。

### A21：以喜好設定建柱失敗（AC28 實測，原因未查）

`GetFavoritesByType` 列出的名稱，交給 `CreateColumns` 卻回報找不到。柱請改用建築材料。

### A22：未定義的屬性值讀回來是一串字（AC28 實測，2026-12-27）

`GetPropertyValuesOfElements` 對未定義的屬性回 `<Undefined>` 文字，而且標示為可用，介面語言是中文也一樣；不適用的屬性則回錯誤。這串字和使用者自己輸入的相同文字分不出來。`GetTypedPropertyValuesOfElements` 會回 `userUndefined`，可以分辨。官方的 `API.GetPropertyValuesOfElements` 也有這個狀態，但部分內建屬性回「不支援」。**處理**：遇到 `<...>` 的值才查有型別的讀值；查不到狀態就回錯誤，不猜。未定義可能是沒有人填過，也可能是使用者主動設為未定義，兩者讀回來相同。

### A23：樓層序號可以跳過 0（AC28 實測，2026-12-27）

`GetStories` 的 `index` 從 0 起算，樓層設定開啟跳過 0（`skipNullFloor`）時，畫面上的序號從地面層起加 1。**處理**：指令一律用 `index`，對使用者說樓層時用名稱，或用 `get_stories` 的 `shown_number`。沒有回報 `skipNullFloor` 時，序號視為不明。

### A24：畫面數值依工作單位，公制下工具的樓層數值是公尺（AC28 實測，2026-12-28）

工作單位設為公釐、公分、公尺時，`GetStories` 的標高與層高都是同樣的公尺數值；切換工作單位與計算單位時，`useSIUnits` 的長度與角度不變。面積、體積的單位切換與英制樓層未實測。樓層設定等畫面依「工作單位」顯示；不開 SI 的屬性字串依「計算單位」。**處理**：和畫面核對前先換算。用 API（`SetProjectPreferences`）切換工作單位後，樓層設定中正在編輯的那一列仍顯示原單位的數字，其他列才是新單位；核對時看非編輯的列。

### A25：內建的 Zone 編號不能用屬性清空（AC28 實測，2026-12-28）

以 `SetPropertyValuesOfElements` 把內建 Zone 編號寫成空字串，回報成功但編號不變；`ModifyZones` 可以清空。**處理**：寫入後一定讀回，不只看回報。
