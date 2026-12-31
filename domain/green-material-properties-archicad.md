---
type: Knowledge Entry
title: "綠建材資料寫入與查詢（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T01:33:31+08:00" }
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
  version: "1.3"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [building-material-review-archicad.md, finish-code-governance-archicad.md, write-preview-archicad.md]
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

## 依據

- 建築技術規則建築設計施工編第 298 條第 5 款及第 299 條第 12 款規定適用範圍與綠建材定義。第 321 條規定室內裝修材料、樓地板面材料及窗的綠建材使用率至少 60%（窗未使用綠建材時得不計），戶外地面依條文扣除指定範圍後至少 20%。第 323 條指定依設計技術規範計算。工具提供資料與效期供建築師審閱。讀取日期 2026-12-31。[建築技術規則建築設計施工編](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0070115)
- 綠建材設計技術規範第 8 點列四種認可：指定品項的環保標章、綠建材標章、指定品項的資源再生綠色產品認定，以及中央主管建築機關認定具同等性能者。第 9 點要求申請使用執照、室內裝修審查及變更使用執照檢附有效認可文件。讀取日期 2026-12-31，植根轉載本，未逐字對官方檔。[綠建材設計技術規範](https://www.rootlaw.com.tw/Attach/L-Doc/A040040101035000-1081219-1000-001.pdf)
- 營建署 111 年 4 月 22 日營署建管字第 1110025329 號函指出，建照、雜照、申報開工、施工勘驗、竣工查驗或變更設計時已附過仍在效期內的認可文件，之後申請使用執照時即使逾期仍得作為檢附文件之一。讀取日期 2026-12-31。[臺北市政府講習資料收錄全文](https://www-ws.gov.taipei/001/Upload/845/relfile/-1/845/30107fda-32f1-41aa-88da-48daedf1e9c0.pdf)

## 查詢

- 對指定元件或整類元件讀取 Certified 與各槽位的名稱、證號、類別、效期。
- 讀不到的欄位列在 `unreadable_fields`，不當成未填；不適用於該元件的欄位另列在 `not_available_fields`，視為沒有資料；整組屬性都不適用的元件計入 `properties_unavailable`；名稱或證號讀不到、又沒有其他資料的元件計入 `data_unknown`，不計入 `without_data`。效期讀不到標為 `unreadable`，和「無法判定」分開。
- 依證號彙整：使用元件數、效期狀態。元件數不重複計算，同一元件有兩個槽位用同一個證號，仍算一個。同一標章用在多個元件時，名稱、類別、效期**各自**取讀得到的值；某個元件沒填，不算矛盾。
- 同一標章在不同元件上的值互相矛盾時，不替使用者選：該欄留空，所有的值列在 `conflicts`，並附警告。日期寫法不同但是同一天，不算矛盾。效期的判定不一致時標為 `conflicting`，列在 `conflicting_validity`，請使用者確認哪一個正確。
- 效期判定取 `ValidUntil` 的迄日。支援西元與三位數民國年、全形符號、中文年月日、八位數西元日期與日期區間。兩位數年份、無效日期及有歧義的寫法列為無法判定。
- 查詢與寫入都將晚於判定日超過 20 年的效期列為讀不懂。這是防打錯字的合理性檢查，並非法規要求。

## 寫入

欄位填寫建議以 `CertNo` 記證號、`ValidUntil` 記迄日，`Category` 可記認可種類。若專案已用 `Category` 記健康、高性能、再生或生態類別，先與建築師確認欄位用法。

1. 先問預計送件日，將日期傳給 `as_of`。使用者不知道時以當天判定，並在回覆註明。選好元件並逐格收集材料資料。一道牆依面材、底材、結構的順序分配，其他材料接續，超過六種列為未分配。Mat3 只能記基本資料，排到第三格的材料若有 TVOC、甲醛、CNS 或其他試驗資料，提醒使用者哪些欄位無法寫入。
2. 用 Tapir dryRun 預覽，列出要寫的欄位、略過的元件、效期警示與將清空的舊欄位。逐元件、逐格比對去除前後空白的證號，原證號與新證號均非空且不同時，將該格這次省略且有值的欄位設為未定義。其他槽位及全域屬性不受換證影響。請使用者確認之前，先說明 `cleared_fields` 的前 60 筆欄位及原值、總筆數 `cleared_total`、未列筆數 `cleared_omitted`，以及兩項統計。`cleared_by_field` 依槽位與欄位統計清空的元件數，`replacements_by_old_cert_no` 依舊證號統計換證的元件數，同一元件在同一舊證號下只計一次。舊證號或待清欄位讀取失敗時停在預覽。
3. 已過期標章要請使用者明確核准。先問該標章在上述哪個送件階段曾檢附，且當時是否有效，回覆記錄使用者的回答及帶著失效標章的欄位。逐筆向使用者確認每項 `unparsed_validity`，取得全部明確核准後才傳入各筆 `approval_id`，AI 不可代答。
4. 一般的是／否與數字值以文字送出。清空使用 Tapir 3.2.0 的 `UserUndefined` 狀態，數字欄位清空後為未定義。
5. 寫入後逐筆讀回，依型別比對：是／否不分大小寫，數字依畫面顯示的小數位比對。

**復原**：含換證的寫入透過 Tapir 3.2.0 的 `ExecuteCommands` 在同一個交易套用。試跑任一筆失敗即不發憑證；套用任一筆被拒時回復整次操作，只有離線測試。成功後可在復原選單查 `Replace green material certificates`。其餘寫入每 500 個值送一批，每批一個復原步驟，依 `note` 確認次數。見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

### 寫入時怎麼判定效期

標章的結束日早於預計送件日（未知時用當天），未經核准不得寫入。凡是這次有寫入任何欄位的槽位都要判定；只寫三個全域欄位時不判定，把證號與名稱連同其他欄位一起清空也不算寫入標章。

| 這次給的 `ValidUntil` | 依據 | 結果 |
|---|---|---|
| 有給 | 這次給的日期 | 過期列 `expired_licences`，解析不了列 `unparsed_validity` |
| 沒給，元件上是同一張證號（或這次沒給證號） | 每個元件上既有的 `ValidUntil`，逐元件判定 | 同上，並標 `source: element` 與是哪些元件 |
| 沒給，且換成不同的非空證號 | 該格既有效期隨換證清空 | 列 `unknown_validity`，原因 `erased`；已無值時按空值處理 |
| 沒給，首次填入證號 | 保留既有資料，但無法由原有日期證明新證有效 | 已過期列 `expired_licences`，讀不懂列 `unparsed_validity`，其餘列 `unknown_validity` |
| 給空白 | 寫完就沒有效期 | 換證時列 `unknown_validity`（`erased`）。未換證時，既有效期已過期仍列 `expired_licences` |
| 兩邊都沒有 | 無法判定 | 列 `unknown_validity`，原因 `empty`（沒填）或 `not_available`（沒有這個屬性） |

- `unknown_validity` 是**效期不明**的標章：寫入後沒有效期，或留著的效期屬於別張標章。`element_valid_until`、`element_cert_no` 是元件上原有的效期與證號。
- `unknown_validity` 只提示。對 `unparsed_validity`，先請使用者依證書更正後重預覽。槽位、證號、效期原文與來源相同的列為一筆，附元件總數、前 50 個 GUID 與未列數量。保留原文時，逐筆取得核准並將 ID 傳給 `approved_unparsed_validity`。核准 ID 綁定該筆全部元件與判定日，與過期核准 `allow_expired` 各自確認。
- 證號比對只去掉前後空白，其他寫法不同就當成不同證號。
- 若證號只差大小寫、全半形或空白，仍按換證預覽。請先向使用者確認是否為同一張，並說明 `similar_certificate_numbers` 裡舊效期已過期的元件數。
- 元件上既有的效期或證號**讀取失敗**時不發 `plan_token`：可能有過期標章沒被看到。
- 判定用到的既有值也綁在憑證裡；預覽後有變動，套用就拒絕。
- 寫入用的 `as_of` 不可早於今天，否則拒絕：上游以執行當日判定，用過去的日期會讓已過期的標章通過。晚於今天可以（判定較嚴）。唯讀查詢的 `as_of` 不受限制。

## 資料來源

TABC 資料的抓取、材料組（Set）規劃與比對（上游 `GM_update`、`GM_import`、`GM_set`）不碰模型，可直接沿用上游的工具與流程；這個 repo 不收錄第三方的 TABC 資料快照。使用資料快照時，依上游 6.2 規則先回報快照的抓取時間，超過 30 天建議更新。

## 不做

- 不建立構造層或複合結構（上游 Scenario 3 的建立組合牆）。
- 不判斷綠建材使用率是否達標。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：元件、欄位與值、判定效期的日期（`as_of`）、判定效期用到的元件既有效期與既有證號、可編輯而實際會寫入的項目，以及每個要寫入的欄位在預覽時的值。過期標章的核准（`allow_expired`）不是設定，仍須使用者明確核准。

## 不蓋掉預覽後的變更（Archicad 28 已實測，讀取失敗只有離線測試）

- 套用前會重讀要寫入的欄位。只要有一個和預覽時不同，整批拒絕，一筆都不寫，那份預覽也作廢；即使現在的值剛好等於要寫入的值也一樣。
- 拒絕訊息列出元件、欄位、預覽時的值與現在的值；項目多時列前 10 筆與總數。
- 未定義、空字串與使用者輸入的 `<Undefined>` 文字是三種不同的值，互相改變也算變更。屬性型別是數字的欄位，不論要寫入什麼，都另外比對未經顯示捨入的數值。
- 讀不到的欄位不當成沒變；回覆裡沒有值也沒有錯誤，或屬性型別不明，都算讀不到。預覽時讀不到就不發 `plan_token`，並列出元件與欄位；套用前讀不到就拒絕。兩者都分開說明「讀取失敗」與「屬性不適用於該元件」。
- 同一組欄位若有兩份預覽，套用第一份改變了值之後，第二份會被拒絕，要重新預覽。
- 重讀之後到寫入完成之間仍有很短的空檔，這段時間內的變更不會被發現；大量寫入分批送出時，空檔會長一些。

## 上游方法對照

下表照上游 BIM_MCP_study `GM_parameter-schema.md` 與 `GM_catalog.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出規則與步驟，以及本專案目前做到哪裡。現況以 `check_green_material_schema`、`get_green_material_info`、`preview_green_material_write`／`apply_green_material_write` 的程式行為為準。上方「## 對照」的三列不重複。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟或規則 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| v5 六槽位共 64 欄（全域 3、Mat1/2/4/5/6 各 11、Mat3 6） | `direct` | 無 | 欄名相同。 |
| 資料型別 YESNO、NUMBER、TEXT | `approximate`：schema 檢查只看名稱是否存在、是否可編輯，不檢查型別 | 還沒做 | 型別建錯不會在檢查時發現。 |
| 三個參數群組（認證與標示、物理與化學性能、國家標準與試驗） | `approximate`：回報屬性所在的群組名稱，不比對分組 | 還沒做 | |
| 綁定在 ElementType，不綁 Instance 與 Material | `approximate`：值寫在元件上 | 軟體不同（Revit 的 ElementType） | 同一做法的元件要一起選取，漏選的元件沒有資料。 |
| `load_shared_parameters` 依品類綁定，重複呼叫冪等略過 | `unsupported`：使用者在屬性管理員建立並指定分類 | 刻意改（上方「屬性建立」） | |
| 寫入時只傳有材料的槽位，未用槽位保持空白 | `direct` | 無 | |
| 品類未綁定時把缺的欄位列在 `MissingParameters`，不拋例外 | `approximate`：預覽缺屬性就整批拒絕；查詢要 25 個彙整欄位全部存在，缺一個就報錯 | 原因不明 | |
| Mat3 只有 6 個識別欄位；排第三的材料即使是構造層，試驗資料也不寫 | `direct`：Mat3 傳其他欄位會被拒絕 | 無 | **注意**：第三順位材料的 CNS、TVOC、甲醛資料沒有地方寫。 |
| 兩材料組合：Mat1 固定是板材（結構層）、Mat2 固定是塗料（面材層），**不可顛倒** | `discover`：一道牆按面材、底材、結構順序填槽 | 刻意改（本案建築師決定） | 面材優先，槽位由操作者填寫。 |
| 多材料組合依 `layerComposition`，否則固定順序；超過 6 個材料時依 `Structure > Finish > Substrate > Other` 分配，其餘列 `unassigned` | `discover`：一道牆依面材、底材、結構、其他分配，由操作者填槽 | 刻意改（本案建築師決定） | 優先保留表面材料資料，Mat3 有試驗資料時提醒。 |
| `Material.Name` 用 `GBM編號_TABC材料完整名稱`，Material 層只放識別 | `unsupported`：不改建築材料 | 刻意改（上方「對照」） | |
| 建立複合牆、樓板構造層（含 Core Boundary） | `unsupported` | 刻意改（上方「不做」） | |
| 6.1 不得未經使用者明確核准就把已失效標章寫進任何綠建材參數（依資料庫 `period` 判定） | `approximate`：可解析的過期日期須明確核准，讀不懂的日期逐筆核准 | 刻意改（本案建築師決定） | 換證清空既有效期後列效期不明，只提示。只有離線測試。 |
| 以**執行當日**比較結束日 | `approximate`：先問預計送件日，未知則用當天並註明 | 刻意改（本案建築師決定） | `as_of` 綁在憑證上，寫入的判定日不得早於今天。 |
| 效期格式異常（缺漏、沒有 `~`、民國年解析失敗）一律視為「未過期」並明列 | `approximate`：寫入時讀不懂的效期逐筆核准、缺漏的效期提示；查詢時兩者列為無法判定 | 刻意改（本案建築師決定） | 可解析的單日照樣判定。 |
| 核准後在回報中明載哪些欄位帶著失效標章 | `direct`：`written_with_expired_licence` | 無 | |
| 6.2 判斷前讀回資料快照抓取時間並回報，超過 30 天建議更新（不硬擋）；分 `fetchedAt`（確據）與檔案 mtime（推估）兩級且要明示；資料庫不存在要回報下一步而不是報錯 | `discover`：沒有工具；上方「資料來源」只要求回報抓取時間與 30 天 | 還沒做 | 30 天是上游記錄的檢討值（須核驗）。手動回報時不得把 mtime 當成抓取時間。 |
| 4.1 明細表依類別與證號統計綠建材總面積與使用率 | `approximate`：依證號彙整元件數與效期，沒有面積與使用率 | 還沒做 | 是否達標本專案刻意不判斷（上方「不做」）。`elements` 明細最多回 300 列，超出時沒有另報省略數。 |
| 4.2 以圖形覆寫標示有無認證 | `approximate`：`highlight_elements_by_value` 暫時標色 | 軟體不同（Revit 視圖的圖形覆寫；本專案可用的指令只有暫時 highlight） | |
| 5、目錄 §5：回覆末尾附展示網頁連結；**不得自動開啟**網頁，先問使用者 | `unsupported`：本 repo 沒有展示網頁 | 刻意改（上方「資料來源」） | 「先問再開」的規則見 [green-material-keyword-search.md](green-material-keyword-search.md)。 |
| 目錄 §1、§2、§2.1：四大類與 `GBMITEM` 代碼、需求意圖對照、8 類建材對 Revit 品類 | `unsupported`：`Category` 是自由文字，工具不檢查也不對照 | 還沒做 | |
| 目錄 §3：品項的 JSON 資料結構（含起訖日期） | `unsupported`：本 repo 不抓資料 | 刻意改（上方「資料來源」） | |
| 目錄 §4：性能數值用白話與標準單位，不用 LaTeX 與科學記號 | `unsupported`：沒有這條規定 | 還沒做 | |
