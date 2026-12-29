---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-wall-thickness-dimension-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-thickness-dimension-archicad.md
    title: "Archwiz Bridge domain/wall-thickness-dimension-archicad.md"
name: auto-dimension
description: Adds only wall-thickness dimensions to straight Archicad walls. Writes after preview and confirmation. 觸發條件：自動標註、牆厚標註、批次標尺寸、auto dimension、wall thickness dimension。
---

# Auto dimension - wall thickness (Archicad)

Method: `domain/wall-thickness-dimension-archicad.md`. Only wall-thickness dimensions are supported in this version.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. `preview_wall_thickness_dimensions(port, story, wall_guids, position_ratio, favorite_name)` (`favorite_name` if the user named one); show walls, positions, the favorite, `skipped`, and per wall `thickness_m` (total) and `expected_value_m` (what the dimension should show). Before asking for confirmation, say which walls are composite with `expected_basis` `core_thickness` (their dimensions show the core thickness, not the total), and for how many the expected value is unknown, with the reasons in `expected_unknown_reason`. Those walls will end as created but not checked.
3. First run a trial on one wall: preview with `wall_guids=[one GUID]`, show it, and after the user confirms apply with its `plan_token`; ask the user to check the dimension's position and value in Archicad.
4. Ask for explicit confirmation of the full batch; repeating adds a second dimension per wall.
5. After confirmation only: `apply_wall_thickness_dimensions(port, plan_token)` with the token of the full-batch preview.
6. Report `status`, `created`, `write_failed`, `read_back_mismatch` and `verification`. `success` is true only for `checked`:
   - `checked`: every value read back matches the preview.
   - `mismatch`: list `value_mismatch` (wall, expected, read back). The dimensions are already in the model; Archicad's undo takes them back. Do not apply again before the user decided.
   - `unverified` with `value_not_checked`: say "created, not checked", not that it failed. The dimensions are in the model. List the walls with the values read back and the reasons, ask the user to check them by hand in Archicad, and mention that undo takes them back. Do not delete them.
   - A `mismatch` can come with `value_not_checked` too: report both lists. `write_failed` lists walls without a dimension.
   When a list was cut, give its `_total` and `_omitted`.
   When `note` gives a number of times to press Undo, relay it: every 50 walls are one undo step, so one Undo leaves the earlier dimensions in the model. Also relay any warning in `note` about refused batches or unknown results.

## Never

- Offer room clear-width or grid chain dimensions; they are not implemented.
- Apply without a preview the user saw.
- Say that all values were checked unless `verification` is `checked`.

## Single-use preview (live-tested on Archicad 28 before apply took the token alone; that change and the report of an interrupted write have offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview. Apply takes only `port` and `plan_token` and refuses any other argument; to change a setting, preview again and get a new confirmation. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Composite walls show the core thickness

Live-tested on Archicad 28 with Tapir 3.2.0: on composite walls the dimension measures the core, not the total thickness, for all six reference line positions; on basic walls it equals the wall thickness. The expected values in the preview and the comparison after the write were live-tested too; a value that differs and failed reads have offline tests only. Walls with several core skins or none, complex profiles and slanted walls stay unknown in the preview; what a few of them showed is in the domain file. Whether a core dimension suits the drawing is the user's decision.

## Known limit: duplicates are not refused

If someone added dimensions on the same walls after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back, in several steps for more than 50 walls.
