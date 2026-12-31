---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-green-material-properties-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/green-material-properties-archicad.md
    title: "Archwiz Bridge domain/green-material-properties-archicad.md"
name: GM_query
description: Reads green material data on Archicad elements, grouped by certificate with validity. Read-only. 觸發條件：查詢綠建材、有沒有綠建材、綠建材標示、green material query。
---

# Green material query (Archicad)

Method: `domain/green-material-properties-archicad.md`. To find a certified product by keyword, read `domain/green-material-keyword-search.md`.

## Steps

1. `archicad-connect` → `port`.
2. `check_green_material_schema(port)`; if incomplete, say which properties are missing and stop or continue with what exists.
3. When preparing a filing, ask for the expected filing date first and pass it as `as_of` to `get_green_material_info`, with the GUIDs or element type. When unknown, use today and state that date in the report.
4. Present certificates (number, name, category, validity, element count), then expired and undeterminable ones separately. Report `warnings`, `data_unknown` (the data could not be read; some may exist) and `unreadable_validity` apart from elements without data. Report `properties_unavailable` (elements the green material properties do not exist for, usually because of their classification) and each element's `not_available_fields` separately from `unreadable_fields`: not available is not a failed read. If a certificate has `conflicts`, list the values and ask which is right; never pick one.
5. Ask the user to check each unparsed date against its certificate. If they go on to write, follow GM_inject and obtain explicit approval for each unparsed row in the write preview. Offer `highlight_elements_by_value` on `GreenMaterial_Certified` to distinguish the recorded flags.

## Never

- Treat an undeterminable date as expired, or an expired licence as valid.
