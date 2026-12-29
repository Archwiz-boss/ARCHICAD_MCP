# Directory Update Log

## 2026-12-30
* **Update**: walking-egress-review now follows designated-exits-only behaviour (`exit_doors`, `exits` basis reporting, `undesignated_exterior_doors` review, and candidate-door prompts on no-exit or duplicate-ID errors; offline tests).

## 2026-12-29
* **Update**: excel-to-legend no longer treats refused lines and texts as proof that there is nothing to undo; the batch write skills relay that a batch refused completely can mean more undo steps (judged from the source code of Tapir, not reproduced live; offline tests).
* **Update**: curtain-wall and cad-floor-grid-align no longer treat a refused write as proof that nothing changed (judged from the source code of Tapir, not reproduced live); view-category-visibility goes back one name per run (offline tests).
* **Update**: curtain-wall and cad-floor-grid-align do not ask for Undo when nothing was written (offline tests).
* **Update**: view-category-visibility goes back in two runs when layer names contain each other; facade-generation says that a pre-release version of Tapir counts as unreadable (offline tests).
* **Update**: facade-generation needs Tapir 3.2.0 or later and says why; the refusal of older versions has offline tests only.
* **Update**: the batch write skills relay how many times to press Undo when a write went out in several batches; view-category-visibility says that undo does not take layer visibility back and how to go back; excel-to-legend says that the empty worksheet stays (tested on Archicad 28 with Tapir 3.2.0).
* **Update**: detect-clashes says that crossing walls joined by Archicad are not listed.
* **Update**: auto-dimension follows the live retest on Archicad 28 with Tapir 3.2.0 and relays how many times to press Undo when more than 50 walls were written.
* **Update**: auto-dimension reports dimensions that were created but not checked as no success, with walls and reasons (offline tests).
* **Update**: auto-dimension shows the expected dimension values before confirmation, names composite walls and unknown values, and reports `verification` after the values were read back (offline tests).
* **Update**: the single-use write skills follow the live retest on Archicad 28 with Tapir 3.2.0; auto-dimension warns that composite walls are dimensioned by their core thickness and asks for a check of the values.
* **Update**: GM_inject handles refusals when a field to write changed since the preview or cannot be read (offline tests).
* **Update**: cad-floor-grid-align, dwg-column-import, dwg-beam-import, facade-generation, viewport-arrangement and auto-dimension say that duplicates added after the preview are not refused.
* **Update**: guarded-batch-write follows the live retest on Archicad 28 with Tapir 3.2.0: story elevations, host walls and other commands of the same batch are checked live, and a batch should change the story of a wall before it adds a door to it.
* **Update**: guarded-batch-write says that the actual story of new elements is not checked, and warns about walls with both a favorite and a written story.
* **Update**: guarded-batch-write names all commands that decide the story of new elements when other commands of the same batch, before or after, change them or their host wall (offline tests).
* **Correction**: the 2026-12-28 entry saying that the sill height is checked live for every anchor claims too much. Only windows in straight walls were checked on Archicad 28, with six anchor settings and a wall one story below the zone; doors, slanted walls and walls whose top is linked to the story above were not.

## 2026-12-28
* **Update**: the seven dedicated single-use write skills give every setting at preview, and relay the confirmed, unknown and unsent counts when a write breaks off (offline tests).
* **Update**: guarded-batch-write names the host wall of new doors and windows, says when a wall created in the same batch decides their story, and handles refusals after story elevations or a host wall changed (offline tests).
* **Update**: guarded-batch-write follows the live results on Archicad 28: copies are reported as not checked, and a hidden story can make Archicad wait for the user.
* **Update**: guarded-batch-write tells the user the story of new elements and handles the refusal after a story switch.
* **Update**: model-consistency-checks no longer calls differing zone areas a missing area definition; element-query and floor-level-ordering limit the unit statements to what was tested.
* **Update**: smoke-exhaust and quantity-takeoff read the `reason` and `height_unknown` of `other_story_openings`; the sill height is checked live for every anchor.
* **Update**: smoke-exhaust tells an unknown band area from zero and reports the known part; it and quantity-takeoff report `other_story_openings`.
* **Update**: smoke-exhaust takes the zone top from Archicad, floor thickness included, and says what is null when it cannot be read.
* **Update**: quantity-takeoff, building-compliance, smoke-exhaust and fire-safety-check say that `same_zone_both_sides` is a list to check, not proof that an opening was counted.
* **Update**: quantity-takeoff, building-compliance, smoke-exhaust and fire-safety-check list the openings with the same zone on both sides for the user to check.
* **Update**: model-consistency-checks says that the other side of an unreadable zone can still hold a valid number.
* **Update**: GM_query reports `properties_unavailable` and `not_available_fields`; model-consistency-checks names the side that is not available.
* **Update**: threshold-opening-takeoff asks the user to check openings with the same zone on both sides.
* **Update**: skills follow the quoted labels, `not_available`, certificate `conflicts` and the area property warning.
* **Update**: guarded-batch-write keeps `propertyValue` out of writes with `valueStatus` `Default` or `UserUndefined`.
* **Update**: element-coloring shows empty values in deep purple.
* **Update**: skills that read property values report unreadable values apart from empty ones; element-query, element-coloring and floor-level-ordering follow the undefined wording, `exact_values` and unknown story numbers.
* **Update**: floor-level-ordering and element-query say that results are in metres while Archicad's screens follow the working units.

## 2026-12-27
* **Update**: element-query, element-coloring, floor-level-ordering and model-consistency-checks follow the fixes from the first live test batch (undefined values, shown story numbers, legend numbers, ambiguous property references).

## 2026-12-23
* **Update**: quantity-takeoff, scaffold-takeoff and building-compliance settle overlapping zones before totals.

## 2026-12-22
* **Update**: Skills follow 0.18.0 (passages, worksheet layer, window in front, zone layers).
* **Update**: Skills follow the fixes from the Archicad 28 live run (building material for columns, hidden-layer warnings, curtain wall route, layout overlaps).
* **Update**: building-compliance, fire-safety-check, detect-clashes, GM_query and dwg-column-import point to the new domain entries.
* **Creation**: project-standards-review, zone-contents.
* **Creation**: guarded-batch-write.

## 2026-12-21
* **Creation**: Batch 3f: view-category-visibility, excel-to-legend, dwg-column-import, dwg-beam-import, excel-workbook-update.
* **Creation**: Batch 3e: curtain-wall, facade-generation, walking-egress-review.
* **Creation**: Batch 3d: GM_query, GM_inject.
* **Creation**: Batch 3c: beam-slab-alignment, ifc-structural-sync, cad-floor-grid-align.
* **Creation**: Batch 3b: family-inventory-cleanup, batch-material, mep-settings-curation.
* **Creation**: Batch 3a: smoke-detector-check, tall-partition-index, finish-schedule-governance, qa-review.
* **Creation**: Batch 2e: sheet-management, viewport-arrangement, wall-section-batch, auto-dimension.
* **Creation**: Batch 2d: batch-room-height, text-note-batch.
* **Creation**: Batch 2c: building-compliance, smoke-exhaust, parking-check, fire-safety-check.
* **Creation**: Batch 2b: quantity-takeoff, partition-takeoff, scaffold-takeoff.
* **Creation**: Batch 2a: detect-clashes, threshold-opening-takeoff.
* **Update**: All skills carry OKF v0.3 frontmatter (`type: Skill`, `status: draft`, `generated`, `sources`).
* **Creation**: archicad-connect, element-query, floor-level-ordering, zone-numbering, wall-orientation-check, element-coloring, model-consistency-checks.
