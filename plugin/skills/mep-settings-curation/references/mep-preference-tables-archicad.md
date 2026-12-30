---
type: Knowledge Entry
title: "MEP 尺寸偏好表盤點（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-mep-settings
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/mep-mechanical-settings.md
    title: "BIM_MCP_study MEP 設定盤點（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: mep-preference-tables-archicad
description: "讀取 Archicad MEP 偏好設定中的管線、風管、線架尺寸表，列出每張表的尺寸（mm）、重複尺寸與無效列；只盤點，不修改。使用者要盤點管徑、風管尺寸表時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [library-part-inventory-archicad.md]
  tags: [MEP, 管徑, 風管, preference table, 尺寸表]
---

# MEP 尺寸偏好表盤點（Archicad）

## 對照

Revit 的 Mechanical Settings（Segments and Sizes、Duct Sizes）→ Archicad 的 MEP 偏好設定（MEP Preferences）中的段落偏好表。Archicad 27 起由 Tapir 讀取；欄位依版本略有不同。

## 方法

1. 依領域（Piping 管線、Ventilation 風管、CableCarrier 線架）讀取偏好表。
2. 每張圓形斷面表列出尺寸（公尺換算為 mm）、是否可編輯、重複尺寸與 Archicad 標示為無效的列。
3. 風管的矩形表與線架表先列出張數。

## 尚未做

- 模型實際用了哪些尺寸（Revit 版的「這個尺寸有沒有人在用」）。要等 MEP 元件尺寸的讀取方式在實機確認後再加。
- 新增或刪除尺寸。Revit 版刪除前一定先做用量掃描；在用量掃描完成前，這個 repo 不提供刪除。

## 上游方法對照

下表照上游 BIM_MCP_study `mep-mechanical-settings.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。名詞對照見上方「對照」，不重複。表中的法規條文與設計值都是**上游記錄的檢討值（須核驗）**。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| §1 目錄 ≠ 用量，兩者分開盤點；只看目錄就刪是盲刪 | `approximate` | 還沒做 | 只盤點目錄。上方「尚未做」已寫明不盤用量。 |
| §1 目錄盤點：管段尺寸與風管各形狀尺寸表 | `approximate` | 軟體不同（Revit 的 Mechanical Settings；Archicad 的 MEP Preferences） | 圓形斷面表列尺寸；矩形表與線架表只回張數。 |
| §1 `Used in Size Lists`／`Used in Sizing` 勾選不等於用量 | `unsupported` | 原因不明 | 不讀勾選欄。Archicad 表格是否有對應旗標未查證。 |
| §2.1 風管用量：矩形／橢圓的寬與高都算，圓形看直徑 | `unsupported` | 還沒做 |  |
| §2.2 管用量：逐 segment 判定「(segment, 直徑)」 | `unsupported` | 還沒做 |  |
| §2.3 不可漏掉管件與配件的 Connector 尺寸 | `unsupported` | 還沒做 |  |
| §2.4 列出目錄外用量（orphan） | `unsupported` | 還沒做 |  |
| §3.1 法規與設計手冊分開標，不可把手冊值寫成法規；上游記載台灣沒有法規明訂風管 sizing 的摩擦率或風速上限；建築設備編 §106 第四款「排煙管內風速每分鐘不得小於四五○公尺」 | `unsupported` | 還沒做 | §106 是**排煙**條文、是**下限**、單位是 m/min（450 m/min ＝ 7.5 m/s ≈ 1476 FPM），不可當供風管的風速上限。 |
| §3.2 設計值（非法規）：摩擦率約 0.08–0.10 in-wg/100 ft（0.65–0.82 Pa/m，二手）；Revit 預設 0.10 in-wg/100 ft（25 Pa/30 m，上游讀過一手）；供風主管 1000–1500 FPM、分支 600–1200 FPM（二手）；> 2000 FPM 有噪音、不宜超過 3000 FPM（二手）；給水 ≤ 2.0 m/s、居室段 ≤ 1.5 m/s（二手，非台灣條號） | `unsupported` | 還沒做 | 標「二手」者上游要求正式引用前核原書。 |
| §3.3 先切專案單位再開 Sizing 對話框 | `unsupported` | 軟體不同（Skill 對照盤點：JSON API 與 Tapir 沒有改專案單位的入口） | 本工具固定把公尺換成 mm 顯示。 |
| §3.4 目錄沒有或沒勾 `Used in Sizing` 的尺寸，自動定管徑選不到 | `unsupported` | 原因不明 | 沒有 sizing 相關說明；Archicad 的對應行為未查證。 |
| §4.1 新增尺寸（無安全限制） | `unsupported` | 刻意改（CHANGELOG 0.9.0：刪除與改表留給 Archicad 對話框） |  |
| §4.2 移除四步：列表（dry run、存復原清單）→ 執行 → QC 比對 → 誤刪復原；只能刪沒有元件在用的 | `unsupported` | 刻意改（同上；上方「尚未做」另寫用量掃描完成前不提供刪除） | 使用者在對話框手動刪除時，上游的「先確認用量、先存原定義、刪後逐筆比對」仍應照做。 |
| §4.3 被擋下的項目要說明哪些元件在用、幾個 | `unsupported` | 還沒做 |  |
| §5.1 在 Revit 尺寸對話框按 OK 會把內徑量化，增減一律走 API | `unsupported` | 軟體不同（Revit 對話框的行為） | Archicad 對話框是否也會改寫數值未查證。 |
| §5.2 API 單位陷阱（feet、度、百分比、弧度、風管內外徑是佔位值） | `approximate` | 軟體不同（兩邊 API 單位不同） | Tapir 回公尺，本工具換成 mm；只讀直徑。 |
| §5.3 Revit 版本差異（R22–R26 的成員不同） | `unsupported` | 軟體不同（Revit 版本） | 本工具需要 Archicad 27 以上。 |
| §5.4 角度清單只有在指定角度模式下才生效；關掉角度會讓既有彎頭失效，不可和尺寸整理混做 | `unsupported` | 還沒做 | 不讀、不改角度。 |
| §6.1 台灣在地化：金屬管的 JIS A 呼稱就是英制 nominal，不該砍；CNS PVC 系列 ≠ Schedule 40/80，才是要整理的 | `unsupported` | 還沒做 | Archicad 預設表內容未查證。 |
| §6.2 CNS／JIS 尺寸系列仍缺；補齊前不可臆造尺寸 | `unsupported` | 還沒做 |  |
| §6.3 增減協定不等於目標尺寸標準 | `unsupported` | 還沒做 |  |

本條目列出的重複尺寸與無效列是本專案加的。重複是用完全相等的直徑判斷，只差浮點誤差的兩列不會列出（上游 §4.2 提醒過這種情形）。
