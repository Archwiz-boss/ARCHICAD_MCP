---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-model-consistency-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/model-consistency-archicad.md
    title: "Archwiz Bridge domain/model-consistency-archicad.md"
name: model-consistency-checks
description: Checks only duplicate Archicad door/window marks and conflicting Zone area definitions. Read-only. 觸發條件：模型一致性、門窗編號重複、面積定義不一致、duplicate mark、model audit。
---

# Model consistency checks (Archicad, batch 1)

Method: `domain/model-consistency-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. Before the mark check, ask the user which reading applies; do not choose for them: (a) the same mark on different types, usual for a door/window schedule where many doors share a mark (suggested), or (b) the same mark on more than one element, when every door and window has its own number. Then `check_duplicate_marks(port, judgement="types" | "elements")` (defaults: Door + Window, Element ID). Use another `mark_property` if the office numbers doors in a custom property. A type is library part + opening width and height.
3. `check_zone_area_definitions(port)`. If it fails on the default built-in names, use `list_properties(port, search="面積")` (or "Area") and pass the two property GUIDs.
4. Report the reading used; duplicates (compared mark, the original marks as written in the model, count, GUIDs), `type_undetermined` marks as not judged, empty marks (empty or undefined, never duplicates), inconsistent zones with both values, and unreadable items separately (`not_available` names those the property does not exist for; for zones, the side `a` or `b`; the other side can still be a valid number, given as text).

## Rules

- Read-only. Offer `element-coloring` to visualise findings; do not fix anything automatically.
- If zone areas disagree, do not call it a modelling error: the two properties can be calculated differently. Before any area summary, ask the user which area to use, what the deduction settings are, and whether the zones have been updated in Archicad. Zone areas are never a permit basis.
