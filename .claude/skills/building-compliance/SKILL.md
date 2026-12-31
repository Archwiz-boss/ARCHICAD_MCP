---
type: Skill
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T16:00:00+08:00" }
sources:
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "Archwiz Bridge domain/exterior-openings-review-archicad.md"
  - id: domain-terminology
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/archicad-terminology-map.md
    title: "Archwiz Bridge domain/archicad-terminology-map.md 第 4 節 Zone 面積邊界"
name: building-compliance
description: Gathers Archicad daylight and floor area data for Taiwan code; pending, no verdict. Read-only. 觸發條件：採光、容積、樓地板面積、法規檢討、daylight、FAR。
---

# Building compliance review data (Archicad)

Methods: `domain/exterior-openings-review-archicad.md`; zone area limits in `domain/archicad-terminology-map.md` section 4; floor area in `domain/floor-area-review-archicad.md`; stairs in `domain/stair-review-archicad.md`. Look up article numbers in `domain/building-code-lookup-tw.md`; never quote code values from memory. Read `domain/reply-style-archicad.md` for the reply style.

## Daylight (採光)

1. `archicad-connect` → `port`. Take stories, habitable-room exclusions and review ratio from the request or the case; if any is missing, propose them (e.g. exclude 浴廁, 儲藏, 管道間; balcony and terrace zones are already treated as outdoors) and ask once, together with the smoke exhaust items if both are wanted. Read `domain/exterior-openings-review-archicad.md` section 現行條文 first: Article 41 lists ratios only for certain uses (other uses have none there), area below 75 cm does not count, and openings must be within the effective daylight range. The tool applies none of these three.
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, required_ratio)`.
3. Reply with how many zones are `below_required` and which, plus `uncertain` openings and any skipped or unreadable counts; the per-zone table comes on 「看明細」.
4. Always say: nominal opening area, not glazing; the three limits in step 1 not applied; status pending; a professional must verify. The owner's decision (not law) is to use the zone area as the daylight denominator: state how the zones were drawn (to wall centre lines or wall faces); zones drawn only to wall faces make the denominator small and the ratio high, which is optimistic. For smoke exhaust (opening operation coefficients and the ceiling assumption) use the `smoke-exhaust` skill.
5. If `same_zone_both_sides.count` is not 0, read `domain/exterior-openings-review-archicad.md` section 兩側是同一個 Zone 的開口 before reporting them, then list those openings and ask the user to check them. Do not guess the reason or what it means for the code.
6. Doors and windows to a balcony or terrace count as exterior openings (`adjoins_outdoor_zone`; `may_adjoin_outdoor_zone` means probably but not related, ask the user); name the zones in `outdoor_zones`, and report `outdoor_only_openings` when its `count` is not 0 and list `unrelated_openings_on_zone_walls` when present (`domain/exterior-openings-review-archicad.md` section 陽台、露台). Which of them are behind a balcony deeper than 2 m is the user's designation (section 主人的決定 D): never guess the depth; rerun with `deep_balcony_openings` and report `daylight_ratio` next to `ratio`.
7. Relay the tool's top-level `warnings` and each zone's `warnings`. If `other_story_openings` has a `count` other than 0 (null included), a `not_checked`, or a non-zero `height_unknown` or `wall_story_unknown`, read `domain/exterior-openings-review-archicad.md` section 別層開口 before reporting; ask the user which listed openings belong here.

## Preliminary floor area (容積、樓地板面積)

1. `get_zone_takeoff(port, story)` per story; sum `polygon_area_m2` (or the agreed area property). If `overlapping_zones` is not empty, name the pairs and settle them with the user before summing (read `domain/zone-takeoff-archicad.md` section Zone 不可重疊).
2. Present only to spot early that FAR may be exceeded; not exceeding proves nothing. Do not judge building coverage ratio (建蔽率) from zone areas (`domain/archicad-terminology-map.md` section 4). Never as permit area, FAR result or compliance.

## Parking

Use the `parking-check` skill.

## Rules

- Never write "符合法規" or "compliant"; write "低於／不低於指定檢討值（待核驗）".
- Every number comes from this turn's tool output.
