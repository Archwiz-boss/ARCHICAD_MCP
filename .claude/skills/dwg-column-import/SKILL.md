---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-dxf-column-beam-import-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/dxf-column-beam-import-archicad.md
    title: "Archwiz Bridge domain/dxf-column-beam-import-archicad.md"
name: dwg-column-import
description: Creates Archicad columns from a DXF layer (save DWG as DXF). Writes after preview and confirmation. 觸發條件：dwg 建柱、cad 建柱、圖層建柱、柱號對應、column from dwg。
---

# DXF column import (Archicad)

Method: `domain/dxf-column-beam-import-archicad.md`. To compare a new drawing revision with an existing model, read `domain/structural-dxf-compare-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; pick the column layer and label layer with the user; check the unit.
2. `read_dxf_columns(path, layer, text_layer)`; show count, size summary, labels found, skipped shapes, and every row of `skipped_polylines` (reason, count, places). An outline that is not closed or has no right angles is no column; if the user says it is one, have it corrected in the CAD file and read it again.
3. `archicad-connect` → `port`. Alignment: compare one column (or a grid crossing from `get_grids(port)`) with the model and agree dx_m, dy_m.
4. Ask for the building material (`list_building_materials`). Column favorites failed on Archicad 28 (name not found), so prefer the material. `preview_create_columns(port, story, columns, height_m, dx_m, dy_m, favorite_name, building_material)`. If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. Show the preview and warn that duplicates added after the preview are not refused (read `domain/write-preview-archicad.md` section 重複套用不會被擋).
5. After confirmation: `apply_create_columns(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report created count and every `read_back_mismatch` (asked and actual size); a mismatch is a failure. Say that Archicad now shows the target story; ask the user to check the model afterwards and ask before the next batch (another story or column type). When `note` gives a number of times to press Undo, relay it (every 200 columns are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).
