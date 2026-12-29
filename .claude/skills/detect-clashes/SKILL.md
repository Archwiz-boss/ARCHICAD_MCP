---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-clash-detection-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/clash-detection-archicad.md
    title: "Archwiz Bridge domain/clash-detection-archicad.md"
name: detect-clashes
description: Checks collisions between two groups of Archicad elements chosen by type (e.g. beams and columns against walls and slabs), optionally on one story, and reports GUID pairs ordered by severity with counts by type pair. Read-only; never estimates penetration depth. Use when the user asks about clashes, collisions, interference, or pipes/ducts through beams or walls. 碰撞, 干涉, 穿梁, 穿牆, clash, collision.
---

# Detect clashes (Archicad)

Method: `domain/clash-detection-archicad.md`. For sleeves and beam openings also read `domain/sleeve-classification-archicad.md` and `domain/beam-penetration-review-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. Agree the scope with the user before calling: group 1 types, group 2 types, story (recommend one story for large models), whether hotlinked elements count. Use Archicad element type names (`Wall`, `Slab`, `Beam`, `Column`, `Roof`, `Shell`, `Object`, MEP types).
3. `check_collisions(port, group1_types, group2_types, story=...)`. Pass tolerances only if the user asks; the tool sends all three settings together.
4. Report `total`, `body_collisions`, `clearance_only`, then `by_type_pair`, then the first pairs (type, Element ID) and `most_hit`.
5. Report what was left out: `skipped.other_story`, `skipped.hotlinked`, `skipped.unreadable` for each group, and `truncated`.
6. Offer to highlight the involved elements with `highlight_elements_by_value` or to list GUIDs; remind the user to `clear_highlight` afterwards.

## Rules

- Say "collision" / "碰撞", not "penetration depth" or "volume": the tool has no such data. Do not estimate.
- If a group exceeds the size limit, narrow by story or type; do not split silently and merge.
- Wall × slab and beam × column overlaps at joints are often modelling joins; mention this before the user reads large counts as defects.
- Crossing walls that Archicad joined (same layer intersection group) are not listed. Never read 0 pairs as "no walls cross"; say so when both groups contain walls.
- Every number in the answer comes from this turn's tool output.
