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

Method: `domain/dxf-column-beam-import-archicad.md` (new drawing revision against a model: `domain/structural-dxf-compare-archicad.md`). Replies and questions: `domain/reply-style-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; propose the column layer, label layer and unit.
2. `read_dxf_columns(path, layer, text_layer)`; report count, sizes, labels, skipped shapes and `skipped_polylines` by reason and count (places on 「看明細」). List `unusual_sizes` (a side below 100 mm or above 3000 mm). An outline not closed or without right angles is no column; if the user says it is, have it fixed in CAD and reread.
3. `archicad-connect` → `port`. Propose dx_m, dy_m from one column (or a grid crossing from `get_grids(port)`) and a building material (`list_building_materials`; column favorites failed on Archicad 28, name not found). Ask in one message: which `unusual_sizes` are columns, layers, unit, alignment, height, material, and the beam questions if beams come from the same drawing.
4. `preview_create_columns(port, story, columns, height_m, dx_m, dy_m, favorite_name, building_material)`. Relay a `note` that begins with WARNING first. Brief preview: story, new columns (nothing overwritten), `to_create` and `not_created`, count per size, skipped. List every row of `duplicates` (a column is already within 50 mm): the column, the existing GUID, ID and distance, and `duplicates_not_shown`. They are not created unless the user names rows; then preview again with their `approval_id` in `approved_duplicates`, never on your own (`domain/write-preview-archicad.md` section 同位置的重複元件). Apply refuses if a column was added at a planned place after the preview. If `plan_omitted` is above 0 (only `plan_listed` rows shown), say `plan_total`, `plan_omitted` and the count of each size in `sizes` before asking for confirmation.
5. After confirmation: `apply_create_columns(port, plan_token)`. Token, refusal, interruption and unverified results: `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report created count and every `read_back_mismatch` (asked and actual size); a mismatch is a failure. Say that Archicad now shows the target story and ask the user to check the model; ask before a batch the user has not seen previewed. Relay `note` with its warnings: each 200 columns are one Undo step (`domain/write-preview-archicad.md` section 分批寫入與復原).
