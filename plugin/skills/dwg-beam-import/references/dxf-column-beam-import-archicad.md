---
type: Knowledge Entry
title: "DXF 柱梁翻模（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-dwg-col
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/dwg-column-import.md
    title: "BIM_MCP_study DWG 柱匯入（Revit 版）"
  - id: bim-dwg-beam
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/dwg-beam-import.md
    title: "BIM_MCP_study DWG 梁翻模（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: dxf-column-beam-import-archicad
description: "在本機讀取 DXF 的圖層，把矩形或圓形柱外框轉成柱（中心、尺寸、旋轉、柱號），把單線梁軸轉成梁，先預覽與對位偏移，確認後以 Archicad 原生柱梁建立並確認元件存在。使用者要從結構圖翻柱、翻梁時讀這份。"
metadata:
  version: "1.2"
  created: "2026-12-21"
  updated: "2026-12-29"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [grid-setout-archicad.md, beam-slab-alignment-archicad.md]
  tags: [DXF, DWG, 翻模, 柱, 梁, column, beam]
---

# DXF 柱梁翻模（Archicad）

## 對照

Revit 版透過 Python worker（ezdxf，DWG 另需 ODA 轉檔）讀圖，再建 Revit 柱梁。Archicad 版的 MCP server 本來就在使用者電腦上執行，所以直接在本機用 ezdxf 讀 **DXF**；DWG 請先在 CAD 或 Archicad 另存為 DXF。

## 讀圖

1. **圖層盤點**：列出各圖層的實體數量與圖面單位（$INSUNITS）；單位不明時由使用者給換算倍率（mm 為 0.001）。
2. **柱**：封閉的四點聚合線 → 矩形柱（中心、兩邊長、旋轉角）；圓 → 圓柱。可指定文字圖層，取半徑內最近的文字當柱號。輸出尺寸統計，方便確認柱種類。
3. **梁**：線與聚合線的每一段當梁軸；太短的線（預設 0.3 m）略過。雙線梁要先畫出中心線。

## 建立

1. **對位**：DXF 原點常與模型不同，先比對一根柱或一條軸線，求出 dx、dy。
2. **柱**：建在指定樓層標高上，給高度；有柱號就寫入 Element ID。
3. **梁**：給參考線高度（樓層標高之上）與預設斷面；依大梁、小梁、地梁分批執行。
4. **斷面**：指定建築材料，柱梁才會是照尺寸建立的一般斷面。柱梁工具的預設或喜好設定如果是複雜輪廓，Archicad 會忽略寬、深與圓形，卻仍回報成功（AC28 實測）。柱一定要給建築材料或喜好設定；目前請用建築材料，因為喜好設定在 AC28 實測時，Tapir 回報找不到名稱，原因未查。
5. 建立前先把 Archicad 切到目標樓層，避免「元素在看不見的樓層上被創建」對話框卡住後續指令。
6. 預覽附 plan_token；寫入後逐一讀回斷面種類、寬、深（高）、是否圓形、高度與位置，任何一項不符就不算成功。

## 分批與健檢

沿用上游的分步協作：先健檢單位與放樣（數量、尺寸統計、對位），再一批一批建，每批完成後問下一批，不一口氣全建。

## 只可套用一次的預覽（Archicad 28 已實測）

在已儲存且可辨識位置的專案預覽，請使用者確認後再套用。每份 `plan_token` 綁定伺服器行程、連接埠、專案、預覽方案與所有會影響結果的設定，開始派送前即消耗。設定要在預覽時就給；套用只交連接埠與 `plan_token`，另外再附設定會被拒絕，要改設定就重新預覽。

若逾時、寫入或讀回中斷，錯誤訊息會列出已確認寫入的數量與識別碼（最多 50 個，並註明省略幾個）、結果不明的是哪一批與幾個，以及還沒送出的數量（中斷時的回報只有離線測試）。結果不明的不能當成成功或失敗。先檢查模型，再重新預覽並請使用者確認。

**綁定的設定**：柱為樓層與標高、高度、每根柱的位置、寬深、旋轉角、是否圓形與編號、對位 dx／dy（算入位置）、喜好設定、建築材料。梁為樓層與標高、參考線高度、每根梁的起訖點、斷面與編號、對位 dx／dy（算入位置）、喜好設定、建築材料。

## 已知限制：不擋重複的柱或梁

預覽之後、套用之前，如果別人在模型裡加了同樣的東西（同位置已多了柱或梁），工具仍會照預覽套用，不會拒絕，結果會多出重複或重疊的柱或梁。套用後請檢查模型；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 200 支送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批都沒有寫入的不算，但有寫入的批次又有整批被拒絕時，會補一句：通常不留復原步驟，仍可能已經改動，實際步驟可能更多；沒有東西要寫時，`note` 會說不需要復原；每一筆都被拒絕時，會請使用者先檢查模型並看復原步驟名稱，因為依 Tapir 原始碼判斷，被拒絕的項目仍可能已經改動（沒有實機重現）；有整批結果不明時，會說可能還有復原步驟。以上幾種情況只有離線測試。
