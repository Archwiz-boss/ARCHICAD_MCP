---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-model-consistency-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/model-consistency-archicad.md
    title: "Archwiz Bridge domain/model-consistency-archicad.md"
name: model-consistency-checks
description: Runs read-only consistency checks on an Archicad model - duplicate door/window marks within each type and Zones whose two area definitions disagree - and reports findings with unreadable values kept separate. Use when the user wants a model audit, duplicate mark check, or to know whether zone areas can be summed. 模型一致性, 門窗編號重複, 面積定義不一致, duplicate mark, model audit.
---

# Model consistency checks (Archicad, batch 1)

Method: `domain/model-consistency-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `check_duplicate_marks(port)` (defaults: Door + Window, Element ID). Use another `mark_property` if the office numbers doors in a custom property.
3. `check_zone_area_definitions(port)`. If it fails on the default built-in names, use `list_properties(port, search="面積")` (or "Area") and pass the two property GUIDs.
4. Report duplicates (mark, count, GUIDs), empty marks (empty or undefined, never duplicates), inconsistent zones with both values, and unreadable items separately (`not_available` names those the property does not exist for; for zones, the side `a` or `b`; the other side can still be a valid number, given as text).

## Rules

- Read-only. Offer `element-coloring` to visualise findings; do not fix anything automatically.
- If zone areas disagree, do not call it a modelling error: the two properties can be calculated differently. Before any area summary, ask the user which area to use, what the deduction settings are, and whether the zones have been updated in Archicad. Zone areas are never a permit basis.
