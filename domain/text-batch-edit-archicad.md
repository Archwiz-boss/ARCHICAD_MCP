---
type: Knowledge Entry
title: "文字批次修改與平移（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T01:38:00Z" }
sources:
  - id: bim-text-note
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/text-note-batch/SKILL.md
    title: "BIM_MCP_study text-note-batch skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（GetDetailsOfElements、ModifyTexts）"
name: text-batch-edit-archicad
description: "依內容搜尋 Archicad Text 元件，批次取代文字、平移位置，或兩者一起：先預覽、確認後寫入、逐筆讀回。含自動文字（autotext）的元件不改內容。使用者要跨圖面統一修改附註、移動重複文字時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [zone-numbering.md, element-query.md, write-preview-archicad.md]
  tags: [text, 文字, 附註, 批次, replace, move, read-back]
---

# 文字批次修改與平移（Archicad）

## 對照

Revit TextNote → Archicad Text 元件（Tapir `TextDetails`：text、rawText、position、height）。Revit 版的「在多個 DraftingView 中」對應 Archicad 的樓層或整個專案；Tapir 讀到的是模型中的 Text 元件，**不含圖冊（Layout）上的文字與標籤（Label）**。

## 輸入

| 參數 | 說明 |
|---|---|
| search | 要找的文字，元件內容含它即入選 |
| replace | 選填；把 search 換成它 |
| move_dx_m、move_dy_m | 選填；平移量（公尺） |
| story | 選填；限定一層 |
| case_sensitive | 預設不分大小寫 |

至少要給 replace 或平移量其中一個。

## 規則

1. **自動文字不改內容**：rawText 與 text 不同，代表元件含自動文字（例如 `<PROJECTNAME>`）。直接改顯示文字會把自動文字變成死文字，所以只平移、不取代，並列在 skipped。
2. **可編輯過濾**：熱連結內與不可編輯的元件列為 skipped。
3. **預覽**：`ModifyTexts` 沒有 dryRun，預覽由讀取算出，附單次 `plan_token`；套用只交連接埠與 `plan_token`，寫入前用預覽時的設定重算，和預覽不同就拒絕。專案前提、憑證規則與中斷處理見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)。
4. **寫入後讀回**：逐筆比對文字與位置，不符的列在 read_back_mismatch。

## 輸出

每筆：GUID、舊文字、新文字、舊位置、新位置；skipped 與原因；寫入後 attempted、write_failed、read_back_mismatch、success。

**復原**：每 100 個文字送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批都沒有寫入的不算，但有寫入的批次又有整批被拒絕時，會補一句：通常不留復原步驟，仍可能已經改動，實際步驟可能更多；沒有東西要寫時，`note` 會說不需要復原；每一筆都被拒絕時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；有整批結果不明時，會說可能還有復原步驟。以上幾種情況只有離線測試。

## 不做

- 不改字型、字高、樣式。
- 不處理圖冊與標籤上的文字。
- 不支援正規表示式；search 一律當純文字。
