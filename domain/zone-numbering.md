---
type: Knowledge Entry
title: "Zone 重新編號"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-31T04:00:00+08:00" }
sources:
  - id: bim-room-numbering
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/room-numbering-workflow.md
    title: "BIM_MCP_study 房間重新編號 SOP（Revit 版）"
  - id: bim-adapter-boundary
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-adapter-boundary.md
    title: "BIM_MCP_study Archicad 轉譯邊界 第 3 節 E"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: zone-numbering
description: "Archicad Zone 重新編號 SOP：指定樓層與起始號碼，依圖面位置由上到下、由左到右排序，先 dry-run 預覽再寫入，並以 IsEditable 過濾與逐筆 read-back 兩道關卡防止假成功。使用者要房間／區域重新編號時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [floor-level-ordering.md, element-query.md, write-preview-archicad.md]
  tags: [zone, numbering, 區域編號, 房間編號, dry-run, read-back]
---

# Zone 重新編號

## 對照

Revit Room → Archicad Zone；Level → Story；房號 → Zone 號碼屬性（預設內建屬性 `Zone_ZoneNumber`，可改用使用者指定的屬性）。

## 輸入

| 參數 | 來源 | 說明 |
|---|---|---|
| 樓層 | 使用者指定 | index、名稱或可唯一對應的別名，規則見 `floor-level-ordering.md` |
| 起始號碼 | 使用者指定 | 必須以數字結尾；前綴與位數保留，例如 `B098` → `B098, B099, B100` |
| Y 容差 | 預設 3 m | 中心點 Y 差在容差內視為同一列 |

## 排序

1. 取該樓層所有 Zone（以元素歸屬 story 判斷）。
2. 位置用 Zone 多邊形的面積形心；沒有多邊形時用參考點或 Zone 戳記位置；都沒有就列入 skipped。
3. Y 由大到小（圖面上方往下），容差內為同一列；同列內 X 由小到大。
4. 從起始號碼連續遞增。

## 舊號碼與衝突以要寫入的屬性為準

號碼屬性可以改用自訂屬性。舊號碼、「不用改」與衝突檢查，都讀**實際要寫入的那個屬性**，不看內建號碼：兩者可能不同，看錯會漏掉衝突，或把該改的當成不用改。衝突的比對範圍是這次不編號的所有 Zone：其他樓層的，以及同一層被略過的（不可編輯、沒有位置、讀不到詳細資料）。同一個號碼有多個 Zone 在用時全部列出。

讀不到號碼時分三種，數量列在 `number_read`：

| 狀態 | 意義 | 處理 |
|---|---|---|
| `undefined` | 屬性存在但沒有填值（Archicad 的「未定義」） | 視為沒有號碼，不算衝突，照常編號。使用者自己輸入的 `<Undefined>` 文字是值，不算未定義 |
| `not_available` | 這個屬性不適用於該 Zone | 不在這次編號範圍的 Zone 不可能佔用號碼，不擋；要編號的 Zone 寫不進去，擋下 |
| `read_failed` | 屬性存在但讀取失敗 | 不論在哪一層都擋下：不知道它的號碼，就不能說沒有衝突 |

擋下時 `plan_token` 為空值，`number_unreadable` 列出是哪些 Zone（最多 50 筆，總數在 `number_unreadable_total`）。

## 兩道強制關卡

1. **寫入前**：只處理通過 `IsEditable` 過濾的 Zone。鎖定樓層、Teamwork 未保留、熱連結內的 Zone 會掉出過濾，列為 skipped，**不得硬寫**。屬性本身的「可編輯」不代表元素現在能寫。
2. **寫入後**：逐筆檢查 `executionResults`（失敗只出現在逐筆結果，整體呼叫不會報錯），並且**一定要 read-back**。實測曾出現「全部批次回報成功、實際一筆都沒改」。

## 流程

1. **預覽**（`preview_zone_numbering`）：用 Tapir 的 `dryRun`，不改模型。檢查：
   - 解析出的樓層是否正確、數量與號碼範圍是否合理、順序是否由上到下由左到右；
   - `skipped` 是否可接受；
   - `conflicts` 必須為空（新號碼已被其他樓層或未處理的 Zone 使用）；
   - `number_unreadable` 必須為空，見上面「舊號碼與衝突以要寫入的屬性為準」；
   - `dry_run_failures` 必須為空。
2. **給使用者確認**預覽結果。
3. **寫入**（`apply_zone_numbering`）：只交連接埠與預覽回傳的 `plan_token`，樓層與起始號碼沿用預覽時給的；專案前提、單次憑證規則與中斷處理見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)。模型在預覽後有變動時會拒絕，必須重新預覽。
4. **驗證**：`success` 為真才算完成；有 `write_failed` 或 `read_back_mismatch` 要逐筆回報。

## 限制

- 批次寫入沒有交易保證，無法假設全有或全無。寫入前要先告知使用者；結果不要時用 Archicad 的復原。
- **復原**：每 500 個 Zone 送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。
- 同名屬性可能互為鏡像（例如不同群組的「區域號碼」指向同一份資料），換屬性前先用讀取確認。
