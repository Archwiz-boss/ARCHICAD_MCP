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

Method: `domain/exterior-openings-review-archicad.md`, section 高度帶. Read `domain/reply-style-archicad.md` for the reply style.

## Steps

1. `archicad-connect` → `port`. Take stories and excluded zones from the request or the case (ask only if missing, once); defaults to state, not ask: band 0.8 m, ratio 0.02, types judged from library part names. Two rule sets apply different room thresholds (`domain/exterior-openings-review-archicad.md` section 現行條文): do not drop rooms only because they are 50 ㎡ or less.
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, band_below_top_m=0.8, apply_operation_factors=true, required_effective_ratio=0.02)`. The factors are the owner's decision, not law (`domain/exterior-openings-review-archicad.md` section 主人的決定 A). If the case names a property or classification holding the operation type, pass `type_property` or `type_classification_system`, `type_value_map`; pass `operation_factors` only when the user gives other factors for this run.
3. Reply with zones flagged, partial or unknown and any skipped or unreadable counts, then the unknown openings that affect the effective area (`unknown_openings_affecting_effective_area_count`, nonzero or missing band area) and ask for their types. An unknown type with numeric zero band area contributes zero and keeps its type and factor null: give their count as outside the height band. Rerun with the types given in `opening_types` {GUID or Element ID: type}. While `effective_area_m2` is null, report `effective_area_known_part_m2` as a partial figure. The per-zone and per-opening tables (`operation_type`, `factor`, `factor_basis`, `matched`, `band_area_m2`, `effective_area_m2`, `opening_bottom_m`, `opening_top_m`, `zone_top_m`) come on 「看明細」. Ask the user to check judged types against the real sashes (section 人工核對).
4. Flag a zone as "no effective opening found (pending)" only when `band_area_m2` is the number 0. When it is null the band area is unknown: say so, give `band_area_known_m2` as a partial figure with `band_openings_unknown` openings missing, and never write 0.
5. Always state: status pending; the calculation assumes the zone top (the elevation Archicad shows, floor thickness included) is the ceiling, and a lower real ceiling moves the 80 cm band down so openings now outside may enter it; factors are a project decision; areas use nominal dimensions.
6. If `other_story_openings` has a `count` other than 0 (null included), a `not_checked`, or a non-zero `height_unknown` or `wall_story_unknown`, read `domain/exterior-openings-review-archicad.md` section 別層開口 before reporting; ask the user which listed openings belong here.
7. If `same_zone_both_sides.count` is not 0, read `domain/exterior-openings-review-archicad.md` section 兩側是同一個 Zone 的開口 and section 算不出高度帶面積的開口 before reporting them (what counts in `opening_area_m2` and `band_area_m2`), then list those openings and ask the user to check them. Do not guess the reason or what it means for the code.
8. Doors and windows to a balcony or terrace count as exterior openings (`adjoins_outdoor_zone`; `may_adjoin_outdoor_zone` means probably but not related, ask the user): name the zones in `outdoor_zones` and report `outdoor_only_openings` when its `count` is not 0 and list `unrelated_openings_on_zone_walls` when present (`domain/exterior-openings-review-archicad.md` section 陽台、露台). `deep_balcony_openings` does not change smoke exhaust areas.

## Rules

- No compliance verdicts; status stays pending until a professional verifies.
- Relay the tool's top-level `warnings`; if they say that zones could not be read, say that the result leaves those zones out.
- Report zones whose band area could not be computed (warnings) separately from zero. `zone_top_m` is null when Archicad did not give the zone top; do not work it out from the zone height.
- Every number comes from this turn's tool output.
