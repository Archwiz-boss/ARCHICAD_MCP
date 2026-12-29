---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-library-part-inventory-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/library-part-inventory-archicad.md
    title: "Archwiz Bridge domain/library-part-inventory-archicad.md"
name: family-inventory-cleanup
description: Inventories Archicad library parts placed in the model (counts by element type, hotlinked share), loaded library parts nothing is placed from, and unused attributes per type, so the user can clean up in Archicad. Read-only, never deletes. Use for 圖庫整理, 未使用元件, 清理屬性, purge, family inventory, unused type.
---

# Library part and attribute inventory (Archicad)

Method: `domain/library-part-inventory-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `get_library_part_usage(port, keyword)`; present placed parts by count and the unused list. If `unused_list_complete` is false, say a listed part may still be used.
3. `get_unused_attributes(port, types)` for the attribute types the user cares about.
4. Propose a cleanup list; the user performs deletions in Archicad (Attribute Manager, Delete and Replace, library manager).

## Never

- Delete or claim to delete anything.
- Suggest removing parts that sit in hotlinks.
