---
type: Knowledge Entry
title: "批次寫入閘門（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:40:10+08:00" }
sources:
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
  - id: multiconn
    resource: https://pypi.org/project/multiconn-archicad/0.11.2/
    title: "multiconn_archicad 0.11.2 的 ExecuteCommands 說明"
name: guarded-batch-write-archicad
description: "沒有專用工具可用時，把一批 Tapir 寫入指令先在 Archicad 內試跑並還原，使用者確認後再以單一復原步驟寫入、讀回核對。使用者要做專用工具以外的批次建立、修改、移動或刪除時讀這份。"
metadata:
  version: "1.7"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [archicad-terminology-map.md]
  tags: [批次寫入, ExecuteCommands, dryRun, 預覽, 復原]
---

# 批次寫入閘門（Archicad）

## 何時用

先找專用工具。專用工具會檢查建築作業的規則（排序、對位、單位、命名），批次閘門只保證「先試跑、確認後才寫」。讀取與探索可以搭配 tapir-archicad-mcp 查指令與參數格式。

## 方法

1. 以 Tapir 原本的格式列出指令，一批最多 50 個。只接受 Tapir 允許進批次的 56 種：元件的建立、修改、移動、刪除，以及圖層、屬性、分類。
2. 試跑時 Archicad 會執行整批再還原。工具隨後重新讀取批次引用的既有元件及屬性，也會檢查試跑新建的元件是否已消失。
3. 給使用者看指令、相關元件、屬性的舊值與新值，以及試跑回應。舊值中 `undefined: true` 表示未定義，使用者輸入的 `<Undefined>` 仍顯示為文字。新值的 `new_status` 分開標示恢復預設值（`Default`）與設為未定義（`UserUndefined`）。`trial_guid` 是試跑新建元件的暫時識別，還原後即失效。
   - 元件與屬性變更各最多列 100 筆。元件的總數與省略數見 `elements_involved`、`elements_omitted`，屬性變更則見 `property_changes_total`、`property_changes_omitted`。
   - 回傳的 `commands` 只列指令名稱。完整內容見此次傳入的 `commands` 參數。有省略時，先告知使用者各省略幾筆，檢視完整內容並列出省略的項目再請求確認，或拆成每批每種清單最多 100 筆，分別重新預覽。
