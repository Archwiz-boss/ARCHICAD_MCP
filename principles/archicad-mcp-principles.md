---
type: Principle
title: "Archwiz Bridge 原則"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-claude-md
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/CLAUDE.md
    title: "BIM_MCP_study CLAUDE.md（AI Guard Rails）"
  - id: bim-philosophy
    resource: https://shuotao.github.io/REVIT_MCP_study/docs/BIM_MCP/reference/philosophy-22-propositions.html
    title: "BIM_MCP_study 二十二條命題"
  - id: bim-three-constitutions
    resource: https://shuotao.github.io/REVIT_MCP_study/docs/BIM_MCP/reference/three-constitutions.html
    title: "BIM_MCP_study 三部憲法"
name: archicad-mcp-principles
description: "Archwiz Bridge 的核心原則：繼承 BIM_MCP_study 的哪些原則、補上哪些 Archicad 特有原則。設計新工具、新 skill 或判斷能不能宣稱支援時先讀。"
---

# Archwiz Bridge 原則

## 繼承自 BIM_MCP_study

以下原則照上游執行，理念的完整論述請看上游原文[^bim-philosophy][^bim-three-constitutions]，本 repo 不複製。

1. **三層分工**：domain 定義方法，skill 編排工具，tool 只做一件事。skill 與 domain 衝突時以 domain 為準。
2. **資料誠實**：回答裡的每個 GUID、名稱、數量、面積都必須來自本輪的工具回傳，不從記憶或上一輪補[^bim-claude-md]。
3. **狀態重新錨定**：依賴目前專案、樓層、選取的動作，本輪先重新查詢再執行，見 [session-context-guard](session-context-guard.md)。
4. **寫入可逆且先預覽**：改模型前先 dry-run，使用者確認後才寫入。
5. **不繞過 MCP**：不自己組 JSON 直接打 Archicad 的 API 連接埠；缺工具就補正式的工具。
6. **限制隨工作一起傳遞**：委派給 subagent 時，把適用的限制寫進委派訊息，對方看不到你的 system prompt。

## Archicad 特有

7. **只靠 Archicad + Tapir 就要能用**：本 repo 不得依賴任何私有 add-on。需要私有能力的功能不放在這裡。
8. **公開安全優先**：任何追蹤中的檔案都不得出現客戶、專案代號、內部主機、個人路徑。每次 commit 前跑公開安全掃描。
9. **沒有實機證據就不宣稱支援**：版本與工具的驗證等級以實機紀錄為準；離線測試只能稱為 offline。分級（A／B／C）是路由判斷，不是驗證結果。
10. **多版本是預設**：Archicad 25–29、Windows 與 macOS 都是目標。指令在特定版本才有的限制要寫在工具或 domain 裡，不要讓使用者踩到才知道。
11. **候選不是結論**：自動判定（例如牆內外）只輸出候選，不自動修正模型。
12. **Zone 面積不是送審面積**：Zone 面積只能做初期量體檢核，不得作為建照面積依據。
