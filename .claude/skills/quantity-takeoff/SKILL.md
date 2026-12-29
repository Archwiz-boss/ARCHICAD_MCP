---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-zone-takeoff-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-takeoff-archicad.md
    title: "Archwiz Bridge domain/zone-takeoff-archicad.md"
name: quantity-takeoff
description: Builds auditable zone-based quantities for one Archicad story - baseboard length, wall-finish area, room table area/perimeter, volume - from zone polygons, zone heights, bounding walls and boundary openings, each with its formula and source. Read-only. Use for 數量計算, 踢腳, 內牆粉刷, 空間表, room perimeter, finish takeoff.
---

# Zone-based quantity takeoff (Archicad)

Method: `domain/zone-takeoff-archicad.md`.

## Steps

1. `archicad-connect` → `port`; `get_stories` to resolve stories and report order.
2. Confirm with the user: which stories, which zones to exclude (keywords), and which area definition matters. If an Archicad area property is wanted, find it with `list_properties` and pass it as `area_property`.
3. `get_zone_takeoff(port, story, exclude_zone_keywords, area_property)` per story.
4. Present a per-zone table with number, name, area, perimeter, height and the requested quantity, then totals. Keep full precision in calculations; round only for display.
5. State the height source ("zone height, not measured ceiling height") and the area definition used.
6. Relay the top-level `warnings` first; if they mention hidden layers, ask the user to show them and rerun. If they mention overlapping zones, list each pair in `overlapping_zones` (names, heights, areas, shared area), ask which one is surplus, and do not present the totals as final until that is settled. If they say the area property could not be read, name those zones; an error there is not zero or empty. Empty baseboard or wall-finish values are unknown, not zero. Report `excluded`, each zone's `warnings`, `openings_not_on_boundary` counts and `unreadable`.
7. If `same_zone_both_sides.count` is not 0, list those openings (GUID, ID, width, height, area, zone) and ask the user to check them. The list shows at most 300 (`count` has them all) and does not say what was deducted: `on_boundary` only tells whether the owner wall bounds the zone. Off the boundary nothing is deducted. On it, a door's width comes off `baseboard_m` and a known area off `wall_finish_m2`, once each; without that size, or when the quantity is null, nothing is. Read the zone's `warnings` before saying an opening was deducted. Do not guess why Archicad gives the same zone twice.

## Rules

- Never deduct an opening that is not in `openings_on_boundary`.
- If `other_story_openings.count` is a number other than 0, those doors and windows were not deducted because of their story or their wall's story: list them with their `reason` and ask the user before using the quantities. If `height_unknown` is not 0, say that so many openings of other stories could not be judged. If `wall_story_unknown` is not 0, say that so many doors and windows of this story have no zone and their wall could not be read, so it is unknown whether they are missing from the result. If `count` is null or `not_checked` is there, say that openings of other stories were not checked and give the reason; never write 0 or none.
- If `area_property` differs from `polygon_area_m2`, show both and ask which to use before summing.
- Zone areas are not permit areas; do not present them as regulatory floor area.
- Writing into the user's Excel workbook is out of scope for these tools; give tables the user can paste, or plan a separate workbook step.
- Every number comes from this turn's tool output.
