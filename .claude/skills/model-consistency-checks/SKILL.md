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

Method: `domain/model-consistency-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `archicad-connect` → `port`.
2. Two readings of the mark check: (a) `types`: the same mark on different types (door/window schedule, many doors share a mark; suggested); (b) `elements`: the same mark on more than one element (every door and window has its own number). Use the one the case settled. For a read-only screening without one, run `check_duplicate_marks(port, judgement="types")`, say so and offer 「逐樘查」; ask before relying on it for any change or sign-off. Defaults: Door + Window, Element ID; use another `mark_property` if the office numbers doors in a custom property. A type is library part + opening width and height.
3. `check_zone_area_definitions(port)`. If it fails on the default built-in names, use `list_properties(port, search="面積")` (or "Area") and pass the two property GUIDs.
4. Reply briefly: reading used; duplicate groups (compared mark, original marks as written in the model, count); counts of `type_undetermined` (not judged), empty marks (empty or undefined, never duplicates), inconsistent zones and unreadable items. On 「看明細」: GUIDs, both area values, and `not_available` (the property does not exist there; for zones the side `a` or `b`; the other side can still be a valid number, given as text).

## Rules

- Read-only. Offer `element-coloring` to visualise findings; do not fix anything automatically.
- If zone areas disagree, do not call it a modelling error: the two properties can be calculated differently. Before any area summary, ask once which area to use, what the deduction settings are, and whether the zones have been updated in Archicad. Zone areas are never a permit basis.
