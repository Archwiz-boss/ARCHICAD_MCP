---
type: Knowledge Entry
title: "DXF 柱梁翻模（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T06:00:00+08:00" }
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
  version: "1.4"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [grid-setout-archicad.md, beam-slab-alignment-archicad.md, write-preview-archicad.md]
  tags: [DXF, DWG, 翻模, 柱, 梁, column, beam]
---

# DXF 柱梁翻模（Archicad）

## 對照

Revit 版透過 Python worker（ezdxf，DWG 另需 ODA 轉檔）讀圖，再建 Revit 柱梁。Archicad 版的 MCP server 本來就在使用者電腦上執行，所以直接在本機用 ezdxf 讀 **DXF**；DWG 請先在 CAD 或 Archicad 另存為 DXF。

## 讀圖

1. **圖層盤點**：列出各圖層的實體數量與圖面單位（$INSUNITS）；單位不明時由使用者給換算倍率（mm 為 0.001）。
2. **柱**：封閉的矩形聚合線 → 矩形柱（中心、兩邊長、旋轉角）；圓 → 圓柱。怎樣才算矩形見下面「柱外框的判定」；不算的不建柱，原因與數量列在 `skipped_polylines`，要給使用者看。可指定文字圖層，取半徑內最近的文字當柱號。輸出尺寸統計，方便確認柱種類。
3. **梁**：線與聚合線的每一段當梁軸；太短的線（預設 0.3 m）略過。雙線梁要先畫出中心線。

### 柱外框的判定

聚合線要同時符合下列四項才當成矩形柱：

| 條件 | 容許誤差 | 依據 | 不符時的 `reason` |
|---|---|---|---|
| 封閉：有封閉標記，或最後一點回到第一點 | 兩點相距 0.001 ft（約 0.3 mm）以內視為同一點 | 上游 `DwgColumnExecutor.cs` 去重複點的距離 | `not closed` |
| 都是直線段 | — | 有弧段就不是矩形 | `has arc segments` |
| 去掉連續重複的點後剛好四個角，每個角都是直角 | 相鄰兩邊夾角的餘弦不超過 0.05（偏離直角約 2.9 度） | 上游 `IsRectangularQuad` 的判定值 | `not four corners`、`corners are not right angles` |
| 兩組對邊等長 | 相差 5 mm 以內 | 上游柱尺寸以 5 mm 為一級，差距更小就分不出尺寸 | `opposite sides differ in length` |

- 表中數值是上游記錄的檢討值（須核驗）。對邊等長是本專案加的：很長的外框每個角只偏一點，角度都合格，兩端寬度卻可能差很多。
- 首尾重複點的封閉線（五個點）若是矩形，照樣認得。
- 沒有封閉的四點折線不當成柱：它可能是牆角或沒畫完的線。使用者確認是柱，就在 CAD 封閉後重讀。
- 柱的寬取第一邊、深取第二邊，不做 5 mm 量化。

## 建立

1. **對位**：DXF 原點常與模型不同，先比對一根柱或一條軸線，求出 dx、dy。
2. **柱**：建在指定樓層標高上，給高度；有柱號就寫入 Element ID。
3. **梁**：給參考線高度（樓層標高之上）與預設斷面；依大梁、小梁、地梁分批執行。
4. **斷面**：指定建築材料，柱梁才會是照尺寸建立的一般斷面。柱梁工具的預設或喜好設定如果是複雜輪廓，Archicad 會忽略寬、深與圓形，卻仍回報成功（AC28 實測）。柱一定要給建築材料或喜好設定；目前請用建築材料，因為喜好設定在 AC28 實測時，Tapir 回報找不到名稱，原因未查。
5. 建立前先把 Archicad 切到目標樓層，避免「元素在看不見的樓層上被創建」對話框卡住後續指令。
6. 預覽附 plan_token；寫入後逐一讀回斷面種類、寬、深（高）、是否圓形、高度與位置，任何一項不符就不算成功。

## 分批與健檢

沿用上游的分步協作：先健檢單位與放樣（數量、尺寸統計、對位），再一批一批建，每批完成後問下一批，不一口氣全建。

## 只可套用一次的預覽

