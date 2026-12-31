---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-walking-distance-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/walking-distance-archicad.md
    title: "Archwiz Bridge domain/walking-distance-archicad.md"
name: walking-egress-review
description: Estimates walking distance from each Archicad zone to exits; pending data, no verdict. Read-only. 觸發條件：步行距離、避難步行距離、重複步行距離、逃生距離、walking egress。
---

# Walking distance review (Archicad)

Method: `domain/walking-distance-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask for the limit (`limit_m`, depends on the code and occupancy — never assume a default; see `domain/walking-distance-archicad.md` for upstream reference values). Confirm stair zone keywords (`stair_zone_keywords`; pass `[]` on an egress floor if stairs are not exits) and any designated exit doors (`exit_doors` by door GUID or Element ID, or `exit_door_keywords`).
3. `check_walking_distance(port, story, cell_m, limit_m, stair_zone_keywords, exit_door_keywords, exit_doors, exclude_zone_keywords, passages)`.
4. If the call fails with no designated exits, show the candidate exterior doors listed in the error message (and, apart from them, the doors with no zone relation) and ask the user which doors to pass in `exit_doors` (or `passages` with `exit: true`). If the message names zones left out because of a word for a lift, ask whether one is in fact a stair (then pass `stair_zone_keywords`). If `exit_doors` fails because an Element ID matches multiple doors on the story, show the candidate GUIDs and coordinates and ask the user to choose by GUID.
5. State which exits were recognized (`exits`) and on what basis (`basis`, calling out any `auto_detected: true` stair zones or stair doors matched by default keywords). Ask the user to confirm that none of the exit doors is sealed off: a wall behind an exit or stair door does not block it and raises no warning. The default stair keywords leave out words for a lift or escalator (電梯, 升降機, 昇降機, 升降梯, 昇降梯, 扶梯, 電動梯, elevator, lift), so 「電梯間」 and 「1樓電梯間」 are not stairs (「樓電梯間」 is one only when the zone name starts with it); if `warnings` names zones left out this way, show them and ask whether one is in fact a stair. Names such as 客梯間 or 貨梯間 still match 梯間: check `exits` for lift lobbies. Also list `undesignated_exterior_doors` (one-sided doors that were blocked and not counted as exits, with ID, GUID, and coordinates) so the user can decide whether any should be designated. If `doors_without_zone_relation` is not empty, list those doors apart: Archicad did not report which zone they belong to (a zone may not reach the wall, its layer may be hidden, or no zone is placed). Ask the user to check each one: an exit goes in `exit_doors`; for an interior door, fix the zones and rerun, or pass its position and width in `passages`.
6. Present zones by worst distance with the farthest point; list zones over the limit and zones with no path. If a warning says the zone outline runs past a wall line, name the wall and ask the user to move the outline back to the wall face, update the zone and rerun. For a large zone that no door touches, show its `floor_level_windows`, ask where people walk through and rerun with `passages` (`exit: true` if it leads outside). State that passages are assumptions the user made; shafts are expected to have no path. Each passage opens one wall, returned as `wall` / `wall_id`: check it is the one the user meant, and say so when it is marked `wall_assumed`. Relay an `Assumption:` warning about wall bodies that could not be read. If a warning says a wall with no opening stands in front of a door or passage, name that wall and ask whether people walk through it there before adding the passage it gives; if the gap to the door is narrow, first rerun with a smaller `cell_m`. If it says a door that is not designated as an exit stands there, show its ID and ask whether people walk through it (add the passage) or it is itself the way out (`exit_doors`).
7. Relay `warnings` (hidden layers, overlapping zones) before any number. A zone with `max_walking_through_walls` has a path through a curved, polygonal or curtain wall: name the wall and say the distance can be too short and needs measuring by hand. Only the path of the farthest point is checked, so no such field does not prove the figure is unaffected. State the approximation (grid path, cell size, `grid_allowance_m` included) and the pending status.

## Repeated walking distance to two stairs

Method: the section 重複步行距離 of `domain/walking-distance-archicad.md` (建築技術規則建築設計施工編第 95 條第 2 項).

1. Ask whether 第 95 條第 1 項 applies (two or more stairs required). The user decides; do not infer it.
2. Call `check_walking_distance` with `repeated_distance: true`. Ask the user for the 第 93 條 walking limit and pass it as `limit_m`: stairs farther than it are not paired (equal is within) and the repeated limit is half of it, unless the user gives `repeat_limit_m`. Without `limit_m` every reachable stair is paired: say 「沒有給上限，未檢查第二座是否在距離內」. Exclude zones that are not 居室 with `exclude_zone_keywords`. `repeat_separation_m` (2 m) and `repeat_min_clear_m` (0.6 m: narrower gaps count as closed, doorways never) are project defaults and not in the code; report `separation_m` and `min_clear_m` as used.
3. If `repeated_distance.status` is `undetermined`, read its `reason`. If it says the walkable floor could not be worked out, give the wall or place it names and stop: nothing was checked. If it says the curtain walls could not be read, still report `max_walking_m`, say no repeated length is given (not "nothing repeated", not a pass) and ask the user to check the connection to Archicad and Tapir before rerunning. Otherwise show `exits_not_identified_as_stair` and the stairs marked `linked_stair_zones`, ask which belong to the same stair, and rerun with `stair_groups`. Never guess the grouping.
4. Relay what the figures rest on: `closed_gaps` (place and clear width), `zones_joined_without_door` (zones that meet with no wall between count as connected; ask the user to confirm), `walls_by_reference_line` (no thickness, so gaps beside them look wider than they are) and `doors_without_a_zone_on_both_sides`.
5. First list `zones_lacking_a_second_stair`. For each, give the point counts and `one_stair_points` / `no_stair_points`: the nearest stair, the excluded second stair and how far over the limit it is, keeping "over the limit" apart from "no path" and "only one stair" apart from "none". Then list `zones_with_points_not_determined` with their `reason`: nothing was found out there, which is not a pass.
6. If a zone has `closed_gaps_in_the_way` or `only_on_walking_grid`, say that `max_walking_m` goes through a place the repeated distance does not, so the two figures do not agree. Give the places and the clear width, and ask whether people walk through there. For a narrow gap rerun with a smaller `repeat_min_clear_m`. For the other kinds a passage cannot help: the zone outline has to reach the other zone there, or the user measures by hand. If nobody can walk there, `max_walking_m` is too short. Report `points_inside_walls` too.
   If `unseen_walls.in_the_way` lists walls, name them (GUID, ID, kind, points): curved, polygonal and curtain walls do not block, so no length is given where a path meets one, and `max_walking_m` goes through them too. These points need measuring by hand. List `unseen_walls.not_included` as walls that were not looked at, and ask the user to confirm `unseen_walls.doors_in_curtain_walls`.
7. Per zone report both `least_repeated_pair` and `nearest_pair` (or that they are the same): `stairs`, `path_lengths_m`, `max_repeated_m`, `start_point`, `separates_at`. Do not pick one of them as the answer. `one_stair`, `no_stair`, `incomplete`, `undetermined` and `no_separate_route` are findings to report with their `reason`, never a length of 0 and never a pass.
8. State that two routes further apart than `repeat_separation_m` count as separate even in one corridor or room, and that stretches with a wall between them do not count however close they are (both make the figure shorter), so where a corridor is wider than that, rerun with its width and show both figures. State that these readings are the owner's choices, not the code's (no official explanation of how to determine the overlap was found), and list the points the method leaves to the architect (待建築師判斷).

## Never

- Present the distance as the code-measured value or as compliant.
- Assume a default walking-distance limit or treat undesignated exterior doors as exits.
- Present the repeated distance as compliant, or take a zone without a figure as meeting the limit.
- Call a door with no zone relation an exterior door, or add it to `passages` before the user has confirmed it.
