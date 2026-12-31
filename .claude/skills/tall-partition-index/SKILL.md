---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-tall-partition-index-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/tall-partition-index-archicad.md
    title: "Archwiz Bridge domain/tall-partition-index-archicad.md"
name: tall-partition-index
description: Indexes Archicad walls at or above a height (default 6 m) and their zones; not a takeoff. Read-only. 觸發條件：高牆、高隔間、6m 以上牆、tall partition。
---

# Tall partition index (Archicad)

Method: `domain/tall-partition-index-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Confirm the threshold, the wall filter (e.g. Element IDs starting TYPE, or a property) and zone exclusions (管道間, 樓梯間, 電梯間).
3. `find_tall_walls(port, story, min_height_m, wall_keywords, wall_property, exclude_zone_keywords)`.
4. Present walls (ID, height, length, zones) and the list of zones affected. Say which zones were taken out (`removed_zones`), and list `walls_only_excluded_zones` apart; excluded rooms never remove a wall. If `property_unreadable` is not empty, say the keywords could not be checked on those walls.
5. Offer to mark them with `highlight_elements_by_value` (temporary, model unchanged).
