---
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
5. When the user names a floor, pass that text to tools as-is; they resolve aliases and refuse ambiguous ones (e.g. `1F` in a multi-building project). Relay the ambiguity and ask.
