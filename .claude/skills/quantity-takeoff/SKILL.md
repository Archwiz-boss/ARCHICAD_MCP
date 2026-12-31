---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-zone-takeoff-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-takeoff-archicad.md
    title: "Archwiz Bridge domain/zone-takeoff-archicad.md"
name: quantity-takeoff
description: Computes Archicad zone-based baseboard, wall finish, room table and volume quantities. Read-only. 觸發條件：數量計算、踢腳、內牆粉刷、空間表、room perimeter、finish takeoff。
---

# Zone-based quantity takeoff (Archicad)

Method: `domain/zone-takeoff-archicad.md`. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `archicad-connect` → `port`; `get_stories` to resolve stories and report order.
2. Take stories, excluded zones (keywords) and area definition from the request or what the case settled; ask only what is missing, once. Defaults to state: nothing excluded, polygon area. For an Archicad area property, find it with `list_properties` and pass it as `area_property`.
3. For wall finish or scaffolding, ask once for the clear height of each room, all rooms in one question; "use zone height" is a valid answer. `get_zone_takeoff(port, story, exclude_zone_keywords, area_property, clear_heights_m)` per story, keyed by zone GUID or number.
4. Reply with the totals asked for (full precision in calculations, round for display) and the exceptions. The per-zone table and lists of the domain section 「輸出」 come on 「看明細」, or at once when a table is what the user asked for.
5. In one line: area definition and height source (`finish_height_source`; zone height is not a measured ceiling height; volume always uses it). If `zones_without_clear_height.count` is not 0, say how many and ask once for their clear heights.
6. Exceptions come first, brief or not: the top-level `warnings`; hidden layers (ask to show them and rerun); overlapping zones (list each pair in `overlapping_zones` with names, heights, areas, shared area, ask which is surplus; totals are not final until settled, read `domain/zone-takeoff-archicad.md` section Zone 不可重疊); zones whose area property could not be read (not zero or empty). Empty baseboard or wall-finish values are unknown, not zero. State `excluded`, zone `warnings`, `openings_not_on_boundary` counts and `unreadable`.
7. If `same_zone_both_sides.count` is not 0, read `domain/zone-takeoff-archicad.md` section 兩側是同一個 Zone 的門窗 before saying anything was deducted, then list those openings and ask the user to check them. Do not guess why Archicad gives the same zone twice.

## Rules

- Never deduct an opening that is not in `openings_on_boundary`.
- If `other_story_openings` has a `count` other than 0 (null included), a `not_checked`, or a non-zero `height_unknown` or `wall_story_unknown`, read `domain/zone-takeoff-archicad.md` section 別層門窗 before reporting; listed openings were not deducted, so ask the user before using the quantities.
- If `area_property` differs from `polygon_area_m2` and the case has not settled which to use, show both and ask before summing.
- Zone areas are not permit areas; do not present them as regulatory floor area.
- Writing into the user's Excel workbook is out of scope for these tools; give tables the user can paste, or plan a separate workbook step.
- Every number comes from this turn's tool output.
