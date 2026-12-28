---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: domain-guarded-batch-write-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/guarded-batch-write-archicad.md
    title: "ARCHICAD_MCP domain/guarded-batch-write-archicad.md"
name: guarded-batch-write
description: Runs a batch of Tapir write commands (create, modify, move, delete elements; layers, properties, classifications) that no dedicated tool covers, as a trial run Archicad rolls back, then as one undo step after confirmation, with read-back. Use for 批次寫入, 批次修改, 批次移動, 批次刪除, batch write, ExecuteCommands.
---

# Guarded batch write

Method: `domain/guarded-batch-write-archicad.md`.

## Steps

1. Look for a dedicated tool first. Use this skill only when none fits.
2. `list_archicad_instances` for the port. Rollback is documented as tested on Archicad 27 and 29 only; on other versions advise a copy of the project the first time.
3. Get the element GUIDs with `find_elements`. Get parameter formats from tapir-archicad-mcp's schema tool if it is connected; never guess field names. To set a property back to its default or to undefined, send `valueStatus` (`Default` or `UserUndefined`) without `propertyValue`; to write a value, send `propertyValue` without `valueStatus` or with `Value`.
4. `preview_command_batch`. If it fails, report `failure` and fix the command. There is no token to apply. If the batch is refused because a `propertyValue` would be ignored, ask the user which of the two they mean; do not drop either one on your own.
5. Show the user the commands, the elements and the old and new values. Wait for confirmation.
6. If `deletes` is not empty, name what will be deleted and ask for that approval explicitly before setting `allow_delete`.
7. `apply_command_batch` with the same commands, `undo_name` and `plan_token`.
8. Report `created_but_missing`, `deleted_but_present`, `property_mismatch` (with its `reason` when given) and `no_visible_change`. Tell the user one Ctrl+Z undoes the batch.

## Acceptance cases

- Preview a move of one element: its position is unchanged afterwards and the undo list has no new step.
- Apply the move, then Ctrl+Z once: the element is back.
- A batch whose second command fails leaves the first one undone.
- A property write with `valueStatus` `Default` or `UserUndefined` and a `propertyValue`, even an empty one, is refused by preview and apply, and the model is unchanged.
- A batch with DeleteElements is refused without `allow_delete`.
