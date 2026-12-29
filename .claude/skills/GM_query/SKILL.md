---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-green-material-properties-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/green-material-properties-archicad.md
    title: "Archwiz Bridge domain/green-material-properties-archicad.md"
name: GM_query
description: Reads green material data stored in GreenMaterial_* custom properties on Archicad elements (GM schema v5) - certified flag, slot names, certificate numbers, categories, validity - grouped by certificate with expired and undeterminable dates. Read-only. Use for 查詢綠建材, 有沒有綠建材, 綠建材標示, green material query.
---

# Green material query (Archicad)

Method: `domain/green-material-properties-archicad.md`. To find a certified product by keyword, read `domain/green-material-keyword-search.md`.

## Steps

1. `archicad-connect` → `port`.
2. `check_green_material_schema(port)`; if incomplete, say which properties are missing and stop or continue with what exists.
3. `get_green_material_info(port, element_guids or element_type)`.
4. Present certificates (number, name, category, validity, element count), then expired and undeterminable ones separately. Report `warnings`, `data_unknown` (the data could not be read; some may exist) and `unreadable_validity` apart from elements without data. Report `properties_unavailable` (elements the green material properties do not exist for, usually because of their classification) and each element's `not_available_fields` separately from `unreadable_fields`: not available is not a failed read. If a certificate has `conflicts`, list the values and ask which is right; never pick one.
5. Offer `highlight_elements_by_value` on `GreenMaterial_Certified` to colour certified vs not.

## Never

- Treat an undeterminable date as expired, or an expired licence as valid.
