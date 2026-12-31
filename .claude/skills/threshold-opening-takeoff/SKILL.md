---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-opening-count-by-zone
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/opening-count-by-zone.md
    title: "Archwiz Bridge domain/opening-count-by-zone.md"
name: threshold-opening-takeoff
description: Counts Archicad doors or windows by the zones on both sides, not areas or threshold lengths. Read-only. 觸發條件：門檻、門窗統計、房間門數、threshold takeoff、door count、opening statistics。
---

# Threshold / opening takeoff (Archicad)

Method: `domain/opening-count-by-zone.md`.

## Steps

1. `archicad-connect` → `port`.
2. Confirm with the user: opening types (default doors), story or whole project, zone exclusion keywords (e.g. 機房, 廁所, 管道間, UPS), library-part exclusion keywords (e.g. 鐵捲門), and grouping. If the project uses its own door number property, find it with `list_properties` and pass it as `group_by`.
3. `count_openings_by_zone(port, story, opening_types, exclude_zone_keywords, exclude_libpart_keywords, group_by)`.
4. Open the answer with one sentence stating the active rules, then the `groups` table (group, count, opening width sum).
5. If `warnings` mentions hidden layers, stop and ask the user to show the zone layers; do not present the counts. Report `excluded` (with reasons), `no_zone`, `one_sided`, `no_relation` and `unreadable` counts. If a group is `(empty)`, `(unreadable)` or a quoted label such as `"(empty)"`, read `domain/opening-count-by-zone.md` section 分組方式 before comparing or adding groups. Offer the `per_zone` table if useful; it counts an opening once per zone, so an opening between two zones is in both.
6. If `same_zone_both_sides.count` is not 0, read `domain/opening-count-by-zone.md` section 統計方法 point 10 before reporting them, then list those openings (ID, library part, zone) and ask the user to check each.

## Rules

- An opening touching an excluded zone on either side is excluded; do not override this.
- Give counts only by default, grouped by library part name. `opening_width_sum_m` is opening width in metres, not threshold length. When lengths are wanted, ask for the size source in each case before computing.
- Openings with no zone on either side are not counted and are not blockers; list them so the user can check zone coverage.
- Every number in the answer comes from this turn's tool output.
