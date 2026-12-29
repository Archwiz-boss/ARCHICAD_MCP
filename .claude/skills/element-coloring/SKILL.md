---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-element-highlight-by-value
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/element-highlight-by-value.md
    title: "Archwiz Bridge domain/element-highlight-by-value.md"
name: element-coloring
description: Temporarily highlights Archicad elements with one colour per distinct property value and returns the legend; empty and unreadable values get their own colours. Does not change the model. Use when the user wants to colour-code, visualise or highlight elements by a parameter or property. 上色, 顏色標示, 參數上色, highlight, color code.
---

# Element coloring (Archicad highlight)

Method: `domain/element-highlight-by-value.md`.

## Steps

1. Get element GUIDs with the `element-query` skill (`find_elements`).
2. Pick the property with `list_properties`.
3. `highlight_elements_by_value(port, element_guids, property_ref)`.
4. Show the legend (value, count, colour). Deep purple "(empty)" covers empty and undefined values, black is unreadable (`not_available` counts those the property does not exist for). A typed text that equals a label is shown in quotation marks, e.g. `"(empty)"`; it is a real value. Mention merged "other" values if present.
5. When done, or before a new highlight, `clear_highlight(port)`.

## Rules

- Say clearly that the highlight is temporary and not saved in the model.
- Values are grouped in SI units; do not regroup by formatted display strings. When a legend row has `exact_value`, `value` was only shortened for display; `exact_values` does the same for the merged "other" row, in the order of `values`.
