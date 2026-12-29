---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-ifc-structural-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/ifc-structural-review-archicad.md
    title: "Archwiz Bridge domain/ifc-structural-review-archicad.md"
name: ifc-structural-sync
description: Lists Archicad elements exported as structural IFC types but not the native tool. Read-only. 觸發條件：IFC 結構、IFC 梁柱、梁柱同步、IFC structural。
---

# IFC structural review (Archicad)

Method: `domain/ifc-structural-review-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `find_ifc_structural_candidates(port, ifc_types, element_types)`.
3. Present the tool × IFC type table and the candidates; offer `highlight_elements_by_value` on their GUIDs.
4. Explain that rebuilding candidates as native beams and columns is not implemented yet.
