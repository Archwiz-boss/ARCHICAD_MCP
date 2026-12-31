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

Method: `domain/drawing-placement-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get exact labels with `get_layout_book` and `list_views` (skill `sheet-management`).
2. Agree the order of views, `columns`, cell size and origin (paper metres; 0.3 = 300 mm). When the layout already has drawings, also agree `rows`, so that there are spare cells: without it there are just enough cells for the views.
3. `preview_place_views(port, layout, views, columns, cell_width_m, cell_height_m, origin_x_m, origin_y_m, view_map, scale, rows, row_gap_m, column_gap_m)`; `scale` only if the user asked for one. The gaps to existing drawings default to 0.015 (rows) and 0.010 (columns), values recorded upstream that the user has to verify. If the preview is refused because existing drawings could not be read, ask the user to open the layout once in Archicad and return to the floor plan, then preview again; never treat the layout as empty.
4. Show the grid: each view with its cell and lower-left position, and the `scale` if set. Also show `skipped_cells` with the drawing that blocks each cell, `unplaced` views, and every entry of `warnings`. If `unplaced` is not empty, let the user choose more `rows`, another grid or another layout, or accept placing only the rest. If `already_on_layout` is not empty, ask whether a second drawing of that view is wanted. Method: the Domain section 避開圖紙上原有的圖.
5. Ask for explicit confirmation; the write is not atomic.
6. After confirmation only: `apply_place_views(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Start with `summary`: how many views were placed and how many were not. `success` does not count `unplaced` views, so never read it as "everything was placed". When it is false, say which drawings are already written (`created`) and list every row of `needs_review` with its reasons; also report `write_failed` and `layout_not_reread`. If `source_not_reported` lists views, ask the user to check that those drawings show the right view. When `note` gives a number of times to press Undo, relay it (every 50 drawings are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原). If overlaps exist, propose a larger cell and re-run on a fresh layout or after undo. If `window_in_front` is a layout, ask the user to bring the floor plan forward. A drawing larger than its cell can still overlap; this is reported only after the write, so ask the user to check the layout afterwards. If `size_unreadable` lists drawings, say their overlaps could not be checked.

## Never

- Apply without a preview the user saw in this conversation.
- Stack views on existing drawings or create a new layout when cells run out.
- Claim the layout is tidy when overlaps were not checked.
