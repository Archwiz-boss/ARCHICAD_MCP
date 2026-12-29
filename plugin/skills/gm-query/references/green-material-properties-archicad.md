---
type: Knowledge Entry
title: "綠建材資料寫入與查詢（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-gm-schema
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/GM_parameter-schema.md
    title: "BIM_MCP_study 綠建材參數與標註規範 v5（Revit 版）"
  - id: bim-gm-catalog
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/GM_catalog.md
    title: "BIM_MCP_study 綠建材目錄（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: green-material-properties-archicad
description: "把綠建材標章資料以 Archicad 自訂屬性（沿用 BIM_MCP_study v5 的 64 個 GreenMaterial_* 欄位）寫到元件上，並查詢、彙整與檢查效期；已失效標章未經使用者明確核准不得寫入。使用者要查詢或寫入綠建材資訊時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-material-review-archicad.md, finish-code-governance-archicad.md]
  tags: [綠建材, green material, GBM, TABC, property, 效期]
---

# 綠建材資料寫入與查詢（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| 共享參數 `GreenMaterial_*`（綁 ElementType） | 自訂屬性 `GreenMaterial_*`（值在元件上） |
| Type 層一次寫入，所有實例共用 | 逐元件寫入；同一做法的元件要一起選取 |
| Material 名稱編碼證號 | 不改建築材料；證號只寫在屬性上 |

欄位名稱、槽位（Mat1–Mat6）與每個槽位的欄位完全沿用上游 v5：全域 3 欄（Certified、RecycledRatio、AcousticNRC），Mat1、Mat2、Mat4、Mat5、Mat6 各 11 欄，Mat3 只有 6 個識別欄位，共 64 欄。名稱一致，明細表與上游工具的資料可以互相對照。

## 屬性建立

Archicad 自訂屬性必須指定適用的分類，這要依專案的分類系統決定，所以這個 repo 不自動建立。先用 `check_green_material_schema` 檢查缺哪些，再由使用者在屬性管理員建立（或匯入屬性 XML）。

## 查詢

- 對指定元件或整類元件讀取 Certified 與各槽位的名稱、證號、類別、效期。
- 讀不到的欄位列在 `unreadable_fields`，不當成未填；不適用於該元件的欄位另列在 `not_available_fields`，視為沒有資料；整組屬性都不適用的元件計入 `properties_unavailable`；名稱或證號讀不到、又沒有其他資料的元件計入 `data_unknown`，不計入 `without_data`。效期讀不到標為 `unreadable`，和「無法判定」分開。
- 依證號彙整：使用元件數、效期狀態。元件數不重複計算，同一元件有兩個槽位用同一個證號，仍算一個。同一標章用在多個元件時，名稱、類別、效期**各自**取讀得到的值；某個元件沒填，不算矛盾。
- 同一標章在不同元件上的值互相矛盾時，不替使用者選：該欄留空，所有的值列在 `conflicts`，並附警告。日期寫法不同但是同一天，不算矛盾。效期的判定不一致時標為 `conflicting`，列在 `conflicting_validity`，請使用者確認哪一個正確。
- 效期判定：取 ValidUntil；若是「起 ~ 迄」格式取迄日；接受西元與民國年。**解析不了的日期列為「無法判定」，不視為過期**（上游 6.1 規則：把資料品質問題當成合規問題會擋掉有效材料）。

## 寫入

1. 使用者先選好要寫入的元件（例如用 `find_elements` 找出同一做法的牆）。
2. 預覽：用 Tapir dryRun，列出要寫的欄位與值、不可編輯而略過的元件，並標出已過期的標章。
3. **已過期標章**：未經使用者明確核准不得寫入；核准後在回報中明列哪些欄位帶著失效標章。
4. 是／否與數字一律轉成文字再寫入（`true`、`0.3`），Tapir 的屬性寫入只收文字（AC28 實測）。
5. 寫入後逐筆讀回，依型別比對：是／否不分大小寫，數字依畫面顯示的小數位比對。

**復原**：每 500 個值（元件數 × 欄位數）送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批都沒有寫入的不算，但有寫入的批次又有整批被拒絕時，會補一句：通常不留復原步驟，仍可能已經改動，實際步驟可能更多；沒有東西要寫時，`note` 會說不需要復原；每一筆都被拒絕時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；有整批結果不明時，會說可能還有復原步驟。以上幾種情況只有離線測試。

## 資料來源

TABC 資料的抓取、材料組（Set）規劃與比對（上游 `GM_update`、`GM_import`、`GM_set`）不碰模型，可直接沿用上游的工具與流程；這個 repo 不收錄第三方的 TABC 資料快照。使用資料快照時，依上游 6.2 規則先回報快照的抓取時間，超過 30 天建議更新。

## 不做

- 不建立構造層或複合結構（上游 Scenario 3 的建立組合牆）。
- 不判斷綠建材使用率是否達標。

## 只可套用一次的預覽（Archicad 28 已實測）

在已儲存且可辨識位置的專案預覽，請使用者確認後再套用。每份 `plan_token` 綁定伺服器行程、連接埠、專案、預覽方案與所有會影響結果的設定，開始派送前即消耗。設定要在預覽時就給；套用只交連接埠與 `plan_token`，另外再附設定會被拒絕，要改設定就重新預覽。

若逾時、寫入或讀回中斷，錯誤訊息會列出已確認寫入的數量與識別碼（最多 50 個，並註明省略幾個）、結果不明的是哪一批與幾個，以及還沒送出的數量（中斷時的回報只有離線測試）。結果不明的不能當成成功或失敗。先檢查模型，再重新預覽並請使用者確認。

**綁定的設定**：元件、欄位與值、判定效期的日期（`as_of`）、可編輯而實際會寫入的項目，以及每個要寫入的欄位在預覽時的值。過期標章的核准（`allow_expired`）不是設定，仍須使用者明確核准。

## 不蓋掉預覽後的變更（Archicad 28 已實測，讀取失敗只有離線測試）

- 套用前會重讀要寫入的欄位。只要有一個和預覽時不同，整批拒絕，一筆都不寫，那份預覽也作廢；即使現在的值剛好等於要寫入的值也一樣。
- 拒絕訊息列出元件、欄位、預覽時的值與現在的值；項目多時列前 10 筆與總數。
- 未定義、空字串與使用者輸入的 `<Undefined>` 文字是三種不同的值，互相改變也算變更。屬性型別是數字的欄位，不論要寫入什麼，都另外比對未經顯示捨入的數值。
- 讀不到的欄位不當成沒變；回覆裡沒有值也沒有錯誤，或屬性型別不明，都算讀不到。預覽時讀不到就不發 `plan_token`，並列出元件與欄位；套用前讀不到就拒絕。兩者都分開說明「讀取失敗」與「屬性不適用於該元件」。
- 同一組欄位若有兩份預覽，套用第一份改變了值之後，第二份會被拒絕，要重新預覽。
- 重讀之後到寫入完成之間仍有很短的空檔，這段時間內的變更不會被發現；大量寫入分批送出時，空檔會長一些。
