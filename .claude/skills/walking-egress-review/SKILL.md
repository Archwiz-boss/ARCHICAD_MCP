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

Method: `domain/walking-distance-archicad.md`. Replies and questions: `domain/reply-style-archicad.md`. Every figure is pending data for the architect to judge, not a code verdict. The Method file has the upstream limit values and the lift words dropped from the stair keywords (「電梯間」 is no stair).

## Steps

1. `archicad-connect` → `port`; resolve the story.
2. Ask in one message what is not settled: the limit (`limit_m`, depends on code and occupancy; never assume a default), stair zone keywords (`stair_zone_keywords`; `[]` on an egress floor if stairs are not exits), designated exit doors (`exit_doors` by door GUID or Element ID, or `exit_door_keywords`) and, if repeated distance is wanted, the first two questions of that section.
3. `check_walking_distance(port, story, cell_m, limit_m, stair_zone_keywords, exit_door_keywords, exit_doors, exclude_zone_keywords, passages)`.
4. No designated exits: show the error's candidate exterior doors and, apart, the doors with no zone relation; ask which to pass in `exit_doors` (or `passages` with `exit: true`). Zones left out for a lift word: ask whether one is a stair (then `stair_zone_keywords`). An Element ID matching several doors: show GUIDs and coordinates; the user picks by GUID.
5. State the recognized `exits` and their `basis`, calling out `auto_detected: true` stair zones or stair doors. Ask the user to confirm no exit door is sealed off: a wall behind an exit or stair door neither blocks nor warns. Show zones `warnings` left out for a lift word and ask if one is a stair; check `exits` for lift lobbies (客梯間, 貨梯間 still match 梯間). List `undesignated_exterior_doors` (blocked, not counted as exits; ID, GUID, coordinates) so the user can designate any. List `doors_without_zone_relation` apart (zone short of the wall, hidden or missing) and ask about each: exit → `exit_doors`; interior → fix zones and rerun, or give position and width in `passages`.
6. Present zones by worst distance with the farthest point; list zones over the limit and zones with no path. Say what was not checked: `unreadable`, zones excluded by keyword, stair zones taken as exits (no row), and on an egress floor the stair-to-outside distance (第 94 條), which the tool does not compute. Then by case: Outline past a wall line: name the wall; the user moves the outline to the wall face, updates the zone; rerun. Large zone no door touches: show `floor_level_windows`, ask where people walk, rerun with `passages` (`exit: true` if outside). Shafts normally have no path. Wall without opening before a door or passage: name it and ask if people walk through before adding the passage it gives (narrow gap: first rerun with smaller `cell_m`). Undesignated door there: show its ID; walked through (add the passage) or the way out (`exit_doors`)? Passages are the user's assumptions, one wall each (`wall` / `wall_id`): check it is the one meant, say when `wall_assumed`, relay any `Assumption:` warning.
7. Relay `warnings` (hidden layers, overlapping zones) before any number. `max_walking_through_walls`: the path crosses a curved, polygonal or curtain wall; name it, the distance can be too short, measure by hand. Only the farthest point is checked, so a missing field does not prove the figure unaffected. State the approximation (grid path, cell size, `grid_allowance_m` included) and the pending status.

## Repeated walking distance to two stairs

Method: the section 重複步行距離 of `domain/walking-distance-archicad.md` (建築技術規則建築設計施工編第 95 條第 2 項).

1. Ask whether 第 95 條第 1 項 applies (two or more stairs required); the user decides, do not infer it. Ask for the 第 93 條 walking limit too.
2. Call `check_walking_distance` with `repeated_distance: true` and that limit as `limit_m`: stairs farther than it are not paired (equal is within) and the repeated limit is half of it, unless the user gives `repeat_limit_m`. Without `limit_m` every reachable stair is paired: say 「沒有給上限，未檢查第二座是否在距離內」. Exclude zones that are not 居室 with `exclude_zone_keywords`. Report `separation_m` and `min_clear_m` as used: the defaults `repeat_separation_m` 2 m and `repeat_min_clear_m` 0.6 m (narrower gaps count as closed, doorways never) are the project's, not the code's.
3. If `repeated_distance.status` is `undetermined`, read its `reason`. Walkable floor not worked out: give the wall or place named and stop, nothing was checked. Curtain walls unread: still report `max_walking_m`, say no repeated length is given (not "nothing repeated", not a pass) and ask the user to check the connection to Archicad and Tapir before rerunning. Otherwise show `exits_not_identified_as_stair` and the stairs marked `linked_stair_zones`, ask which belong to the same stair, and rerun with `stair_groups`. Never guess the grouping.
4. Relay what the figures rest on: `closed_gaps` (place and clear width), `zones_joined_without_door` (no wall between counts as connected; ask the user to confirm), `walls_by_reference_line` (no thickness, so gaps beside them look wider) and `doors_without_a_zone_on_both_sides`.
5. First list `zones_lacking_a_second_stair`: for each, the point counts and `one_stair_points` / `no_stair_points` (nearest stair, excluded second stair, how far over the limit), keeping "over the limit" apart from "no path" and "only one stair" apart from "none". Then `zones_with_points_not_determined` with their `reason`: nothing was found out there, which is not a pass.
6. If a zone has `closed_gaps_in_the_way` or `only_on_walking_grid`, say `max_walking_m` goes through a place the repeated distance does not, so the two figures disagree. Give places and clear width and ask whether people walk through there. For a narrow gap rerun with a smaller `repeat_min_clear_m`; for the other kinds a passage cannot help: the zone outline has to reach the other zone there, or the user measures by hand. If nobody can walk there, `max_walking_m` is too short. Report `points_inside_walls` too. If `unseen_walls.in_the_way` lists walls, name them (GUID, ID, kind, points): curved, polygonal and curtain walls do not block, so no length is given where a path meets one, `max_walking_m` goes through them too, so measure these points by hand. List `unseen_walls.not_included` as not looked at; have the user confirm `unseen_walls.doors_in_curtain_walls`.
7. Per zone report both `least_repeated_pair` and `nearest_pair` (or that they are the same): `stairs`, `path_lengths_m`, `max_repeated_m`, `start_point`, `separates_at`. Do not pick one as the answer. `one_stair`, `no_stair`, `incomplete`, `undetermined` and `no_separate_route` are findings to report with their `reason`, never a length of 0 and never a pass.
8. State that two routes further apart than `repeat_separation_m` count as separate even in one corridor or room, and stretches with a wall between them do not count however close (both make the figure shorter), so where a corridor is wider, rerun with its width and show both figures. These readings are the owner's choices, not the code's (no official explanation of how to determine the overlap was found); list the points the method leaves to the architect (待建築師判斷).

## Never

- Present the distance as the code-measured value or as compliant.
- Assume a default walking-distance limit or treat undesignated exterior doors as exits.
- Present the repeated distance as compliant, or take a zone without a figure as meeting the limit.
- Call a door with no zone relation an exterior door, or add it to `passages` before the user has confirmed it.
