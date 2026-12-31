---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-31T14:40:00+08:00" }
sources:
  - id: domain-drawing-placement-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/drawing-placement-archicad.md
    title: "Archwiz Bridge domain/drawing-placement-archicad.md"
name: viewport-arrangement
description: Places Archicad views on a layout in a grid. Writes after preview and confirmation. 觸發條件：放到圖紙、排列視埠、視圖上圖、place views on layout、viewport arrangement。
---

# Viewport arrangement (Archicad)

Method: `domain/drawing-placement-archicad.md`. Reply style: `domain/reply-style-archicad.md`. Write safety: `domain/write-preview-archicad.md`.

1. `archicad-connect` → `port`; resolve exact layout and view labels with `get_layout_book` and `list_views`. Propose view order, columns, cell size and origin; include spare rows for occupied layouts. Ask once for missing choices.
2. `preview_place_views(port, layout, views, columns, cell_width_m, cell_height_m, origin_x_m, origin_y_m, view_map, scale, rows, row_gap_m, column_gap_m)`. Set `scale` only if requested. When existing drawings cannot be read, report it; ask the user to open the layout in Archicad and return to the floor plan before previewing again.
3. Show layout, grid and count of new drawings, state that existing drawings are not overwritten, report scale if set, each `skipped_cells` entry with its blocker, `unplaced`, every warning, and unreadable or unchecked items. Include each affected cell and lower-left position when one cell affects other drawings; offer the full placement list on 「看明細」. Relay `teamwork_warning` when present. Bundle decisions on `unplaced` (more rows, another grid/layout or place only the rest) and `already_on_layout` (applying adds a second drawing of each listed view; ask whether to proceed). Make clear that drawing size and overlaps are checked after writing.
4. State the write can be partial. After explicit confirmation of the displayed preview, `apply_place_views(port, plan_token)` with its single-use token. Changed settings require a fresh preview and consent. Follow the write safety Domain for refusal, interruption or unverified results; check the model before retrying an unknown result.
5. Report `summary` (placed and unplaced), `write_failed`, `layout_not_reread` and every `needs_review` row with reasons; on failed `success`, identify `created` drawings. Ask the user to check sources in `source_not_reported` and the layout for overlaps. Report `size_unreadable` as overlaps not checked. For overlaps, suggest a larger cell on a fresh layout or after Undo. If `window_in_front` is a layout, ask the user to bring the floor plan forward. Relay Undo instructions and warnings from `note`.

## Reference

Paper dimensions are in metres (0.3 = 300 mm). Without `rows`, the grid has just enough cells for the selected views. Verify upstream gaps of 0.015 (rows) and 0.010 (columns); see 避開圖紙上原有的圖 in the method. A drawing larger than its cell can overlap even if preview finds a free cell; the tool reports it after writing. `success` excludes unplaced views. Each batch of up to 50 drawings has its own Undo step. Keep existing drawings clear and use only the chosen layout.
