---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-mep-preference-tables-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/mep-preference-tables-archicad.md
    title: "Archwiz Bridge domain/mep-preference-tables-archicad.md"
name: mep-settings-curation
description: Inventories Archicad MEP preference tables for piping, ventilation and cable carriers - sizes in mm, duplicate sizes, invalid rows. Read-only; size usage in the model and table edits are not implemented. Use for 盤點管徑, 風管尺寸表, MEP preferences, segments and sizes.
---

# MEP preference tables (Archicad)

Method: `domain/mep-preference-tables-archicad.md`.

## Steps

1. `archicad-connect` → `port`; check the Archicad version is 27 or later.
2. `get_mep_preference_tables(port, domain)` for each domain asked.
3. Present each table's sizes and its duplicate and invalid rows.
4. State that usage in the model is not checked, so no size should be removed on this basis.
