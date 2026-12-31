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

Method: `domain/dxf-column-beam-import-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `read_dxf_layers(path)`; propose the beam layer per batch, the unit, and the layers with the beam marks.
2. `read_dxf_beams(path, layer, min_length_m)`. Relay every `warning` first. If it says the beams are probably drawn as two lines, read again with `double_line=true`; if it says beams are not returned, read again with the `skip_beams` it names until all are read. Report the count, `directions`, `widths` and every reason in `not_built` with its count (places on 「看明細」), and always say `one_sided_breaks` when there are any. Lines that could pair with more than one line: ask for the widest beam on the drawing and read again with that `max_width_m`. Nothing in `not_built` is a beam until the user says so (domain section 雙線梁的判定).
3. Section: propose sizing by mark. Read with `text_layer_x` and `text_layer_y` (the same name twice when both directions share a layer) and ask the user for the size table of the marks found (mark, width, depth in metres); pass it as `size_table`. Without marks, ask for one section per batch. Never guess a depth. Always tell the user, beam by beam, which have no mark, two marks, a mark that may belong to another beam, a mark outside the table, or a drawn width that differs from the table: these are not created until the user decides (domain section 梁號對尺寸表). For `unsure_marks` ask one short question with a list: each mark, its place and the beams it can mean (`beam`, ends, width). Marks with `position: "unknown"` have a text format that does not tell where they stand: say so once for all of them, say that their beams are only the nearest ones and not a complete list, and ask the user to look at the drawing and name the beam. Never pick one yourself.
4. `archicad-connect` → `port`. Propose alignment offset (the columns' verified one for the same drawing), reference level above the story and building material; ask what is missing, with the questions of steps 2 and 3, in one message.
5. `preview_create_beams(port, story, beams, level_m, width_m, height_m, dx_m, dy_m, favorite_name, building_material)`: pass the beams as read (with their own `width`, `height`, `id`); `width_m` and `height_m` only for beams without their own. Pass a building material unless the user wants the profile of a favorite. If the preview returns `warning`, tell the user that first: it names the beams that were not built when the drawing was read and the section they would get now. Then show a brief preview: story, number of new beams (nothing overwritten), centrelines, count and size of each mark in `marks` (or of each size), what is not created and why, and that duplicates added after the preview are not refused (read `domain/write-preview-archicad.md` section 重複套用不會被擋). If `plan_omitted` is above 0, the preview lists only the first `plan_listed` rows: before asking for confirmation, tell the user `plan_total`, `plan_omitted` and the count of each size in `sizes`. One approval may cover this and an unapplied column preview (`domain/reply-style-archicad.md` section 兩份預覽一次同意).
6. After confirmation: `apply_create_beams(port, plan_token)`. Apply takes only `port` and `plan_token`; a changed setting needs a new preview and confirmation. If apply is refused, interrupted or unverified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Report created count and every `read_back_mismatch`; a mismatch is a failure. Ask the user to check the model, offer `beam-slab-alignment`, and ask before a batch the user has not seen previewed. Relay `note`: the number of Undo presses (every 200 beams are one undo step, so one Undo takes back only the last batch) and any warning (`domain/write-preview-archicad.md` section 分批寫入與復原).
