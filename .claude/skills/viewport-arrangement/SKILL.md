---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-drawing-placement-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/drawing-placement-archicad.md
    title: "Archwiz Bridge domain/drawing-placement-archicad.md"
name: viewport-arrangement
description: Places a list of Archicad views on one layout in a grid (row by row from the top-left, cell sizes in paper metres) with a computed preview, user confirmation, read-back and an overlap check from drawing content boxes. Use for 放到圖紙, 排列視埠, 視圖上圖, place views on layout, viewport arrangement.
---

# Viewport arrangement (Archicad)

Method: `domain/drawing-placement-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get exact labels with `get_layout_book` and `list_views` (skill `sheet-management`).
2. Agree the order of views, `columns`, cell size and origin (paper metres; 0.3 = 300 mm).
3. `preview_place_views(port, layout, views, columns, cell_width_m, cell_height_m, origin_x_m, origin_y_m, view_map, scale)`; `scale` only if the user asked for one.
4. Show the grid: each view with its cell and lower-left position, and the `scale` if set. Remind that a view already on the layout gets a second drawing.
5. Ask for explicit confirmation; the write is not atomic.
6. After confirmation only: `apply_place_views(...)` with the same arguments plus `plan_token`.
7. Report `created`, `write_failed`, `read_back_mismatch` and `overlaps`. When `note` gives a number of times to press Undo, relay it: every 50 drawings are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results. If overlaps exist, propose a larger cell and re-run on a fresh layout or after undo. If `window_in_front` is a layout, ask the user to bring the floor plan forward. Overlaps include drawings that were already on the layout. If `size_unreadable` lists drawings, say their overlaps could not be checked.

## Never

- Apply without a preview the user saw in this conversation.
- Claim the layout is tidy when overlaps were not checked.

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: duplicates are not refused

If someone added drawings to the layout after the preview, even the same view at the same position, apply still places what was previewed. `overlaps` compares with all drawings that were on the layout just before the write, but only reports after the write, does not say that two drawings show the same view, and cannot judge drawings in `size_unreadable`. Ask the user to check the layout afterwards, and mention that Archicad's undo takes the write back.
