# Domain 目錄

建築作業的方法正本：SOP、法規、算式、檢核步驟。AI 執行工作流前必須先讀對應的 domain 檔；skill 與 domain 衝突時以 domain 為準。

- 回報數字或檢討結果時，寫出依據的 Domain 檔及步驟。
- 工具回傳缺少方法需要的欄位時，先停下來補資料，或說明資料不足。不可用一般知識補足。

## 格式：OKF v0.3

本目錄是一個 [Open Knowledge Format v0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md) bundle，目錄清單在 [index.md](index.md)，變更紀錄在 [log.md](log.md)。同時保留 BIM_MCP_study 的欄位，所以同一份檔案可以送 BIM_MCP_study，也可以送 [HJPLUS 台灣建築師知識庫](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB)。

每個條目的 frontmatter：

```yaml
---
type: Knowledge Entry                    # OKF 必填
title: "<與檔內 # 標題相同>"              # OKF，必須等於 H1
status: draft                            # OKF：draft | stable | deprecated
generated: { by: <actor>, at: "<RFC 3339>" }   # OKF：誰、何時寫的
verified:                                # OKF：實機或人工確認後才寫，by 用 human:<GitHub 帳號>
  - { by: "human:<handle>", at: "<RFC 3339>" }
sources:                                 # OKF：來源，每筆必有 resource
  - id: <key>
    resource: <URL>
    title: "<名稱>"
name: <kebab-case，與檔名相同>             # BIM_MCP_study
description: "<一句話：何時讀這份檔>"       # BIM_MCP_study / OKF
metadata:                                # BIM_MCP_study
  version: "1.0"
  created: "YYYY-MM-DD"
  updated: "YYYY-MM-DD"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline                  # offline | live-windows | live-macos | live-both
  related: []
  tags: []
---
```

規則：

- 新增、刪除或改名條目時同步更新 `index.md`，並在 `log.md` 記一筆。只修改內容不用記（看 git 紀錄）；舊紀錄不刪。`.claude/skills/` 與 `principles/` 的 `log.md` 相同。
- `metadata.verification` 升級（離開 `offline`）時，同時寫 `verified`，並把 `status` 改為 `stable`。
- 改了內容就更新 `generated.at`；之前的 `verified` 會自動失效（OKF §5.3），需要重新確認。
- 檢查：`python3 scripts/validate_okf.py`。
