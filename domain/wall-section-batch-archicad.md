---
type: Knowledge Entry
title: "牆面開口剖面批次建立（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T14:22:00+08:00" }
sources:
  - id: bim-wall-section
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/wall-section-batch/SKILL.md
    title: "BIM_MCP_study wall-section-batch skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad（CreateSections、GetDetailsOfElements）"
name: wall-section-batch-archicad
description: "為一層樓有開口（門窗、套管）的直牆批次建立剖面：平行模式每道牆一個朝向牆面的剖面，垂直模式每個開口一個橫切剖面。先預覽座標與命名，確認後建立，再到專案對應表核對。使用者要批次建立套管剖面、牆面剖面時讀這份。"
metadata:
  version: "1.4"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [partition-takeoff-archicad.md, layout-book-archicad.md, write-preview-archicad.md]
  tags: [section, 剖面, 套管, 開口, wall, batch]
---

# 牆面開口剖面批次建立（Archicad）

## 範圍

- 一次一層樓；只處理**有宿主開口**的牆，可用開口元件名稱關鍵字（例如「套管」）或指定牆 GUID 縮小範圍。
- 只處理一般直牆（`Straight`）。弧牆、梯形牆、多邊形牆、熱連結內的牆有開口時列為 skipped，不編號。

## 命名

先問使用者前綴與起始號碼，預設 `WS-01` 起。專案對應表已有同名剖面就列為名稱衝突，**有衝突不寫入**。

### 編號順序

`sort_order` 決定流水號怎麼排：

| 值 | 排法 |
|---|---|
| `x_then_y`（預設） | 照平面位置：先由左到右，再由上到下 |
| `element_id` | 依牆的 Element ID；垂直模式同一道牆內依開口離牆起點的距離，距離相同時保留 Archicad 回傳的順序（和改版前相同） |

`x_then_y` 的規則：

1. **牆的位置**取參考線起點與終點的中點，用專案座標（X 向右、Y 向上）。視圖有旋轉時，畫面上的左右會和編號不同。
2. **先分欄**：中點由左到右看，和該欄最左邊那道牆的 X 相差不超過 `column_tolerance_m` 的牆算同一欄。量的是和第一道牆的距離，不是和隔壁那道的距離，所以一排靠得很近的牆不會一道接一道全併成一欄。只有會建立剖面的牆參加分欄。
3. **同一欄內由上到下**（Y 大的在前，比到 mm）。
4. **位置相同時**依序比 X、Element ID、GUID，重跑的結果一致。
5. **垂直模式**同一道牆內的開口也由左到右；牆的兩端落在同一欄（X 相差不超過 `column_tolerance_m`，而且上下方向較長）時由上到下。開口位置相同時比開口的 Element ID，再比 GUID。

`column_tolerance_m` 預設 0.5 m。這是**本專案的值，不是上游的數值**，使用者 2026-12-31 決定採用，每次都可以改：上游直接比兩個中點的 X，沒有容差，上下對齊的兩道牆只要差幾 mm，就會變成左邊的先編。0.5 m 大於一般牆厚與參考線位置（牆面、中心）造成的偏差，小於一般房間的寬度，不會把相鄰兩排牆併成一欄。設為 0 就和上游一樣直接比原始座標，不取整：X 差一點點也算左右不同，垂直模式也只有兩端 X 相同的牆才由上到下。從第一道牆量起、不逐道串接，依據是上游 `section-auto-numbering.md` 的防橋接（Chaining）原則。

預覽的每一列寫明編號（`name`）、牆（`wall`、`wall_guid`）、中點（`wall_midpoint`）與第幾欄（`column`），給使用者核對編號對應哪道牆。

## 幾何

以牆的參考線為準：起點 B、單位方向 u、長度 L、厚度 t；左法向 n = (−u.y, u.x)。剖面看向剖面線（起點→終點）的左側。

| 模式 | 剖面線 | 深度 |
|---|---|---|
| 平行（預設） | 參考線右側距離 d = offset + t，自 B − u·margin 到 B + u·(L + margin) | d + t + margin |
| 垂直 | 通過開口中心 C = B + u·centerOffset，自 C − n·(t + margin) 到 C + n·(t + margin) | 開口寬 / 2 + margin |

平行模式多退一個牆厚，是因為參考線可能在牆的任一側或中心，這樣不論哪一種都在牆外。

垂直範圍限制在牆底以下與牆頂以上各 `height_margin_m`（預設 0.5 m），以專案零點為準。不限制時剖面會涵蓋整個模型的高度。這只限制剖面範圍；AC28 實測時，放到圖紙上的圖面高度沒有跟著變小，原因未查，需要時請在圖紙上裁切圖面。

## 關卡

