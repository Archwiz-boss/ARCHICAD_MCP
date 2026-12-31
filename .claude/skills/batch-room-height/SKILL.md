---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-zone-height-batch-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/zone-height-batch-archicad.md
    title: "Archwiz Bridge domain/zone-height-batch-archicad.md"
name: batch-room-height
description: Sets Archicad zone heights by keyword rules, unlinking zone tops. Writes after preview and confirmation. 觸發條件：房間高度、房高、批次房高、統一房高、zone height、room height。
---

# Batch zone height (Archicad)

Method: `domain/zone-height-batch-archicad.md`. Read it first. Reply style: `domain/reply-style-archicad.md`.

## Steps

1. `archicad-connect` → `port`; resolve the story with `get_stories`.
2. Rules are an ordered list, e.g. `[{"keywords": ["樓梯", "Stair"], "height_m": 3.2}]`, plus optional `default_height_m` for the rest. Ask only what the request lacks, once, with a suggestion.
3. `preview_zone_heights(port, story, rules, default_height_m)`.
4. Brief preview: story, changing zones counted by old → new height and rule, `unchanged` count, `skipped` by reason, and every zone with a top-link warning by number/name (it will be unlinked). Zone list on 「看明細」.
5. Ask for explicit confirmation; say the write unlinks linked zone tops and is not atomic (undo in Archicad).
6. After confirmation only: `apply_zone_heights(port, plan_token)`. Only those two arguments; a changed setting needs a new preview and confirmation. If refused, interrupted or unverified, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
7. Report `success`; if false, list `write_failed` and `read_back_mismatch` element by element. Relay `note`: Undo presses (every 100 zones are one undo step, so one Undo takes back only the last batch) and warnings (`domain/write-preview-archicad.md` 分批寫入與復原).

## Never

- Apply without a preview the user saw in this conversation.
- Call zone height "ceiling height" or "clear height".
- Re-preview and apply silently after a token mismatch; show the new preview first.
