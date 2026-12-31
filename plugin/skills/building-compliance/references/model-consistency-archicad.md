---
type: Knowledge Entry
title: "模型一致性檢查（第一批）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:32:00+08:00" }
sources:
  - id: bim-model-consistency
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/model-consistency-checks/SKILL.md
    title: "BIM_MCP_study 模型一致性檢查 skill（Revit 版）"
  - id: bim-terminology-map
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/archicad-terminology-map.md
    title: "BIM_MCP_study Archicad 名詞對照 第 4 節"
name: model-consistency-archicad
description: "Archicad 模型一致性唯讀檢查（第一批）：同類型門窗編號重複、Zone 兩種面積定義不一致。只報告不修改。模型稽核、門窗編號重複、面積定義不一致時讀這份。"
metadata:
  version: "1.5"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md]
  tags: [consistency, 一致性, 門窗編號, 重複, zone area]
---

# 模型一致性檢查（第一批）

## 1. 門窗編號重複

- 預設檢查 Door、Window，屬性預設為元素 ID（內建 `General_ElementID`），可改用專案自訂的編號屬性。
- 參數 `judgement` 預設 `types`（不同型式共用同一編號才算重複；門窗編號代表型式，本專案主人 2026-12-31 決定），兩種讀法不能互換。本案已定的直接沿用；只做唯讀初篩時可先用 `types`，回報時講明並提供「逐樘查」；要據以修改或定案前一定要問使用者：

| `judgement` | 讀法 | 缺陷 |
|---|---|---|
| `types`（預設，上游建議） | 門窗表讀法：編號識別的是類型，許多樘合法共用 `D1` | 同一編號用在不同類型 |
| `elements` | 嚴格讀法：每樘各有自己的編號（逐樘標號時適用） | 同一編號用在多個元件 |

- 選錯的後果：逐樘標號的專案用 `types`，同編號同類型的重複會漏掉；門窗表型專案用 `elements`，所有共用的編號都會被報。
- **類型**：Archicad 沒有 Revit 的族群與類型，本工具把「圖庫元件名稱＋開口寬＋開口高（到 mm）」當作一種類型；同名但尺寸不同算不同型。圖庫元件名稱或寬高讀不到的另列。圖庫元件與尺寸相同、其他參數不同（例如門扇樣式、開啟方向）的門窗視為同一類型。`types` 只支援 Door、Window、Skylight。
- 同一編號的類型讀不到、而讀得到的只有一種時，列在 `type_undetermined`，不算重複，也不能當作沒問題。
- **編號正規化**照上游：Unicode NFKC（全形轉半形）、移除所有空白（含全形空白）、轉大寫。`Ｄ１`、`D 1`、`d1` 是同一個編號。`mark` 是比對用的值，`original_marks` 與 `items[].original_mark` 是模型裡的原文；回報使用者時兩者都列，改模型要找的是原文。
- **只比對同一元件類型內**：門與窗同號不報。
- 不轉 SI。空編號、讀取錯誤分開列出，不算重複。空編號包含只有空白的文字與未定義：好幾樘門都沒填編號，不是編號重複。

## 2. Zone 面積定義不一致

