---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-partition-takeoff-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/partition-takeoff-archicad.md
    title: "Archwiz Bridge domain/partition-takeoff-archicad.md"
name: partition-takeoff
description: Computes Archicad partition wall length and area, deducting hosted openings. Read-only. 觸發條件：輕隔間、隔間牆面積、partition wall takeoff。
---

# Partition wall takeoff (Archicad)

Method: `domain/partition-takeoff-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. Ask how partitions are identified in this project. Use `list_properties` (e.g. search "複合", "composite", "分類") and `get_element_table` on a few walls to show candidate values, then agree the property and include/exclude keywords.
3. `get_wall_takeoff(port, story, filter_property, include_keywords, exclude_keywords, group_property)`.
4. Present `groups` (walls, length, gross, openings, net), then per-wall rows if asked.
5. Report `skipped` (hotlinked, not matching), walls with `warnings`, and `unreadable`. Relay the top-level `warnings`: walls whose property could not be read are not walls without a value. If a group is `(empty)`, `(unreadable)` or a quoted label such as `"(empty)"`, read `domain/partition-takeoff-archicad.md` section 怎麼認出輕隔間牆 before using the totals.
6. Explain that length is the reference line, not a face length. Areas are the whole wall. Say how many walls are in `walls_above_zone_top.walls` and `.unjudged` (rows with `above_m` on 「看明細」); unjudged is not "not above", and a null list means not checked.

## Rules

- Openings are deducted only from their owner wall, whatever their home story (`home_story` marks another one); never by proximity. If `unreadable.openings` is not 0, say net areas may be too large.
- Do not invent the identification rule; if the user is unsure, show the distinct values first.
- Every number comes from this turn's tool output.
