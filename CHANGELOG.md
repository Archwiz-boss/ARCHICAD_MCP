# Changelog

## Unreleased

- Changed: `preview_create_beams` reads the beams of the story and compares the batch with them and with itself, each beam with the section it will really get. A beam whose two ends are within 50 mm of another one, in plan and level together and drawn either way, is listed in `duplicates` (same size, or same place with another size) and is not created unless the user names it: preview again with its `approval_id` in the new `approved_duplicates`. A beam at the same place in plan at another level (`same_place_in_plan`, `level_difference_m`), or on the same line with another length, is listed in `overlaps` and still created. `apply_create_beams` refuses, with nothing written, when a beam was added, moved or resized at a planned place after the preview. Beams that cannot be read are counted in `unreadable_existing` with a warning first; if the beams cannot be read at all there is no `plan_token`. The 50 mm for beams is this project's own value, not checked against practice. Without duplicates the request sent to Archicad is the same as before. Offline tests only; both tools stay `retest`.
- Changed: `preview_create_columns` reads the columns of the story and compares the batch with them and with itself. A column whose centre is within 50 mm of another one is listed in `duplicates` (same size, or same place with another size) and is not created; the preview gives `to_create`, `not_created`, and for each row the existing GUID, Element ID and distance, 60 rows at most with the rest counted. Only rows the user names are created: preview again with their `approval_id` in the new `approved_duplicates`. `apply_create_columns` refuses, with nothing written, when a column was added, moved or resized at a planned place after the preview; changes elsewhere do not matter. Columns that cannot be read are counted in `unreadable_existing` with a warning first; if the columns cannot be read at all there is no `plan_token`. Without duplicates the request sent to Archicad is the same as before. Offline tests only; both tools stay `retest`.
- Fixed: `check_walking_distance` with `repeated_distance` no longer fails when the curtain walls cannot be read: the walking distance is still reported and no repeated length is given, with the reason. Its no-path warnings now name an undesignated door in front of an exit, a zone outline that runs past a wall line, and every wall in front of a door at once. Distances are calculated as before. Offline tests only; the tool stays `retest`.
- Fixed: green material apply results count slots with approved unparsed validity when their writes and read-back succeed, even if a different slot on the same element fails. Offline tests only.
- Fixed: issue readiness reports layout database errors once and still warns when navigator branches could not be read. Offline tests only.
- Fixed: recording a tool-status reason leaves existing reasons intact for tools whose code still matches their recorded override.
- Fixed: a batch preview that cannot verify rollback after sending a trial run warns the user to check the model, undo if needed, and stop before applying the batch. Offline tests only; the preview remains pending live retesting.
- Added: `check_walking_distance` can report the repeated walking distance to two stairs (`repeated_distance`, 建築技術規則建築設計施工編第 95 條第 2 項), off by default and never a verdict. The routes run through the walkable floor as polygons (zones and doorways less the wall bodies) in drawing coordinates. Two routes count as separate beyond `repeat_separation_m` (default 2 m) and gaps narrower than `repeat_min_clear_m` (default 0.6 m) count as closed; both are project defaults, not figures from the code. `stair_groups` says which exits are one stair. Places where the repeated distance and `max_walking_m` do not agree are listed, and points without a figure are counted. Curved, polygonal and curtain walls do not block: where a path meets one, no length is given and the wall is listed. Without `repeated_distance` the output is unchanged. Offline tests only; the tool stays `retest`.
- Fixed: green material writes and queries share stricter validity parsing. Unparsed dates require approval by group before a write. Certificate replacement previews list old values to clear, and replacements write them as undefined in one transaction. The green material, beam penetration, sleeve classification and MEP methods now reflect the third building-code review. Offline tests only. The query and both write tools need live retesting.
- Docs: the other write skills (Zone numbering and height, finish codes, beam-slab alignment, grids, wall-thickness dimensions, curtain wall, facade panels, layer visibility, tables, guarded batch write, Excel workbook update) now ask missing items at once and show brief write previews that keep overwritten values and exceptions; the takeoff and opening review methods separate what is said by default from 「看明細」. Preview and confirmation before every write are unchanged. Tool behaviour is unchanged.
- Docs: replies and questions are shorter in the QA review, quantity takeoff, daylight, smoke exhaust, model consistency, text edit and DXF column/beam skills, with a shared reply style in `domain/reply-style-archicad.md`, which the plugin carries with those skills. The QA review before issuing drawings now runs four read-only checks without asking (門窗編號 judged by `types` unless already settled), write previews are shown in brief with full detail on request, and two previews may share one approval while each is still applied on its own. Preview and confirmation before every write are unchanged. Tool behaviour is unchanged.
- Added: `preview_text_edits` takes `layouts` and `worksheets`, so `apply_text_edits` can also change texts on pages the user names one by one by number, name or GUID. There is no way to ask for all of them; unknown, ambiguous and wrong pages, master layouts, and a `story` next to pages are refused. Texts whose formatting would be lost (several paragraphs, word wrap, mixed formatting, changed character width or spacing, or anything of this unreadable) are left out and counted by reason. The apply refuses when a page, a text or its formatting changed, and reads content, position and formatting back. Named pages need Tapir 3.2.0 or later. Preview and apply now report model texts when their content could not be read. Offline tests only; both tools stay `retest`.
- Docs: `preview_text_edits` now says in `note` what replacing content does to the formatting: paragraph indents and tab stops are cleared, and alignment, line spacing and the formatting of single words become those of the whole text. It also gives the number of texts with several paragraphs. A move alone is not affected. Tapir did this before as well (also in 0.20.0), but nothing said so. Judged from the Tapir 3.2.0 source code, not checked live; which texts are changed and the `plan_token` check are unchanged.
- Added: `get_exterior_openings_by_zone` can apply the owner's natural smoke exhaust factors with `apply_operation_factors` and `band_below_top_m`. It identifies operation types through explicit designations, property or classification values, or library part names, including 推開 and 推射. Unknown types stay listed and contribute zero when their band area is zero. The zone total stays null if any band area is missing or an opening with nonzero band area has an unknown type. Offline tests only. The tool is back to `retest`.
- Fixed: `check_parking_spaces` checked the length of accessible spaces against the standard 5.5 m. They now have their own `accessible_min_length_m`, default 6.0 m (建築物無障礙設施設計規範 804.1), which `min_length_m` does not change; `rules.thresholds` states each value used and where it came from, and a dimension that is not a finite number is listed as size unknown. The loading bay, slope and motorcycle spaces are still not checked. Also in 0.20.0. Offline tests only; the tool is back to `retest`.
- Fixed: finish code remapping replaced codes one after another, so a chained or swapped mapping wrote wrong codes (`F03, F02` with F03→F02 and F02→F01 became `F01, F01`); each code is now looked up once in the original value. Codes joined with `+` are read as separate codes and `W 12` as one code. Also in 0.20.0. Offline tests only; the three finish code tools are back to `retest`.
- Fixed: `preview_zone_numbering` and `apply_zone_numbering` read the old numbers, the unchanged check and the conflicts from the property that is written. With a custom `number_property` they read the built-in number, so duplicates could be written and zones left out while `success` was true. A number that cannot be read gives no `plan_token`, and every skipped zone that holds a new number is listed. Also in 0.20.0. Offline tests only; both tools are back to `retest`.
- Fixed: `preview_green_material_write` and `apply_green_material_write` let expired licences through when the write had no `ValidUntil` or `as_of` was in the past. A slot without a date is now judged by the date the element holds, a licence left with no date, or with the date of another certificate number, is listed in `unknown_validity`, a failed read gives no `plan_token`, and `as_of` before today is refused for writes. Also in 0.20.0. Offline tests only; both tools are back to `retest`.
- Fixed: `preview_text_edits` and `apply_text_edits` without a `story` worked on the window in front, possibly a layout or worksheet. They now cover the model texts of every story, refuse any window other than the floor plan or the 3D window, and name the window and `scope` in the preview. Texts that cannot be read are listed in `skipped`. Also in 0.20.0. Offline tests only; both tools are back to `retest`.
- Fixed: `read_dxf_columns` took any four-point polyline for a rectangular column, including open and slanted ones. An outline now has to be closed, with straight sides, right angles and equal opposite sides; a closed outline that repeats its first point is recognised. The others are listed in `skipped_polylines` with a reason and a count. Also in 0.20.0. Offline tests only; the tool is back to `retest`.
- Changed: `preview_beam_slab_alignment` and `apply_beam_slab_alignment` have the user choose `slab_top` or `slab_bottom` and how structural slabs are recognised (layers, Structural Function or both); slabs are sampled along the beam, beams whose slabs differ in height or cover too few sample points are left for the user to decide, and beams curved in plan are skipped. Offline tests only; both tools are back to `retest`.
- Changed: default letters for new horizontal grid lines skip I and O and continue as AA, AB after Z (the ninth line is now J, not I); labels you give are unchanged. Offline tests only; the two grid creation tools are back to `retest`.
- Changed: `check_duplicate_marks` compares marks after NFKC, without spaces and in upper case, reports the original marks too, and requires `judgement` (`types` or `elements`), which it had no parameter for before. Offline tests only; it is back to `retest`.
- Fixed: in `check_walking_distance` the strip that carries a path through a door or passage now opens its own wall only, with two exceptions that give no warning: a parallel wall in front of a door drawn in two pieces on different reference lines can be slipped through at a joint within the door width, and a wall behind an exit or stair door does not block it. Before (also in 0.20.0) another wall close to a door was walked through, so distances came out short or a path was reported where there is none. Walls are told apart by where their bodies lie (reference line position and 3D box), so a layer with its reference line on the shared face stays a separate wall; where the body cannot be read it blocks and the result says so. A passage opens the wall the given point is in and reports it as `wall` / `wall_id` (`wall_assumed` when that rests on a guess), and a zone cut off by a wall in front of a door names that wall in its warning. Where another wall stands beside an exit, a distance can be up to 1.0 m shorter than before (0.5 m grid; 0.39 m at the default 0.25 m grid), still longer than the exact value (offline tests only; the tool stays `retest`).
- Fixed: the default stair keywords of `check_walking_distance` no longer take a lift or escalator room such as 「電梯間」, 「1樓電梯間」 or 「扶梯間」 for a stair; the zones left out are named in `warnings` and in the no-exit error. Also wrong in 0.20.0 (offline tests only).
- Fixed: `check_walking_distance` now blocks an undesignated door for which Archicad reports no zone, so a path can no longer pass through it, and lists it in `doors_without_zone_relation` with a warning (offline tests only; the tool stays `retest`).
- Docs: compare the upstream methods for regulatory reviews and quantity takeoffs against current Archicad capabilities, and require Domain step citations and explicit handling of missing data in review results.
- Site: the generated knowledge site pages are no longer committed. The `pages` workflow builds them when `main` is deployed, and `gen_site.py --check` now renders the site and checks pages, links and images on every pull request instead of comparing committed pages. The published site is unchanged. README images, hand-written docs and screenshots stay in the repository. Tool behaviour is unchanged.
- Docs: new `THIRD_PARTY_NOTICES.md` (Traditional Chinese and English) lists what comes from the upstream project BIM_MCP_study and the licenses that upstream and the dependencies state. No behaviour changed.
- Packaging: from the next version on, `THIRD_PARTY_NOTICES.md` ships in the wheel, the source archive and the `.mcpb` bundle. The published 0.20.0 bundle does not contain it.
- Packaging: added a Claude directory plugin folder. It is in preparation and has yet to be submitted. Tool behaviour is unchanged.
- Docs: the review entries for stairs, exterior opening distance, fire rating, floor area, corridor width, walking distance, room height and smoke detectors list the thresholds, tables and decision flows of the upstream Domain again. They are marked as upstream review values that need verification and were not compared with the current regulations. Where upstream has two sets that differ, both are listed. Four methods follow upstream again: the fire-rating table by building type, the 100% / 50% / 0% floor-area classes, the exterior opening distance measured from the centre of the opening, and the bounding-box fallback for corridor width, marked as an estimate. The walking-distance entry says that `check_walking_distance` counts every door with a zone on one side only as an exit, while upstream accepts designated exits only. Tool behaviour is unchanged.
- Docs: the plugin README records an offline trial install in Claude Code on Windows, without connecting to Archicad, and adds a `uv` check for when the server fails to connect. Tool behaviour is unchanged.
- Skill descriptions are shorter and end with the trigger words (觸發條件), so the Chinese triggers show in clients that cut long descriptions.
- Tests: added live test scripts in `live_tests/` for Archicad 28, run by hand. They have not been run on a live Archicad yet and are not shipped in the packages.
- `get_zone_takeoff` and `get_exterior_openings_by_zone` now share the height calculation; their output is unchanged (offline tests only).
- Added an AST-based tool-status guard (`scripts/check_tool_status.py`, `tests/tool_status_baseline.json`, `tests/test_tool_status_guard.py`) that fails CI when code reachable from a `passed` tool changes without either marking the tool `retest` or recording an explicit `no_behaviour_change` rationale.
- Docs: reading notes repeated across read-only skills (same-zone openings, openings of other stories, overlapping zones, grouping labels) now live in the Domain entries; `docs/skill-mapping.md` points to `docs/version-support.md` for live results; bundle logs record only added, removed and renamed entries. Tool behaviour is unchanged.
- Changed: `check_walking_distance` now counts designated exits only (stair zones, doors into them, doors named in `exit_doors` by GUID or Element ID, `exit_door_keywords`, or `passages` with `exit: true`), blocks undesignated one-sided exterior doors during pathfinding and lists them in `undesignated_exterior_doors`, reports exit recognition bases in `exits`, and fails with candidate exterior doors when no exit is designated. Set back to `retest` on Archicad 28 pending live retesting.
- Knowledge site: Domain, Skill and tool pages now show the Archicad 28 (Windows) test status of each tool, read from `versions.py`, on a separate line from the architect review status of the method, and are also generated under `en/`.
- Rebased the skill authoring standard on the upstream rules and made its machine-checkable rules part of `pytest`; four skills gained a missing port step or `Read-only` note.
- Write tools are applied with `port` and `plan_token` only. The preview stores its settings and plan; apply rebuilds the plan from them, refuses when the model, project or port changed, and refuses any other argument instead of dropping it. `allow_expired` and `allow_delete` stay as explicit consent. The 17 apply tools and 10 previews are back to `retest` on Archicad 28.
- Column, beam and facade panel previews now report how many rows they leave out and count every element by size; the three previews are back to retest (offline tests only).
- Extend the manual Archicad 28 live suite to every tool waiting for a retest or unverified, with per-request write approvals and a documented fixture model (offline tests only; not yet run on Archicad).
- Centralize shared single-use write-preview, interrupted-write reporting, and duplicate-creation rules into `domain/write-preview-archicad.md`, update 16 write skills and 9 domain files to reference it, add omitted-row preview prompts for column/beam/facade skills, and point `docs/publishing.md` to `docs/version-support.md`.
- Batch writes now require every new element to name its story, read the story back after the write, and no longer predict it from the current story or an elevation (offline tests only).
- Docs: the live test counts in `plugin/README.md` are up to date again, and a test now compares them with `versions.py`. Tool behaviour is unchanged.
- Fixed: `get_layout_book` and `list_views` no longer put the project-named navigator item into paths or match it with the keyword. Live test suite: find the fixture text by story and content, and check the story read-back of the batch case.
- Fixed table worksheet texts landing one row low (explicit anchor, read back after apply; offline tests only), and updated per-tool live results for Archicad 28 after the 2026-12-30 retest (60 passed, 10 ran, 5 retest).
- Changed, offline tests only: batch previews now list the absolute bottom elevation of every new wall, bind it to the story level and read it back after the write (tolerance 1 mm). A story the project does not have is refused before the trial run. The project is checked once more as the last read before the batch is sent.
- Changed, offline tests only: every list in the result of `apply_command_batch` has at most 100 entries, with `<list>_total` and `<list>_omitted` next to it, as in the preview. `success` and `verification` still count every entry, and walls that could not be checked do not push out walls at another height. The raw answers of Tapir are not cut.
- Docs: move the shared undo rules of batched writes into `domain/write-preview-archicad.md`; 12 write skills and 10 domain files keep their own batch size and point to it, and 6 more write domain files link to the single-use preview rules. Tool behaviour is unchanged.
- Live tests: walking distance cases for designated exits, undesignated exterior doors and exit refusals; the test model gains a second wall and door on `MCP-LIVE-03` (offline tested only). Earlier entries say the live suite had not been run: it was run on Archicad 28 on 2026-12-30 (see `docs/version-support.md`), but the cases added or changed after that run, these included, have not been.
- Changed, offline tests only: the previews for zone heights, zone numbers, texts, finish codes, beam alignment, curtain wall panel patterns, wall sections, layer visibility and table worksheets refuse a project that is not saved, like the other seven dedicated write previews.
- Changed, offline tests only: passing an empty `stair_zone_keywords` list to `check_walking_distance` now means that no zone counts as a stair zone; it used to fall back to the default keywords.

