---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-dxf-column-beam-import-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/dxf-column-beam-import-archicad.md
    title: "Archwiz Bridge domain/dxf-column-beam-import-archicad.md"
name: dwg-beam-import
description: Creates Archicad beams from a DXF layer, one beam type per batch. Writes after preview and confirmation. 觸發條件：結構樑翻模、dwg 建樑、cad 建樑、圖層建樑、beam from dwg。
---

# DXF beam import (Archicad)

Method: `domain/dxf-column-beam-import-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; pick the beam layer per batch; check the unit.
2. `read_dxf_beams(path, layer, min_length_m)`; show count and skipped shapes; double-line beams need centrelines first.
3. Agree alignment offset, reference level above the story and section (width, height) for this batch.
4. `archicad-connect` → `port`; `preview_create_beams(port, story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material)`. Pass a building material unless the user wants the profile of a favorite. If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. Show the preview and warn that duplicates added after the preview are not refused (read `domain/write-preview-archicad.md` section 重複套用不會被擋).
5. After confirmation: `apply_create_beams(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report created count and every `read_back_mismatch`; a mismatch is a failure; ask the user to check the model afterwards, offer `beam-slab-alignment` afterwards, and ask before the next batch. When `note` gives a number of times to press Undo, relay it (every 200 beams are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).
