---
type: Principle
title: "Skill 撰寫標準（Archwiz Bridge）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-30T00:00:00Z" }
sources:
  - id: bim-skill-standard
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/031580c0385384758ea2ee803b3df2fac58dfe5f/domain/skill-authoring-standard.md
    title: "BIM_MCP_study Skill 編寫規範 v1.0"
  - id: agentskills-spec
    resource: https://agentskills.io/specification
    title: "Agent Skills specification"
name: skill-authoring-standard
description: "Archwiz Bridge 的 skill 寫法：以上游規範為底，列出 description、本體結構、寫入關卡、和上游的差異與自動檢查。新增或修改 .claude/skills 下的 skill 時讀。"
---

# Skill 撰寫標準（Archwiz Bridge）

以上游的 Skill 編寫規範[^bim-skill-standard]為底。上游有的規則照做；不同或新增的地方列在「和上游不同的地方」。

建立或修改 skill 前，先照上游確認官方規格是否更新：Agent Skills 規格[^agentskills-spec]、[Best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)、[官方範例](https://github.com/anthropics/skills)。

方括號裡的代號（例如 `[desc-verb]`）是自動檢查的規則名稱，檢查失敗時的訊息會帶這個代號。

## Description

格式：

```text
動詞開頭描述功能。唯讀或會寫入。觸發條件：中文關鍵字、english keywords。
```

必須：

- 第三人稱動詞開頭（`Counts …`，不寫 `This skill …`）。`[desc-verb]`
- 寫出做什麼、什麼時候用；「什麼時候用」可由觸發條件承擔。
- 寫出 `Archicad`。`[desc-archicad]`
- 寫明唯讀或會寫入。唯讀寫 `Read-only`（只做暫時標色的寫 `does not change the model`）；會寫入的寫出 `confirmation`。`[desc-access]`
- 最後放「觸發條件：…。」，以「、」分隔，中文和英文關鍵字都要有。`[desc-trigger]`
- 第一個中文觸發詞在前 120 個字元內。`[desc-trigger-position]`
- 少於 1024 字元。`[desc-length]`

禁止：

- 列工具名稱。工具名稱寫在本體，觸發時才載入。`[desc-tools]`
- 第一人稱或第二人稱。
- 模糊語，例如「處理資料」「幫助使用者」。

## 本體結構

- `name` 用小寫英數與單一連字號，和資料夾同名。`GM_inject`、`GM_query` 是上游原名，是例外，不改名。`[name]`
- `# 標題` 之後寫方法來源：`Method: domain/<entry>.md`（多份寫 `Methods:`），或用上游的 `## Reference` 段落。`[method]`
- frontmatter 的 `sources` 至少一筆指向 domain 條目。`[sources]`
- 流程寫成編號步驟，放在 `## Steps`，或放在以子流程命名的段落。`[steps]`
- 用到需要 `port` 的工具之前，先寫 `archicad-connect`（或 `list_archicad_instances`）取得 port。`[port]`
- 工具名稱寫在用到它的步驟裡，名稱必須真的存在。`[tool-exists]`
- `## Rules` 或 `## Never` 是選用的，只放不寫就會做錯的規則。
- 有相關教訓時可加 `## Lessons Reference`。
- 本體少於 500 行。`[body-length]`
- 列入 `.claude/skills/index.md`。`log.md` 只記 skill 的新增、刪除與改名。`[index]`

## 與 Domain 的分工

- domain 是知識（法規、SOP、算式、例外、邊界）；skill 是編排（何時觸發、什麼順序、呼叫哪些工具、哪裡停下來）。兩者衝突時以 domain 為準。
- skill 引用 domain，不複製內容。一支 skill 可引用多份 domain，一份 domain 可被多支 skill 引用。
- 引用的 domain 檔必須存在。`[domain-exists]`
- 重複的判讀說明寫在 domain，skill 寫「遇到什麼情況、先讀哪一份的哪一段」。固定寫法是 ``read `domain/<entry>.md` section <段落標題原文>``，標題改名時檢查會抓到。`[domain-section]`
- skill 只能引用打包時帶得走的檔案（domain）。本體不寫 `principles/`、`docs/`、`src/`、`scripts/`、`tests/`、`live_tests/` 的路徑。`[self-contained]`

## 寫入類 Skill

用到寫入工具，或會改使用者檔案的 skill：

1. 先預覽（`preview_*` 或 dry-run），把預覽結果給使用者看。
2. 使用者確認後才套用。每一個會套用的步驟（包含只做一個元素的試做、校正），步驟內要在套用之前寫明 `After confirmation`（或 `After the user confirms`、「確認後」）。
3. 套用只交 `port` 與預覽給的 `plan_token`，寫入的就是預覽給使用者看過的內容；設定都在預覽時給，套用時再附上會被拒絕。例外只有需要使用者明確同意的旗標（`allow_expired`、`allow_delete`），同意後才在套用時帶。要改設定就重新預覽、重新確認。

第 1、2 點有自動檢查。`[write-gate]`

## 何時把 Domain 升級為 Skill

照上游，滿足任一即可：該 domain 被重複使用 3 次以上；流程涉及 3 個以上工具的特定順序；有明確的觸發關鍵字；流程有條件分支或驗證迴圈。

照上游，每支 skill 應屬於下列設計模式之一：Sequential Workflow、Iterative Refinement、Context-aware Tool Selection、Domain-specific Intelligence、Utility。上游沒有要求在 skill 內標示，本專案也不要求。

## 打包

打包後的 skill 要能獨立使用。`python scripts/build_plugin.py` 把引用到的 domain 檔複製到各 skill 的 `references/` 並改寫路徑；`plugin/` 不手改。

## 實機驗收

skill 不必寫驗收段落。實機測試放 `live_tests/`，結果記在 `docs/version-support.md`；方法本身的邊界寫在 domain。需要時可以在 skill 保留 `## Acceptance` 列出實機要看什麼，但它不代表已經驗收。

## 和上游不同的地方

| 上游 | 本專案 | 原因 |
|---|---|---|
| 格式含一句「說明何時使用」 | 可由觸發條件承擔，不強制另寫一句 | 要讓中文觸發詞落在前 120 字元，前面放不下第二句；和 Archicad 無關 |
| 必須有 `## Reference` 段落 | 標題下的 `Method:` 行即可，`## Reference` 也接受 | 同樣是連到 domain。放在步驟前面，AI 在呼叫第一個 Archicad 工具之前就看到要先讀哪一份 |
| 工具名稱放在 `## 工具` 表格 | 工具名稱寫在步驟裡，表格選用 | Archicad 的寫入工具是 `preview_*`／`apply_*` 成對，順序和 `plan_token` 本身就是步驟；另列表格等於多一份要同步的清單 |
| 範例 description 以中文敘述功能 | 功能句用英文，觸發詞中英並列 | 本 repo 的 skill 以英文撰寫、保留台灣在地用語；這是專案慣例，和 Archicad 無關 |
| 沒有要求寫出軟體名稱 | description 寫出 `Archicad` | 上游的 Revit skill 有許多同名或同主題，兩邊一起安裝時要分得出來 |
| 沒有要求寫明唯讀或寫入 | 寫明 | Archicad 的批次寫入常常不是一個復原步驟能退回，選 skill 時就要知道會不會改模型 |
| 沒有觸發詞位置要求 | 第一個中文觸發詞在前 120 字元 | 有些 AI 用戶端只顯示說明的前一百多個字元；和 Archicad 無關 |
| 沒有要求取得 port | 先取得 port | Archicad JSON API 每個執行中的實例各有一個 port，開兩個專案時選錯會讀寫到另一個專案 |
| 沒有寫入關卡要求 | 先預覽、確認後才套用 | 多數經 Tapir 的 Archicad 批次寫入不是原子操作，中途失敗會留下一部分，事前要讓使用者看過 |
| 每支至少一個 domain | 同上游；`archicad-connect` 例外 | 它只做連線與版本確認，沒有建築方法，性質接近上游的 Utility |
| `name` 為 kebab-case | 同上游；`GM_inject`、`GM_query` 例外 | 沿用上游原名 |
| frontmatter 只有 `name`、`description` 等 | 另有 `type`、`status`、`generated`、`sources` | 本 repo 的 skill 是 OKF v0.3 bundle；和 Archicad 無關 |
| 用 `skill-creator` 建立，`claude-md-sync` hook 驗證 | 不指定工具，以自動檢查驗證 | 本 repo 沒有這個 hook |

上游第 6 節是它自己現有 Skill 的待修清單，不適用。

## 自動檢查

`tests/test_skill_standard.py` 檢查本文件中帶代號的規則，隨 `pytest` 執行：

```bash
uv run --with pytest --with pyyaml --with markdown==3.7 pytest -q tests/test_skill_standard.py
```

frontmatter 格式與 index 連結另由 `scripts/validate_okf.py` 檢查。

暫時或固定的例外寫在該測試檔的 `EXCEPTIONS`，每筆附原因；例外的 skill 一旦符合，測試會要求移除那一筆。

## 人工清單

下列規則靠判斷，不做成檢查：

- [ ] 說得出做什麼、什麼時候用；沒有模糊語，沒有第一、二人稱
- [ ] 觸發詞是使用者真的會說的話
- [ ] 沒有複製 domain 的內容；重複的判讀說明已移到 domain
- [ ] `Rules`／`Never` 只留不寫就會做錯的項目
- [ ] 沒有宣稱工具做不到的能力；沒有未經實機或人工確認的「已驗證」
- [ ] 預覽後給使用者看的內容足以讓使用者決定要不要套用