## 0.20.0 — 2026-12-29

- Fixed, message only, offline tests only: `apply_curtain_panel_pattern` and `apply_create_grids` no longer simply ask for Undo when no write is confirmed. With no panel to change the note says that there is nothing to undo. When Archicad refused the write or the result is unknown, it asks to check the model and the name of the undo step first; if the panel grid moved, it also says when to press Undo once.
- Live test on Archicad 28 (Windows) with Tapir 3.2.0: `get_curtain_wall_panels`, `preview_curtain_panel_pattern` and `apply_curtain_panel_pattern` were checked panel by panel on a curtain wall of 3 rows and 6 columns, and one Undo restored it. `get_curtain_wall_panels` now counts as passed. 57 tools count as passed, 18 ran without their values being checked, 0 await a retest. Hand-changed frames and curtain walls with several or curved segments were not tested.
- Changed: `preview_facade_panels` and `apply_facade_panels` need Tapir 3.2.0 or later. With an older version, or when the version cannot be read, both refuse, nothing is created and no `plan_token` is given. Only two to four plain numbers count as a version; 3.2.0-beta, for example, counts as unreadable. According to the release notes and source code of Tapir, earlier versions turn a new Morph the opposite way, so panels land in the wrong place on walls in some directions. Tapir 3.2.0 was tested live and is right; 3.0.0 and 3.1.0 were not tested live. The refusal has offline tests only. The minimum of the other tools stays 3.0.0.
- Fixed, message only: a write that goes out in several batches is several undo steps in Archicad, but only the wall thickness dimensions said so. Columns, beams, facade panels, green material values, placed views, wall sections, zone heights, zone numbers, texts, beam alignment and finish codes now also give the number of times to press Undo. The count was checked on Archicad 28 (Windows) with Tapir 3.2.0 for all of them. Offline tests only: batches in which nothing was written are not counted, and when Archicad refused every item of a batch while another batch was written, the note adds that there may be more undo steps; when there was nothing to write, the note says that there is nothing to undo; when every item was refused, also for wall thickness dimensions, it asks to check the model and the name of the undo step first, because a refused item can still have changed (judged from the source code of Tapir, not reproduced live); when a whole batch got neither a success nor an error, it says that there may be more undo steps. For wall sections the note adds, also after a single batch, that other installed add-ons can add steps of their own.
- Fixed, message only: `apply_layer_visibility` no longer tells the user to press Ctrl+Z, which does not take layer visibility back. It returns `previous_state` and says how to go back with the same tool, one name per run from the shortest to the longest when layer names contain each other. Going back was checked live with one changed layer. `apply_table_worksheet` says how many times to press Undo and that the empty worksheet stays and must be deleted by hand. Offline tests only: when Archicad refused all lines and texts, or the result is unknown, it no longer says that there is nothing to undo but asks to check the model and the name of the undo step first; when only the lines or only the texts were refused, it adds that there may be more undo steps.
- Fixed: `list_layers` and `preview_table_worksheet` give the built-in Archicad layer its official name. Archicad gives add-ons only a control character as its name, so it is now read from the official JSON API. A layer row without an attribute ID stays as it is.
- Changed, message only: the reason for an unknown expected value of a wall thickness dimension says that the kind of wall was tried on only a few walls, not that it was never tried. The judgement did not change.
- Docs: `check_collisions` does not list crossing walls that Archicad joined, because Archicad checks the model with its joins applied. The tool description, the domain entry and the skill now say so. The judgement did not change.
- Live check on Archicad 28 (Windows) with Tapir 3.2.0: 55 read tools were called and 9 groups of writes were tested, with no regression found; the three curtain wall tools were not covered, because the model had no curtain wall. `docs/version-support.md` lists what was compared with known values, what only ran and what was not tested.
- Changed, offline tests only: `preview_wall_thickness_dimensions` gives `expected_value_m` for every wall, what its dimension should show: the wall thickness, or the core thickness (not the total) on composite walls with one core skin, read from the composite. It is unknown, with the reason, when the core cannot be read and for walls not tried live, such as composites with several core skins, complex profiles and slanted walls. `summary` counts walls, composite walls and unknown values. The structure of the wall, the skins of its composite and the expected value are bound to the `plan_token`.
- Changed, offline tests only: `apply_wall_thickness_dimensions` reads the value of each new dimension back with `GetDimensionData` and compares it with the preview (tolerance 0.01 mm). `success` is true only when every dimension was created and every value matches (`verification` `checked`). Differences are listed in `value_mismatch`, dimensions that were created but could not be checked in `value_not_checked` with the reason, and `status` says in one line what happened. In both cases the dimensions stay in the model and the user is asked to check them. When some dimensions were created and the result is no success, the note warns that applying to all walls again adds a second one. The two tools stay at retest.
- Fixed, message only: Archicad keeps each batch of up to 50 wall thickness dimensions as its own undo step, but the note of `apply_wall_thickness_dimensions` did not say so. With more than one step it now says how many times to press Undo. Batches in which no dimension was created are not counted, because Archicad keeps no step for them.
- Live retest on Archicad 28 (Windows) with Tapir 3.2.0: `preview_wall_thickness_dimensions` and `apply_wall_thickness_dimensions` pass, including the expected values, the read-back, the refusal after a changed structure and the number of undo steps. Values that differ, failed reads and interrupted writes have offline tests only. Walls with several core skins or none, complex profiles and slanted walls stay unknown; `docs/version-support.md` lists what they showed. 56 tools now count as passed, 19 ran without their values being checked, 0 await a retest.
- 離線測試：DXF 建柱與建梁、建立軸線、立面板件、牆厚標註、視圖配置、綠建材寫入的預覽現在只能套用一次。套用時核對已儲存的專案、連接埠與方案，並在派送前消耗憑證。逾時或套用結果不明時，先檢查模型再重新預覽。
- The same seven tools, offline tests only: every setting that affects the result must now be given at preview, is shown there and is bound to the `plan_token`. New preview arguments: `favorite_name` and `layer_index` for `preview_facade_panels`, `scale` for `preview_place_views`, `favorite_name` for `preview_wall_thickness_dimensions`. A different value at apply is refused before anything is written. A `scale` of 0 or less is refused. Column, beam and grid previews now also show the favorite, `story_index` and `label_parameter` they were already bound to.
- The same seven tools, offline tests only: when a write or read-back breaks off, the error gives the confirmed count and identifiers (up to 50, with the number omitted), the batch whose result is unknown, and what was not sent. `apply_green_material_write` also returns `written`.
- Changed, offline tests only: `apply_green_material_write` no longer overwrites a change made after the preview. It reads the fields to write again and refuses the whole batch, before anything is written, when one differs from the preview or cannot be read. The error names the element, the field and both values (first 10 and the total). Undefined, empty text and a typed `<Undefined>` are different values, and fields of a number property are compared without display rounding, whatever is written to them. A reply without a value or an error, and an unknown property type, count as unreadable. A short gap remains between reading the fields again and the end of the write, longer when a large write goes out in batches; a change made in it is not noticed.
- Changed, offline tests only: `preview_green_material_write` gives no `plan_token` when the current value of a field to write cannot be read. `unreadable_fields` lists element, field and `reason` (`not_available` or `read_failed`), `unreadable_total` the number.
- Fixed: when `apply_green_material_write` refuses a changed number, the error no longer calls a typed value "exact" when Archicad only rounded it to 9 decimals; the full text value is shown. What is refused did not change.
- Docs: grids, columns, beams, facade panels, placed views and wall thickness dimensions are written as previewed even if the same thing was added to the model after the preview, which leaves duplicates. No behaviour changed.
- The 14 preview and apply tools of these seven workflows are set back to retest on Archicad 28 because their behaviour changed. 42 tools now count as passed, 19 ran without their values being checked, 14 await a retest.
- Live retest on Archicad 28 (Windows) with Tapir 3.2.0: the preview and apply tools for columns, beams, grids, facade panels, placed views and green material writes pass again, including the entries above except the report of an interrupted write and failed reads, which have offline tests only. Favorite names now work for columns and beams.
- Known issue: on composite walls `apply_wall_thickness_dimensions` creates dimensions that show the core thickness instead of the total, and as tested then still reported success. Check the values by hand. Its two tools stay at retest. 54 tools now count as passed, 19 ran without their values being checked, 2 await a retest.
- Guarded batch writes. Preview requires a saved project with a readable location. Single-use previews are tied to the server process, port, project and commands. When a batch refers to existing elements or properties, the snapshot also covers the state read for those references. The server retains up to 256 pending previews. Inspect the model before previewing again after a timeout.
- Batch preview output now represents an undefined old property as `{"value": null, "undefined": true}`. Literal `<Undefined>` remains text. `new_status` distinguishes restoring a default from setting undefined, and `trial_guid` identifies temporary elements created by the preview. `property_changes_total` and `property_changes_omitted` show how much of the requested property change list is included.
- Batch apply adds `written`, `verification`, `batch_response` and `read_back_errors` where available. Check `verification` first because detailed fields can be absent when the entire read-back fails. Property checks compare by type, tolerate small numeric representation differences, and confirm restored defaults using Tapir's `isDefault`. Creating and deleting the same element in one batch checks for its absence.
- Guarded batch follow-up. Preview reports `elements_omitted` and points to the original `commands` input for omitted elements and property changes. It asks for the full list of deletion targets before explicit approval. Angle read-back allows up to four floating-point steps for the SI degree text that corroborates rounded typed radians. Zero and nonzero angles remain distinct.
- Fixed: `apply_command_batch` refused a valid preview when the user switched stories after it, because Archicad gives an element's home story as a difference from the current story. The comparison now uses the actual home story. Elements moved to another story and changed link settings are still refused, and so is a batch whose elements have such a link when the current story cannot be read. Batches that set a home story link stay bound to the story that was current at preview.
- Changed: `apply_command_batch` refuses a batch when the current story is not the one of the preview and at least one new element has no story written in the field Tapir reads (`floorIndex`, or `floorInd` for most 2D elements). What cannot be judged counts as not written: `resultOf` references, other types, doors and windows, and copies made by move, elevate, rotate or mirror. An unreadable current story is refused too. The error names both stories and says what to do. Batches that write the story of every new element stay valid after a story switch. The current story is read once more as the last call before the write; a very short gap remains.
- Added: `preview_command_batch` returns `new_elements` with the current story (name and index) and the story each group of new elements will be on. Doors, windows and copies have no story there.
- Added, offline tests only: `apply_command_batch` returns `copies_not_checked` when copies were requested. Tapir does not return their GUIDs, so they can be neither listed in `created` nor checked. The judgement in `verification` is unchanged.
- Live tests on Archicad 28 (Windows): `preview_command_batch` and `apply_command_batch` passed, tested in parts on four commits, and their five known issues were fixed. The report after a failed read-back and the note about more than 100 elements have offline tests only; Teamwork, hotlinks, large writes, other versions and the story of several element types were not tested. Both were retested after later changes, see below. See `docs/version-support.md`.
- Fixed, offline tests only: `apply_command_batch` wrote a new element placed by elevation onto another story than previewed when a story level changed after the preview (for example a wall at 3.2 m previewed on 2F at 3.0 m went to 1F after 2F was raised to 3.5 m) and still reported `checked`. The preview now binds the index, level and floorId of the story that decides the placement (the whole story list when a `resultOf` reference decides it), and apply refuses before the write when it changed, naming the story at preview and now. Renaming a story or changing an unrelated story does not refuse.
- Fixed, offline tests only: new doors and windows now read their host wall (`ownerWallId`). The preview lists it with its story (`owner_wall_guid`), and apply refuses when the wall moved, changed story or cannot be read. A host wall created by the same batch is given as `owner_wall_command_index` with story null, and the note says that the command decides the story and that it was not checked. A host that cannot be determined is refused by the preview. A host wall is not listed in `no_visible_change`.
- Fixed, offline tests only: a new zone or wall with a written `floorIndex` and `linkToSettings.newCreationMode` set to `false` no longer counts as bound to the current story, so it can be applied after a story switch and the preview shows that story. `true`, a link without `newCreationMode`, and a zone with `favoriteName` but no explicit `false` stay bound, since Tapir 3.0.0 may then take the mode from the tool or favorite settings.
- Fixed, offline tests only: `copies_not_checked` lists the source of a copy made from an element created in the same batch, taken from the write result. When it cannot be resolved, `sources_unknown` counts it and the note says the source is unknown.
- Changed: `preview_command_batch` and `apply_command_batch` are back to awaiting a retest. They passed live tests earlier, but the handling of story elevations, host walls and zone stories changed afterwards and the new behaviour has offline tests only. 54 tools now count as passed, 19 ran without their values being checked, 2 await a retest.
- Docs, offline tests only: the actual story of new elements is not checked after the write, and a wall with both `favoriteName` and `floorIndex` may land on another story than written when the favorite carries a relative story link. The second case has not been tested live.
- Docs: the current story is compared before and after reads; a switch to another story and back during a read may go unnoticed.
- Changed, offline tests only: when a host wall moved or changed story after the preview, the refusal of `apply_command_batch` names the wall and its story at preview and now.
- Changed, offline tests only: `not_checked` of `apply_command_batch` says that the actual story of new elements is not included in `verification`.
- Live retest on Archicad 28 (Windows) with Tapir 3.2.0: `preview_command_batch` and `apply_command_batch` pass again. This covers the entries above on story elevations, host walls, changes by other commands of the same batch, `newCreationMode`, copies and `not_checked`, the story of the other element types, and lists of more than 100 entries. Failed read-back, a host wall that cannot be read, copies with an unknown source and `resultOf` elevations still have offline tests only. 56 tools now count as passed, 19 ran without their values being checked, none awaits a retest. Earlier live rounds used Tapir 3.0.0; the other tools were not retested with 3.2.0. No tool behaviour changed.
- Docs: a door added before its host wall changes story in the same batch read back on the old story, so the wall should be changed first.
- Fixed, offline tests only: when another command of the batch, before or after, changes a new element or the host wall of a new door or window (for example a story change, move or elevate), the preview no longer shows a story as if it were certain. `story` is null, `changed_by_command_indexes` and `owner_wall_changed_by_command_indexes` list all commands that touch the element or its host wall, and the note names them and says that the story was not checked. `basis` is `changed_in_batch` or `owner_wall_changed`. A change of the layer only counts too; property and classification writes, and copies, do not.

