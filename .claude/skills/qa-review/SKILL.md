---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-model-qa-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/model-qa-archicad.md
    title: "Archwiz Bridge domain/model-qa-archicad.md"
name: qa-review
description: Pre-issue and QA checks of an Archicad model, quick by default, more detail on request. Read-only. 觸發條件：品質檢查、模型檢核、出圖前檢查、QA、model review。
---

# Model QA review (Archicad)

Method: `domain/model-qa-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `archicad-connect` → `port`.
2. Level: use the one the user gave or the case already settled, else 快速出圖. Do not ask before running. Levels (domain table): 快速出圖 = `get_layout_book` (duplicate and blank sheet numbers), `check_issue_readiness` (views on no layout; rooms without name or number), `check_duplicate_marks` (the settled reading, else the default `types`). 一般 adds `check_zone_area_definitions`, `check_finish_codes`, `check_wall_orientation` per story. 詳細 adds `get_model_summary` and `check_collisions`, with details. Ask only for inputs a chosen check cannot run without, all in one message.
3. Which findings are 「先修好再出圖」 and which 「只提醒」: use what the user said for this case; if nothing was said, treat all as 只提醒 and ask once at the end. Do not ask again for the same case.
4. Reply briefly. 快速出圖: one line per item, only items with findings, details on request. Every level: one line naming the level used (and that 一般 or 詳細 are available), what was not checked and how many items were unreadable or not determined (also `not_determined` views and external drawings). 採光、排煙 are outside this review and stay 待核驗. Views that are never issued are for the user to exclude (`exclude_view_keywords`).

## Never

- Report a check as passed when it was not run or its data was unreadable.
