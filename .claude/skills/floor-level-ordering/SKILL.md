---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-floor-level-ordering
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/floor-level-ordering.md
    title: "Archwiz Bridge domain/floor-level-ordering.md"
name: floor-level-ordering
description: Reads Archicad stories, parses their names (building prefix, basement, above-ground, mezzanine, roof) and returns the report order, flagging unresolved names and stories whose name order disagrees with Archicad's story order. Use when output must be ordered by floor, when a story name must be resolved (B1F vs B-1F), or before any per-floor report. 樓層排序, 樓層正規化, B1F, B-1F, RF, 夾層, story order.
---

# Floor level ordering (Archicad)

Method: `domain/floor-level-ordering.md`.

## Steps

1. `get_stories(port)`.
2. Use `report_order` for any per-floor table. Never sort floor names as strings.
3. If `unresolved` is non-empty, list those names and ask the user how to map them; do not guess.
4. If `name_order_matches_story_index` is false, tell the user which names look out of order; do not rename stories.
5. When `archicad_skips_zero` is true, the user sees `shown_number` in Archicad, not `index`. Give the story name with any number, and pass `index` to other tools. When it is `null`, Archicad did not say; use story names only, never a number.
6. `level_m` and `height_m` are in metres (tested on Archicad 28 with the working unit set to millimetres, centimetres and metres; imperial units are untested). Archicad's Story Settings shows the project's working units, so convert before comparing with what the user reads on screen (4.2 is 4200 in millimetres).
7. When the user names a floor, pass that text to tools as-is; they resolve aliases and refuse ambiguous ones (e.g. `1F` in a multi-building project). Relay the ambiguity and ask.