- Docs: added notes from Graphisoft's Archicad 28 help on zone area types and Update Zones, schedule rounding, conditional hole deduction, schedule units, and what changing stories does to undo. Also covered: zone area deductions and Zone Preferences, and the volume unit's effect on density and embodied carbon. Statements that project units do not affect results are limited to what was tested. Differing zone area fields are no longer described as always a modelling error, and the `note` of `check_zone_area_definitions` now says so too. No calculation or result field changed.
- Fixed: a text a user typed that equals a label of the tool, such as `(empty)` or `(unreadable)`, was counted in the group of that label. It is now a group of its own, shown in quotation marks (`"(empty)"`). This covers `count_openings_by_zone` (also `(no id)`, `(no library part)` and `(unnamed zone)`), `check_parking_spaces`, `get_wall_takeoff`, `highlight_elements_by_value`, `get_library_part_usage` and `get_green_material_info`.
- Fixed: `get_green_material_info` lost a certificate's name and category when another element gave the readable date. Each field now takes its own readable value. Different values on different elements are listed in `conflicts` with a warning, and none is chosen; before, the first element won.
- Changed: `get_green_material_info` counts some elements and fields under other names, because it now tells "not available" from "could not be read". Elements on which every read failed moved from `properties_unavailable` to `data_unknown` (and `partly_unreadable`); `properties_unavailable` keeps only the elements the properties do not exist for. Fields that do not exist for an element moved from `unreadable_fields` to the new `not_available_fields`, and no longer count in `data_unknown` or `partly_unreadable`.
- Changed: `elements` of a certificate in `get_green_material_info` counts each element once. Before, an element with the same certificate in two slots counted twice, so these numbers can be lower than in earlier versions. An element given twice with its GUID in upper and lower case also counts once.
- Fixed: `zones_per_code` of `check_finish_codes` counts zones by GUID. Before, different zones with the same number and name counted as one, so these numbers can be higher than in earlier versions. Nothing else in its answer changed.
- Fixed: a property whose group name starts with `BuiltIn:` can be read with the reference `list_properties` gives. Archicad 28 allows such names.
- Added: reading tools tell a property that does not exist for an element (`not_available`) from one that was not evaluated or failed to read. Warnings count both. `check_zone_area_definitions` names the sides in `not_available`; the other side can still be a valid number, given as text. No extra calls are made, and write tools send the same requests as before.
- Added: `get_zone_takeoff` warns and counts when the area property cannot be read.
- Changed: `per_zone` of `count_openings_by_zone` counts an opening once per zone. Before, a door, window or skylight with the same zone on both sides counted twice there, so these numbers can be lower than in earlier versions. Zones are told apart by GUID; zones with the same number and name are listed separately with their GUID, and every zone has its own entry. Totals, groups, width sums and exclusions are unchanged.
- Added: `count_openings_by_zone` lists the openings with the same zone on both sides in `same_zone_both_sides`, for the user to check.
- Fixed: `get_zone_takeoff` deducts an opening once per zone. Before, a door or window with the same zone on both sides was deducted twice, so `baseboard_m`, `wall_finish_m2` and their totals can be higher than in earlier versions, and `openings_on_boundary` no longer repeats it.
- Fixed: `get_exterior_openings_by_zone` counts an opening once per zone. Before, an opening with the same zone on both sides counted twice, so `opening_area_m2`, `ratio`, `band_area_m2` and `band_ratio` can be lower than in earlier versions, and `below_required` can change. What counts as exterior is unchanged.
- Added: both tools list the openings Archicad gives the same zone on both sides in `same_zone_both_sides`, with GUID, size, area and zone, for the user to check. The list shows at most 300 and does not say what was counted: `on_boundary` only tells whether the owner wall bounds the zone, and `skipped_as_interior` whether the exterior filter left the opening out. Whether it entered a quantity depends on the quantity, its sizes and the height band. Openings between two different zones are calculated as before.
- Fixed: the height band of `get_exterior_openings_by_zone` hangs from the zone top Archicad shows. Before, the tool added the zone's bottom offset and height and left out the floor thickness, so `zone_top_m` was too low by that thickness and `band_area_m2` and `band_ratio` could be wrong, usually too high. The top is now read from the built-in property `General_TopElevationToHomeStory`. When it cannot be read, `zone_top_m` and the band values are null with a warning. Areas and ratios without a band are unchanged.
- Fixed: the height band compared the zone top above the zone's home story with an opening height above the wall's home story. With different home stories the band could be 0 without a warning. Both are now converted to the story asked for; when a story level is missing, the band is null with a warning.
- Changed: when one opening of a zone has no band area, `band_area_m2` and `band_ratio` of the zone are null instead of a sum that looks complete, or 0. New `band_area_known_m2` holds the part that could be computed and `band_openings_unknown` the number of openings left out.
- Fixed: the zone top is only used when it is one finite number. NaN, infinity, yes/no values and texts with a comma such as `1,000` give null with a warning, a JSON number is accepted, and a failed read keeps the rest of the answer.
- Added: `get_exterior_openings_by_zone` and `get_zone_takeoff` list, in `other_story_openings` with a warning, doors and windows that may belong to the zones but are left out because of a story. `reason` tells why: Archicad relates them to a zone here (`related_zone`), they reach the height of the zones here (`reaches_zone_height`, plan position not compared), or they stand in a wall of another story and have no zone on either side (`no_zone_relation`). `height_unknown` counts the openings of other stories that cannot be placed in height. `get_exterior_openings_by_zone` also gives `openings_without_zone`.
- Fixed: `other_story_openings` of `get_exterior_openings_by_zone` and `get_zone_takeoff` compares openings of other stories with the zone top Archicad shows, floor thickness included. Before, it used the bottom offset plus the height, so an opening that only reached the part of the floor thickness was left out without a warning. When the top cannot be read, openings that reach the zone height for certain are still listed, and those above it but below a limit count in `height_unknown` with a warning. The limit is the nearest story line above, or the bottom offset plus height plus floor thickness when that is higher. This assumes that such a zone does not reach past the limit, so openings beyond it are not listed; without a readable line above there is no limit. Areas, skirting and wall finish are unchanged. Offline tests only.
- Fixed: a failed read that only a reminder needs no longer loses the whole answer of `get_exterior_openings_by_zone` and `get_zone_takeoff`. The story table is read once and reused. When the check for openings of other stories fails, or no zone is left to compare with because the zones could not be read, the areas and quantities are returned, the counts and the list in `other_story_openings` are null instead of 0, and the new `not_checked` and a warning give the reason. A failed read of the zone tops, or of the check for hidden zone layers, adds a warning. A failed read that the areas and quantities need is still an error. Offline tests only.
- Fixed: doors and windows of the story with no zone on either side were left out of `other_story_openings` without a warning when their wall could not be read. They now count in the new `wall_story_unknown`, with a warning. Offline tests only.
- Fixed: an opening size or zone height that is not a finite number (NaN, infinity) counts as missing, with the usual warning, in `get_zone_takeoff` and in the `same_zone_both_sides` list of `get_exterior_openings_by_zone`. Before, wall finish, skirting and their totals could become NaN without a warning. `get_wall_takeoff` treats such opening sizes the same way. Offline tests only.
- Added: `get_exterior_openings_by_zone` and `get_zone_takeoff` warn when doors or windows could not be read at all. Before, they were only counted in `unreadable.openings`. Offline tests only.
- Added: `get_exterior_openings_by_zone` and `get_zone_takeoff` warn when a zone has no bottom offset and 0 is used to compare it with openings of other stories. Offline tests only.
- Added: `get_exterior_openings_by_zone` and `get_zone_takeoff` warn when zones could not be read, also when others could: the results leave them out and openings of other stories are not compared with them. Before, they were only counted in `unreadable.zones`. Offline tests only.
- Fixed: an element that Archicad lists twice with its GUID in upper and lower case counts once in every tool that lists elements by type. The first spelling is kept.
- Changed: the warning of `get_zone_takeoff` for a door or window without a size says what is and is not deducted. A door without a height still shortens the skirting, as before.
- Changed: `get_zone_takeoff`, `get_exterior_openings_by_zone` and `count_openings_by_zone` compare the GUIDs of related zones and walls without letter case. Answers keep the GUIDs as Archicad gives them.
- Fixed: `preview_command_batch` and `apply_command_batch` refuse the whole batch, before anything reaches Archicad, when a property write has `valueStatus` `Default` or `UserUndefined` and also a `propertyValue`. Archicad ignores that value, so the preview showed something else than the result. The error names the command, the element and the property, and says how to fix it.
- Fixed: an undefined property value (nobody filled it in, or a user set it to undefined) was read as the text `<Undefined>`. `get_element_table` now returns `{"undefined": true}` for it, `highlight_elements_by_value` puts it in the "(empty)" group, and `check_duplicate_marks` lists it under `empty_mark` instead of reporting a duplicate (seen when a custom property holds the mark; an empty Element ID was already handled). The other checks and takeoffs that read properties treat it as empty too. Text a user really typed as `<Undefined>` stays a value: the server asks Archicad for the status instead of comparing the text.
- Fixed: `list_properties` references whose group or name contains a slash can be read back. A reference that fits several properties is refused with their GUIDs.
- Fixed: `list_properties` and `find_elements` treat a negative `offset` as 0. Before, they returned an empty page that pointed to itself.
- Added: `get_stories` gives `shown_number`, the story number Archicad shows, and `archicad_skips_zero`. `index` keeps its meaning and stays the `story_index` of other tools.
- Changed: `highlight_elements_by_value` colours the "(empty)" group deep purple instead of light grey, which was easy to miss on a white floor plan. The other colours are the same.
- Changed: the legend of `highlight_elements_by_value` drops the binary rounding tail of numbers (`1.2344999999999999` is shown as `1.2345`, with the original in `exact_value`). Grouping still uses the exact value.
- Fixed: `apply_command_batch` reported a mismatch for a yes/no property that was written correctly, because Archicad reads `true` back as `True`. Only yes/no properties are compared without letter case. Preview, confirmation, undo and deletion approval are unchanged.
- Fixed: a property that could not be read was counted as "(empty)" or as no data, without a warning. `count_openings_by_zone`, `check_parking_spaces` and `get_wall_takeoff` now put it in the group "(unreadable)", `find_tall_walls` lists it in `property_unreadable`, `preview_finish_code_remap` in `unreadable`, and `get_green_material_info` in `unreadable_fields` and `data_unknown`. Each adds a warning or a count.
- Fixed: when the extra read of a value's status fails, only the cells that need it become errors. Before, the whole table was lost.
- Fixed: a property reference that matches one property exactly is used even when another one differs only in a trailing space.
- Fixed: `apply_command_batch` lost its whole result when the property types could not be read after a successful write. The mismatches are now kept, with the reason.
- Fixed: `apply_command_batch` reported a mismatch after setting a property to undefined. It now counts as written when Archicad's own API gives the status undefined, and stays a mismatch otherwise.
- Changed: `get_stories` returns `null` for `archicad_skips_zero` and for the numbers from the ground floor up when Archicad does not report the setting.
- Changed: the highlight legend also shortens long numbers with a 12-decimal tail (`29999.999999999996`), keeps small numbers as plain decimals, and gives `exact_values` for the values merged into "other".
- Live tests on Archicad 28 (Windows): `list_properties`, `get_element_table`, `get_stories`, `highlight_elements_by_value`, `clear_highlight` and `check_duplicate_marks` now count as passed, checked against the official API, Archicad's screens and hand calculation. The zone numbering, finish code and green material writes were retested and stay passed. At that point 56 tools counted as passed, 19 had run without their values being checked and none awaited a retest. `docs/version-support.md` lists what was not covered.
- Live retest on Archicad 28 (Windows): `get_zone_takeoff` and `get_exterior_openings_by_zone` pass again after the double counting, height band and story level fixes, checked against hand calculation. The two batch write tools await a retest because of issues found offline. 54 tools now count as passed, 19 ran without their values being checked and 2 await a retest.
- `get_zone_takeoff` and `get_exterior_openings_by_zone` are marked for a retest again, because their behaviour changed after the live retest: the comparison of openings of other stories with the zone top Archicad shows, the fallback when that top cannot be read, and null with `not_checked` when a read only a reminder needs fails. No wrong number is known. With the two batch write tools, this made 52 tools passed, 19 run without their values being checked and 4 awaiting a retest.
- `get_wall_takeoff` is marked for a retest too, because it now treats door and window sizes that are not finite numbers as missing. Results with normal sizes are calculated as before, and no wrong number is known. This made 51 tools passed, 19 run without their values being checked and 5 awaiting a retest.
- Live retest on Archicad 28 (Windows): `get_zone_takeoff`, `get_exterior_openings_by_zone` and `get_wall_takeoff` pass again after the changes above, checked against hand calculation on a new test model. The check of openings of other stories against the zone top Archicad shows was covered; failed reads, missing data and sizes that are not finite remain tested offline only. 54 tools now count as passed, 19 ran without their values being checked and 2 await a retest.
- Docs: `get_stories` gives metres (checked on Archicad 28 with metric working units; imperial units are untested), while Archicad's Story Settings shows the project's working units; convert before comparing. `si_units=false` follows the calculation units only.
- Docs: SI angles of properties are degrees, not radians. `si_units=false` follows the calculation units and need not match the element settings dialog.
- Updated `docs/install.md`, `README.md`, `README.en.md`, and `CLAUDE.md` to add a copy-ready AI Agent setup prompt and checklist (clone repo, install Tapir Add-On, configure MCP server, verify connection) and put local `git clone` setup ahead of the `uvx`-only option.
- Added an English homepage (`en/index.html`) and a `中 / EN` language switch in the knowledge site header.
- Added a full English README (`README.en.md`) with a matching English banner (`site/readme/banner-en.html`), generated English buttons and status badges, and language switch buttons in both README files.
- The README opens with a banner, buttons to the knowledge site and status badges. `gen_site.py` generates the buttons and badges, so version and live-test numbers follow the sources. The banner source is `site/readme/banner.html`.
- The knowledge site introduces Archwiz Platform, an upcoming Archicad 28 add-on (`platform.html`): real interface screens with fictional data, a test status for each feature and a comparison with this project. This project does not need it.
- Planned: `check_walking_distance` reports the unreachable area and the longest reachable distance when only part of a zone has no path. Today such a zone looks the same as one without any path.
- Planned: `get_zone_takeoff` can leave out zones by GUID. Keywords cannot tell two overlapping zones with the same name apart.
- Fixed: links to a section with a Chinese heading now work on the knowledge site.
- Renamed: the project is now called Archwiz Bridge, for use with Archicad. The package and the command are `archwiz-bridge`. The old command `archicad-study-mcp`, `python -m archicad_study_mcp.server` and any key you chose in your client settings keep working, so existing settings need no change. The repository address, tool names and tool behaviour are unchanged. Only if you name the package in the source yourself (`archicad-study-mcp[dxf] @ git+...`) do you have to use the new package name.
- Docs: new client settings use the key `archwiz-bridge`. The `.mcp.json` of this repository keeps `archicad-study`, so tool allowlists stay valid.
- Docs: `uvx` from GitHub needs Git too, and the `uvx` example now installs `ezdxf`, which the three `read_dxf_*` tools need.
- Changed: the server now reports the name `archwiz-bridge` and the title "Archwiz Bridge". VS Code derives its internal tool ids from that name, so it asks once more about each tool you had set to "always allow". Connections, settings files, tool names and an approval given to the whole server are not affected.
- Docs: added a trademark notice (README, site footer), a privacy notice in Chinese and English (`docs/privacy.md`) and `SECURITY.md`.
- Docs: the descriptions of `list_archicad_instances`, `get_element_table`, `get_model_summary`, `get_layout_book` and `clear_highlight` now start by saying they are tools of the open-source Archwiz Bridge. Names, parameters and behaviour did not change.
- Added: preparation for a listing in the official MCP registry (`server.json`, not published), a `.mcpb` bundle (`mcpb/`, `scripts/build_mcpb.py`) and the release steps in `docs/publishing.md`. The source archive now holds only the package, README and license instead of the whole repository.
- Changed: the default undo step of `apply_command_batch` is now named "Archwiz Bridge batch" in Archicad. Preview and apply checks did not change.
- Added: the Archwiz logo as the icon of the `.mcpb` bundle and of the registry entry.
- Docs: the repository keeps its name `ARCHICAD_MCP`. `docs/publishing.md` lists which release steps are done and which wait for the owner, and sets the tag name to `v` plus the version.

