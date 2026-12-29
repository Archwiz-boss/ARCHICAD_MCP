# 發佈與送件步驟（草稿）

把 Archwiz Bridge 做成 `.mcpb` 檔，放在本 repo 的 GitHub Release，再登記到 MCP 官方登記處，名稱是 `net.archwiz/bridge`。這份是草稿：repo 還沒改名、沒有 Release、也還沒送件。PyPI 這次不做。

格式依據（送件前先看有沒有更新，登記處目前是預覽版）：

- [server.json 的 MCPB 規定](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx)
- [網域驗證](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/authentication.mdx)
- [MCPB manifest](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)

## 步驟

| # | 誰做 | 做什麼 |
|---|---|---|
| 1 | 擁有者 | 決定 repo 的新名稱，在 GitHub 改名。舊名稱之後不要拿去開新的 repo，否則舊網址不再轉址。 |
| 2 | 維護者 | 依下方「repo 改名後要換的地方」更新網址，重新產生知識站，跑四項檢查。 |
| 3 | 擁有者 | 在 repo 設定開啟 Private vulnerability reporting，`SECURITY.md` 的回報連結才有用。 |
| 4 | 擁有者 | 決定發佈的版本號。登記處的每個版本號只能用一次，送出後內容不能改。 |
| 5 | 維護者 | 更新版本號（位置見下方），把 `CHANGELOG.md` 的 Unreleased 改成該版本，合併到 `main`。 |
| 6 | 維護者 | 從要發佈的那個 commit 打包：`python scripts/build_mcpb.py <工作區外的資料夾>`，再用 `npx @anthropic-ai/mcpb validate mcpb/manifest.json` 檢查。 |
| 7 | 維護者 | 在真正的 AI 用戶端安裝這個 `.mcpb`，確認能啟動並列出 75 支工具。 |
| 8 | 擁有者 | 建立 tag 與 GitHub Release，上傳 `.mcpb`。上傳後不要替換檔案，要改就出新版本。 |
| 9 | 維護者 | 從 Release 下載剛上傳的檔案，依「填寫 server.json」填好網址與雜湊。 |
| 10 | 擁有者 | 依官方文件完成 `archwiz.net` 的網域驗證與登入。DNS 方式的 TXT 紀錄要放在網域本身，不是子網域。金鑰由擁有者自己產生與保管，不進 repo，也不交給 AI 或其他人。 |
| 11 | 擁有者 | 用官方的 `mcp-publisher` 送出 `server.json`。它的 `validate` 指令也會把內容傳到登記處，準備好要送件再執行。 |
| 12 | 維護者 | 到登記處查 `net.archwiz/bridge`，核對名稱、版本、網址與雜湊。 |

## 圖示

已加入，來源是擁有者提供的 Archwiz LOGO，原樣縮成 512×512，沒有改圖案或顏色。同一張圖放兩處，要換就一起換（測試會檢查兩者相同）：

- `mcpb/icon.png`：包進 `.mcpb`，由 `mcpb/manifest.json` 的 `icon` 引用。
- `docs/img/icon/archwiz-bridge-512.png`：隨知識站發布，由 `server.json` 的 `icons` 引用。送件前先確認這個網址打得開。

## 填寫 server.json

`server.json` 裡 `TODO-` 開頭的都是暫位字樣。雜湊的暫位值刻意不符合格式，沒填就送會被擋下。

1. `packages[0].identifier`：Release 裡 `.mcpb` 檔的下載網址，格式是 `https://github.com/<帳號>/<repo>/releases/download/<tag>/<檔名>.mcpb`。用改名後的 repo 名稱，不要靠轉址。
2. `packages[0].fileSha256`：對下載回來的檔案計算 SHA-256，填 64 個小寫十六進位字元。

   ```bash
   openssl dgst -sha256 <檔名>.mcpb
   ```

3. `version` 要和 `mcpb/manifest.json` 相同。

`server.json` 不在 `.mcpb` 裡面，填它不會改變雜湊。

## 版本號的位置

`pyproject.toml`、`src/archicad_study_mcp/__init__.py`、`mcpb/manifest.json`、`server.json` 要一致（測試會檢查），改完執行 `uv lock`。README 中英的狀態段落另外更新。

## repo 改名後要換的地方

搜尋 `Archwiz-boss/ARCHICAD_MCP` 全部換成新名稱，再搜尋資料夾名稱 `ARCHICAD_MCP`：

- `README.md`、`README.en.md`：CI 徽章、clone 網址、`cd` 的資料夾名稱、`uvx` 網址
- `docs/install.md`、`docs/privacy.md`、`SECURITY.md`
- `pyproject.toml`、`mcpb/manifest.json`、`server.json`（`repository.id` 不變）
- `scripts/gen_site.py` 的 `REPO_URL`，改完重新產生知識站
- `.claude/skills/*/SKILL.md` 的 `sources` 網址
- `CLAUDE.md` 第一段的 repo 名稱

不要換：舊指令 `archicad-study-mcp`、模組 `archicad_study_mcp`、`.mcp.json` 的代號、CHANGELOG 的舊紀錄。

## 上架說明草稿

中文：

> Archwiz Bridge 是開源的 MCP 伺服器，供 Archicad 軟體使用。AI 可以查詢與檢核模型、計算數量，並在你看過預覽、確認之後才寫入。需要開著 Archicad 25–29，並安裝 Tapir Add-On 3.0.0 以上。實機測試只做過 Windows 的 Archicad 28：75 支工具中 54 支通過，19 支可以執行但數值未核對，2 支待重測；其他版本與 macOS 只有離線測試。
>
> 同時安裝 [Archwiz Platform](https://mcp.archwiz.net/platform.html) 時，建議只啟用其中一個。
>
> Graphisoft 與 Archicad 是 Graphisoft SE 的註冊商標。本專案與 Graphisoft SE 沒有隸屬關係，也未經其授權、贊助、背書或核准。

English:

> Archwiz Bridge is an open-source MCP server for use with Archicad software. AI can query and check the model, calculate quantities, and write only after you have seen a preview and confirmed it. It needs a running Archicad 25–29 and the Tapir Add-On 3.0.0 or later. Live tests cover Archicad 28 for Windows only: of 75 tools, 54 passed, 19 ran with values still to be checked and 2 need retesting. Other versions and macOS have offline tests only.
>
> If [Archwiz Platform](https://mcp.archwiz.net/platform.html) is also installed, enable only one of the two at a time.
>
> Graphisoft and Archicad are registered trademarks of Graphisoft SE. This project is not affiliated with, authorized, sponsored, endorsed or otherwise approved by Graphisoft SE.
