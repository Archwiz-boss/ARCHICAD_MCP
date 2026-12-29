---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: domain-model-qa-archicad
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/domain/model-qa-archicad.md
    title: "Archwiz Bridge domain/model-qa-archicad.md"
name: qa-review
description: Reviews an Archicad model (overview plus user-picked checks) and lists findings. Read-only. 觸發條件：品質檢查、模型檢核、出圖前檢查、QA、model review。
---

# Model QA review (Archicad)

Method: `domain/model-qa-archicad.md`.

## Steps

1. `archicad-connect` → `port`.
2. `get_model_summary(port)` for the overview; point out obvious anomalies.
3. Ask which checks to run (default: duplicate marks, zone area definitions, sheet numbers).
4. Run each chosen tool as listed in the domain table, per story where the tool needs one.
5. Summarise: per check, the number of findings, the first GUIDs, unreadable counts; mark unrun checks as "not checked".

## Never

- Report a check as passed when it was not run or its data was unreadable.