## 0.19.1 — 2026-12-23

- `get_zone_takeoff` and `check_walking_distance` 0.19.0 passed their live retest on Archicad 28 (Windows). Leaving out one zone of an overlapping pair by keyword was tested with simulated names only. 50 tools now count as passed, 25 ran without their values being checked, none awaits a retest. No tool behaviour changed.

## 0.19.0 — 2026-12-23

- Added: `get_zone_takeoff` warns when zones cover the same place and lists the pairs in `overlapping_zones`, because its totals count that area more than once. Zones left out with `exclude_zone_keywords` are not compared.
- Changed: `overlapping_zones` gives the name, height and area of each zone in a pair, to help tell which one is surplus. `check_walking_distance` uses the same list. The shared area is now calculated from the outlines, arcs and holes included, instead of counted in grid cells. The distances are calculated as before.
- Both tools await a live retest of this part.

## 0.18.4 — 2026-12-22

- `check_walking_distance` 0.18.3 passed its live retest on Archicad 28 (Windows). 50 tools now count as passed, 25 ran without their values being checked, none awaits a retest. No tool behaviour changed.

## 0.18.3 — 2026-12-22

- Fixed: `check_walking_distance` lost the path of zones that cover each other (a regression in 0.18.2). A door now also connects the zones that lie directly in front of it on either side of the wall, not only the ones Archicad relates to it. This also covers a wide door that opens onto two zones.
- Fixed: a zone fully covered by another one was reported as smaller than one cell. It now gets its own distance.
- Added: `overlapping_zones` lists pairs of zones that cover the same place, with the shared area, and a warning.
- Awaits a live retest.

