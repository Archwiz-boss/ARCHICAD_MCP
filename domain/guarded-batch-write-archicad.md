---
type: Knowledge Entry
title: "批次寫入閘門（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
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
  version: "1.3"
  created: "2026-12-22"
  updated: "2026-12-29"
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
4. 使用者確認後才能套用。每份預覽只可使用一次，送出前即失效。預覽綁定連接埠、專案識別、指令及可確認的相關元件與屬性狀態。伺服器最多保留 256 份待用預覽，超過時移除最早的一份。狀態有變、伺服器重啟或預覽被移除時，須重新預覽並確認。
   - 預覽後切換目前樓層，不影響只修改、移動、刪除既有元件或寫入屬性的批次。Archicad 以「與目前樓層的差距」記錄元件的始位樓層連結，工具會換算成實際所屬樓層再比對。元件換了樓層、連結設定改變，或讀不到目前樓層時，仍須重新預覽。
   - 批次中只要有一個新元件沒寫明樓層，或設定了始位樓層連結（`linkToSettings`），整批就綁定預覽時的目前樓層。套用時目前樓層不同，或讀不到目前樓層，工具會拒絕，這份預覽也隨之失效。請切回預覽時的樓層再重新預覽；元件本來就該建在現在的樓層時，直接重新預覽。新牆與新 Zone 的 `linkToSettings` 明寫 `newCreationMode: false` 且寫明樓層時，不算依目前樓層。
   - 依高程決定樓層的新元件，預覽會綁定決定落點的那一層（序號、標高、樓層識別）。該層標高改變、上一層降到高程以下、樓層增刪造成序號變動，套用前都會拒絕，錯誤訊息列出預覽時與現在的樓層。改名或其他樓層的標高改變不影響。高程或樓層是 `resultOf` 參照時，綁定整份樓層清單。
   - 新門窗的宿主牆（`ownerWallId`）會一併讀取並綁定。預覽在 `elements` 與 `new_elements` 列出宿主牆與它的樓層（`owner_wall_guid`）；牆移動、換樓層、讀不到或不是牆，套用前拒絕。牆移動或換樓層時，錯誤訊息列出是哪面牆，以及預覽時與現在的樓層。宿主是同批新建的牆時，`basis` 為 `owner_wall_command`，`owner_wall_command_index` 指出建立牆的指令，樓層沒有核對，不可說成已核對。宿主無法判斷時預覽就拒絕。宿主牆讀回和之前相同時，不列入「沒有變更」清單。
   - 同一批其他指令碰到新元件或其宿主牆時，不分前後，預覽都不顯示樓層：`story` 為空值，沒有核對，不可說成已核對。`changed_by_command_indexes` 列出碰到新元件的全部指令，`basis` 為 `changed_in_batch`。`owner_wall_changed_by_command_indexes` 列出碰到宿主牆的全部指令；宿主是既有的牆時 `basis` 為 `owner_wall_changed`，是同批新建的牆時仍為 `owner_wall_command`。只寫入屬性或分類，或以 `copy: true` 複製，不算碰到。
   - 每個新元件都寫明樓層時，切換樓層後仍可套用。寫法見下方「新元件的樓層」。
   - 預覽的 `new_elements` 列出目前樓層的名稱與 index，以及新元件會建在哪一層。確認前先告訴使用者。
5. 讀回確認新元件存在、刪除的元件已消失，以及屬性相符。同一批先建立再刪除的元件，最後應不存在。數字型屬性按數值核對，文字則逐字核對。單一是／否值可以忽略大小寫。用 Tapir 有型別的回應確認未定義，並以 `isDefault` 確認恢復預設值。讀回和之前相同的元件會另外列出，請使用者在 Archicad 查看。
   - 複製產生的複本無法列出或核對，因為 Tapir 只回報成功，不給 GUID。`copies_not_checked` 列出要求的份數與來源元件，`verification` 不涵蓋複本。來源是同批新建的元件時，從執行結果解析出來源；解析不到時以 `sources_unknown` 計數並在說明中寫明來源未知。來源元件可能出現在「沒有變更」清單，這不表示沒有建立複本。請使用者在 Archicad 查看。
6. 套用後先看 `verification`。若 Archicad 回報寫入成功但讀回未確認，回報批次回應與復原提示。整體讀回失敗時，`created`、`property_mismatch` 等明細可能沒有回傳。需要退回時，先確認 Archicad 的「復原」選單顯示該批次，再按 Ctrl+Z。若送出後逾時或結果不明，先請使用者確認模型有沒有改變，再重新預覽。

## 新元件的樓層

