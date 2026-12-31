---
type: Knowledge Entry
title: "寫入預覽與單次憑證（Archicad）"
status: draft
generated: { by: gemini-4-neon, at: "2026-12-30T04:44:00+08:00" }
sources:
  - id: bim-session-guard
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/031580c0385384758ea2ee803b3df2fac58dfe5f/domain/session-context-guard.md
    title: "BIM_MCP_study Session Context Guard（基準提交 031580c）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: write-preview-archicad
description: "Archicad 專用寫入工具共用的單次預覽憑證規則：專案須先儲存、憑證綁定範圍、套用只收連接埠與 plan_token、被拒絕或伺服器重啟後的處理、Teamwork 專案的提醒、寫入中斷時的回報與檢查，分批寫入的復原步驟，以及哪些建立類工具會擋同位置的重複元件、哪些還不會。套用被拒絕、寫入中斷、結果無法確認，或準備使用建立類寫入工具時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-30"
  updated: "2027-01-01"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [guarded-batch-write-archicad.md, zone-numbering.md, zone-height-batch-archicad.md, text-batch-edit-archicad.md, green-material-properties-archicad.md, wall-thickness-dimension-archicad.md, room-clear-dimension-archicad.md, grid-setout-archicad.md, dxf-column-beam-import-archicad.md, facade-panels-archicad.md, drawing-placement-archicad.md, beam-slab-alignment-archicad.md, curtain-wall-pattern-archicad.md, finish-code-governance-archicad.md, layer-visibility-archicad.md, table-worksheet-archicad.md, wall-section-batch-archicad.md]
  tags: [寫入, 預覽, plan_token, 憑證, 確認, 中斷, 重複]
---

# 寫入預覽與單次憑證（Archicad）

