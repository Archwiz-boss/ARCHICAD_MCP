---
type: Skill
status: draft
generated: { by: claude-code/claude-fable-5-2, at: "2027-01-01T00:00:00Z" }
sources:
  - id: domain-height-ratio-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/height-ratio-archicad.md
    title: "Archwiz Bridge domain/height-ratio-archicad.md"
name: height-ratio-review
description: Checks and draws height ratio for an Archicad site in Taiwan; no verdict. Draws after preview and confirmation. 觸發條件：高度比、陰影圖、斜線圖、面前道路、道路陰影、3.6、斜線、建築線、height ratio、front road、road shadow。
---

# Height ratio review (Archicad)

Method: `domain/height-ratio-archicad.md`. Replies and questions: `domain/reply-style-archicad.md`. Every figure is data for the architect to judge, not a code verdict.

## Steps

1. Ask in one message what is not settled; never assume any of these:
   - Is the site in a volume-controlled district (實施容積管制地區)?
   - Which 1.5 rule: 第 14 條 `H ≤ 1.5W + 6`, the opposite-boundary ratio of a local ordinance, both, or neither? For the ratio rule, which ratio?
   - How the site and roads are drawn: a fill over each front road (preferred) and a fill, Zone or slab for the site, or boundary lines, or coordinates.
   - The legal width of each road.
   - The site ground level, and the height or top elevation of each building part (the user decides what counts toward height, 第 1 條第 9 款).
2. Shapes by GUID need `archicad-connect` → `port`. With coordinates only, no connection is needed.
3. Call `check_height_ratio(site, roads, parts, port)` first without `roads_confirmed`. It checks nothing and returns the roads read from the shapes. A road drawn as several fills goes in `fills`; if the tool refuses because some fills are apart, show which and how far, and ask whether they are one road. Do not drop a fill to get past the refusal. Any other refusal about the drawing (a fill too far into the site, two roads on one site edge, a gap in the frontage, a side that runs away, a possible corner cut) is a question for the user too: relay the places it names and do not work around it.
4. Show the roads for confirmation: site-side line, opposite boundary, least / mean width with places, `length_actual` and `length_to_corner_meet`, segments taken as corner cuts (`chamfers`), short end pieces left out (`left_out`), `straightened` if the line bends, `merged_fills` (how many fills were joined and the widest gap closed), and every warning. Say that a width measured from shapes is not the legal road width. Ask which roads to exclude (第 8 條 existing lane under 7 m) and whether a road is special under 第 14 條第 1 項各款; the user states these, the tool does not decide.
5. Relay the width question for all roads together. A provisional width still needs the user's choice, even after road confirmation. Pass their `legal_width` or `width_basis` (`least`, `mean`, or `whole_mean` when available), then call again with `roads_confirmed: true`, `volume_control`, `method_15`, and `ratio`. For 臺北市土管第 13 條 pass `centre_depth_m` 11 (site up to 500 ㎡) or 12.
6. Report briefly, citing the Domain step: zones per road with areas; per part the worst point of each rule (allowed, actual, margin, coordinates); `art14_para2` per piece lists every road under 7 m whose 9 m strip it reaches; per road `As`, `L`, `Sw`, limit, margin, deepest shadow and whether it passes the opposite boundary. Give `shadow_whole_building` too when it differs. Details on request.
7. Always relay: roads marked `estimated_from_shapes`; `differs_from_knowledge_base`; equal-width warnings; `nothing_to_check` (no part lay on the site, so nothing passed); the `applies` notes of 第 14 條 and 第 164 條; and `not_checked` (第 15、19、23、24 條 are not calculated).

## Drawings (only when asked)

1. After step 6, offer the shadow plan and the sections. Ask once: worksheet name and ID, and scale (default 1:200). Lines get their colours and line types by themselves (Domain section 圖面設定); pass `pens`, `line_types` or `shadow_fill` only when the user names some.
2. `preview_height_ratio_drawings(port, name, reference_id, ...)` with exactly the confirmed arguments of `check_height_ratio`. No `plan_token` means a question is open: ask the user, do not answer it. Resolve `name_conflicts`.
3. Brief preview: worksheet, sections and their roads, fills, lines, texts, the pens and line types in `styles`, every line of `style_notes`, `road_outline`, `roads_without_section`, `simplified`, the worst points and the shadow table. Say that Undo leaves an empty worksheet.
4. After the user confirms: `apply_height_ratio_drawings(port, plan_token)`, nothing else. Relay `unconfirmed`, `not_in_worksheet`, `on_hidden_layer`, `misplaced_fills`, `misplaced_lines`, `misplaced_texts`, `read_back.not_compared` and the Undo count in `note`. If refused or interrupted, read `domain/write-preview-archicad.md` sections 單次預覽與套用規則, 寫入中斷與結果不明.
5. Ask the user to set the worksheet to the same scale in Archicad; the tool cannot. Offer `viewport-arrangement` to place it.

Drawing lines into an elevation is not supported; see the Domain section 直接畫在立面圖上.

## Never

- Say the design complies or does not comply with the code; report whether each figure is within its formula.
- Fill in the district, the 1.5 rule, the ratio, a legal width or a height yourself.
- Skip the road confirmation, or treat a width measured from a fill as the legal width.