## 0.18.2 — 2026-12-22

- Fixed: `check_walking_distance` could step out of a door or passage and into the next one along the outside of the building, which gave a distance that was too short, or a distance where there is no path. It happened between two doors as well as between a passage and a door, on some cell sizes. A path now enters and leaves each door or passage only through the zones it connects. Doors behind each other in a wall modelled in two layers still connect. Awaits a live retest.

## 0.18.1 — 2026-12-22

The third live run on Archicad 28 passed all 8 tools changed in 0.18.0. Changes in `check_walking_distance`, which await a live retest:

- A zone that no door touches lists its windows that start at floor level (`floor_level_windows`, with position and width), because shop fronts are often modelled as windows. They are never used as an exit by themselves.
- Fixed: a wide passage could also open the partitions beside it. It now opens only the wall it is in, and a point without a straight wall is refused.
- `passages` takes `exit: true` for a way that leads outside; without it a passage is not an exit. Results mark every passage as assumed by the user.

## 0.18.0 — 2026-12-22

The second live run on Archicad 28 passed all 26 tools changed in 0.17.0. This version handles the smaller points it found; `docs/version-support.md` lists the tools that need another look.

- Layer warnings look at zone layers only. Hidden walls, doors and windows keep their zone relations, so the warning for them was wrong; `count_openings_by_zone` now notices hidden zones, also when only some are hidden.
- `check_walking_distance` takes `passages` for ways through a wall that are not doors, says when no door touches a zone, and counts the elements of the Opening tool it ignores. A path no longer slips past the end of a partition that stops at the face of an outer wall.
- `get_exterior_openings_by_zone` judges the owner wall by the side its zones are on, so openings in an outer wall along several rooms are no longer uncertain.
- `apply_place_views` returns to the floor plan or 3D window that was in front, and reports the window.
- Skipped elements on hidden layers say so instead of "not editable".
- Table worksheets take a `layer_index`; lines or texts that land on a hidden layer are reported and are not a success.
- Layer visibility tools state that they act on the window in front, and ask for a new preview when that window changed.