4. 使用者確認後才能套用。每份預覽只可使用一次，送出前即失效。預覽綁定連接埠、專案識別、指令及可確認的相關元件與屬性狀態。伺服器替批次寫入最多保留 256 份待用預覽，和其他寫入工具分開計算，超過時移除最早的一份。狀態有變、伺服器重啟或預覽被移除時，須重新預覽並確認。
   - 預覽後切換目前樓層，不影響只修改、移動、刪除既有元件或寫入屬性的批次。Archicad 以「與目前樓層的差距」記錄元件的始位樓層連結，工具會換算成實際所屬樓層再比對。元件換了樓層、連結設定改變，或讀不到目前樓層時，仍須重新預覽。
   - 每個新元件都要在指令裡寫明樓層，欄位見下方「新元件的樓層」。沒寫明、寫在別的欄位名稱，或值不是直接寫的整數（例如 `resultOf` 參照、文字、小數），預覽在試跑前就拒絕，不送出任何指令。訊息指出第幾個指令、清單中的第幾筆（有 `id` 或 `name` 時一併列出）與該填的欄位。工具不從目前樓層或高程推測樓層。
   - 批次中有門窗、複本（`copy: true`），或設定了始位樓層連結（`linkToSettings`），整批就綁定預覽時的目前樓層：門窗與複本沒有樓層欄位，連結則是相對於目前樓層。套用時目前樓層不同，或讀不到目前樓層，工具會拒絕，這份預覽也隨之失效。請切回預覽時的樓層再重新預覽；元件本來就該建在現在的樓層時，直接重新預覽。新牆與新 Zone 的 `linkToSettings` 明寫 `newCreationMode: false` 時，不算依目前樓層。新元件帶相對樓層連結時，那一筆的每個值都要直接寫出；用了 `resultOf` 參照，預覽在試跑前就拒絕。
   - 門窗跟著宿主牆（`ownerWallId`）所在的樓層。宿主牆會一併讀取並綁定。預覽在 `elements` 與 `new_elements` 列出宿主牆與它的樓層（`owner_wall_guid`）；牆移動、換樓層、讀不到或不是牆，套用前拒絕。牆移動或換樓層時，錯誤訊息列出是哪面牆，以及預覽時與現在的樓層。宿主是同批新建的牆時，`basis` 為 `owner_wall_command`，`owner_wall_command_index` 指出建立牆的指令，預覽不顯示樓層，不可說成已核對；寫入後才和那面牆比對。宿主無法判斷時預覽在試跑前就拒絕。宿主牆讀回和之前相同時，不列入「沒有變更」清單。
   - 同一批其他指令碰到新元件或其宿主牆時，不分前後，預覽都不顯示樓層：`story` 為空值，沒有核對，不可說成已核對。`changed_by_command_indexes` 列出碰到新元件的全部指令，`basis` 為 `changed_in_batch`。`owner_wall_changed_by_command_indexes` 列出碰到宿主牆的全部指令；宿主是既有的牆時 `basis` 為 `owner_wall_changed`，是同批新建的牆時仍為 `owner_wall_command`。只寫入屬性或分類，或以 `copy: true` 複製，不算碰到。
   - 只建立寫明樓層的元件、沒有門窗、複本與始位樓層連結的批次，切換樓層後仍可套用。
   - 寫明的樓層 index 必須在專案的樓層清單裡。不在清單裡，或讀不到樓層清單，試跑前就拒絕。訊息指出第幾個指令、第幾筆與寫了什麼，並列出專案現有的樓層（最多 30 層，其餘寫明還有幾層）。套用時和送出前各再核對一次：那一層已刪除，或同一個 index 已經是另一層（Tapir 的 `floorId` 不同），就拒絕。沒有新元件的批次不受影響。
   - 批次建牆時，預覽的 `wall_elevations` 換算出每面新牆的牆底絕對高程（公尺，由專案原點起算）。`walls` 逐面列出第幾個指令、第幾筆、`id`、寫明的樓層與標高、寫入的 `zCoordinate` 與 `bottom_elevation_m`，最多 100 面，其餘數量見 `walls_omitted`。`groups` 依樓層與高程分組，包含全部的牆。確認前先把 `groups` 的絕對高程告訴使用者。
   - 算不出高程時 `bottom_elevation_m` 為空值，`reason` 寫明原因：`zCoordinate` 是 `resultOf` 參照或不是數字、同一批其他指令可能移動這面牆、同一筆有相對於目前樓層的始位樓層連結，或讀不到樓層標高。照實告訴使用者，不要自己推算。
   - 新牆寫明的樓層，標高也綁進預覽。套用時或送出前標高不同、讀不到，就拒絕，訊息列出預覽時與現在的標高。改樓層名稱，或改其他樓層的標高，不影響。
   - 預覽的 `new_elements` 列出目前樓層的名稱與 index，以及新元件寫明的樓層；門窗列宿主牆現在的樓層。`basis` 為 `home_story_link`（同一筆另有相對樓層連結）、`copy`、`owner_wall_command`、`owner_wall_changed`、`changed_in_batch` 時 `story` 為空值。確認前先告訴使用者。
