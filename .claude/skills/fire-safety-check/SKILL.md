---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-element-highlight-by-value
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/element-highlight-by-value.md
    title: "Archwiz Bridge domain/element-highlight-by-value.md"
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "Archwiz Bridge domain/exterior-openings-review-archicad.md"
name: fire-safety-check
description: Highlights Archicad fire ratings, lists exterior openings; no boundary distance or verdict. Read-only. 觸發條件：防火時效、外牆開口、防火區劃 visual review、fire rating。
---

# Fire-safety review support (Archicad)

Methods: `domain/element-highlight-by-value.md`, `domain/exterior-openings-review-archicad.md`, `domain/fire-rating-review-archicad.md`.

## Fire-rating visual review

1. `archicad-connect` → `port`.
2. `list_properties(port, search="防火")` (also try "fire") to find the fire-rating property; confirm with the user.
3. `find_elements` for walls/slabs/doors on the story, then `highlight_elements_by_value(port, guids, property)`.
4. Report the legend (value → count, including empty and unreadable) and remind the user to `clear_highlight`.

## Exterior openings

`get_exterior_openings_by_zone(port, story)` lists exterior opening candidates per zone for a manual review. Those with `adjoins_outdoor_zone` open onto a balcony or terrace: say so; how to measure their distance stays with `domain/exterior-wall-opening-distance-archicad.md` and the architect. If `same_zone_both_sides.count` is not 0, read `domain/exterior-openings-review-archicad.md` section 兩側是同一個 Zone 的開口 before reporting them, then list those openings and ask the user to check them. Do not guess the reason or what it means for the code.

## Not supported

- Distance from exterior openings to the site boundary or neighbouring buildings (Articles 45 and 110): no site-boundary data in these tools. Say so; do not estimate. The manual method is `domain/exterior-wall-opening-distance-archicad.md`.
- Corridor width: method only, `domain/corridor-width-review-archicad.md`. Walking distance: use the `walking-egress-review` skill.

## Rules

- Empty fire-rating values are "unknown", not "no rating required".
- No compliance verdicts. Every number comes from this turn's tool output.
