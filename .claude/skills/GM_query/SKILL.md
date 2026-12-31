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

Method: `domain/green-material-properties-archicad.md`. Reply style: `domain/reply-style-archicad.md`. Product keyword search: `domain/green-material-keyword-search.md`.

1. `archicad-connect` → `port`; run `check_green_material_schema`. Name missing properties; stop or query available fields. With a known scope, read directly. For filing, ask once for any missing GUIDs or element type and the expected filing date. Use it as `as_of` in `get_green_material_info`, or report today's date if unknown.
2. Summarize scope and certificate counts (valid, expired, undeterminable). Report `warnings`, `data_unknown` (may contain data), `unreadable_validity`, and what was skipped or unchecked. Distinguish records without data, `properties_unavailable` with each element's `not_available_fields`, and failed reads (`unreadable_fields`). On 「看明細」 show certificate number, name, category, validity and element count.
3. In one follow-up, list all `conflicts` and ask which values are right; ask the user to check each unparsed date against its certificate. Use GM_inject for any write, with explicit approval for each unparsed row or group in its preview. Offer `highlight_elements_by_value` on `GreenMaterial_Certified` for recorded flags.

## Reference

Classification can make properties unavailable. An undeterminable date stays undetermined; an expired licence stays expired.
