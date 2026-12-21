---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-exterior-openings-review-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/exterior-openings-review-archicad.md
    title: "ARCHICAD_MCP domain/exterior-openings-review-archicad.md 高度帶"
name: smoke-exhaust
description: Gathers smoke-exhaust review data in Archicad - exterior opening area inside a band below each zone's top (upstream used 80 cm below the ceiling) and its ratio to the zone area - as pending design-review data. Read-only. Use for 排煙, 排煙窗, 無窗居室, 有效開口, smoke exhaust.
---

# Smoke exhaust review data (Archicad)

Method: `domain/exterior-openings-review-archicad.md`, section 高度帶.

## Steps

1. `archicad-connect` → `port`; agree stories, excluded zones, band depth (default suggestion 0.8 m, confirm with the user) and the ratio to compare against.
2. `get_exterior_openings_by_zone(port, story, exclude_zone_keywords, required_ratio, band_below_top_m)`.
3. Table per zone: area, band opening area, band ratio; list openings with `opening_bottom_m` / `opening_top_m` and `zone_top_m`.
4. Flag zones with zero band area as "no effective opening found (pending)".
5. State the assumptions: zone top stands in for the ceiling; sill reference unverified; nominal, not openable, area.

## Rules

- No compliance verdicts; status stays pending until a professional verifies.
- Report zones whose band area could not be computed (warnings) separately from zero.
- Every number comes from this turn's tool output.
