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

Method: `domain/dxf-column-beam-import-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `read_dxf_layers(path)`; propose the beam layer per batch and the unit.
2. `read_dxf_beams(path, layer, min_length_m)`; report count and skipped shapes by reason; double-line beams need centrelines first.
3. `archicad-connect` → `port`. Propose alignment offset (the columns' verified one for the same drawing), reference level above the story, section (width, height) and building material; ask what is missing in one message.
4. `preview_create_beams(port, story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material)`; pass a building material unless the user wants the profile of a favorite. Show a brief preview: story, number of new beams (nothing overwritten), centrelines and section, skipped, and that duplicates added after the preview are not refused (read `domain/write-preview-archicad.md` section 重複套用不會被擋). If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. One approval may cover this and an unapplied column preview (`domain/reply-style-archicad.md` section 兩份預覽一次同意).
5. After confirmation: `apply_create_beams(port, plan_token)`. Apply takes only `port` and `plan_token`; a changed setting needs a new preview and confirmation. If apply is refused, interrupted or unverified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report created count and every `read_back_mismatch`; a mismatch is a failure. Ask the user to check the model, offer `beam-slab-alignment`, and ask before a batch the user has not seen previewed. Relay `note`: the number of Undo presses (every 200 beams are one undo step, so one Undo takes back only the last batch) and any warning (`domain/write-preview-archicad.md` section 分批寫入與復原).
