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
  version: "1.2"
  created: "2026-12-22"
  updated: "2026-12-28"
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
2. 試跑：Archicad 真的執行整批，再全部還原。工具隨後重新讀取相關元件，確認模型和試跑前相同。
3. 給使用者看：指令、涉及的元件、屬性的舊值與新值、試跑的回應。試跑回應中的新 GUID 已經不存在，不能拿來用。
4. 使用者確認後寫入。指令或相關元件在預覽後有任何改變，就要重新預覽。
5. 讀回：新元件存在、刪除的元件已消失、屬性值相符。是／否屬性寫 `true`、讀回 `True` 算相符；文字屬性與「是／否」清單的大小寫不同仍算不符；讀不到屬性型別時，不符清單照列並註明無法確認型別。把屬性設為未定義（`valueStatus: UserUndefined`）時，只有官方 API 回報未定義才算相符，不看讀回的文字。讀回和之前相同的元件會另外列出，請使用者在 Archicad 查看。

## 規則

- 刪除要使用者明確核准，不能用一般的「好」代替；核准前要說明刪除的是哪些元件。
- 屬性寫入的 `valueStatus` 是 `Default`（回到預設值）或 `UserUndefined`（設為未定義）時，不可再附 `propertyValue`。Archicad 會忽略附上的值，預覽和結果就會不同，所以整批拒絕，不送出任何指令。空字串也算附上了值。要回到預設或設為未定義，就移除 `propertyValue`；要寫入值，就移除 `valueStatus` 或改為 `Value`。
- 熱連結元件不寫，請到來源檔修改。
- 任一指令失敗，整批還原，不會留下做到一半的結果。
- 寫入後是一個復原步驟，在 Archicad 按 Ctrl+Z 可以整批退回。

## 限制

- 試跑不是純讀取。Archicad 會短暫執行再還原，請在使用者沒有正在編輯時執行。
- Tapir 說明中，還原只在 Archicad 27 與 29 測過；其他版本第一次使用時請在專案副本上試。
- 刪除自動 Zone 的邊界但沒有一起刪除該 Zone 時，Archicad 可能跳出對話框並停住，要有人按掉才會繼續。
- 建立門窗時，目前視窗必須是平面圖。
- 屬性以外的欄位（例如牆高、位置）不逐一比對要求值，只回報元件讀回有沒有改變。
