---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-ifc-structural-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/ifc-structural-review-archicad.md
    title: "Archwiz Bridge domain/ifc-structural-review-archicad.md"
name: ifc-structural-sync
description: Counts Archicad elements by tool and structural IFC type and lists elements exported as a structural type that are not the matching native tool (e.g. Objects as IfcBeam), as the list to rebuild natively. Read-only. Use for IFC 結構, IFC 梁柱, 梁柱同步, IFC structural.
---

# IFC structural review (Archicad)

Method: `domain/ifc-structural-review-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `find_ifc_structural_candidates(port, ifc_types, element_types)`.
3. Present the tool × IFC type table and the candidates; offer `highlight_elements_by_value` on their GUIDs.
4. Explain that rebuilding candidates as native beams and columns is not implemented yet.
