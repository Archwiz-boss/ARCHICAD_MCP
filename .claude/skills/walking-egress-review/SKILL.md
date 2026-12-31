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
2. Ask for the limit (`limit_m`, depends on the code and occupancy — never assume a default; see `domain/walking-distance-archicad.md` for upstream reference values). Confirm stair zone keywords (`stair_zone_keywords`; pass `[]` on an egress floor if stairs are not exits) and any designated exit doors (`exit_doors` by door GUID or Element ID, or `exit_door_keywords`).
3. `check_walking_distance(port, story, cell_m, limit_m, stair_zone_keywords, exit_door_keywords, exit_doors, exclude_zone_keywords, passages)`.
4. If the call fails with no designated exits, show the candidate exterior doors listed in the error message (and, apart from them, the doors with no zone relation) and ask the user which doors to pass in `exit_doors` (or `passages` with `exit: true`). If the message names zones left out because of a word for a lift, ask whether one is in fact a stair (then pass `stair_zone_keywords`). If `exit_doors` fails because an Element ID matches multiple doors on the story, show the candidate GUIDs and coordinates and ask the user to choose by GUID.
5. State which exits were recognized (`exits`) and on what basis (`basis`, calling out any `auto_detected: true` stair zones or stair doors matched by default keywords). Ask the user to confirm that none of the exit doors is sealed off: a wall behind an exit or stair door does not block it and raises no warning. The default stair keywords leave out words for a lift or escalator (電梯, 升降機, 昇降機, 升降梯, 昇降梯, 扶梯, 電動梯, elevator, lift), so 「電梯間」 and 「1樓電梯間」 are not stairs (「樓電梯間」 is one only when the zone name starts with it); if `warnings` names zones left out this way, show them and ask whether one is in fact a stair. Names such as 客梯間 or 貨梯間 still match 梯間: check `exits` for lift lobbies. Also list `undesignated_exterior_doors` (one-sided doors that were blocked and not counted as exits, with ID, GUID, and coordinates) so the user can decide whether any should be designated. If `doors_without_zone_relation` is not empty, list those doors apart: Archicad did not report which zone they belong to (a zone may not reach the wall, its layer may be hidden, or no zone is placed). Ask the user to check each one: an exit goes in `exit_doors`; for an interior door, fix the zones and rerun, or pass its position and width in `passages`.
6. Present zones by worst distance with the farthest point; list zones over the limit and zones with no path. For a large zone that no door touches, show its `floor_level_windows`, ask where people walk through and rerun with `passages` (`exit: true` if it leads outside). State that passages are assumptions the user made; shafts are expected to have no path. Each passage opens one wall, returned as `wall` / `wall_id`: check it is the one the user meant, and say so when it is marked `wall_assumed`. Relay an `Assumption:` warning about wall bodies that could not be read. If a warning says a wall with no opening stands in front of a door or passage, name that wall and ask whether people walk through it there before adding the passage it gives; if the gap to the door is narrow, first rerun with a smaller `cell_m`.
7. Relay `warnings` (hidden layers, overlapping zones) before any number. State the approximation (grid path, cell size, `grid_allowance_m` included) and the pending status.

## Never

- Present the distance as the code-measured value or as compliant.
- Assume a default walking-distance limit or treat undesignated exterior doors as exits.
- Call a door with no zone relation an exterior door, or add it to `passages` before the user has confirmed it.
