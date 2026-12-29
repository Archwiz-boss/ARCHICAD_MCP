---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: domain-guarded-batch-write-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/guarded-batch-write-archicad.md
    title: "Archwiz Bridge domain/guarded-batch-write-archicad.md"
name: guarded-batch-write
description: Batch-writes Archicad via Tapir only when no dedicated tool fits; trial run and confirmation first. 觸發條件：批次寫入、批次修改、批次移動、批次刪除、batch write、ExecuteCommands。
---

# Guarded batch write

Method: `domain/guarded-batch-write-archicad.md`.

## Steps

1. Look for a dedicated tool first. Use this skill only when none fits.
2. Use `list_archicad_instances` for the port and confirm the open project. Preview requires a saved project with a readable location. Tapir documents rollback tests on Archicad 27 and 29, and this project tested it on 28. On other versions, use a project copy the first time.
3. Get the element GUIDs with `find_elements`. Get parameter formats from tapir-archicad-mcp's schema tool if it is connected; never guess field names. To set a property back to its default or to undefined, send `valueStatus` (`Default` or `UserUndefined`) without `propertyValue`; to write a value, send `propertyValue` without `valueStatus` or with `Value`.
4. `preview_command_batch`. If it fails, report `failure` and fix the command. There is no token to apply. If the batch is refused because a `propertyValue` would be ignored, ask the user which of the two they mean; do not drop either one on your own.
5. Show the user the commands, the elements and the old and new values. Show `old.undefined` as 未定義, preserve literal `<Undefined>` text, and read `new_status` to distinguish restoring a default from setting a property to undefined. `trial_guid` identifies an element created temporarily by the preview and is invalid after rollback. The preview lists up to 100 elements and 100 property changes. The returned `commands` list contains command names. Review the full details in the original `commands` input parameter. If `elements_omitted` or `property_changes_omitted` is positive, tell the user the counts and list the omitted items before asking for confirmation, or split into batches of at most 100 entries per list and preview each batch again. If the answer has `new_elements`, tell the user which story the new elements will be on (name and index). `basis` says why: `written`, `current_story`, `elevation`, `owner_wall`, `owner_wall_command`, `owner_wall_changed`, `changed_in_batch`, `copy` or `unknown`. For doors and windows, name the host wall (`owner_wall_guid`) and its story. For `owner_wall_command`, say that the story is decided by the wall of command `owner_wall_command_index` and was not checked. When other commands of the batch, before or after, touch a new element (`changed_by_command_indexes`) or its host wall (`owner_wall_changed_by_command_indexes`), `story` is null: name all these commands and say that they decide the story, which was not checked. Where `story` is null, say that it could not be determined; do not guess. If a new wall has both `favoriteName` and `floorIndex`, warn that a relative story link in the favorite may put it on another story than the one shown (walls made from a favorite of a linked wall landed on the written story on Archicad 28; a favorite whose own `newCreationMode` is true was not tested). If a batch both changes the story of a wall and adds a door or window to it, put the wall change first: in the other order the door read back on the old story. If new elements go on a story that is not shown, suggest switching to it before the preview: Archicad can open a message and wait until the user presses 繼續 (Continue) themselves.
6. If `deletes` is not empty, show the full list of deletion targets, including omitted ones, before asking for explicit deletion approval. Set `allow_delete` only after that approval.
7. After confirmation: call `apply_command_batch(port, plan_token)`, with `allow_delete=true` only after the approval of step 6. It takes nothing else: the commands and `undo_name` are those of the preview, and sending them again is refused. Each preview is single-use. A change in project or server restart requires a fresh preview and confirmation. With `bound_to_current_story` true, ask the user to stay on the same story until the batch is applied. If apply is refused because the current story changed, ask whether the elements belong on the previewed story (switch Archicad back) or on the current one, then preview again. Write the story in every new element to avoid this; the field per command is in the domain file. If apply is refused because story elevations or a host wall changed, tell the user what the error names and preview again; never retry with the old token.
8. Check `verification` first. After a failure of the entire read-back, details such as `created` and `property_mismatch` may be absent. Report the details that are available, including mismatch reasons. For `written: true` with `verification: unverified`, report the incomplete read-back and include the batch response and recovery instructions. Ask the user to check the Undo menu for the batch before pressing Ctrl+Z. When the write result is unknown, ask them to inspect the model before previewing again. After a timeout, never send the batch again: ask the user to look for a message in Archicad and to check the model first. If `copies_not_checked` is present, say that the copies were requested but could not be listed or checked, and ask the user to look at them. The actual story of new elements is not checked after the write: say so, and ask the user to look at it in Archicad. Never report copies as verified, or as missing because their sources are in `no_visible_change`.

## Acceptance cases

- Preview a move of one element: its position is unchanged afterwards and the undo list has no new step.
- Apply the move, then Ctrl+Z once: the element is back.
- A batch whose second command fails leaves the first one undone.
- A property write with `valueStatus` `Default` or `UserUndefined` and a `propertyValue`, even an empty one, is refused by preview and apply, and the model is unchanged.
- A new wall without `floorIndex`, previewed on one story and applied on another, is refused and the model is unchanged. With `floorIndex` it is applied on that story.
- A new wall placed by `zCoordinate` is refused when the level of the story it goes on changed after the preview; renaming that story or changing another story's level does not refuse it.
- A new door in an existing wall lists the wall and its story; moving the wall after the preview refuses the apply.
- A new element has `story` null and names every other command of the batch, before or after, that moves it or its host wall or puts either on another story.
- A move with `copy: true` reports `copies_not_checked`, and the copy is not in `created`.
- A batch with DeleteElements is refused without `allow_delete`.
- Offline cases include duplicate and concurrent apply, server restart and project change, a timeout after dispatch, typed read-back of text and numbers, literal versus undefined values, default flags, read-back failure, and creation followed by deletion in the same batch. Repeat them in a disposable project for live testing.
