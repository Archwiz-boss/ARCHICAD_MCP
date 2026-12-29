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

Method: `domain/zone-height-batch-archicad.md`. Read it first.

## Steps

1. `archicad-connect` → `port`; resolve the story with `get_stories`.
2. Agree the rules with the user as an ordered list, e.g. `[{"keywords": ["樓梯", "Stair"], "height_m": 3.2}, {"keywords": ["機房"], "height_m": 4.5}]`, and whether a `default_height_m` applies to all other zones.
3. `preview_zone_heights(port, story, rules, default_height_m)`.
4. Show the user: resolved story, each planned zone (number/name, old → new height, rule), `unchanged` count, `skipped` with reasons, and every top-link warning.
5. Ask for explicit confirmation. Say the write unlinks linked zone tops and is not atomic (undo in Archicad). After apply: when `note` gives a number of times to press Undo, relay it (every 100 zones are one undo step, so one Undo takes back only the last batch). Relay any warning in `note` too (`domain/write-preview-archicad.md` section 分批寫入與復原).
6. After confirmation only: `apply_zone_heights(port, plan_token)`. Apply takes only `port` and `plan_token`; to change a setting, preview again and get a new confirmation. If apply is refused, interrupted, or its result cannot be verified, read `domain/write-preview-archicad.md` section 單次預覽與套用規則 and section 寫入中斷與結果不明.
7. Report `success`; if false, list `write_failed` and `read_back_mismatch` element by element.

## Never

- Apply without a preview the user saw in this conversation.
- Call zone height "ceiling height" or "clear height".
- Re-preview and apply silently after a token mismatch; show the new preview first.
