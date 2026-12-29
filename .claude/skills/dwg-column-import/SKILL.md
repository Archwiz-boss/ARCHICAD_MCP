---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-dxf-column-beam-import-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/dxf-column-beam-import-archicad.md
    title: "Archwiz Bridge domain/dxf-column-beam-import-archicad.md"
name: dwg-column-import
description: Reads columns from a local DXF layer (rectangles and circles with sizes, rotation and nearby labels), checks units and alignment, then creates native Archicad columns on a story with a preview, confirmation and existence check, batch by batch. DWG must be saved as DXF. Use for dwg 建柱, cad 建柱, 圖層建柱, 柱號對應, column from dwg.
---

# DXF column import (Archicad)

Method: `domain/dxf-column-beam-import-archicad.md`. To compare a new drawing revision with an existing model, read `domain/structural-dxf-compare-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; pick the column layer and label layer with the user; check the unit.
2. `read_dxf_columns(path, layer, text_layer)`; show count, size summary, labels found, skipped shapes.
3. Alignment: compare one column (or a grid crossing from `get_grids`) with the model and agree dx_m, dy_m.
4. `archicad-connect` → `port`; ask for the building material (`list_building_materials`). Column favorites failed on Archicad 28 (name not found), so prefer the material. `preview_create_columns(port, story, columns, height_m, dx_m, dy_m, favorite_name, building_material)`.
5. After confirmation: `apply_create_columns(...)` with the same arguments plus `plan_token`.
6. Report created count and every `read_back_mismatch` (asked and actual size); a mismatch is a failure. Say that Archicad now shows the target story; ask before the next batch (another story or column type).

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: duplicates are not refused

If someone added columns at the same position after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back. When `note` gives a number of times to press Undo, relay it: every 200 columns are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.
