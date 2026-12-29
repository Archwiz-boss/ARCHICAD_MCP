---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-wall-thickness-dimension-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-thickness-dimension-archicad.md
    title: "Archwiz Bridge domain/wall-thickness-dimension-archicad.md"
name: auto-dimension
description: Adds associative wall-thickness dimensions in batch to the straight walls of one Archicad story (or chosen walls), one per wall at a ratio along its reference line, optionally from a Dimension favorite, with a computed preview, a one-wall trial, confirmation and read-back. Use for 自動標註, 牆厚標註, 批次標尺寸, auto dimension, wall thickness dimension.
---

# Auto dimension - wall thickness (Archicad)

Method: `domain/wall-thickness-dimension-archicad.md`. Only wall-thickness dimensions are supported in this version.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. `preview_wall_thickness_dimensions(port, story, wall_guids, position_ratio, favorite_name)` (`favorite_name` if the user named one); show walls, positions, the favorite and `skipped`.
3. First run a trial on one wall: preview and apply with `wall_guids=[one GUID]`, and ask the user to check the dimension's position and value in Archicad.
4. Ask for explicit confirmation of the full batch; repeating adds a second dimension per wall.
5. After confirmation only: `apply_wall_thickness_dimensions(...)` with the same arguments plus `plan_token`.
6. Report `created`, `write_failed` and `read_back_mismatch`. `success` does not cover the dimension values: ask the user to check them.

## Never

- Offer room clear-width or grid chain dimensions; they are not implemented.
- Apply without a preview the user saw.

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: composite walls show the core thickness

Live-tested on Archicad 28 with Tapir 3.2.0: on composite walls the dimension measures the core, not the total thickness, for all six reference line positions, and the tool still reports success. The preview's `thickness_m` is the total. Basic walls are right. Tell the user before applying.

## Known limit: duplicates are not refused

If someone added dimensions on the same walls after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back.
