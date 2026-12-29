---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-dxf-column-beam-import-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/dxf-column-beam-import-archicad.md
    title: "Archwiz Bridge domain/dxf-column-beam-import-archicad.md"
name: dwg-beam-import
description: Reads beam axes from a local DXF layer, checks units and alignment, then creates native Archicad beams on a story at a reference level with a default section, with a preview, confirmation and existence check, one beam type per batch (girders, secondary, ground beams). Use for 結構樑翻模, dwg 建樑, cad 建樑, 圖層建樑, beam from dwg.
---

# DXF beam import (Archicad)

Method: `domain/dxf-column-beam-import-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; pick the beam layer per batch; check the unit.
2. `read_dxf_beams(path, layer, min_length_m)`; show count and skipped shapes; double-line beams need centrelines first.
3. Agree alignment offset, reference level above the story and section (width, height) for this batch.
4. `archicad-connect` → `port`; `preview_create_beams(port, story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material)`. Pass a building material unless the user wants the profile of a favorite.
5. After confirmation: `apply_create_beams(...)` with the same arguments plus `plan_token`.
6. Report created count and every `read_back_mismatch`; a mismatch is a failure; offer `beam-slab-alignment` afterwards; ask before the next batch.

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: duplicates are not refused

If someone added beams at the same position after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back. When `note` gives a number of times to press Undo, relay it: every 200 beams are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.
