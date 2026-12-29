---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "Archwiz Bridge domain/exterior-openings-review-archicad.md 高度帶"
name: smoke-exhaust
description: Gathers smoke-exhaust review data in Archicad - exterior opening area inside a band below each zone's top (upstream used 80 cm below the ceiling) and its ratio to the zone area - as pending design-review data. Read-only. Use for 排煙, 排煙窗, 無窗居室, 有效開口, smoke exhaust.
---

# Smoke exhaust review data (Archicad)

Method: `domain/exterior-openings-review-archicad.md`, section 高度帶.

## Steps

1. `archicad-connect` → `port`; agree stories, excluded zones, band depth (default suggestion 0.8 m, confirm with the user) and the ratio to compare against.
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, required_ratio, band_below_top_m)`.
3. Table per zone: area, band opening area, band ratio; list openings with `opening_bottom_m` / `opening_top_m` and `zone_top_m`.
4. Flag a zone as "no effective opening found (pending)" only when `band_area_m2` is the number 0. When it is null the band area is unknown: say so, give `band_area_known_m2` as a partial figure with `band_openings_unknown` openings missing, and never write 0.
5. State the assumptions: zone top (the elevation Archicad shows, floor thickness included) stands in for the ceiling; nominal, not openable, area.
6. If `other_story_openings.count` is a number other than 0, those openings are not counted: list them with their `reason` and ask the user which belong here. `reaches_zone_height` compares heights only, not the plan position. If `height_unknown` is not 0, say that so many openings of other stories could not be judged. If `wall_story_unknown` is not 0, say that so many doors and windows of this story have no zone and their wall could not be read, so it is unknown whether they are missing from the result. If `count` is null or `not_checked` is there, say that openings of other stories were not checked and give the reason; never write 0 or none.
7. If `same_zone_both_sides.count` is not 0, list those openings (GUID, ID, width, height, area, zone) and ask the user to check them. The list shows at most 300 (`count` has them all) and does not say what was counted: `skipped_as_interior` only tells whether the exterior filter left the opening out. An opening that stayed counts once in `opening_area_m2`, only when its width and height are known, and in `band_area_m2` only with the part inside the band (0 when it is outside; null when it could not be computed, and then the zone's `band_area_m2` is null too). Do not guess the reason or what it means for the code.

## Rules

- No compliance verdicts; status stays pending until a professional verifies.
- Relay the tool's top-level `warnings`; if they say that zones could not be read, say that the result leaves those zones out.
- Report zones whose band area could not be computed (warnings) separately from zero. `zone_top_m` is null when Archicad did not give the zone top; do not work it out from the zone height.
- Every number comes from this turn's tool output.
