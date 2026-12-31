---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-zone-takeoff-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-takeoff-archicad.md
    title: "Archwiz Bridge domain/zone-takeoff-archicad.md 室內施工架"
name: scaffold-takeoff
description: Computes indoor scaffolding quantities per story from Archicad zones. Read-only. 觸發條件：施工架、室內裝修施工架、scaffold takeoff。
---

# Indoor scaffold takeoff (Archicad)

Method: `domain/zone-takeoff-archicad.md`, section 室內施工架的分類.

## Steps

1. `archicad-connect` → `port`; `get_stories`. Drop stories named FN or TF before anything else.
2. Ask once for the clear height of each room (or one user-given scaffold height). Rooms without one use zone height, stated.
3. For each remaining story: `get_zone_takeoff(port, story, clear_heights_m=..., exclude_zone_keywords=["戶外平台","戶外平臺","露台","露臺","陽台","陽臺","管道間","水箱"])` plus any project-specific words.
4. Classify each zone: name contains 安全梯/無障礙梯/樓梯/電梯/貨梯/昇降機/升降機/客梯 → stair/lift (`extent_m.x_m × extent_m.y_m × finish_height_m`); otherwise general (`perimeter_m × finish_height_m`). A user-given scaffold height replaces `finish_height_m`. 梯廳 is general.
5. If `overlapping_zones` is not empty, list the pairs and ask which zone is surplus before giving totals (read `domain/zone-takeoff-archicad.md` section Zone 不可重疊). Present per-story tables and totals for the two classes, with the height basis stated.

## Rules

- Story exclusion wins over name classification.
- Exterior scaffolding uses a user-drawn outer perimeter × given height; do not derive it from zones.
- Mention zones with arc outlines (extent from vertices only) and zones missing height.
- Every number comes from this turn's tool output.
