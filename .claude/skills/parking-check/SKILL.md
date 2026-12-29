---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-parking-space-check-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/parking-space-check-archicad.md
    title: "Archwiz Bridge domain/parking-space-check-archicad.md"
name: parking-check
description: Counts Archicad parking spaces and lists undersized ones; pending data, no verdict. Read-only. 觸發條件：停車位、車位數量、車位尺寸、無障礙車位、parking check。
---

# Parking check (Archicad)

Method: `domain/parking-space-check-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. Confirm how spaces are modelled: library part keywords (default 停車, 車位, parking), accessible keywords, and any category property (find it with `list_properties`). Confirm the minimum sizes to review against.
3. `check_parking_spaces(port, story, libpart_keywords, min_width_m, min_length_m, accessible_keywords, accessible_min_width_m, group_property)`.
4. Present `groups`, `total`, `below_minimum` (with required sizes) and `size_unknown`. Relay `warnings`. If a group is `(empty)`, `(unreadable)` or a quoted label such as `"(empty)"`, read `domain/parking-space-check-archicad.md` section 分類 before comparing or adding groups.
5. Offer `highlight_elements_by_value` on the category property to review visually; remind to `clear_highlight`.

## Rules

- Headroom (2.1 m) is not checked by this tool; say so if the user asks, and suggest a manual review or `check_collisions` against beams/slabs above.
- Pending data only; no compliance verdict.
- Every number comes from this turn's tool output.
