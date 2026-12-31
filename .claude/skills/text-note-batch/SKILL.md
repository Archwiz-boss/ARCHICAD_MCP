---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-text-batch-edit-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/text-batch-edit-archicad.md
    title: "Archwiz Bridge domain/text-batch-edit-archicad.md"
name: text-note-batch
description: Edits or moves Archicad texts, also on named layouts or worksheets. Writes after preview and confirmation. 觸發條件：批次文字、批次移動文字、取代附註、圖冊文字、工作圖文字、batch text、move text notes。
---

# Batch text edit (Archicad)

Method: `domain/text-batch-edit-archicad.md`. Read it first. Read `domain/reply-style-archicad.md` for the reply style.

Model texts are the default. Use the section "Layouts and worksheets" only when the user names the pages.

## Steps

1. `archicad-connect` → `port`. The floor plan or the 3D window has to be in front; from a layout, worksheet or other window the preview refuses.
2. Take `search`, `replace` and/or `move_dx_m` / `move_dy_m`, `story` (without it: every story of the project) and case sensitivity (default: ignored) from the request; ask only what is missing, once.
3. `preview_text_edits(port, search, replace, move_dx_m, move_dy_m, story, case_sensitive)`.
4. Show a brief preview: `scope` and `window`, number of texts, every distinct old → new content (identical ones grouped with a count), the common shift, and `skipped` counts by reason (autotext, hotlinked, not editable, unreadable). Every text with its positions comes on 「看明細」.
5. State the limit: model Text elements only, not texts on layouts, worksheets or other windows, and no Labels.
6. When content is replaced, pass on what `note` says about formatting before asking: paragraph indents and tab stops are cleared, every paragraph gets the alignment and line spacing of the whole text, formatting of single words is lost, and Tapir cannot tell which texts have indents or tab stops. Give the number of texts with several paragraphs. A move alone keeps the formatting.
7. Ask for explicit confirmation; the write is not atomic (undo in Archicad).
8. After confirmation only: `apply_text_edits(port, plan_token)`. Apply takes only `port` and `plan_token`; a changed setting needs a new preview and confirmation. If apply is refused, interrupted or unverified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
9. Report `success`; if false, list `write_failed` and `read_back_mismatch`. When `note` gives a number of times to press Undo, relay it (every 100 texts are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).

## Layouts and worksheets

The steps above apply, with these differences (`domain/text-batch-edit-archicad.md` section 指定圖冊頁或工作圖). Offline-tested only: say so.

1. Have the user name every page. Pass `layouts` and/or `worksheets` as lists of numbers, names or GUIDs (`get_layout_book` lists the layouts), and no `story`. There is no "all layouts". If a page is not found or ambiguous, show the candidates and let the user choose.
2. Any window can be in front; none is switched. Tapir 3.2.0 or later is needed. Master layouts are refused: explain that their texts show on every layout that uses them.
3. A page that cannot be read refuses the whole preview. Ask the user to open that page once in Archicad, then preview again.
4. `move_dx_m` / `move_dy_m` are paper metres on a layout (0.001 = 1 mm on the sheet) and worksheet metres on a worksheet. State the unit in the preview; ask only if the user's figure is ambiguous.
5. Before asking for confirmation, pass on every line of `read_first`: the pages, how many texts change, how many do not and why, and that paragraph indents and tab stops cannot be read, so nobody knows which of these texts have them, and replacing clears them. Do not shorten this to "no indents".
6. Texts in `skipped` have to be changed by hand in Archicad. Never tell the user that a page is finished while `not_changed` or `unreadable_match_unknown` is above 0.
7. After the apply, report per page from `pages`, then `write_failed` and `read_back_mismatch`. "Unchanged, whatever Archicad answered" is a failure. Do not apply or retry on your own: preview again and get a new confirmation.
8. The number of undo steps is not known. Relay `note`; do not say that one Undo is enough.

## Never

- Choose, guess or add a page the user did not name.
- Use the GUID of a page as an element GUID in any other tool or command: it can end Archicad 28.
- Apply without a preview the user saw in this conversation.
- Rewrite a text whose content contains autotext.
- Treat `search` as a regular expression.
