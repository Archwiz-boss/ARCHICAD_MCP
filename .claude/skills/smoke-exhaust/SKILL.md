---
type: Skill
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T16:00:00+08:00" }
sources:
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "Archwiz Bridge domain/exterior-openings-review-archicad.md 高度帶"
name: smoke-exhaust
description: Gathers exterior opening area in a band below Archicad zone tops; pending data, no verdict. Read-only. 觸發條件：排煙、排煙窗、無窗居室、有效開口、smoke exhaust。
---

# Smoke exhaust review data (Archicad)

Method: `domain/exterior-openings-review-archicad.md`, section 高度帶.

## Steps

1. `archicad-connect` → `port`; agree stories, excluded zones, band depth (0.8 m) and the ratio to compare against. Two rule sets apply different room thresholds (`domain/exterior-openings-review-archicad.md` section 現行條文): do not drop rooms only because they are 50 ㎡ or less.
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, required_ratio, band_below_top_m)`.
3. Table per zone: area, band opening area, band ratio; list openings with `opening_bottom_m` / `opening_top_m` and `zone_top_m`. These are nominal whole openings. Then convert by hand to effective area with the owner's coefficients (not law): read `domain/exterior-openings-review-archicad.md` section 主人的決定, judge each opening's operation type from `libpart`, multiply its `band_area_m2` by the coefficient, and show both figures. Ask the user about doors, folding or mixed windows and names that do not tell the type; never give them a coefficient, and while any is open report the zone's effective sum as a known part only.
4. Flag a zone as "no effective opening found (pending)" only when `band_area_m2` is the number 0. When it is null the band area is unknown: say so, give `band_area_known_m2` as a partial figure with `band_openings_unknown` openings missing, and never write 0.
5. State the assumptions in the report: zone top (the elevation Archicad shows, floor thickness included) stands in for the ceiling, which is an assumption (owner's decision, not law); if the zone top is higher than the real ceiling the 80 cm band sits too high and the result may be wrong. The tool's areas are nominal, not openable; say which figures were converted by hand.
6. If `other_story_openings` has a `count` other than 0 (null included), a `not_checked`, or a non-zero `height_unknown` or `wall_story_unknown`, read `domain/exterior-openings-review-archicad.md` section 別層開口 before reporting; ask the user which listed openings belong here.
7. If `same_zone_both_sides.count` is not 0, read `domain/exterior-openings-review-archicad.md` section 兩側是同一個 Zone 的開口 and section 算不出高度帶面積的開口 before reporting them (what counts in `opening_area_m2` and `band_area_m2`), then list those openings and ask the user to check them. Do not guess the reason or what it means for the code.

## Rules

- No compliance verdicts; status stays pending until a professional verifies.
- Relay the tool's top-level `warnings`; if they say that zones could not be read, say that the result leaves those zones out.
- Report zones whose band area could not be computed (warnings) separately from zero. `zone_top_m` is null when Archicad did not give the zone top; do not work it out from the zone height.
- Every number comes from this turn's tool output.