凡成對的 `preview_*`／`apply_*` 都適用。設定、讀回比對及每批件數見各工具 Domain。摘要依 [回覆與提問的共通寫法](reply-style-archicad.md#寫入預覽)，缺的設定一次問齊。

## 單次預覽與套用規則

1. **先儲存，再預覽**。專案未命名或 Archicad 無法提供穩定識別與位置時，先儲存再預覽。
2. **給使用者看摘要並取得同意，再套用**。只交 `port`、單次 `plan_token` 與使用者明確同意的核准參數。綠建材用 `allow_expired` 核准過期標章，`approved_unparsed_validity` 傳入逐筆核准的 ID。設定改變就重新預覽並取得同意。
3. **被拒絕要交代原因**。多給設定或核准參數缺漏、不符時，模型未寫入，原憑證仍可用。移除多餘設定，或取得明確核准後附上正確參數。[兩份預覽一次同意](reply-style-archicad.md#兩份預覽一次同意)時，任一份被拒絕一律停下、重做預覽並重新取得同意。
4. **其餘拒絕或伺服器重啟**。派送前拒絕表示本次未寫入，憑證已失效。告知原因及工具列出的變動，核對模型現況、重新預覽給使用者看並取得同意。

## Teamwork 專案

預覽有 `teamwork_warning` 就用一句話轉告，前面說過也要再說，沒有憑證也要說。可能因元件由別人保留或尚未保留而寫不進去，請使用者先在 Archicad 確認保留，套用後核對結果再傳送變更。警告不代替同意，照常使用憑證及讀回比對。

## 寫入中斷與結果不明

逾時、寫入或讀回中斷時，完整轉述已確認寫入的數量與識別碼（最多 50 個，另報省略數）、回錯或未確認數、結果不明的批次及數量、未派送數；若已收到所有寫入回覆但未完成讀回，也要說明。結果不明不得算成功或失敗。
原憑證已消耗。先請使用者查模型，核對已寫入與結果不明的項目。不要的可用 Archicad 復原退回，圖層顯示除外（見下節）。針對剩餘範圍重新預覽及取得同意。

## 分批寫入與復原

轉告 `note` 的復原次數及警告。每批通常是一步，只按一次只退最後一批。圖冊與工作圖文字沒實測，次數不確定。圖層顯示不在復原清單，按復原會退回更早的其他操作。

- 整批被拒絕通常不留復原步驟，仍可能改動。有寫入也有整批被拒絕時，實際步驟可能更多。
- 沒有東西要寫就不必復原。若每筆皆被拒絕，先查模型與復原步驟名稱，Tapir 原始碼顯示仍可能改動，未實機重現。
- 整批結果不明時可能還有復原步驟。以上四種情況只有離線測試。

## 同位置的重複元件

建立軸線（`preview_create_grids`）、立面板件（`preview_facade_panels`）、柱（`preview_create_columns`）與梁（`preview_create_beams`）時，預覽會比對模型現有的同類元件及同一批內部。同位置已有的**預設不建**，其餘照建。只有離線測試。

| 情況 | 預覽欄位 | 會不會建 |
|---|---|---|
| 同位置、同尺寸 | `duplicates`，`kind` 為 `same place and size` | 不建，除非使用者點名 |
| 同位置、尺寸不同 | `duplicates`，`kind` 為 `same place, other size` | 不建，除非使用者點名 |
| 部分重疊（長短不同的共線軸線或梁、蓋到一部分的板件、上下兩支梁身不重疊的梁、弧形梁或斜梁） | `overlaps` | 照建，只提醒 |
| 個別現有元件讀不到 | `unreadable_existing` 的數量，`note` 最前面有警告 | 照建，但不能說沒有重複 |

位置比法與容差見 [重複的軸線](grid-setout-archicad.md#重複的軸線)、[重複的板件](facade-panels-archicad.md#重複的板件)、[重複的柱](dxf-column-beam-import-archicad.md#重複的柱) 與 [重複的梁](dxf-column-beam-import-archicad.md#重複的梁)。

1. **告訴使用者**會建（`to_create`）與不建（`not_created`）的數量，逐筆列出不建的、撞到的 GUID 與 ID、相距多少。清單最多 60 筆，其餘數量看 `duplicates_not_shown`、`overlaps_not_shown`；每筆最多列 5 個現有元件。`on_hidden_layer` 表示在隱藏圖層，畫面上看不到。
2. **要照樣建，由使用者逐筆點名**。把那幾筆的 `approval_id` 放進 `approved_duplicates` 重新預覽，再取得同意。沒有全部放行的開關，AI 不可代答或推論「應該都要建」。
3. **`approval_id` 只對使用者看過的那一筆有效**。那一筆或撞到的元件，位置、尺寸或樓層變了就失效，預覽會拒絕。重新預覽並再問一次。位置與尺寸以公尺取到小數第六位（1 微米）比對，取完相同就視為沒有變動，舊核准仍有效；第 4 步的比對也一樣。
4. **預覽後有變動就拒絕套用**。同位置或重疊的元件增加、減少、移動或改尺寸時，寫入 0 次、憑證失效，重新預覽並取得同意。離計畫位置遠的變動不影響。
5. **全部都重複**就沒有東西要建，不發 `plan_token`。
6. **個別元件讀不到**（沒有 GUID、座標不是數字、同時附了錯誤等），即使全部都讀不到，仍發 `plan_token`。先轉告 `note` 最前面的警告：幾個讀不到、可能還有重複，再取得同意。
7. **讀取指令失敗、被取消或回覆格式不對**，預覽報錯、不發 `plan_token`；套用時遇到就拒絕，寫入 0 次。

一次只套用一份。兩份同一刻套用時，可能都在對方寫入前完成檢查，仍會重複。

## 重複套用不會被擋

軸線、立面板件、柱與梁會檢查，見上一節。牆厚標註與批次寫入的建立指令還不會檢查，套用前提醒使用者同一目標兩份預覽各套用一次，或預覽後有人在同位置或同一面牆加入同樣元素，都可能重複或重疊。套用後請使用者檢查模型，需要時按 `note` 復原。

- 放置視圖不檢查同一視圖是否已放過，但新圖面擋到要用的格子會拒絕，見「視圖放上圖紙與排列（Archicad）」。
- 房間淨寬標註在同樣兩個面之間已有相同標註時會拒絕（只有離線測試）。沒有接在牆柱上的標註只能用位置與數值比對。
- 綠建材等工具會在寫前比對既有欄位，值有變動就拒絕整批，見各工具 Domain。

## 參考

- 憑證在派送前消耗，綁定行程、`port`、專案識別、方案及影響結果的設定。模型或相關設定變動、換專案或連接埠、已使用、被清除、伺服器重啟，皆可能使套用在派送前遭拒。行程最多保留 256 份待套用預覽，超過就清除最舊的一份，重啟即全部失效。
- Teamwork 有回傳預覽就有警告，工具不會因此擋寫入。單人專案及輸入錯誤或讀取錯誤的回應無此欄位，錯誤時無法套用。批次試跑回滾失敗要先查模型，見 `guarded-batch-write-archicad.md` 的「限制」。

## 測試狀態

分清楚兩個時間點：套用還要重給設定的舊版，和現在只收連接埠與 `plan_token` 的版本。

- **舊版的單次預覽與憑證消耗**：7 組（建柱、建梁、軸線、立面板、放置視圖、綠建材寫入、牆厚標註）於 Windows 版 Archicad 28（Tapir 3.2.0）實測過。
- **現行版本的實機紀錄**（2026-12-30，Windows 版 Archicad 28、Tapir 3.2.0，每支只測一組小型案例）：下列 15 組只交連接埠與 `plan_token` 套用，寫入後讀回相符，同一份預覽再套用被拒絕：Zone 高度、文字、Zone 編號、裝修代碼、梁底對齊、圖層顯示、帷幕面板、牆剖面、建柱、建梁、軸線、立面板、放置視圖、綠建材寫入、牆厚標註。
  - 「預覽後模型改變要拒絕」只測了其中 9 組：Zone 高度、文字、Zone 編號、裝修代碼、梁底對齊、圖層顯示、帷幕面板、牆剖面、綠建材寫入。
  - 套用時多給設定被拒絕，只測 Zone 高度。拿別支工具的憑證被拒絕，只測了兩種組合：文字預覽交給 Zone 高度套用、Zone 高度預覽交給批次寫入套用。
  - 這一輪沒有測復原、超過一批、寫入中斷與讀回失敗。
  - 梁底對齊之後（2026-12-31）改寫了找樓板的方法，憑證機制不變，改寫後只有離線測試。
- **表格工作圖**：套用後讀回的內容相符，但畫面上文字低一格；修正後只有離線測試，仍待重測。
- **同位置的重複元件**：軸線、立面板件、柱與梁的檢查只有離線測試。
- **現行版本只有離線測試**：專案未儲存時拒絕預覽；換專案、換連接埠、伺服器重啟、超過 256 份時清除舊預覽、缺少核准旗標的拒絕；寫入或讀回中斷時的回報。
- **Teamwork 專案沒有實機測試**：所有寫入工具都一樣，預覽的 `teamwork_warning` 也只有離線測試。
