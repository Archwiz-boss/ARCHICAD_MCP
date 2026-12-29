---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-building-material-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/building-material-review-archicad.md
    title: "Archwiz Bridge domain/building-material-review-archicad.md"
name: batch-material
description: Lists Archicad building materials and guides white models without duplicating materials. Read-only. 觸發條件：材料、材質、白模、building material、white model、render。
---

# Building material review (Archicad)

Method: `domain/building-material-review-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `list_building_materials(port, keyword)`; present the table.
3. For a white model, explain the Graphic Override or 3D style route in Archicad and why materials are not duplicated.

## Never

- Claim materials were changed; this skill does not write.
