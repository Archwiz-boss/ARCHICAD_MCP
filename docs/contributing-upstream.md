# 回貢獻到 BIM_MCP_study

BIM_MCP_study 已經有 Archicad opt-in 的架構（`domain/archicad-*.md` 與 `archicad-skill-adapter` skill）。本 repo 的成果可以這樣送回去：

| 本 repo 的內容 | 在 BIM_MCP_study 的位置 | 注意 |
|---|---|---|
| 跨平台的作業方法 | `domain/*.md` | 方法本身不綁 Archicad 時才送；frontmatter 照 `domain/frontmatter-standard.md` |
| Archicad 專屬方法 | `domain/archicad-*.md` | 更新 `archicad-portability-matrix.md` 的驗證狀態 |
| Revit→Archicad 對照 | `archicad-skill-adapter` 的 references | 名詞、單位、能力落差 |
| 工具本身 | 不送 | BIM_MCP_study 的工具層是 Revit add-in，本 repo 的工具以依賴方式提供 |

## 流程

1. 在本 repo 完成並實機驗證（見 `docs/version-support.md`）。
2. 在 BIM_MCP_study 的 fork 開 branch，只放上表中的文件。
3. 在 BIM_MCP_study 執行它的 QA/QC（`scripts/verify-qaqc.ps1 -SkipBuild -SkipDeploy`），domain 數量有變時同步它要求的計數。
4. 送 PR 時說明驗證所用的 Archicad 版本與作業系統。

domain 檔內不要寫本 repo 的路徑，才能原樣搬過去。
