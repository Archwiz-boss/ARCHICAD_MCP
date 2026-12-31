---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-text-batch-edit-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/text-batch-edit-archicad.md
    title: "Archwiz Bridge domain/text-batch-edit-archicad.md"
name: text-note-batch
description: Replaces or moves Archicad model Text elements only, not Labels. Writes after preview and confirmation. 觸發條件：批次文字、批次移動文字、取代附註、batch text、move text notes。
---

# Batch text edit (Archicad)

Method: `domain/text-batch-edit-archicad.md`. Read it first.

## Steps

1. `archicad-connect` → `port`. The floor plan or the 3D window has to be in front; from a layout, worksheet or other window the preview refuses.
2. Agree with the user: `search`, and `replace` and/or `move_dx_m` / `move_dy_m`, optional `story` (without it: every story of the project), case sensitivity.
3. `preview_text_edits(port, search, replace, move_dx_m, move_dy_m, story, case_sensitive)`.
4. Show the user each planned text (old → new text, old → new position), and `skipped` with reasons (autotext, hotlinked, not editable, unreadable).
5. State `scope` and `window` from the preview, and the limit: model Text elements only, not texts on layouts, worksheets or other windows, and no Labels.
6. When content is replaced, pass on what `note` says about formatting before asking: paragraph indents and tab stops are cleared, every paragraph gets the alignment and line spacing of the whole text, formatting of single words is lost, and Tapir cannot tell which texts have indents or tab stops. Give the number of texts with several paragraphs. A move alone keeps the formatting.
7. Ask for explicit confirmation; the write is not atomic (undo in Archicad).
8. After confirmation only: `apply_text_edits(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
9. Report `success`; if false, list `write_failed` and `read_back_mismatch`. When `note` gives a number of times to press Undo, relay it (every 100 texts are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Never

- Apply without a preview the user saw in this conversation.
- Rewrite a text whose content contains autotext.
- Treat `search` as a regular expression.