5. 讀回確認新元件存在、刪除的元件已消失，以及屬性相符。同一批先建立再刪除的元件，最後應不存在。數字型屬性按數值核對，文字則逐字核對。單一是／否值可以忽略大小寫。用 Tapir 有型別的回應確認未定義，並以 `isDefault` 確認恢復預設值。讀回和之前相同的元件會另外列出，請使用者在 Archicad 查看。
   - 每個新元件的實際樓層都讀回，和指令寫明的樓層比對；門窗和宿主牆寫入後所在的樓層比對。相符的數量見 `stories_checked`。樓層不同的列在 `story_mismatch`（第幾個指令、第幾筆、GUID、寫明的樓層與讀回的樓層），`verification` 為 `mismatch`。讀不到樓層、Tapir 沒有回傳新元件的 GUID，或宿主牆讀不到的，列在 `story_unreadable` 並附原因，`verification` 為 `unverified`。兩種都不算成功。同一批又刪掉的新元件不比對；已列在 `created_but_missing` 的不重複列。
   - 每面新牆的牆底也讀回，和預覽的絕對高程比對，容許誤差 1 mm：Archicad 與回應都用雙精度數值，捨入誤差遠小於 1 mm；相對與絕對弄混時，差距是整個樓層標高。讀回值 = 牆所在始位樓層的標高 + `bottomOffset`，`bottomOffset` 是相對於始位樓層的值（Tapir 3.0.0、3.2.0 原始碼）。相符的數量見 `wall_elevations_checked`。不符的列在 `wall_elevation_mismatch`（第幾個指令、第幾筆、GUID、預期與讀回的絕對高程），`verification` 為 `mismatch`。讀不到，或預覽就沒有高程可比的，列在 `wall_elevation_unverified` 並附原因，`verification` 為 `unverified`。兩種都不算成功。
   - 複製產生的複本無法列出或讀回，因為 Tapir 只回報成功，不給 GUID。批次中有複本時，寫入照常進行，但 `verification` 為 `unverified`，不算成功；`copies_not_checked` 列出要求的份數與來源元件。來源是同批新建的元件時，從執行結果解析出來源；解析不到時以 `sources_unknown` 計數並在說明中寫明來源未知。來源元件可能出現在「沒有變更」清單，這不表示沒有建立複本。請使用者在 Archicad 查看。
   - 套用結果的每份清單最多列 100 筆，旁邊的 `<清單名稱>_total` 是完整總數，`<清單名稱>_omitted` 是省略筆數：`created`、`created_but_missing`、`deleted_but_present`、`unexpectedly_missing`、`property_mismatch`、`no_visible_change`、`read_back_errors`、`story_mismatch`、`story_unreadable`、`wall_elevation_mismatch`、`wall_elevation_unverified`，以及 `copies_not_checked` 裡的 `sources`。各份清單分開計算上限；`property_mismatch` 先列讀到不同值的，再列無法確認的。`success` 與 `verification` 一律依完整清單判定。有省略時，把總數與省略筆數告訴使用者，不要把列出來的筆數當成全部。Tapir 的原始回應（`answers`、`batch_response`）不截斷，新元件的完整 GUID 在那裡。
6. 套用後先看 `verification`。若 Archicad 回報寫入成功但讀回未確認，回報批次回應與復原提示。整體讀回失敗時，`created`、`property_mismatch` 等明細可能沒有回傳。需要退回時，先確認 Archicad 的「復原」選單顯示該批次，再按 Ctrl+Z。若送出後逾時或結果不明，先請使用者確認模型有沒有改變，再重新預覽。

## 新元件的樓層

樓層欄位依 Tapir 3.0.0 與 3.2.0 原始碼整理。只有直接寫在對應欄位的整數算寫明樓層；欄位名稱不符、值是 `resultOf` 參照或其他型別，都算沒寫明，預覽拒絕。

| 指令 | 樓層欄位 | 處理 |
|---|---|---|
| `CreateArcs`、`CreateCircles`、`CreateHatches`、`CreateHotspots`、`CreateLineElements`、`CreatePolylines`、`CreateSplines` | `floorInd` | 必填。沒寫明就拒絕 |
| `CreateWalls`、`CreateBeams`、`CreateColumns`、`CreateSlabs`、`CreateObjects`、`CreateLamps`、`CreateMorphs`、`CreateTexts`、`CreateMeshes`、`CreateShells` | `floorIndex` | 必填。沒寫明就拒絕 |
| `CreateZones` | `floorIndex` | 必填，可寫 2 或 2.0。有 `linkToSettings` 或喜好設定卻沒明寫 `newCreationMode: false` 時，另外綁定目前樓層 |
| `CreateDoors`、`CreateWindows` | 無 | 必須給 `ownerWallId`：既有牆的 GUID，或以 `resultOf` 指向同批較早 `CreateWalls` 的 `elements[n].elementId`。門窗跟宿主牆同一層，寫入後和宿主牆的樓層比對 |
| `MoveElements`、`ElevateElements`、`RotateElements`、`MirrorElements` 加上 `copy: true` | 無 | 可以執行，但複本讀不回來，結果不算成功 |

