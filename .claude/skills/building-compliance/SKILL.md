---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "Archwiz Bridge domain/exterior-openings-review-archicad.md"
  - id: domain-terminology
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/archicad-terminology-map.md
    title: "Archwiz Bridge domain/archicad-terminology-map.md 第 4 節 Zone 面積邊界"
name: building-compliance
description: Gathers design-review data for Taiwanese building regulations in Archicad - room daylight opening ratios per zone, preliminary floor-area sums by story, and a pointer to parking checks - always as pending data, never a compliance verdict. Read-only. Use for 採光, daylight, 容積, FAR, 樓地板面積, 法規檢討.
---

# Building compliance review data (Archicad)

Methods: `domain/exterior-openings-review-archicad.md`; zone area limits in `domain/archicad-terminology-map.md` section 4; floor area in `domain/floor-area-review-archicad.md`; stairs in `domain/stair-review-archicad.md`. Look up article numbers in `domain/building-code-lookup-tw.md`; never quote code values from memory.

## Daylight (採光)

1. `archicad-connect` → `port`; agree stories, habitable-room exclusions (e.g. 浴廁, 儲藏, 管道間, 陽台) and the ratio the user wants to review against (upstream used 1/8 for dwelling rooms; ask the user to confirm the current code).
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, required_ratio)`.
3. Table per zone: area, exterior openings, opening area, ratio, `below_required`. Mark `uncertain` openings.
4. Say clearly: nominal opening area, not glazing; status pending; a professional must verify.
5. If `same_zone_both_sides.count` is not 0, list those openings (GUID, ID, width, height, area, zone) and ask the user to check them. The list shows at most 300 (`count` has them all) and does not say what was counted: `skipped_as_interior` only tells whether the exterior filter left the opening out. An opening that stayed counts once in `opening_area_m2`, only when its width and height are known. Do not guess the reason or what it means for the code.
6. Relay the tool's top-level `warnings` and each zone's `warnings`. If `other_story_openings.count` is a number other than 0, those openings are not counted: list them with their `reason` and ask the user which belong here. `reaches_zone_height` compares heights only, not the plan position. If `height_unknown` is not 0, say that so many openings of other stories could not be judged. If `wall_story_unknown` is not 0, say that so many doors and windows of this story have no zone and their wall could not be read, so it is unknown whether they are missing from the result. If `count` is null or `not_checked` is there, say that openings of other stories were not checked and give the reason; never write 0 or none.

## Preliminary floor area (容積、樓地板面積)

1. `get_zone_takeoff(port, story)` per story; sum `polygon_area_m2` (or the agreed area property). If `overlapping_zones` is not empty, name the pairs and settle them with the user before summing.
2. Present only as a preliminary massing check. Never as permit area, FAR result or compliance.

## Parking

Use the `parking-check` skill.

## Rules

- Never write "符合法規" or "compliant"; write "低於／不低於指定檢討值（待核驗）".
- Every number comes from this turn's tool output.
