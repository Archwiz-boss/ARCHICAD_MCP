---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-facade-panels-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/facade-panels-archicad.md
    title: "Archwiz Bridge domain/facade-panels-archicad.md"
name: facade-generation
description: Creates a grid of box panels (Morphs) on one side of a straight Archicad wall - panel size, gap, offset and a repeating depth sequence for relief - with a computed preview, confirmation and existence check. Photo analysis stays in the conversation; only flat box panels are built. Use for 立面, 立面板, 格柵, facade panels.
---

# Facade panels (Archicad)

Method: `domain/facade-panels-archicad.md`.

## Steps

1. `archicad-connect` → `port`; get the wall GUID. These tools need Tapir 3.2.0 or later and refuse older or unreadable versions (a pre-release such as 3.2.0-beta counts as unreadable): according to the release notes and source code of Tapir, earlier versions turn a new Morph the opposite way, so panels land in the wrong place on walls in some directions (3.2.0 is tested live, 3.0.0 and 3.1.0 are not). If refused, relay the reason and the connected version, and ask the user to update Tapir.
2. If the user brings a photo, agree panel width, height, gap and depth rhythm from it; state the result as numbers.
3. `preview_facade_panels(port, wall_guid, panel_width_m, panel_height_m, gap_m, depths_m, side, face_offset_m, bottom_m, top_m, favorite_name, layer_index)`; `favorite_name` and `layer_index` if any.
4. Show grid size, favorite, layer index, panel count, first panels and which side they face; confirm the side with the user. Relay `warning` if set.
5. After confirmation: `apply_facade_panels(...)` with the same arguments plus `plan_token`.
6. Report created count and failures.

## Never

- Promise curved, chamfered or tilted panels; they are not implemented.

## Single-use preview (live-tested on Archicad 28; the report of an interrupted write has offline tests only)

Preview in a saved project with a readable location and get confirmation. The plan token is bound to the server process, port, project, plan and every setting that affects the result, and is consumed before dispatch. Give all settings at preview; a different setting at apply is refused before writing. If a write times out, fails partway or cannot be verified, relay what the error says: confirmed count and identifiers, the batch whose result is unknown, and what was not sent. Never call the unknown batch written or failed. Inspect the model first, then preview again and get a new confirmation.

## Known limit: duplicates are not refused

If someone added panels on the same wall after the preview, apply still writes what was previewed, so the model ends up with duplicate or overlapping elements. Applying two previews of the same wall does the same. Tell the user before applying, ask them to check the model afterwards, and mention that Archicad's undo takes the write back. When `note` gives a number of times to press Undo, relay it: every 100 panels are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.