- 寫明樓層後實際建在該層：牆、Zone、樑、柱、樓板、物件、燈具、變形體、文字、網面、殼、弧、圓、填充、熱點、折線、樣條線在 Archicad 28 實測過（Tapir 3.2.0）。線（`CreateLineElements`）寫明樓層的實測沒有單獨記錄，待實機確認。其他 Archicad 版本都待實機確認。
- 門窗跟所屬牆同一層、複本的始位樓層跟來源元件相同，是 Archicad 28 的實測結果（複本以牆實測，垂直位移超過一層也一樣）。工具不據此推測：門窗寫入後讀回比對，複本的樓層不顯示。
- 牆寫明 `floorIndex` 後，`zCoordinate` 是相對於該樓層的底部偏移，不是絕對高程；沒寫 `zCoordinate` 時是 0，牆底就在該樓層標高（Tapir 的欄位說明與 3.0.0、3.2.0 原始碼）。這個值在套用喜好設定與工具預設值之後才寫入，所以兩者的底部偏移都不會帶進來。手上是絕對高程時，要先減掉該層標高。例如 2F 標高 3 m，牆底要在絕對高程 3.5 m，就寫 `floorIndex: 1`、`zCoordinate: 0.5`；寫成 3.5，牆底會在 6.5 m。
- 上面這種錯誤在實機發生過：Archicad 28 build 3001、Tapir 3.2.0，直接用 `CreateWalls` 建測試模型時寫了樓層又填樓層標高，牆浮高了一個樓層標高，後來用 `ModifyWalls` 把 `bottomOffset` 設為 0 才修正。預覽列出絕對高程、寫入後讀回，就是為了擋下它。
- 樑、柱、樓板、物件、燈具與變形體的高程依原始碼仍是絕對高程，再換算成對寫明樓層的偏移；這一點沒有實測，工具也不列出、不讀回它們的高程，請以寫入後在 Archicad 看到的位置為準。
- 預覽不推測複本的樓層，`story` 為空值；門窗顯示宿主牆的樓層；宿主牆由同一批的指令建立或改動時為空值，不分前後。
- 新元件建在目前看不見的樓層時，Archicad 會跳出提示視窗並停住，要由使用者自己按「繼續」，之後的指令才會有回應。指令可能逾時；不可重送，先檢查模型有沒有新元件。預覽前先切到要建立的樓層，可以減少這種情況。
- 不加 `copy` 的移動、升降、旋轉、鏡射不建立新元件，不受限制。

## 規則

- 請在要求使用者明確核准刪除前，列出所有刪除對象，包括預覽省略的項目。取得明確核准後才可送出 `allow_delete=true`。
- 屬性寫入的 `valueStatus` 是 `Default`（回到預設值）或 `UserUndefined`（設為未定義）時，不可再附 `propertyValue`。Archicad 會忽略附上的值，預覽和結果就會不同，所以整批拒絕，不送出任何指令。空字串也算附上了值。要回到預設或設為未定義，就移除 `propertyValue`；要寫入值，就移除 `valueStatus` 或改為 `Value`。
- 熱連結元件不寫，請到來源檔修改。
- 任一指令失敗，整批還原，不會留下做到一半的結果。
- 寫入後是一個復原步驟，在 Archicad 按 Ctrl+Z 可以整批退回。

## 限制