單次預覽憑證的專案前提、套用規則、拒絕或重啟後處理與中斷回報，見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則) 與 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)（實測與離線測試範圍見 [測試狀態](write-preview-archicad.md#測試狀態)）。

**綁定的設定**：柱為樓層與標高、高度、每根柱的位置、寬深、旋轉角、是否圓形與編號、對位 dx／dy（算入位置）、喜好設定、建築材料。梁為樓層與標高、參考線高度、每根梁的起訖點、斷面與編號、對位 dx／dy（算入位置）、喜好設定、建築材料。

## 已知限制：不擋重複的柱或梁

同位置在預覽後已多了柱或梁時，套用仍會照預覽建立而不會拒絕，共通說明見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#重複套用不會被擋)。套用後請檢查模型；不要的可以在 Archicad 用復原退回，次數見下面。

**復原**：每 200 支送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原；只按一次只會退回最後一批（Archicad 28、Tapir 3.2.0 已實測，次數相符）。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。

## 上游方法對照

下表照上游 BIM_MCP_study `dwg-column-import.md` 與 `dwg-beam-import.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出步驟，以及本專案目前做到哪裡。現況以 `read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`、`preview_create_columns`／`apply_create_columns`、`preview_create_beams`／`apply_create_beams` 的程式行為為準。表中數值是上游記錄的檢討值（須核驗）。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。

### 建柱

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 平面視圖開啟，CAD 已匯入或連結到該視圖 | `approximate`：直接讀磁碟上的 DXF 檔，不需要在模型裡放 CAD | 刻意改（上方「對照」） | 模型裡沒有底圖可對位，要自己給 `dx_m`、`dy_m`。 |
| DXF 與 DWG 都能讀（DWG 讀文字另需 ODA） | `approximate`：只讀 `.dxf` | 刻意改（上方「對照」：DWG 先另存為 DXF） | |
| 以圖層名指定，不看顏色線型 | `direct` | 無 | 圖層名要完全相同。 |
| 矩形斷面不挑畫法：封閉聚合線（含倒角、多頂點）、四條 Line 迴圈、圖塊 INSERT 都可 | `approximate`：只認四個角的封閉矩形聚合線與圓；倒角柱、多頂點的矩形、Line 迴圈、圖塊列入 `skipped_entities` | 還沒做 | |
| 只接受矩形（圓柱、L 形、異形不支援） | `direct`：開口折線、梯形、平行四邊形都不當成柱，原因與數量列在 `skipped_polylines` | 刻意改（上方「柱外框的判定」） | 直角的判定值照上游。上游把「不封閉的折線會被當成柱」列為已知問題，本專案要求封閉；對邊等長也是本專案加的。圓柱見下一列。只有離線測試。 |
| 圓柱不支援 | `direct`：圓建成圓柱 | 原因不明 | 本專案多做的部分。 |
| 100–3000 mm 範圍外的矩形視為非柱濾掉；尺寸 5 mm 量化；近正方形旋轉角歸零 | `unsupported` | 還沒做 | 細小圖框或大外框會一起列入，確認前看尺寸統計。 |
| 同位置 50 mm 內視為重複，自動去重 | `unsupported` | 還沒做 | 圖面重疊線會建出兩根柱；也不擋模型裡已有的柱（見上方「已知限制」）。 |
| 斷點 1：單位健檢 `preflight`（`unitSanity`、警示、尺寸與放樣範圍），看到 `check` 一定先停；`$INSUNITS=0` 要選對單位 | `approximate`：回傳單位與尺寸統計；沒有可用的 `$INSUNITS` 就要求給 `unit_scale`，沒有合理性檢查與警示 | 還沒做 | `$INSUNITS` 寫錯（實為 cm、寫成 mm）時工具不會發現，要人看尺寸統計。只認英吋、英尺、mm、cm、m 五種代碼。 |
| 放樣驗收：抽查柱中心是否落在 CAD 輪廓中心 | `approximate`：寫入後讀回位置、寬、深、高、斷面種類、是否圓形；**不讀回旋轉角** | 原因不明 | 旋轉的柱要在 Archicad 目視核對。 |
| 三模式：自動建型別／既有族群依尺寸／依柱號；選哪個是斷點，不替使用者預設 | `approximate`：一律依寬深建一般斷面，須指定建築材料或喜好設定 | 軟體不同（Revit 族群類型；Archicad 柱的斷面尺寸是元件本身的值，沒有類型要建） | |
| 模式 C：依柱號比對既有類型（三段優先序），找不到列 `unmatchedLabels`、不亂建 | `approximate`：最近的文字寫入 Element ID，尺寸照圖；不比對任何類型或喜好設定 | 軟體不同（Revit 族群類型；Archicad 沒有對應的類型清單可比） | 沒配到文字的柱照建，不會另外列出。 |
| 柱號取 2000 mm 內最近的標注 | `approximate`：半徑 `label_radius_m` 預設 1 m | 原因不明 | 可以改參數。 |
| 文字單位自動偵測（試 mm、cm、m、inch、ft，取標注最貼近柱的） | `unsupported`：文字與幾何用同一個倍率 | 還沒做 | |
| 底取平面視圖樓層，頂抓上一層；缺樓層先 `create_level` | `approximate`：底在指定樓層標高，高度由使用者給 `height_m` | 原因不明 | 不自動接到上一層。 |
| 不一口氣跑完：掃描 → 放樣斷點 → 模式斷點 → 建柱 | `direct`：讀圖、預覽、確認、寫入 | 無 | 見上方「分批與健檢」。 |
| 建柱不可自動復原 | `direct`：可以復原，每 200 支一步 | 軟體不同（Archicad 的指令復原步驟） | |

### 建梁

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 雙線配對取中心線：兩條平行線、間距 10 cm–2.5 m、重疊大於 30 cm；**獨立線段是雜訊，不建** | `unsupported`：每條 Line 或聚合線的每一段（≥ 0.3 m）都當成一支梁的軸線 | 還沒做 | **使用者要注意**：直接讀雙線梁圖層會建出兩支梁，端蓋線與柱外框也會變成梁。先畫好單線中心線（上方「讀圖」）。 |
| 樑寬由雙線間距取得 | `discover`：使用者給 `width_m` | 還沒做 | |
| 樑深不能從平面猜，要靠文字配對或人工指定 | `direct`：使用者給 `height_m` | 無 | 上游的警告照用。 |
| 模式 A 快速：整批一個類型 | `direct`：整批一組斷面 | 無 | |
| 模式 B 名稱對應：X、Y 向文字圖層分別指定，嚴格區分大小寫，配不到就略過 | `unsupported`：梁不讀文字 | 還沒做 | 上游斜梁另有兩段式配對，一併沒有。 |
| 步驟 1 列圖層與線數，問批次與模式 | `approximate`：`read_dxf_layers` 列各圖層實體數；批次由使用者分次執行 | 還沒做 | |
| 步驟 3 健檢：梁數、X／Y／斜向、樑寬範圍 | `approximate`：回傳線段與總數，不分方向、沒有寬度 | 還沒做 | |
| `beamRole`（大樑／次樑／地樑）寫入結構用途，AI 必須傳 | `unsupported`：分批由使用者執行，不寫任何用途欄位 | 還沒做 | Archicad 梁有無對應的結構用途欄位、Tapir 能否寫，未查證。 |
| 分批順序：大樑 → 次樑 → 地樑 | `direct`：`note` 提示分類型分次執行 | 無 | |
| 建立後強制重置對正與偏移（Y 中心、Z 頂、Z 偏移 0），避免繼承上次繪製的值 | `unsupported`：不設定也不讀回梁的斷面錨點與偏移，沿用工具預設或喜好設定 | 還沒做 | 預覽說明假設錨點在上緣；預設值不是上緣時梁高會整批偏掉，寫入後要抽查。 |
| 名稱模式需要型別先存在 | `direct`：斷面尺寸直接寫入，須給建築材料才不受複雜輪廓影響 | 軟體不同（Revit 族群類型） | 見上方「斷面」。 |
| 建樑不可復原 | `direct`：可以復原，每 200 支一步 | 軟體不同（Archicad 的指令復原步驟） | |
