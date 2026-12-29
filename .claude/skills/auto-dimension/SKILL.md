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
4. Ask for explicit confirmation of the full batch; repeating adds a second dimension per wall. Duplicates added after the preview are not refused; warn the user before applying and ask them to check the model afterwards (read `domain/write-preview-archicad.md` section 重複套用不會被擋).
5. After confirmation only: `apply_wall_thickness_dimensions(port, plan_token)` with the token of the full-batch preview. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
6. Report `status`, `created`, `write_failed`, `read_back_mismatch` and `verification`. `success` is true only for `checked`:
   - `checked`: every value read back matches the preview.
   - `mismatch`: list `value_mismatch` (wall, expected, read back). The dimensions are already in the model; Archicad's undo takes them back. Do not apply again before the user decided.
   - `unverified` with `value_not_checked`: say "created, not checked", not that it failed. The dimensions are in the model. List the walls with the values read back and the reasons, ask the user to check them by hand in Archicad, and mention that undo takes them back. Do not delete them.
   - A `mismatch` can come with `value_not_checked` too: report both lists. `write_failed` lists walls without a dimension.
   When a list was cut, give its `_total` and `_omitted`.
   When `note` gives a number of times to press Undo, relay it (every 50 walls are one undo step, so one Undo leaves the earlier dimensions in the model). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Offer room clear-width or grid chain dimensions; they are not implemented.
- Apply without a preview the user saw.
- Say that all values were checked unless `verification` is `checked`.

## Composite walls show the core thickness

Live-tested on Archicad 28 with Tapir 3.2.0: on composite walls the dimension measures the core, not the total thickness, for all six reference line positions; on basic walls it equals the wall thickness. The expected values in the preview and the comparison after the write were live-tested too; a value that differs and failed reads have offline tests only. Walls with several core skins or none, complex profiles and slanted walls stay unknown in the preview; what a few of them showed is in the domain file. Whether a core dimension suits the drawing is the user's decision.