- 試跑不是純讀取。Archicad 會短暫執行再還原，請在使用者沒有正在編輯時執行。
- Tapir 說明中，還原只在 Archicad 27 與 29 測過，本專案另外在 28 實測過；其他版本第一次使用時請在專案副本上試。
- 刪除自動 Zone 的邊界但沒有一起刪除該 Zone 時，Archicad 可能跳出對話框並停住，要有人按掉才會繼續。
- 建立門窗時，目前視窗必須是平面圖。
- 屬性以外的欄位（例如牆高、位置）不逐一比對要求值，只回報元件讀回有沒有改變。例外是新元件的樓層與新牆的牆底高程。
- 未儲存或無法取得位置的專案無法產生預覽。等待套用完成前，請保持同一個專案開啟。Tapir 分開處理專案查詢與批次寫入，切換專案後須重新確認連接埠和專案，再做新的預覽。
- 只建立新元件且未引用既有元件時，套用前的快照只涵蓋專案識別、連接埠、指令（含復原名稱）、寫明的樓層，以及新牆所在樓層的標高。例如其他元件在預覽後被新增，這份預覽仍可能有效。
- 綁定目前樓層的批次（有門窗、複本或始位樓層連結），送出前會再讀一次目前樓層。Tapir 無法在批次內檢查樓層，讀取到執行之間仍有極短的空檔。套用完成前請不要切換樓層。
- 樓層只在讀取前後比對。讀取期間切換樓層又切回原樓層，可能無法發現。
- 凡是同批其他指令碰到新元件或其宿主牆，預覽就不顯示樓層。只改圖層或升降也一樣。Archicad 28 以牆實測，改圖層、垂直移動與升降都不會改變始位樓層，但其他類型沒有測，工具維持不顯示。屬性、分類的寫入與 `copy: true` 的複製除外。
- 樓層的讀回是寫入之後才做的：發現不符時，元件已經建立，請依復原提示退回。高程只比對新牆的牆底；其他新元件的高程，以及所有新元件的平面位置，都不比對。
- 同一批其他指令把新元件改到別的樓層時，讀回會和建立時寫明的樓層不同，照樣列為不符。要建在哪一層，請直接在建立指令寫那一層。
- 同一批其他指令碰到新牆時，不論實際有沒有改到高度，牆底都不算核對過，結果是 `unverified`。要得到核對過的結果，請在建立指令直接寫最後的高度，不要在同一批再改這面牆。
- 樓層標高、樓層是否存在，也是在送出前再讀一次，讀取到執行之間仍有極短的空檔。這段時間改了標高，寫入後的讀回會列為不符。
- 送出前的最後一次讀取一律是專案識別：已換成別的專案，或讀不到，就拒絕，不寫入，須重新預覽。核對到執行之間仍有極短的空檔，套用完成前請不要切換專案。
- 牆同時寫 `favoriteName` 與 `floorIndex` 時，喜好設定若帶相對樓層連結，新牆可能不在寫明的樓層。預覽顯示寫明的樓層，寫入後讀回比對，不在該層就列為不符。Archicad 28 實測由帶相對樓層連結的牆建立的喜好設定，3 次都建在寫明的樓層；喜好設定本身的 `newCreationMode` 為 `true` 時沒有測到。
- 預覽的屬性變更也會列出新值與舊值相同的寫入。
- Archicad 28 已實測一般流程、刪除核准、復原、寫明樓層的新元件、複本的說明、宿主牆的讀取與綁定、同一批其他指令改動新元件或宿主牆、明寫 `newCreationMode: false` 的 Zone 與牆，以及超過 100 筆的省略提示。這些實測用的是改動前的版本。只有離線測試的部分：沒寫明樓層的拒絕、不存在的樓層的拒絕、新牆絕對高程的預覽與讀回、樓層標高改變時的拒絕、送出前再核對專案、寫入後的樓層讀回與不符回報、有複本時不算成功、讀回失敗的回報、宿主牆讀不到、來源解析不到的複本、套用結果清單超過 100 筆時的省略。
- 同一批先開門、再改宿主牆的樓層時，Archicad 28 讀回的門仍在原樓層，牆已在新樓層；讀回會把這扇門列為樓層不符。要改牆的樓層，請先改牆再開門。
- 尚未實測：Teamwork、熱連結、大量寫入，以及 Archicad 28 以外的版本。

## 上游方法對照

上游沒有對應的方法：2026-12-31 在上游 BIM_MCP_study 提交 `031580c` 的 `domain/` 沒有找到這一條，本條目是本專案依 Tapir 的 `ExecuteCommands` 撰寫（見頁首 `sources`），所以沒有步驟差異表。

上游另有概念相近的工具 `batch_modify_elements`（`MCP-Server/src/tools/model-review-tools.ts`）：預設試跑後回滾，改參數、換類型、移動、複製、旋轉，一次最多 200 個操作（上游記錄的檢討值，須核驗），不支援刪除。本條目沒有依據它改寫。
