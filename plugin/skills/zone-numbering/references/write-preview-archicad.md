---
type: Knowledge Entry
title: "寫入預覽與單次憑證（Archicad）"
status: draft
generated: { by: gemini-4-neon, at: "2026-12-30T01:55:00Z" }
sources:
  - id: bim-session-guard
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/031580c0385384758ea2ee803b3df2fac58dfe5f/domain/session-context-guard.md
    title: "BIM_MCP_study Session Context Guard（基準提交 031580c）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: write-preview-archicad
description: "Archicad 專用寫入工具共用的單次預覽憑證規則：專案須先儲存、憑證綁定範圍、套用只收連接埠與 plan_token、被拒絕或伺服器重啟後的處理、寫入中斷時的回報與檢查，以及建立類工具不擋重複的已知限制。套用被拒絕、寫入中斷、結果無法確認，或準備使用建立類寫入工具時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-30"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [guarded-batch-write-archicad.md, zone-numbering.md, zone-height-batch-archicad.md, text-batch-edit-archicad.md, green-material-properties-archicad.md, wall-thickness-dimension-archicad.md, grid-setout-archicad.md, dxf-column-beam-import-archicad.md, facade-panels-archicad.md, drawing-placement-archicad.md]
  tags: [寫入, 預覽, plan_token, 憑證, 確認, 中斷, 重複]
---

# 寫入預覽與單次憑證（Archicad）

## 適用範圍

適用本專案所有成對的專用寫入工具（`preview_*` 與 `apply_*`）。各工具各自綁定的特定設定、寫入後讀回比對規則與分批復原次數，見各自的 Domain 條目。

## 單次預覽與套用規則

- **專案須先儲存**：在已儲存且 Archicad 可辨識位置的專案才能預覽。未命名的暫存專案，或 Archicad 無法回傳穩定專案識別與位置時，預覽會直接拒絕；先儲存專案再重新預覽。
- **憑證綁定內容**：每份 `plan_token` 綁定伺服器行程、連接埠（`port`）、專案識別、預覽方案，以及所有會影響結果的設定（各工具具體綁定的項目見各自條目）。
- **只能用一次**：`plan_token` 在開始派送寫入前即消耗，無法重複使用。伺服器記憶體中最多保留 256 份待套用的預覽，超過時最舊的預覽會被清除。
- **套用不收其他設定**：所有設定都要在預覽時給完。套用時只交 `port` 與 `plan_token`，寫入的就是預覽給使用者看過的內容；套用時另外再附其他設定會在寫入前被拒絕。唯一例外是需要使用者明確同意的核准旗標（例如綠建材過期標章的 `allow_expired`），仍須經使用者明確核准才在套用時附上。要改任何設定，必須重新預覽並請使用者重新確認。
- **被拒絕或伺服器重啟後怎麼辦**：
  - **憑證仍可使用的兩種拒絕**：套用時多附其他設定被拒絕，或缺少必要的核准旗標（例如綠建材過期標章的 `allow_expired`）被拒絕時，沒有寫入，原憑證仍可使用。前者改成只交 `port` 與 `plan_token`；後者先向使用者取得明確核准，再以原憑證附上該旗標。
  - **其餘拒絕或伺服器重啟**：若預覽後模型或相關設定變動、換了專案或連接埠、憑證已被使用、因超過上限被清除，或伺服器重啟（待套用預覽只存在目前行程中，重啟即失效），套用會在派送寫入前被拒絕；此時模型尚未被寫入，且該份憑證已失效。請向使用者說明拒絕原因（及工具列出的變動內容，如有），不可在沒給使用者看新預覽的情況下靜默重新預覽並套用；必須先確認模型現況、重新預覽並取得新的確認。

## 寫入中斷與結果不明

若套用過程中發生逾時、寫入中斷或讀回中斷，錯誤訊息會列出以下項目：

- **已確認寫入**：已確認寫入的數量與識別碼（最多列 50 個，超過時註明省略幾個）。
- **回傳錯誤或未確認**：有項目回傳錯誤或未獲 Archicad 確認時的數量。
- **結果不明**：哪一批與共幾個項目尚未收到回覆，可能已寫入也可能未寫入。
- **還沒送出**：尚未派送的數量；若所有項目都已收到回覆但讀回未完成，會標明讀回未完成。

回報與檢查方式：

1. 完整轉述錯誤訊息裡的上述數字與識別碼。**結果不明的批次絕不可當成成功（已寫入）或失敗（未寫入）。**
2. 原預覽在派送前已消耗，不可重用。先請使用者檢查 Archicad 模型，確認實際已寫入與結果不明的項目（不需要的可用 Archicad 復原退回），之後再對需要處理的範圍重新預覽並請使用者重新確認。

## 重複套用不會被擋

適用建立新元件、軸線、尺寸標註、立面板件或放上圖紙的寫入工具（例如牆厚標註、軸線建立、DXF 柱梁翻模、立面板件陣列、視圖放上圖紙）。

- 預覽之後、套用之前，若有人在相同位置、同一道牆或同一張圖紙加入了同樣的東西，工具仍會照預覽套用而不會拒絕，結果會多出重複或重疊的元素或圖面。對同一目標預覽兩次並各自套用一次也一樣。
- **操作提醒**：套用前先告知使用者這項限制；套用後請使用者檢查模型或圖紙，並說明不要的結果可在 Archicad 用復原退回（分批寫入的工具超過一批時要按多次復原，每批件數見回傳的 `note` 與各工具的 Domain 條目）。
- **差異註記**：會在寫入前重讀既有欄位比對的工具（例如綠建材寫入）會在預覽後值變動時拒絕整批寫入，規則見各自條目。

## 測試狀態

- **單次預覽與憑證消耗**：僅在「套用仍需重給設定」的版本中，對 7 組專用寫入工具（建柱、建梁、軸線、立面板、放置視圖、綠建材寫入、牆厚標註）於 Windows 版 Archicad 28（Tapir 3.2.0）實測過。
- **其餘 9 組專用寫入工具**（Zone 編號、Zone 高度、文字、裝修代碼、梁底對齊、帷幕面板、牆剖面、圖層顯示、表格工作圖）是在套用改為只收連接埠與 `plan_token` 時才改用單次預覽憑證並要求已儲存專案，目前只有離線測試。
- **套用改為只收連接埠與 `plan_token`**（全部 16 組專用寫入工具的套用端）以及**寫入或讀回中斷時的回報**，目前均只有離線測試。
