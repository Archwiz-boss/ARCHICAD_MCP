---
type: Principle
title: "QA 清單（Archwiz Bridge）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-qa
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/qa-checklist.md
    title: "BIM_MCP_study QA/QC Checklist"
name: qa-checklist
description: "Archwiz Bridge 提交與發布前的檢查清單：測試、OKF、公開安全、索引一致、版本證據與實機驗收。commit、發 release、改成公開前讀。"
---

# QA 清單（Archwiz Bridge）

對應上游 QA/QC 的分段方式[^bim-qa]，依本 repo 的實際組成調整。

## 每次 commit

- [ ] `uv run --with pytest --with pyyaml --with markdown==3.7 pytest -q` 全部通過
- [ ] `uv run --with pyyaml python scripts/validate_okf.py` 0 errors
- [ ] `python3 scripts/check_public_safety.py` 0 findings（本機要有 `.private-terms.txt`）
- [ ] 新增工具已登記 `tools/registry.py`，並寫進 README 工具表與對應 skill
- [ ] 新增 domain／skill／principle 已列入該目錄的 `index.md` 與 `log.md`
- [ ] 知識站已重新產生：`python scripts/gen_site.py`，`--check` 通過
- [ ] `CHANGELOG.md` 已記錄

## 發布版本

- [ ] `pyproject.toml` 與 `__init__.py` 版本一致
- [ ] stdio 啟動後 `tools/list` 與 `TOOL_POLICY` 一致
- [ ] `docs/version-support.md` 的驗證等級與 `versions.py` 一致，且每個非 offline 的版本都有證據列

## 實機驗收（每支工具、每個版本）

- [ ] 正常案例、空結果、錯誤案例各一
- [ ] 寫入工具：鎖定樓層（IsEditable 掉出）、逐筆失敗、read-back 不一致
- [ ] 記錄 Archicad 版本與 build、作業系統、Tapir 版本、日期、結果

## 改成公開 repo 前

- [ ] 全歷史掃描公開安全（不只目前版本）
- [ ] 無私有 add-on、客戶資料、內部系統的描述
- [ ] LICENSE、README、貢獻說明完整
