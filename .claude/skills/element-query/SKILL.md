---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-element-query
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/element-query.md
    title: "Archwiz Bridge domain/element-query.md"
name: element-query
description: Queries Archicad elements in three stages (explore properties, align scope, extract values) and returns GUID-backed tables. Use when the user wants to find, list, filter or count Archicad elements by type, story, selection or property. 查詢, 篩選, 元素屬性, 列表, 統計, find elements, property query.
---

# Element query (Archicad)

Method: `domain/element-query.md`. Read it first.

## Steps

1. Run the `archicad-connect` skill to get `port`.
2. Explore: `list_properties(port, search=...)`. Pick the property by its `ref` or GUID; never guess names. Copy the whole `ref`, slashes included; if a `ref` is refused as ambiguous, use one of the GUIDs it lists.
3. Align scope with `find_elements(port, element_type, ...)`:
   - story → first `get_stories(port)`, then pass its `index` as `story_index` (not `shown_number`, the number the user sees in Archicad);
   - selection → `selection_only=true`; if it returns 0, tell the user nothing is selected. Do not widen.
4. Extract: `get_element_table(port, element_guids, properties, si_units=true)` in pages of ≤200 (use `next_offset`).
5. Report the scope, totals, `unavailable_count` and, separately: cells with `{"undefined": true}` (undefined: nobody filled it in, or a user set it to undefined; the two cannot be told apart), empty text, cells with `"not_available": true` (the property does not exist for that element), and other per-cell errors.

## Rules

- If a tool says a section, layout or worksheet is in front, ask the user to bring the floor plan or 3D window forward; never work around it.

- Every GUID, name and number in the answer comes from this turn's tool results.
- Use `si_units=true` for any maths, grouping or comparison. Angles are in degrees.
- `si_units=false` follows the project's calculation units. It need not match the element settings dialog, which uses working units; say so when the user compares the two. SI lengths and angles stayed the same when the working and calculation units were switched (tested on Archicad 28); switching area and volume units is untested. Convert SI values before comparing with the screen.
