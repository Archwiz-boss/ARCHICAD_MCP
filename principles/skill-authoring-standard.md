---
type: Principle
title: "Skill 撰寫標準（Archwiz Bridge）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-skill-standard
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/skill-authoring-standard.md
    title: "BIM_MCP_study Skill 編寫規範 v1.0"
  - id: agentskills-spec
    resource: https://agentskills.io/specification
    title: "Agent Skills specification"
name: skill-authoring-standard
description: "Archwiz Bridge 的 skill 寫法：description、本體結構、與 domain 的關係、OKF 欄位與驗收段落。新增或修改 .claude/skills 下的 skill 時讀。"
---

# Skill 撰寫標準（Archwiz Bridge）

以上游的 Skill 編寫規範[^bim-skill-standard]為基礎，以下只列本 repo 的規則與差異。

## Frontmatter

- `name`：小寫英數與單一連字號，與資料夾同名。
- `description`：第三人稱動詞開頭，寫「做什麼」和「何時用」，附中英文觸發詞，1024 字元內。
- **description 不列工具名稱**（工具改名時 description 會劣化；工具放本體）。這點與上游一致。
- OKF 欄位：`type: Skill`、`status`、`generated`、`sources`（至少指向對應的 domain 條目）。

## 本體結構

1. 一句話指出方法來源：`Method: domain/<entry>.md`。
2. `## Steps`：編號步驟，第一步取得 port（`archicad-connect`），寫入類步驟明寫「使用者確認後才」。
3. `## Rules` 或 `## Never`：只放會出錯的規則，不重述 domain。
4. `## Acceptance`（新工具必備）：實機驗收要看什麼，作為 `docs/version-support.md` 的檢查項目。

## 與 domain 的分工

- 方法、公式、例外、邊界寫在 domain；skill 只寫工具順序與停止條件。
- skill 用英文為主，保留台灣在地用語作觸發詞；domain 以繁體中文為主。

## 檢查清單

- [ ] `name` 與資料夾同名，已列入 `.claude/skills/index.md`，`log.md` 有紀錄
- [ ] description 無工具名稱、有觸發詞
- [ ] 第一步取得 port；寫入步驟有確認關卡
- [ ] 指向的 domain 條目存在
- [ ] `python3 scripts/validate_okf.py` 通過
