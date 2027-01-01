---
type: Knowledge Entry
title: "圖層顯示控制（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-visibility
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/view-category-visibility/SKILL.md
    title: "BIM_MCP_study view-category-visibility skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: layer-visibility-archicad
description: "以圖層名稱關鍵字批次隱藏或顯示 Archicad 圖層（例如植栽、家具），先預覽、確認後寫入、讀回狀態；並列出所有圖層的隱藏、鎖定、線框狀態。使用者要隱藏某類元件、整理顯示時讀這份。"
metadata:
  version: "1.4"
  created: "2026-12-21"
  updated: "2027-01-01"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-highlight-by-value.md, write-preview-archicad.md]
  tags: [圖層, layer, 可見性, visibility, 隱藏]
---

# 圖層顯示控制（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| 視圖的類別可見性（V/G） | 圖層（Layer）的顯示／隱藏；存成圖層組合（Layer Combination）供各視圖套用 |
| 連結模型的類別 | 熱連結元件沿用其圖層，或另設熱連結圖層 |

Archicad 沒有「每個視圖各自的類別開關」。顯示狀態跟著圖層走，已存視圖則記住套用的圖層組合。所以這裡改的是**前景視窗的圖層狀態**。AC28 實測時，工作圖與平面圖的狀態互不影響，要改哪個視窗就先把它切到前景。

## 方法

1. 列出圖層與狀態，建議要動哪些（圖層命名因事務所而異）；名稱對不上時先問，其餘在預覽時一併確認。
2. 預覽：符合隱藏關鍵字的設為隱藏、符合顯示關鍵字的設為顯示；同時符合兩者的列為衝突，不寫入。
3. 確認後寫入，讀回每個圖層狀態。

**預覽只對那一個視窗有效**（只有離線測試）：憑證綁定最前面視窗的類型與資料庫識別。預覽後換到另一張圖紙、工作圖或剖面，即使類型相同也會拒絕，不會寫入。送出前會再核對一次視窗，不同就拒絕；核對後到 Archicad 收到指令之間的極短空檔無法消除，套用時請不要切換視窗。兩張圖紙各自預覽、各自套用，互不影響。認不出是哪一個視窗時不發憑證，並在預覽說明原因：把視窗重新切到最前面再預覽，仍不行就更新 Tapir。平面圖與 3D 視窗各只有一個，認不出識別也能照常使用。

單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。圖層顯示不能用復原退回，改回的方法見下一節。

## 改回原來的狀態

- **圖層顯示不在 Archicad 的復原清單裡。** 按 Ctrl+Z 不會改回圖層，反而會退回更早的其他操作（Archicad 28 已實測，寫入前後的復原清單相同）。
- 要改回，把同一個視窗切到前景，再用同一組工具設定一次。套用的回傳會在 `previous_state` 列出有改動的圖層與原本的狀態：原本隱藏的放進隱藏關鍵字，其他的放進顯示關鍵字。實測只改了 1 個圖層，改回後全部圖層狀態和原來相同；一次改多個圖層只有離線測試。
- 關鍵字會比對到名稱包含它的其他圖層，改回前一樣要看預覽。
- 圖層名稱互相包含（例如「植栽」與「植栽 2」），而且要改回不同的狀態時，由短到長，一次只設一個名稱。放在同一次會因為同時符合隱藏與顯示而被拒絕（只有離線測試）。

## 內建圖層的名稱

Archicad 的內建圖層，提供給附加元件的名稱只有一個控制字元（0x14），不是可讀的文字；Tapir 照樣轉出，不是讀取錯誤。圖層清單改用官方 JSON API 的名稱補上，也就是 Archicad 畫面上的名稱。讀不到官方名稱時維持原樣。顯示／隱藏的關鍵字不會比對到這個圖層。

## 建議

- 要長期保留的顯示設定，請在 Archicad 存成圖層組合，再讓視圖套用。
- 改之前記下目前的圖層組合名稱，需要時可以切回去。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/view-category-visibility/SKILL.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| `set_category_visibility`：在指定視圖隱藏或顯示整個類別（含連結模型） | `approximate` 依圖層名稱關鍵字改最前面視窗的圖層狀態 | 軟體不同 | Archicad 沒有每個視圖各自的類別開關，顯示跟著圖層走，見本檔「對照」。 |
| 常用類別名稱表（`Planting`、`Furniture`、`Doors`、`Windows`、`Walls`、`Floors`、`Columns`、`Pipes`、`Ducts`、`Cable Trays`、`Site`、`Topography`） | `discover` 沒有固定類別名稱，先用 `list_layers` 和使用者確認關鍵字 | 軟體不同 | 圖層命名因事務所而異。同一圖層可能放多種元件，一個類別也可能散在多個圖層。 |
| 步驟 1：`get_active_view` 或 `get_all_views`，用 `viewId` 指定視圖 | `approximate` 只能改最前面視窗，要改哪個先切到前景 | 軟體不同 | 出處：本檔「對照」（AC28 實測工作圖與平面圖狀態互不影響）。 |
| 批次對多個視圖套用（每個視圖並行呼叫一次） | `unsupported` 一次一個視窗，不改圖層組合 | 還沒做 | 要讓多個已存視圖一起改，需在 Archicad 改它們套用的圖層組合。 |
| `hide_elements`、`unhide_elements`：依 ElementId 隱藏或還原特定元素 | `unsupported` 只能整個圖層開關 | 原因不明 | Archicad 是否有對應的單一元件隱藏可用，未查證。 |
| 連結模型元素沒有主模型 ElementId，只能整類別控制，且主模型與連結一起生效、無法分開 | `approximate` 熱連結元件沿用它的圖層；要分開控制需另設熱連結圖層 | 軟體不同 | 出處：本檔「對照」。 |
| 步驟 4：回報每個視圖、類別與結果 | `direct` 回報 `window`、`attempted`、`write_failed`、`read_back_mismatch`、`previous_state` | 無 | |
| 注意：視圖套用視圖樣版且樣版控制可見性時，設定可能無效，要先解除或改樣版 | `approximate` 不檢查已存視圖的設定 | 軟體不同 | Revit 的 View Template 在 Archicad 沒有一對一的對應（上游 `archicad-terminology-map.md`）。已存視圖記住自己的圖層組合，改前景視窗不會改到它。 |
| `hidden: true` 與 `false` 互為反操作，隨時可還原 | `approximate` 不能用 Ctrl+Z；要照 `previous_state` 反向再設一次 | 軟體不同 | 出處：本檔「改回原來的狀態」（AC28 實測：圖層顯示不在復原清單）。 |
| 批次遇到空錯誤時逐一重試 | `approximate` 寫入結果不明時不自動重試，先檢查狀態 | 刻意改 | 出處：上游 `archicad-adapter-boundary.md`（曖昧寫入不得自動重試）與 `write-preview-archicad.md`「寫入中斷與結果不明」節。 |
| 直接執行，沒有預覽步驟 | `direct` 一定要先預覽；同時符合隱藏與顯示的圖層列為衝突、不寫入 | 刻意改 | 出處：本檔「方法」。 |
| （上游沒有）Archicad 內建圖層的名稱改用官方 JSON API 補上 | `direct` | 軟體不同 | 見本檔「內建圖層的名稱」。 |