## 0.17.0 — 2026-12-22

Fixes for what the first live run on Archicad 28 found. The fixes are offline-tested and await a live retest; `docs/version-support.md` lists the result of every tool.

- Columns and beams: `building_material` sets a plain cross-section. Columns need it or a favorite, because a profile in the tool default ignores width and depth. Section, size and position are read back, and a difference is no longer reported as success.
- Tools that list elements stop when a section, layout or worksheet is in front, where Archicad returns only part of the model. An empty plan is no longer reported as a successful write.
- Hidden layers empty Archicad's zone relations: the zone, opening, wall and walking-distance tools now warn, and `get_zone_takeoff` leaves baseboard and wall finish empty instead of too large.
- `check_walking_distance` ends the path on the door line, adds one cell diagonal, and no longer passes through walls where zones touch, so it errs on the long side.
- `apply_place_views` judges overlaps from the bounds on the layout and includes the drawings that were already there. This works on Archicad 25 and 26 too.
- `apply_curtain_panel_pattern` writes the classes into the curtain wall's own pattern, because Archicad 28 refuses a class for a single panel. Walls it cannot handle are refused in the preview.
- Green material booleans and numbers are sent as text and compared by type; `certified` is a real boolean.
- `check_wall_orientation` looks at which side of the wall each zone is on, so an outer wall along two rooms is an exterior candidate.
- Creating columns, beams, grids, sections, dimensions and facade panels first shows the target story, which avoids a dialog that blocks Archicad. Sections are limited to the wall height plus a margin. Facade panels start at the real wall face and take a `layer_index`.

