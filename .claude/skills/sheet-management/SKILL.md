---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-layout-book-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/layout-book-archicad.md
    title: "Archwiz Bridge domain/layout-book-archicad.md"
name: sheet-management
description: Inventories the Archicad Layout Book - subsets, layouts with their shown IDs (sheet numbers), masters - and flags duplicate and missing sheet numbers; lists views from the View Map or Project Map for placement. Read-only. Use for 圖紙, 圖號, 圖冊, layout book, sheet list, sheet number check, 找視圖.
---

# Sheet management (Archicad)

Method: `domain/layout-book-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `get_layout_book(port)`. Present layouts grouped by subset as "ID name".
3. Report `duplicate_numbers` and `unnumbered` separately; duplicates need the user's decision, unnumbered layouts are usually covers.
4. When the user wants views for placement: `list_views(port, map="view", keyword)`; use `map="project"` only when the view is not saved in the View Map.
5. Hand over to `viewport-arrangement` with the exact labels returned.

## Never

- Renumber or reorder layouts; this batch is read-only for the Layout Book.
- Invent sheet numbers that did not come from `get_layout_book` in this turn.
