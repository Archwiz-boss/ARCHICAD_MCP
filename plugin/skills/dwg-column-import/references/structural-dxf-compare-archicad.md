---
type: Knowledge Entry
title: "結構圖與模型逐層比對（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-archicad-structural-dwg-sync
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-structural-dwg-sync.md
    title: "BIM_MCP_study Archicad 結構 DWG/DXF 逐層同步與檢核"
name: structural-dxf-compare-archicad
description: "新版結構 DXF 和既有 Archicad 柱梁板逐層比對，列出新增、移除、位置與尺寸改變，預設只出報表。收到新版結構圖時讀這份。"
metadata:
  version: "1.3"
  created: "2026-12-22"
  updated: "2027-01-01"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [dxf-column-beam-import-archicad.md, ifc-structural-review-archicad.md, model-consistency-archicad.md]
  tags: [結構圖, 版次比對, DXF, 柱, 梁]
---

# 結構圖與模型逐層比對（Archicad）

## 和翻模的差別

[DXF 柱梁翻模](dxf-column-beam-import-archicad.md)是第一次把圖變成模型。這份是模型已經有了，收到新版結構圖時找出差異。預設不改模型。

## 開始前

1. 一次只比一層，樓層由使用者確認，不從圖面排版猜。
2. 記錄圖檔名稱、版次、日期與圖層。
3. 確認單位：讀 DXF 的單位設定，再用圖上的已知尺寸核對。不確定就停下來問。
4. 用至少兩個控制點（例如軸線交點）對位。圖面可能旋轉時用三個。對位誤差超過 2 mm 就停止（上游記錄的檢討值（須核驗），上游的範例設定 `alignment_residual_mm: 2.0`）。

## 比對

