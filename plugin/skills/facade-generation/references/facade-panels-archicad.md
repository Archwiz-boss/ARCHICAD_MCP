---
type: Knowledge Entry
title: "立面板件陣列（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-30T01:38:00Z" }
sources:
  - id: bim-facade
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/facade-generation.md
    title: "BIM_MCP_study 立面生成（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: facade-panels-archicad
description: "在一道直牆的一側，以造型（Morph）方塊建立格狀立面板件，可指定板寬、板高、間隙、離牆距離與重複的深度序列製造凹凸。先預覽、確認後建立、再確認元件存在。使用者要做立面板、格柵、凹凸立面時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-30"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [curtain-wall-pattern-archicad.md, write-preview-archicad.md]
  tags: [立面, facade, morph, 板件, 格柵]
---

# 立面板件陣列（Archicad）

## 對照與範圍

Revit 版以照片分析得出五種幾何（弧形板、斜切凹窗、傾斜板、圓角開口、平板）並以 DirectShape 建立。Archicad 版先做最常用、可預期的一種：**平板方塊陣列**，以造型工具建立，深度序列可做出凹凸。其他幾何留待之後。

照片分析（決定板寬、間隙、深度節奏）由 AI 與使用者在對話中完成，這個工具只負責把確定的參數變成模型。

## 幾何

- 牆的參考線起點 B、方向 u；所選一側（left／right，以起點往終點看）的外法向 n。
- 板件沿牆置中排列：欄數 = ⌊(牆長 + 間隙) ÷ (板寬 + 間隙)⌋，列數同理用高度。
- 每片板的角點 = B + u·沿牆位置 + n·離牆距離，高度從牆底起算；方塊 x 沿牆、y 向外（深度）、z 向上。
- 離牆距離從參考線量起，預設是所選一側的牆面再加 0.02 m；可自行指定。牆體在參考線的哪一側，由牆的 3D 範圍中心判斷。讀不到 3D 範圍時退回牆厚 + 0.02 m，並在預覽中警告。
- 深度序列依「列 × 欄數 + 欄」的順序循環。

## 關卡

`CreateMorphs` 沒有 dryRun；預覽附 plan_token。寫入後確認每個新元件存在且為造型。可指定造型最愛設定統一材料與圖層。變形體工具的預設圖層不存在時建立會失敗，這時指定 `layer_index`。兩者都在預覽時給。

## 需要 Tapir 3.2.0 以上

連到較舊的 Tapir，或讀不到版本時，預覽與套用都直接拒絕，不建立任何板件。版本只接受兩段到四段純數字，例如 3.2.0；帶後綴的版本（例如 3.2.0-beta）視為讀不到。依 Tapir 3.2.0 的發布說明與原始碼，先前版本建立 Morph 時旋轉方向相反，部分方向的牆會把板子放錯位置。3.2.0 已在 Archicad 28 實測 30 度牆與沿 Y 牆的兩側，位置正確；3.0.0、3.1.0 是依原始碼判斷，沒有實機測試。遇到拒絕時，請使用者更新 Tapir，不要改用其他方式硬建。

## 不做

- 不在牆上開洞、不避開窗戶；有窗的牆面請先縮小範圍（bottom／top）或分段處理。
- 弧牆、熱連結內的牆不處理。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：牆與其樓層、每片板的位置與尺寸（板寬、板高、間隙、深度、側別、離牆距離、上下範圍都算入）、方向、造型喜好設定（`favorite_name`）、圖層（`layer_index`）。

## 已知限制：不擋重複的板件

同一道牆在預覽後已多了板件，或對同一道牆預覽兩次、各套用一次時，套用仍會照預覽建立而不會拒絕，共通說明見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#重複套用不會被擋)。套用後請檢查模型；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 100 片送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批都沒有寫入的不算，但有寫入的批次又有整批被拒絕時，會補一句：通常不留復原步驟，仍可能已經改動，實際步驟可能更多；沒有東西要寫時，`note` 會說不需要復原；每一筆都被拒絕時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；有整批結果不明時，會說可能還有復原步驟。以上幾種情況只有離線測試。
