---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-text-batch-edit-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/text-batch-edit-archicad.md
    title: "Archwiz Bridge domain/text-batch-edit-archicad.md"
name: text-note-batch
description: Finds Archicad Text elements whose content contains a string (optionally on one story) and replaces that string and/or moves them by a metre offset, with a computed preview, user confirmation, editable-only writes and read-back of text and position. Texts with autotext are moved but never rewritten. Use for 批次文字, 批次移動文字, 取代附註, batch text, move text notes.
---

# Batch text edit (Archicad)

Method: `domain/text-batch-edit-archicad.md`. Read it first.

## Steps

1. `archicad-connect` → `port`.
2. Agree with the user: `search`, and `replace` and/or `move_dx_m` / `move_dy_m`, optional `story`, case sensitivity.
3. `preview_text_edits(port, search, replace, move_dx_m, move_dy_m, story, case_sensitive)`.
4. Show the user each planned text (old → new text, old → new position), and `skipped` with reasons (autotext, hotlinked, not editable).
5. State the scope limit: model Text elements only, not Layout texts or Labels.
6. Ask for explicit confirmation; the write is not atomic (undo in Archicad).
7. After confirmation only: `apply_text_edits(port, search, plan_token, replace, move_dx_m, move_dy_m, story, case_sensitive)` with the same arguments.
8. Report `success`; if false, list `write_failed` and `read_back_mismatch`. When `note` gives a number of times to press Undo, relay it: every 100 texts are one undo step, so one Undo takes back only the last batch. Also relay any warning in `note` about refused batches or unknown results.

## Never

- Apply without a preview the user saw in this conversation.
- Rewrite a text whose content contains autotext.
- Treat `search` as a regular expression.
