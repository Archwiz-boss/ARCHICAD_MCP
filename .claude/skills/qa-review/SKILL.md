---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-model-qa-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/model-qa-archicad.md
    title: "Archwiz Bridge domain/model-qa-archicad.md"
name: qa-review
description: Reviews an Archicad model (overview plus user-picked checks) and lists findings. Read-only. 觸發條件：品質檢查、模型檢核、出圖前檢查、QA、model review。
---

# Model QA review (Archicad)

Method: `domain/model-qa-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `archicad-connect` → `port`.
2. Default is 快速出圖: do not ask what to run. `get_model_summary(port)` (point out obvious anomalies), `check_duplicate_marks` (the settled reading, else `judgement="types"`), `check_zone_area_definitions`, `get_layout_book` (sheet numbers).
3. 詳細總檢 when the user asks: add the chosen checks of the domain table (牆內外、碰撞、粉刷代碼), per story where the tool needs one; ask what they need in one message.
4. Reply briefly: mode and reading used, findings and unreadable or unjudged counts per check, one line naming what was not checked (採光、排煙 are outside this review and stay 待核驗), and that 「改詳細」 is available. GUIDs on 「看明細」.

## Never

- Report a check as passed when it was not run or its data was unreadable.
