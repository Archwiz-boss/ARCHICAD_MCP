---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-wall-interior-exterior-candidates
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/wall-interior-exterior-candidates.md
    title: "Archwiz Bridge domain/wall-interior-exterior-candidates.md"
name: wall-orientation-check
description: Classifies Archicad walls as interior or exterior candidates from zone boundaries. Read-only. 觸發條件：內外牆、外牆清單、牆方向、wall orientation、exterior wall。
---

# Wall orientation check (Archicad)

Method: `domain/wall-interior-exterior-candidates.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story with `get_stories` if needed.
2. `check_wall_orientation(port, story)`.
3. Report counts of interior candidates, exterior candidates, partly exterior candidates (部分是外牆, with the exterior length or share of each on request), walls with no zone boundary, and `coverage`. Name the zones in `outdoor_zones` (balconies and terraces count as outdoors; `outdoor_zone_keywords` changes the words) and the count of `only_outdoor_zones`.
4. Relay `warnings`, `side_not_determined` and `exterior_part_not_determined` (say 無法判斷). Report `zones_without_relations`, `zones_without_wallparts` and `wall_refs_off_story` if non-zero.
5. Offer to highlight the groups: call `clear_highlight` first if needed, then explain the user can visually review them (highlight by group needs a property; otherwise list GUIDs).

## Rules

- Always say "candidate". Never say a wall is wrong; never flip walls.
- "No zone boundary" is not "exterior". Suggest placing zones if coverage is low.
