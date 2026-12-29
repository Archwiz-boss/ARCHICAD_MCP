---
okf_version: "0.3"
title: Archwiz Bridge 原則與治理
description: Archwiz Bridge 的核心原則、skill 撰寫標準、工具能力邊界、session 防呆、QA 清單與正反教材；設計新工具或 skill 前先讀。
license: MIT
---

# 原則

* [Archwiz Bridge 原則](archicad-mcp-principles.md) - 繼承自 BIM_MCP_study 的原則與 Archicad 特有原則

# 撰寫與邊界

* [Skill 撰寫標準（Archwiz Bridge）](skill-authoring-standard.md) - description、本體結構、寫入關卡、與上游的差異、自動檢查
* [工具能力邊界（Archicad）](tool-capability-boundary.md) - JSON API 與 Tapir 的已知陷阱與降級方式
* [Session 防呆：狀態重新錨定（Archicad）](session-context-guard.md) - port、專案、樓層、選取的重新確認

# 品質

* [QA 清單（Archwiz Bridge）](qa-checklist.md) - commit、發布、實機驗收、改公開前的檢查
* [Lessons Learned（Archicad）](lessons.md) - 確認有效的做法
* [Anti-Lessons（Archicad）](anti-lessons.md) - 看起來對、其實不能用的結果
