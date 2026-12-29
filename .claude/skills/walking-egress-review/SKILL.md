---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-walking-distance-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/walking-distance-archicad.md
    title: "Archwiz Bridge domain/walking-distance-archicad.md"
name: walking-egress-review
description: Estimates walking distance from each Archicad zone to exits; pending data, no verdict. Read-only. 觸發條件：步行距離、避難步行距離、逃生距離、walking egress。
---

# Walking distance review (Archicad)

Method: `domain/walking-distance-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask for the limit (depends on the code and occupancy) and confirm stair zone names and any exit door keywords.
3. `check_walking_distance(port, story, cell_m, limit_m, stair_zone_keywords, exit_door_keywords, exclude_zone_keywords, passages)`.
4. Present zones by worst distance with the farthest point; list zones over the limit and zones with no path. For a large zone that no door touches, show its `floor_level_windows`, ask where people walk through and rerun with `passages` (`exit: true` if it leads outside). State that passages are assumptions the user made; shafts are expected to have no path.
5. Relay `warnings` (hidden layers) before any number. State the approximation (grid path, cell size, `grid_allowance_m` included) and the pending status.

## Never

- Present the distance as the code-measured value or as compliant.
