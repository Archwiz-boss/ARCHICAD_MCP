---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-dxf-column-beam-import-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/dxf-column-beam-import-archicad.md
    title: "Archwiz Bridge domain/dxf-column-beam-import-archicad.md"
name: dwg-beam-import
description: Creates Archicad beams from DXF single or double lines, sized by mark. Writes after preview and confirmation. 觸發條件：結構樑翻模、dwg 建樑、cad 建樑、圖層建樑、beam from dwg。
---

# DXF beam import (Archicad)

Method: `domain/dxf-column-beam-import-archicad.md`. Replies and questions: `domain/reply-style-archicad.md`.

## Steps

1. `read_dxf_layers(path)`; propose the beam layer per batch, the unit, and the layers with the beam marks.
2. `read_dxf_beams(path, layer, min_length_m)`. Relay every `warning` first. Probably two-line beams: reread with `double_line=true`; beams not returned: reread with the named `skip_beams` until all are read. Report count, `directions`, `widths`, each `not_built` reason with its count (places on 「看明細」) and any `one_sided_breaks`. Lines that could pair with several: ask for the widest beam and reread with that `max_width_m`. Nothing in `not_built` is a beam until the user says so (domain section 雙線梁的判定).
3. Section: propose sizing by mark. Read with `text_layer_x` and `text_layer_y` (the same name twice when both directions share a layer), get from the user the size table of the marks found (mark, width, depth in metres) and reread with it as `size_table`. Without marks, ask one section per batch. Never guess a depth. List for the user, beam by beam, those with no mark, two marks, a mark that may belong to another beam, a mark outside the table, or a drawn width that differs from the table: they are not created until the user decides (domain section 梁號對尺寸表). Ask about `unsure_marks` with a list: each mark, its place and the beams it can mean (`beam`, ends, width). For `position: "unknown"` marks (text format hides their position) say once that their beams are only the nearest, not a complete list, and ask the user to name the beam from the drawing. Never pick one yourself. Also tell the user `unused_marks`.
4. `archicad-connect` → `port`. Propose alignment offset (the columns' verified one for the same drawing), reference level above the story and building material. Ask what is missing, including the open questions of steps 1–3, in one message.
5. `preview_create_beams(port, story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material)`: pass the beams as read (with their own `width`, `height`, `id`); `width_m`, `height_m` only for beams without them; a building material unless the user wants a favorite's profile. Relay a preview `warning` first (beams not built at reading and the section they would now get). Then a brief preview: story, new beams (nothing overwritten), centrelines, count and size of each mark in `marks` (or of each size), `to_create` and `not_created`, what is not created and why. A `note` that begins with WARNING comes first of all. List every row of `duplicates` (a beam is already there: both ends within 50 mm, or the same place in plan at another level with `crosses_in_height`, the two sharing some height): the beam, the existing GUID, ID, distance and `level_difference_m`, and `duplicates_not_shown`. They are not created unless the user names rows; then preview again with their `approval_id` in `approved_duplicates`, never on your own (`domain/write-preview-archicad.md` section 同位置的重複元件). Tell the user each of `overlaps` too; they are created: same line with another length, `same_place_in_plan` at another level with `level_difference_m` (an upper and a lower beam that share no height), or `curved_or_slanted` (only the two ends of that beam were compared). Apply refuses if a beam was added at a planned place after the preview. If `plan_omitted` is above 0 (only `plan_listed` rows shown), say `plan_total`, `plan_omitted` and the count of each size in `sizes` before asking for confirmation. One approval may cover this and an unapplied column preview (`domain/reply-style-archicad.md` section 兩份預覽一次同意).
6. After confirmation: `apply_create_beams(port, plan_token)`. Token, refusal, interruption and unverified results: `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Report created count and every `read_back_mismatch`; a mismatch is a failure. Ask the user to check the model, offer `beam-slab-alignment`, and ask before a batch the user has not seen previewed. Relay `note` with its warnings: each 200 beams are one Undo step (`domain/write-preview-archicad.md` section 分批寫入與復原).
