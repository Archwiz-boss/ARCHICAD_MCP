---
type: Knowledge Entry
title: "圖層顯示控制（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T04:44:00+08:00" }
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
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-30"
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

1. 列出圖層與狀態，讓使用者確認要動哪些（圖層命名因事務所而異，關鍵字要先對過）。
2. 預覽：符合隱藏關鍵字的設為隱藏、符合顯示關鍵字的設為顯示；同時符合兩者的列為衝突，不寫入。
3. 確認後寫入，讀回每個圖層狀態。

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