- `CreateSections` 沒有 dryRun；預覽由讀取算出，附 plan_token。
- 單次預覽憑證與套用規則見 [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md#單次預覽與套用規則)，寫入中斷時見 [寫入中斷與結果不明](write-preview-archicad.md#寫入中斷與結果不明)。
- 寫入後逐筆檢查回傳，並到專案對應表確認每個剖面名稱都出現；沒出現的列為 read_back_missing。
- 每 50 個剖面送出一批，每一批是一個復原步驟。超過一批時，`note` 會寫要按幾次復原。Archicad 28、Tapir 3.2.0 實測，剖面本身的步驟數和 `note` 相符。整批被拒絕、沒有東西要寫或結果不明時 `note` 的寫法與測試狀態，見 [分批寫入與復原](write-preview-archicad.md#分批寫入與復原)。
- 其他已安裝的附加元件可能在建立剖面後另外加上自己的復原步驟，這時要按的次數比 `note` 多，只有一批時也一樣。實測時就有另一個附加元件每批多加一步。只要有建立剖面，`note` 都會提醒這件事。按復原前先看「編輯」選單上的步驟名稱。

## 不做

- 不把剖面放上圖紙（用 `drawing-placement-archicad.md`）。
- 不設定剖面的標記樣式；沿用 Archicad 剖面工具的預設值。

## 上游方法對照

下表照上游 BIM_MCP_study `.claude/skills/wall-section-batch/SKILL.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。skill 沒寫的預設值與行為，取自上游同一提交的 `MCP/Core/Commands/CommandExecutor.ParallelSection.cs`。本專案的現況依程式整理，屬離線比對，沒有在 Archicad 重測。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只分四種：軟體不同、刻意改、還沒做、原因不明；沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| Step 1：先問命名前綴 | `direct` 問前綴與起始號碼，預設 `WS-` 起 | 無 | |
| Step 1：流水號排序 `x_then_y`（預設）、`y_then_x` 或 `creation` | `approximate` 預設 `x_then_y`，另有 `element_id`；沒有 `y_then_x` 與 `creation` | 刻意改 | 同樣取牆位置線的中點、先比 X。差別有二：上游同一個 X 由下往上（Y 小的在前），本專案依使用者決定由上到下；上游沒有容差，本專案有可調的 `column_tolerance_m`。見本檔「編號順序」段。`element_id` 是本專案原本的排法。 |
| Step 2：確認目前視圖，只處理視圖範圍內的牆 | `approximate` 改由使用者指定樓層，可再用牆 GUID 縮小範圍 | 原因不明 | |
| 長度小於 `minWallLength` `500` mm 的牆不處理（上游記錄的檢討值（須核驗）） | `unsupported` 沒有最短牆長條件 | 還沒做 | |
| Step 3：取得結構連結模型（ST、RC），牆取自連結模型 | `unsupported` 只處理本模型的牆；熱連結內的牆列為 skipped | 還沒做 | Revit Link 在 Archicad 最接近 Hotlink Module（上游 `archicad-terminology-map.md`）。 |
| 開孔來源：管附件、風管附件（套管）與牆實體相交 | `approximate` 只認牆上的宿主 Door、Window，可用元件名稱關鍵字（如「套管」）篩選 | 原因不明 | 用 Opening 工具、MEP 元件或 Object 做的套管不會被找到。這是和上游目的差距最大的一項。 |
| Step 4：`sequentialNaming` 為真時命名 `前綴-001`；否則用牆 ID | `approximate` 一律流水號、兩位數（`WS-01`） | 原因不明 | 沒有用牆 ID 命名的模式。 |
| 視圖重名時自動加後綴 | `approximate` 有同名剖面列入 `name_conflicts`，整批不寫 | 刻意改 | 出處：本檔「命名」段。 |
| 長牆：相鄰開孔間距大於 `3` m（上游記錄的檢討值（須核驗））時分割，名稱加 `-1`、`-2` | `unsupported` 平行模式一道牆一個剖面 | 還沒做 | 垂直模式（每個開口一個橫切剖面）是本專案另有的做法。 |
| 觀察方向 `auto`：牆中點兩側 `500` mm 找房間，從房間側朝外看；可指定 `inside_out`、`outside_in` | `approximate` 一律看向起點到終點的左側，不看 Zone | 原因不明 | 看到的可能是牆的另一面，和上游相反。 |
| 剖面線貼在觀察側牆面外（以牆中心線推半個牆厚定位） | `approximate` 剖面線放在參考線右側，多退一個牆厚 | 軟體不同 | Archicad 牆以參考線定位，參考線可能在任一側或中心，見本檔「幾何」段。 |
| 偏移 `1` mm、視深為牆厚加 `30` mm（上游記錄的檢討值（須核驗）） | `approximate` `offset_m` 預設 0.5 m，視深為剖面線距離加牆厚加 `margin_m` | 原因不明 | |
| 左右裁切：整道牆段（分割時以間隙中點切分）；不自動裁切時兩端各加 `500` mm | `approximate` 牆兩端各加 `margin_m`（預設 0.3 m） | 原因不明 | |
| 上下裁切：當層減 `150` mm 到上一層加 `150` mm，沒有上一層時取當層加 `4` m（上游記錄的檢討值（須核驗））；不自動裁切時為牆高上下加 `200` mm | `approximate` 牆底與牆頂上下各 `height_margin_m`（預設 0.5 m） | 原因不明 | |
| 比例 `1:50`（`scale`） | `unsupported` 沒有比例參數 | 還沒做 | 剖面沿用 Archicad 的預設。 |
| 只要有位置線的牆都處理，弧牆沒有另外排除 | `approximate` 只處理 `Straight` 的牆，其他列為 skipped | 刻意改 | 出處：本檔「範圍」段。 |
| 呼叫後直接建立 | `direct` 先預覽座標與名稱，確認後用單次 `plan_token` 建立 | 刻意改 | 本專案寫入工具的共同規則，見 `write-preview-archicad.md`。 |
| 單一 Transaction 建立全部剖面 | `approximate` 每 50 個一批，每批是一個復原步驟；其他附加元件可能另加復原步驟 | 軟體不同 | Revit 的 Transaction 沒有對應，見本檔「關卡」段。 |
| Step 5：回報檢查幾面牆、幾面有開孔、建立幾個、命名範圍 | `approximate` 回報 `plan`、`skipped`、`created`、`write_failed`、`read_back_missing` | 原因不明 | 沒有開孔的牆直接不列，看不出檢查了幾面牆。 |
| 診斷：列出長度大於 `4` m 卻沒有建立剖面的牆 | `unsupported` | 還沒做 | |
| 可接續剖面排序編號（第二段） | `unsupported` | 還沒做 | |
| 可接續把剖面放到圖紙（第三段） | `direct` 用 `drawing-placement-archicad.md` | 無 | |