## 0.16.0 — 2026-12-22

Knowledge-base integration (documents only, no tool changes):

- 23 upstream BIM_MCP_study methods rewritten for Archicad: 15 new domain entries (code lookup, floor area, permit area cutting and formulas, stairs, corridors, fire rating, exterior opening distance, beam penetration, sleeves, MEP demand matrix, green material search, structural drawing comparison, PDF drawing comparison, workflow diagrams) and more formula rules in the Excel write-back entry. Each entry links its upstream sources.
- Regulation content is a lookup guide with article numbers, always marked as pending verification.
- Links to the HJPLUS Taiwan architect knowledge base in the README, the domain README and the site.

## 0.15.0 — 2026-12-22

Reads that the official JSON API offers and Tapir does not (offline-tested only):

- `get_profile_preview` returns the picture of a complex profile's cross-section; `get_attribute_folders` the Attribute Manager folder tree with empty folders (Archicad 27+); `get_classification_tree` every item of a classification system with duplicate IDs; `get_zone_contents` the elements related to each zone, also on Archicad 25.
- The Archicad version check now covers official JSON API commands as well.
- Domain entries project-standards-archicad and zone-contents-archicad, skills project-standards-review and zone-contents.
- Site: command names in the home page change log are shown again; a test scans every page for stray regex references.
- README: credits section.

## 0.14.0 — 2026-12-22

Version checks and a guarded batch write (offline-tested only):

- The gateway refuses Tapir commands that the connected Archicad is too old for, before sending them, and names the version needed. `list_archicad_instances` lists the tools unavailable on each running version; a test derives the per-tool requirement from the code.
- `preview_command_batch` / `apply_command_batch`: any of the 56 commands Tapir's ExecuteCommands accepts, trial-run and rolled back first, then applied as one undo step with a plan_token and read-back. Deletions need explicit approval.
- Domain entry and skill guarded-batch-write.

## 0.13.0 — 2026-12-21

- 文件：`docs/skill-mapping.md` 全表批次欄更新，所有批次完成；README 狀態改為完成。

Batch 3f, remaining skills and evaluated items (offline-tested only):