依 Tapir 3.0.0 原始碼整理，表中各類新元件都已在 Archicad 28 實測（線與先前的測試用 Tapir 3.0.0，其餘用 3.2.0）。只有直接寫在對應欄位的整數算寫明樓層；欄位名稱不符、值是 `resultOf` 參照或其他型別，都當成沒寫明。

| 指令 | 樓層欄位 | 沒寫明時 |
|---|---|---|
| `CreateArcs`、`CreateCircles`、`CreateHatches`、`CreateHotspots`、`CreateLineElements`、`CreatePolylines`、`CreateSplines` | `floorInd` | 目前樓層 |
| `CreateMeshes`、`CreateShells`、`CreateZones` | `floorIndex` | 目前樓層。Zone 的 `linkToSettings.newCreationMode` 為 `true` 時依目前樓層；有 `linkToSettings` 或喜好設定卻沒寫 `newCreationMode` 時，可能沿用工具或喜好設定，當成沒寫明 |
| `CreateWalls`、`CreateBeams`、`CreateColumns`、`CreateSlabs`、`CreateObjects`、`CreateLamps`、`CreateMorphs`、`CreateTexts` | `floorIndex` | 依高程選擇：高程以下最高的一層。牆沒寫 `zCoordinate` 時以 0 計算。決定落點的樓層綁進預覽 |
| `CreateDoors`、`CreateWindows` | 無 | 跟所屬牆同一層（Archicad 28 實測）。宿主牆的讀取與綁定也已實測 |
| `MoveElements`、`ElevateElements`、`RotateElements`、`MirrorElements` 加上 `copy: true` | 無 | 複本的始位樓層跟來源元件相同（Archicad 28 以牆實測，垂直位移超過一層也一樣） |

- 牆不寫樓層與高程時，停在 2F 套用也可能建在 1F，因為高程以 0 計算。
- 依高程選擇的指令不會用到目前樓層，但使用者沒有寫明樓層，所以仍一併綁定。
- 沒有樓層欄位的指令（門窗、複本）一律綁定目前樓層。預覽不推測複本的樓層，`story` 為空值；門窗顯示宿主牆的樓層；宿主牆由同一批的指令建立或改動時為空值，不分前後。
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
- 屬性以外的欄位（例如牆高、位置）不逐一比對要求值，只回報元件讀回有沒有改變。
- 未儲存或無法取得位置的專案無法產生預覽。等待套用完成前，請保持同一個專案開啟。Tapir 分開處理專案查詢與批次寫入，切換專案後須重新確認連接埠和專案，再做新的預覽。
- 只建立新元件且未引用既有元件時，套用前的快照只涵蓋專案識別、連接埠及指令（含復原名稱）。例如其他元件在預覽後被新增，這份預覽仍可能有效。
- 綁定目前樓層的批次，送出前最後一步會再讀一次目前樓層。Tapir 無法在批次內檢查樓層，讀取到執行之間仍有極短的空檔。套用完成前請不要切換樓層，或在每個新元件寫明樓層。
- 樓層只在讀取前後比對。讀取期間切換樓層又切回原樓層，可能無法發現。
- 凡是同批其他指令碰到新元件或其宿主牆，預覽就不顯示樓層。只改圖層或升降也一樣。Archicad 28 以牆實測，改圖層、垂直移動與升降都不會改變始位樓層，但其他類型沒有測，工具維持不顯示。屬性、分類的寫入與 `copy: true` 的複製除外。
- 套用後不核對新元件的實際樓層，`verification` 不包含這一項，`not_checked` 會寫明。請使用者在 Archicad 查看新元件在哪一層。
- 牆同時寫 `favoriteName` 與 `floorIndex` 時，喜好設定若帶相對樓層連結，新牆可能不在寫明的樓層。工具仍當成寫明樓層，預覽也顯示寫明的樓層。Archicad 28 實測由帶相對樓層連結的牆建立的喜好設定，3 次都建在寫明的樓層；喜好設定本身的 `newCreationMode` 為 `true` 時沒有測到。
- 預覽的屬性變更也會列出新值與舊值相同的寫入。
- Archicad 28 已實測一般流程、刪除核准、復原、切換樓層、新元件的樓層、複本的說明、樓層標高改變的拒絕、宿主牆的讀取與綁定、同一批其他指令改動新元件或宿主牆、明寫 `newCreationMode: false` 的 Zone 與牆，以及超過 100 筆的省略提示。只有離線測試的部分：讀回失敗的回報、宿主牆讀不到、來源解析不到的複本、高程或樓層是 `resultOf` 參照。
- 同一批先開門、再改宿主牆的樓層時，Archicad 28 讀回的門仍在原樓層，牆已在新樓層。要改牆的樓層，請先改牆再開門，套用後到 Archicad 核對。
- 尚未實測：Teamwork、熱連結、大量寫入，以及 Archicad 28 以外的版本。
