---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: domain-project-standards-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/project-standards-archicad.md
    title: "Archwiz Bridge domain/project-standards-archicad.md"
name: project-standards-review
description: Shows the cross-section picture of an Archicad complex profile, the Attribute Manager folder tree with empty folders and unsorted attributes, and the full item tree of a classification system with duplicate IDs. Read-only. Use for 輪廓, 屬性資料夾, 分類系統, 樣板檢查, complex profile, attribute folders, classification tree.
---

# Project standards review (Archicad)

Method: `domain/project-standards-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. Profile: `get_profile_preview(port, profile)`. If the name is ambiguous, show the candidates and ask.
3. Folders: `get_attribute_folders(port, attribute_type)` for one type at a time (Archicad 27+). Report attributes left in the root and empty folders.
4. Classification: `get_classification_tree(port)` lists the systems; then pass `system`, with `keyword` or `max_depth` for large trees. Report `duplicate_ids`.
5. Compare with the office standard only if the user supplies one.

## Never

- Read dimensions from the profile picture; it has no scale.
- Call an empty folder deletable; templates reserve them.