- `list_layers`, `preview_layer_visibility` / `apply_layer_visibility`: layer states and keyword-based hide/show with read-back (Archicad's counterpart of per-view category visibility).
- `preview_table_worksheet` / `apply_table_worksheet`: a table of cell strings drawn into a new worksheet as lines and texts, name-conflict refusal.
- `read_dxf_layers`, `read_dxf_columns`, `read_dxf_beams`: local DXF reading with the optional `ezdxf` extra (`pip install archicad-study-mcp[dxf]`); units from $INSUNITS.
- `preview_create_columns` / `apply_create_columns`, `preview_create_beams` / `apply_create_beams`: native columns and beams with alignment offset, IDs and existence check.
- Domain entries layer-visibility-archicad, table-worksheet-archicad, dxf-column-beam-import-archicad, excel-workbook-update-archicad; skills view-category-visibility, excel-to-legend, dwg-column-import, dwg-beam-import, excel-workbook-update.
- The four upstream repository-process skills (claude-md-sync, domain-diagram, hj-pr-proposal, loop-up) are not ported; this repository's own checks cover sync and site generation.

## 0.12.0 — 2026-12-21

Batch 3e, geometry and paths (offline-tested only):

- `get_curtain_wall_panels`, `preview_curtain_panel_pattern` / `apply_curtain_panel_pattern`: curtain wall panel grid (rows from the top) and repeating class pattern via ModifyCurtainWallPanels with read-back.
- `preview_facade_panels` / `apply_facade_panels`: box morph panels on one side of a straight wall, centred, with gap, offset and a repeating depth sequence.
- `check_walking_distance`: approximate grid shortest path from every part of each zone through doors to the nearest exit (stair zones, doors into them, exterior doors, keyword doors); worst distance, farthest point, excess over a given limit; pending status only.
- Domain entries curtain-wall-pattern-archicad, facade-panels-archicad, walking-distance-archicad; skills curtain-wall, facade-generation, walking-egress-review.

## 0.11.0 — 2026-12-21

Batch 3d, green materials (offline-tested only):

- `check_green_material_schema`: the 64 GreenMaterial_* custom properties of BIM_MCP_study GM schema v5 present, missing, groups, editability.
- `get_green_material_info`: green material data on elements grouped by certificate, with expired and undeterminable validity (ROC and Gregorian dates, periods use their end; unparsed is not expired).
- `preview_green_material_write` / `apply_green_material_write`: slot-validated writes with Tapir dryRun, expired licences blocked unless explicitly approved, read-back.
- Domain entry green-material-properties-archicad; skills GM_query, GM_inject. GM_import, GM_set and GM_update do not touch the model and are used from upstream; no TABC data is stored here.

## 0.10.0 — 2026-12-21

Batch 3c, structure and setting out (offline-tested only):

- `preview_beam_slab_alignment` / `apply_beam_slab_alignment`: straight horizontal beams moved so the top meets the slab underside found at the midpoint (anchor-point aware, holes excluded, max gap); ModifyBeams with level read-back.
- `find_ifc_structural_candidates`: tool × structural IFC type counts and elements exported as a structural type that are not the matching native tool.
- `get_grids`, `preview_create_grids` / `apply_create_grids`: grid elements read back; orthogonal grid from bay spacings with optional label parameter.
- Domain entries beam-slab-alignment-archicad, ifc-structural-review-archicad, grid-setout-archicad; skills beam-slab-alignment, ifc-structural-sync, cad-floor-grid-align.

## 0.9.0 — 2026-12-21

Batch 3b, attributes and library (offline-tested only; all read-only):

- `get_library_part_usage`: placed library parts with counts by element type and hotlinked share, plus loaded parts nothing is placed from (with Tapir's completeness flag).
- `get_unused_attributes`: unused attributes per type with totals and Archicad's own used count.
- `list_building_materials`: building materials with ID, manufacturer, cut surface, cut fill, priority, thermal conductivity and density.
- `get_mep_preference_tables`: MEP segment preference tables per domain with sizes in mm, duplicate and invalid rows.
- Domain entries library-part-inventory-archicad, building-material-review-archicad, mep-preference-tables-archicad; skills family-inventory-cleanup, batch-material, mep-settings-curation. Deletion and table edits are deliberately left to Archicad's dialogs.

## 0.8.0 — 2026-12-21

Batch 3a, reviews (offline-tested only):

- `check_detectors_by_zone`: detectors (library-part keywords) inside each zone polygon, count required by a user-supplied coverage area, boundary and air-outlet distance flags; pending status only.
- `find_tall_walls`: walls at or above a height threshold with Element ID / property keyword filter and zone exclusions, with the zones they bound.
- `check_finish_codes`, `preview_finish_code_remap` / `apply_finish_code_remap`: finish codes in zone properties (gaps, usage, malformed, missing) and whole-code remap with Tapir dryRun and read-back.
- `get_model_summary`: element counts by type, story and layer for QA overviews.
- Domain entries smoke-detector-check-archicad, tall-partition-index-archicad, finish-code-governance-archicad, model-qa-archicad; skills smoke-detector-check, tall-partition-index, finish-schedule-governance, qa-review.

## 0.7.0 — 2026-12-21

Batch 2e, layouts and documentation (offline-tested only); completes batch 2 except the deferred GM pair:

- `get_layout_book`, `list_views`: Layout Book subsets, layouts with shown IDs, masters, duplicate and missing sheet numbers; views from the View Map or Project Map with keyword filter.
- `preview_place_views` / `apply_place_views`: views placed on one layout in a grid (paper metres) via CreateDrawings; read-back and overlap check from drawing content boxes (Archicad 27+).
- `preview_wall_sections` / `apply_wall_sections`: sections for straight walls hosting openings, parallel per wall or perpendicular per opening, keyword filter on opening library parts, name-conflict refusal, Project Map read-back.
- `preview_wall_thickness_dimensions` / `apply_wall_thickness_dimensions`: one associative wall-thickness dimension per straight wall, optional Dimension favorite; referencePoint/direction semantics still to be confirmed live.
- Domain entries layout-book-archicad, drawing-placement-archicad, wall-section-batch-archicad, wall-thickness-dimension-archicad; skills sheet-management, viewport-arrangement, wall-section-batch, auto-dimension.

## 0.6.0 — 2026-12-21

Batch 2d, guarded writes (offline-tested only):

- `preview_zone_heights` / `apply_zone_heights`: zone heights for one story from ordered keyword rules (first match wins, optional default); preview computed from a model read with a plan token (ModifyZones has no dryRun); editable-only, hotlinked zones skipped; warns that writing a height unlinks the zone top; per-element results checked and heights read back.
- `preview_text_edits` / `apply_text_edits`: replace and/or move Text elements found by content, optionally on one story; texts with autotext are moved but never rewritten; text and position read back.
- Domain entries zone-height-batch-archicad and text-batch-edit-archicad; skills batch-room-height and text-note-batch.
- GM_query and GM_inject deferred until the green-material data flow is designed without Revit dependencies.

## 0.5.0 — 2026-12-21

Batch 2c, regulatory review data (offline-tested only; all outputs carry a pending status, never a verdict):

- `get_exterior_openings_by_zone`: exterior opening candidates per zone from two relation signals, opening-to-area ratio, optional required-ratio flag and band-below-zone-top area for smoke exhaust.
- `check_parking_spaces`: parking objects by library-part keywords, counts by category or property, spaces below minimum width/length with accessible width handled separately.
- Domain entries exterior-openings-review-archicad and parking-space-check-archicad; skills building-compliance, smoke-exhaust, parking-check, fire-safety-check (fire-rating review via highlight; site-boundary distances not supported).

## 0.4.0 — 2026-12-21

Batch 2b, quantity takeoff (offline-tested only):

- `get_zone_takeoff`: per-zone polygon area/perimeter (arcs and holes handled), extent, zone height, bounding walls from wallParts, openings deducted only when their owner wall bounds the zone, round openings as π·w·h/4; derived baseboard, wall finish and volume with formulas.
- `get_wall_takeoff`: per-wall reference-line length (arc walls included), height, gross/net area with hosted opening deductions, property-keyword filter and grouping, hotlinked walls skipped.
- `archicad/geometry.py` plane geometry helpers.
- Domain entries zone-takeoff-archicad and partition-takeoff-archicad; skills quantity-takeoff, partition-takeoff, scaffold-takeoff.

## 0.3.0 — 2026-12-21

Batch 2a (offline-tested only):

- detect-clashes: `check_collisions` (Tapir GetCollisions; type groups, story filter, hotlinked elements excluded by default, all-or-nothing tolerance settings, de-duplicated pairs ordered column > beam > slab > roof/shell > wall).
- threshold-opening-takeoff: `count_openings_by_zone` (openingRelations both sides, zone and library-part exclusion keywords with word-boundary rules for ASCII, grouping by library part / Element ID / width / property).
- Domain entries clash-detection-archicad and opening-count-by-zone; skills detect-clashes and threshold-opening-takeoff.

### Earlier in this release

- Knowledge site redesigned in the archwiz.net drawing-sheet style (sheet frame, grid rulers, title block, sheet numbers); every domain, skill, principle and docs guide now has its own rendered page; tools list parameters and the skills that use them; client-side filter on list pages.
- `.github/workflows/pages.yml`: rebuilds the site from the repository and deploys it to GitHub Pages on every push to main.
- docs/install.md: step-by-step setup for Windows and macOS (Tapir, uv, Claude Desktop / Claude Code / other clients, running from source, troubleshooting).
- domain/archicad-terminology-map.md: Revit → Archicad terms, data ownership, unit basis, Zone area limits and rounding rule (adapted from BIM_MCP_study).
- principles/tool-capability-boundary.md: A11 Tapir unresponsive after bulk requests, A12 highlight wireframe side effect, A13 empty result is not absence.
- Knowledge site in docs/ (home, domain, skills, tools, principles) generated by `scripts/gen_site.py`; tests and CI fail when pages drift from sources.
- principles/ bundle mirroring BIM_MCP_study governance docs (principles, skill authoring, tool capability boundary, session guard, QA checklist, lessons, anti-lessons); upstream philosophy pages are linked, not copied.
- domain/ and .claude/skills/ are OKF v0.3 bundles (index.md, log.md, OKF frontmatter alongside BIM_MCP_study keys); `scripts/validate_okf.py` in CI.

## 0.2.0 — 2026-12-21

First batch of workflows ported from BIM_MCP_study (offline-tested only, not yet live-verified):

- element-query: `list_properties`, `find_elements`, `get_element_table` (SI units, per-cell errors, no widening of empty selection).
- floor-level-ordering: `get_stories` with name parsing and story-order consistency flag.
- zone-numbering: `preview_zone_numbering` (Tapir dryRun) and `apply_zone_numbering` (plan token, IsEditable gate, per-element results, read-back).
- wall-orientation-check: `check_wall_orientation` from Zone wallParts.
- element-coloring: `highlight_elements_by_value`, `clear_highlight`.
- model-consistency-checks: `check_duplicate_marks`, `check_zone_area_definitions`.
- Six domain files and six skills; in-memory fake Archicad for tests (53 tests).

## 0.1.0 — 2026-12-21

- Skeleton: MCP server on `multiconn_archicad`, gateway abstraction, tool policy registry.
- Tools: `list_archicad_instances`, `get_version_support`.
- Version matrix Archicad 25–29 (all `offline`), minimum Tapir 3.0.0.
- Public-safety scan script with a local untracked denylist.
- Skill `archicad-connect`.