- 比對每個 Zone 的兩個面積屬性（預設「計算面積」與「被測量的面積」），差異超過容差（預設 0.01 m²）即列出。
- AC28 實測一個專案中 42 個 Zone 有 36 個不一致（例如 49.95 對 53.34）。兩個欄位的計算口徑不同，數字不同不一定是建模錯誤（[Graphisoft 說明](https://help.graphisoft.com/AC/28/INT/_AC28_Help/150_UserInterfaceToolSettings/150_UserInterfaceToolSettings-7.htm)）。請使用者確認邊界、扣除設定、Zone 是否已更新，以及要採用哪個欄位；確認前不要拿來加總。
- 任一邊沒有數字的 Zone 列在 `unreadable`，不算一致。`not_available` 寫明哪一邊的屬性不適用於這個 Zone；沒列在 `not_available` 的那一邊仍可能是有效數字，只是以文字回傳（例如 `"5"`）；`null` 是沒填；其他文字可能是模型裡的值，也可能是未計算或讀取失敗的錯誤訊息，沒有欄位標明是哪一種，不確定時到 Archicad 查看該 Zone。
- 預設的兩個內建屬性（`BuiltIn:Zone_CalculatedArea`、`BuiltIn:Zone_MeasuredArea`）在 Archicad 28 可以使用，其他版本尚未確認；名稱不被接受時，用 `list_properties` 找出屬性後改傳 GUID。
- 這兩個屬性和 Archicad 畫面上各種面積的對應，還沒有用手畫、內緣、參考線三種方式建立的 Zone 逐一核對。

## 邊界

- 只報告，不修改。
- **Zone 面積不得作為建照送審的面積依據**，只能用於初期量體檢核。

## 尚未納入（後續批次）

牆未貼附樓板、同類群組偏移不一致、車位重疊。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/model-consistency-checks/SKILL.md`、它指向的 `domain/model-consistency-checks.md`，以及 `domain/archicad-terminology-map.md` 第 4 節的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

上游四項檢查都是唯讀，容差與判定方式是專案決定，由使用者宣告，預設值只是退路。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

「三、判定方式」：上游一定要問使用者；本專案自 2026-12-31 起**刻意改**（主人決定：門窗編號代表型式）：預設 `types`，回報時講明並提供「逐樘查」，要據以修改或定案前仍要問，見第 1 節。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 共通原則：唯讀；讀不到的值獨立成一類，不可當成否、0 或空字串 | `direct` 空編號、讀取錯誤、屬性不適用分開列出 | 無 | |
| 共通原則：最需要看的排最前，並列出略過幾個、為什麼 | `approximate` 依類型分組列出，沒有依嚴重度排序 | 還沒做 | |
| 一、牆頂、牆底是否貼附樓板（旗標與幾何交叉比對）。參數：齊平容差 `5` mm、忽略縫隙上限 `1500` mm、穿入深度 `600` mm、格網 `5000` mm、取樣間距 `1000` mm、`3`～`25` 點、端點內縮 `0.02`（上游記錄的檢討值（須核驗））。帷幕牆、堆疊牆子牆略過 | `unsupported` | 還沒做 | 本檔「尚未納入」。上游另有警告：被貼附對象要取全專案、外框盒代表斜板會有偏差、旗標讀不到不能算未貼附。 |
| 二、同型群組「距樓層偏移」一致性：多數決，無多數不指控；偏移容差 `1` mm、超出上層容差 `50` mm（上游記錄的檢討值（須核驗）） | `unsupported` | 還沒做 | 本檔「尚未納入」。 |
| 三、判定方式「同號用在不同類型」（建議）或「同號用在多個元件」，**一定要問使用者** | `approximate` 參數 `judgement`（`types`／`elements`），預設 `types` | 刻意改 | 上游做法是每次問；本專案主人說門窗編號代表型式，所以唯讀檢查預設 `types`，修改或定案前仍問（見第 1 節）。 |
| 三、編號來源要詢問：類型註記、實例註記、類型名稱或自訂參數 | `approximate` 預設元素 ID（`General_ElementID`），可指定別的屬性 | 刻意改 | 出處：本檔第 1 節。 |
| 三、門與窗一起依編號分桶 | `approximate` Door 與 Window 分開比對，門與窗同號不報 | 刻意改 | 出處：本檔第 1 節。 |
| 三、類型身分是（族群名稱，類型名稱） | `approximate` 圖庫元件名稱＋開口寬＋開口高 | 軟體不同 | Archicad 沒有族群與類型；其他參數不同的門窗視為同一類型。 |
| 三、編號正規化：Unicode NFKC、移除所有空白（含全形）、轉大寫 | `direct` `mark` 是正規化後的值，另回傳原文 `original_marks` | 無 | |
| 三、空白編號單獨列為另一種缺陷，不放進同一桶 | `direct` `empty_mark` | 無 | |
| 三、帷幕牆門窗預設分流（仍計數），三個訊號任一成立就算 | `unsupported` | 還沒做 | Archicad 帷幕牆上的門窗如何回報，未查證。 |
| 三、樓層範圍可選；只查部分樓層時跨樓層重複會漏掉，報告要寫明 | `unsupported` 一律整個專案 | 還沒做 | 目前不會漏跨樓層的重複。 |
| 三、記錄寫法變體、依自然排序（D9 在 D10 前） | `approximate` `original_marks` 列出寫法變體；仍依字串排序 | 還沒做 | |
| 三、輸出編號來源、判定方式、掃描與排除樘數，逐元件列族群、類型、原文、樓層 | `approximate` 回傳屬性、判定方式、各元件類型的元件數、重複組，逐元件列 GUID 與原文，`types` 另列圖庫元件與尺寸；不列樓層 | 還沒做 | |
| 四、車位平面重疊：旋轉矩形分隔軸定理、只比同層、容許重疊預設 `50` mm（上游記錄的檢討值（須核驗））、等於容許值不算 | `unsupported` | 還沒做 | 本檔「尚未納入」。上游警告：不可用軸對齊外框盒代替。 |
| （上游的四項沒有這一項）Zone 兩種面積屬性不一致 | `direct` `check_zone_area_definitions`，容差 `tolerance_m2` 預設 0.01 m² 是本專案自己的值 | 刻意改 | 出處：本檔第 2 節。依據是上游名詞對照第 4 節：兩個面積屬性可能不同，加總前要先有共同依據。 |
| 名詞對照第 4 節：Zone 面積不得作為建照申請依據、不得直接當容積率或建蔽率結果、不得把初步判定寫成符合法規 | `direct` 回傳的 `note` 寫明不作送審依據 | 無 | 上游只允許用在初步規劃的量體檢核。 |
| 名詞對照第 4 節：面積先逐項四捨五入到小數兩位再加總，不可用原值加總；輸出要寫明用哪個面積屬性、Zone 建構約定與適用範圍 | `approximate` 工具不加總；回傳兩個屬性名稱，不記錄建構約定 | 原因不明 | 要加總時照上游的捨入順序，並先問使用者建構約定。 |