1. 圖面端用 `read_dxf_columns`、`read_dxf_beams` 讀取；模型端用 `find_elements` 列出元件，位置與尺寸要並行使用 [tapir-archicad-MCP](https://github.com/SzamosiMate/tapir-archicad-MCP) 的 `GetDetailsOfElements` 讀取。樓板目前沒有讀 DXF 的工具，人工核對。
2. 兩邊都換成公釐、同一個座標再比較。原始值要保留，不可只留取整後的值。
3. 有柱號、梁號就先用編號配對，再用位置。一個對到多個候選時列為「不明」，不要自動選最近的。沒有編號的柱、梁，位置在 20 mm 以內（梁看兩端點）可當同一支；更遠的列為「不明」；20 mm 內有兩個以上候選也列「不明」。20 mm 是上游的範例值 `match_radius_mm`（上游記錄的檢討值（須核驗））。配上對之後，位置差超過 5 mm 仍算改變。
4. 梁兩端點互換，視為同一條梁。

| 結果 | 條件 |
|---|---|
| 新增、移除 | 有編號、只有一邊有 |
| 位置改變 | 平面距離差超過 5 mm |
| 尺寸改變 | 寬或深差超過 5 mm |
| 高程改變 | 高程差另外列，不混進平面距離 |
| 沒有改變 | 都在容許值內 |
| 不明 | 多個候選、資料不足，或沒有編號而 20 mm 內沒有對象 |

5 mm 是上游的初始檢查門檻，不是結構允收公差。

## 報告與後續

- 報告寫明圖檔、版次、樓層、單位、對位誤差、忽略的圖層與推定的欄位。
- 使用者確認差異後，再決定手動修改，或分批走[批次寫入閘門](guarded-batch-write-archicad.md)。
- 元件 ID 可能重複，不要當成唯一識別，用 GUID 對應。
- 結果可用於協調與內部檢查，不可用於結構分析、簽證或施工放樣。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。

## 上游方法對照

下表照上游 BIM_MCP_study `archicad-structural-dwg-sync.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。這份上游本身就是 **Archicad 版**（用 Tapir MCP），不是 Revit 版，所以差異大多不是軟體不同。上游表中的數值都是**上游記錄的檢討值（須核驗）**。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 兩條流程（CAD 輔助柱放樣、新版圖比對）；預設只出 dry-run 報表與覆核標記 | `approximate` | 原因不明 | 本條目只做比對；放樣另見 [dxf-column-beam-import-archicad.md](dxf-column-beam-import-archicad.md)。不做覆核標記。 |
| §1 驗證等級與逐項證據矩陣（含 E-12：`elements_get_details_of_elements` 在 wrapper 0.5.3 回 522 個驗證錯誤，列為 unsupported） | `unsupported` | 原因不明 | 本條目沒有帶入矩陣，卻要求用另一個 Server 的 `GetDetailsOfElements` 讀模型位置尺寸；目前版本能否使用未查證。 |
| §2.1 先做工作圖 linked DWG pilot，記錄檔名、SHA-256、版次、時間與可見圖層 | `unsupported` | 刻意改（Skill 對照盤點 3c：讀 DWG 內容不做） |  |
| §2.2 DXF 解析保留 handle、layout、layer、類型、block 路徑、原始座標與文字；必要時接 AutoCAD MCP；不可看截圖估線 | `approximate` | 原因不明 | 只讀 modelspace；不回 handle 與 block 路徑，不展開圖塊（圖塊畫的柱只計入 `skipped_entities`）。 |
| §3.1 統一用 mm；`$INSUNITS` 要用已知尺寸交叉驗證；換算係數寫明，未知就停止 | `approximate` | 原因不明 | DXF 工具回公尺，比對時換成 mm。單位讀不到時工具要求 `unit_scale`；交叉驗證靠人工。 |
| §3.2 至少兩個控制點（可能旋轉時三個不共線），記錄基準點、旋轉、平移與殘差；超過門檻停止，範例設定 `alignment_residual_mm: 2.0` | `approximate` | 原因不明 | 停止門檻照上游範例值 2 mm（主人 2026-12-31 決定，原本寫 5 mm）。沒寫三點要不共線。沒有控制點對位工具。 |
| §3.3 一次一層，不可從版面猜樓層；記錄 source hash、版次、crop、圖層 | `approximate` | 原因不明 | 記檔名、版次、日期、圖層；沒有檔案雜湊與裁切範圍。 |
| §4 raw、project-mm、snapped 三組幾何並存；snap 增量 5.0 mm 只是建模候選值 | `approximate` | 原因不明 | 要求保留原始值；沒有 snap 候選值。 |
| §4 位置差用平面距離、梁端點反向視為同一條、尺寸差取寬深差的最大值、高程差另列；> 5.0 mm 才算改變，≤ 5.0 mm 算未變 | `direct` | 無 | 5 mm 是初始 QA 門檻，不是結構允收公差。工具缺的資料見表下方。 |
| §5 各類元件最小資料（含 handle、圖層、旋轉角；樓板外框、開口、厚度） | `approximate` | 還沒做 | DXF 工具只讀柱與梁軸線，樓板靠人工核對。 |
| §5 配對：先 source ID／對照表，再依類型、樓層、幾何與 `match_radius_mm`（範例 20.0）；多候選一律不明，不可自動選最近 | `approximate` | 刻意改（主人 2026-12-31 決定） | 先用編號再用位置，多候選列不明；沒有編號的柱梁用 20 mm 半徑，超出的列「不明」。上游先用 source ID／對照表，本專案的圖沒有這種識別，用柱號、梁號代替。 |
| §5 七種狀態（新增、移除、位置、尺寸、高程改變、未變、不明） | `direct` | 無 |  |
| §6 流程 A：Favorite 對照、dry-run、人工核定、單層小批次、回讀；不可直接全棟落柱 | `approximate` | 原因不明 | 不在本條目，見翻模方法。 |
| §7 流程 B：驗 hash／版次／單位／控制點／樓層；樓層由 bbox 推斷要標註；先出 JSON／CSV；人工確認後只對核定且可編輯元素寫檢核屬性；選取／3D／高亮複核 | `approximate` | 還沒做 | 由 AI 整理報告，沒有比對工具與 JSON／CSV 匯出，不寫檢核屬性。 |
| §8 建分類與檢核屬性；寫入三道關卡（可編輯預篩、逐筆執行結果、回讀） | `unsupported` | 還沒做 | 要寫入時走 [guarded-batch-write-archicad.md](guarded-batch-write-archicad.md)。 |
| §8.3 不改 Element ID；它可能重複，以 GUID 關聯 | `direct` | 無 |  |
| §9 建 View Map 覆核視圖並回讀 | `unsupported` | 還沒做 |  |
| §10 synthetic DXF 兩版測試（移 6 mm、尺寸 +10 mm、增刪梁、板高程 10 mm、4 mm 未變邊界）與真實圖 pilot | `unsupported` | 還沒做 | 沒有比對工具可測。 |
| §11 報表最小欄位（run_id、檔案雜湊與時間、transform、控制點、原始與轉換幾何、覆核人與時間等）；首頁列資料來源與限制 | `approximate` | 原因不明 | 寫圖檔、版次、樓層、單位、對位誤差、忽略圖層、推定欄位；其餘欄位沒有要求。 |
| §12 不得用於結構分析或簽證、**配筋與接頭設計、加工製造**、施工放樣、**竣工認定、建照或法定送審**；未經結構專業核定不得自動接受差異 | `approximate` | 原因不明 | 本條目只列分析、簽證、施工放樣；粗體幾項沒有寫，仍應遵守。 |
| §13 停止條件：幾何解析不可信、單位或控制點或樓層不明、有不明配對、元素不可編輯或 Teamwork／熱連結／鎖定不明、寫入或回讀失敗、discovery 回空陣列、未過小樣就要求大批寫入 | `approximate` | 原因不明 | 本條目只寫單位不確定與對位超過 2 mm 兩項停止條件。 |
| §14 建議落地順序 | `unsupported` | 還沒做 |  |

### 本檔和程式不一致的地方

- 「比對」要用編號配對、比寬深與高程；`read_dxf_beams` 預設只回梁軸線兩端點；雙線畫法可另讀梁寬。指定梁號的文字圖層會讀梁號；再給使用者的尺寸表會照梁號帶入寬與深（雙線量到的寬和表上相差超過 5 mm 的不帶入）。指定文字圖層後，`beams` 只列梁號明確的梁，其餘在 `not_built`，這些梁仍在圖上，比對時列「不明」，不可當成移除。**梁深與高程圖上讀不到**：梁深只能比尺寸表的值，高程改變要人工核對。
- `read_dxf_beams` 會丟掉短於 0.3 m（預設 `min_length_m`）的線段，且不計入 `skipped_entities`。
- `read_dxf_columns` 把任何 4 個頂點的聚合線當矩形柱，沒有檢查是否封閉、是否直角（工具回覆寫的是「封閉 4 點聚合線」）。
