---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-wall-thickness-dimension-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-thickness-dimension-archicad.md
    title: "Archwiz Bridge domain/wall-thickness-dimension-archicad.md"
  - id: domain-room-clear-dimension-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/room-clear-dimension-archicad.md
    title: "Archwiz Bridge domain/room-clear-dimension-archicad.md"
name: auto-dimension
description: Adds wall-thickness or room clear-size dimensions in Archicad. Writes after preview and confirmation. 觸發條件：自動標註、牆厚標註、房間淨寬、淨深標註、批次標尺寸、auto dimension、wall thickness dimension。
---

# Auto dimension (Archicad)

Methods: `domain/wall-thickness-dimension-archicad.md` for wall thickness, `domain/room-clear-dimension-archicad.md` for the clear width and depth of rooms. Reply style: `domain/reply-style-archicad.md`.

## Which one

1. `archicad-connect` → `port`; resolve the story.
2. Wall thickness: section Wall thickness, which previews with `preview_wall_thickness_dimensions`. Clear width or depth of rooms or corridors: section Room clear width and depth, which previews with `preview_room_clear_dimensions`. Ask only if the request fits both.

## Wall thickness

1. Ask what is missing (story, walls, position, favorite) once.
2. `preview_wall_thickness_dimensions(port, story, wall_guids, position_ratio, favorite_name)` (`favorite_name` if the user named one). Brief preview: story, number of walls, position, favorite, `skipped` by reason, the composite walls with `expected_basis` `core_thickness` by name (their dimensions show the core thickness, not the total), and how many have an unknown expected value, with the reasons in `expected_unknown_reason` (they will end as created but not checked). Per wall `thickness_m` and `expected_value_m` on 「看明細」.
3. Trial first: preview `wall_guids=[one GUID]`, apply after confirmation, ask the user to check position and value in Archicad.
4. Preview the full batch and ask for explicit confirmation. Repeating adds a second dimension per wall, the trial wall included: leave it out with `wall_guids` or say so. Say that duplicates added after the preview are not refused; ask for a model check afterwards (`domain/write-preview-archicad.md` section 重複套用不會被擋).
5. After confirmation only: `apply_wall_thickness_dimensions(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明. Use the full-batch token.
6. Report `status`, `created`, `write_failed`, `read_back_mismatch` and `verification`. `success` is true only for `checked`:
   - `checked`: every value read back matches the preview.
   - `mismatch`: list `value_mismatch` (wall, expected, read back). The dimensions are already in the model; Archicad's undo takes them back. Do not apply again before the user decided.
   - `unverified` with `value_not_checked`: say "created, not checked", not that it failed. The dimensions are in the model. List the walls with the values read back and the reasons, ask the user to check them by hand in Archicad, and mention that undo takes them back. Do not delete them.
   - A `mismatch` can come with `value_not_checked` too: report both lists. `write_failed` lists walls without a dimension.
   When a list was cut, give its `_total` and `_omitted`.
   Relay `note`: Undo presses (every 50 walls are one undo step, so one Undo takes back only the last batch, earlier dimensions stay) and warnings (`domain/write-preview-archicad.md` 分批寫入與復原).

## Room clear width and depth

Offline-tested only: say so before the first apply. No 3D view is needed.

1. Ask both in one question:
   - Which face: the finish face or the structural face. The user chooses every time; there is no default.
   - On which layers the thin plaster or tile walls are. It differs per project, so never guess or propose a layer name. Check the answer with `list_layers`.
   Already answered for the same project: reuse it and say so in one sentence.
2. `structure` needs `finish_layers`: pass `[]` only when the user says that there are no thin finish walls. For `finish` without a layer, go on without it and say that thin finish walls may not be recognised.
3. Trial first: `preview_room_clear_dimensions(port, story, face, finish_layers, zone_guids=[one GUID], favorite_name)`. Show the clear size in each direction, the two walls or columns, the `warnings`, the `exceptions` (walls to check as structure are named there) and the `skipped` directions with reasons, then ask for confirmation. After confirmation: `apply_room_clear_dimensions(port, plan_token)`; ask the user to look at it in Archicad.
4. Preview the whole story (without `zone_guids`; rooms already dimensioned are skipped). Brief preview: number of Zones and dimensions, all `exceptions`, and which Zones or directions are not dimensioned and why. Lists stop at 60 rows: give `_total` and `_omitted`, and say that apply writes all of them.
5. L-shaped rooms are skipped. Ask for points inside the room if the user wants them, and pass `measure_points={zone_guid: [{"x": ..., "y": ...}]}`.
6. After confirmation only: `apply_room_clear_dimensions(port, plan_token)`, with only those two arguments. If refused or interrupted, read `domain/write-preview-archicad.md`.
7. Report `status`, then:
   - `mismatch`: list `value_mismatch` and `not_sent`. The dimensions made so far are in the model. Do not apply again before the user decided.
   - Stopped after the first batch because nothing could be read back: ask the user to look in Archicad before anything else.
   - `unverified`: say "created, not checked" for `value_not_checked` and ask for a check by hand; `write_failed` lists what Archicad refused.
   Relay the Undo presses in `note`.

Which direction is the width and which the depth is for the user to say. Whether a width is enough for a code is not judged.

## Never

- Offer grid chain dimensions; they are not implemented.
- Choose the face or a finish layer for the user.
- Apply without a preview the user saw.
- Say that all values were checked unless `verification` is `checked`.

## Composite walls show the core thickness

Live-tested on Archicad 28 with Tapir 3.2.0: on composite walls the dimension measures the core, not the total thickness, for all six reference line positions; on basic walls it equals the wall thickness. The expected values in the preview and the comparison after the write were live-tested too; a value that differs and failed reads have offline tests only. Walls with several core skins or none, complex profiles and slanted walls stay unknown in the preview; what a few of them showed is in the domain file. Whether a core dimension suits the drawing is the user's decision.
