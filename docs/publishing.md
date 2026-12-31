# 發佈與送件步驟

把 Archwiz Bridge 做成 `.mcpb` 檔，放在本 repo 的 GitHub Release，再登記到 MCP 官方登記處，名稱是 `net.archwiz/bridge`。PyPI 這次不做。

目前狀態（2026-12-29）：0.20.0 已發佈，並已登記到公開的 [MCP Registry](https://registry.modelcontextprotocol.io)（下稱登記處）。登記名稱 `net.archwiz/bridge`，狀態 `active`，下載網址指向 GitHub Release `v0.20.0` 的 `.mcpb` 檔。

登記處和 Claude 的連接器目錄是兩回事：登記到這裡，不代表在 Claude 裡搜尋得到。

格式依據（送件前先看有沒有更新，登記處目前是預覽版）：

- [server.json 的 MCPB 規定](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/package-types.mdx)
- [網域驗證](https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/authentication.mdx)
- [MCPB manifest](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)

## Claude 目錄外掛

`plugin/` 是 Claude 目錄的外掛資料夾，目前準備中，尚未送件。Claude 目錄外掛由 Anthropic 另外審查。MCP Registry 的 `net.archwiz/bridge` 是伺服器登記，兩邊分開送件。Verified 申請與外掛送件由專案擁有者辦理。請參考 [Claude 外掛發佈說明](https://code.claude.com/docs/en/plugins/publish)。

從 repo 根目錄執行以下指令，重新產生外掛，更新 `plugin/uv.lock` 並檢查一致性。每次修改伺服器程式、Skill、Domain 或版本號後都重跑。若 `--check` 列出不再由來源產生的舊檔，核對來源後再處理。

```bash
python scripts/build_plugin.py
uv lock --project plugin --no-config --no-python-downloads
python scripts/build_plugin.py --check
```

進入 `plugin/` 後，執行 Claude CLI 的本機目錄驗證。指令中的 `.` 指向目前的外掛資料夾：

```bash
claude plugin validate . --profile directory --strict
```

## 步驟

已決定：第一個公開發佈版是 0.20.0；repo 不改名；登記名稱用 `archwiz.net` 網域證明。

下表的狀態是 0.20.0 的進度。之後發新版見「發新版到登記處」。

| # | 狀態 | 誰做 | 做什麼 |
|---|---|---|---|
| 1 | 已完成 | 維護者 | 更新版本號（位置見下方），把 `CHANGELOG.md` 的 Unreleased 歸到該版本。登記處的每個版本號只能用一次，送出後內容不能改。 |
| 2 | 已完成 | 維護者 | 打包：`python scripts/build_mcpb.py <工作區外的資料夾>`，再用 `npx @anthropic-ai/mcpb validate mcpb/manifest.json` 檢查。留下這一份檔案，之後上傳的就是它，不重建。 |
| 3 | 已完成 | 維護者 | 依「填寫 server.json」填好網址與雜湊。 |
| 4 | 已完成 | 擁有者 | 把以上變更合併到 `main`。 |
| 5 | 待做 | 擁有者 | 在 repo 設定開啟 Private vulnerability reporting，`SECURITY.md` 的回報連結才有用。 |
| 6 | 已完成 | 擁有者或維護者 | 在真正的 AI 用戶端安裝第 2 步留下的 `.mcpb`，確認能啟動並列出 78 支工具。要在建立 Release 之前做，發現問題還能重做。 |
| 7 | 已完成 | 擁有者 | 在合併後的 `main` 建立標籤（名稱見下方）與 GitHub Release，上傳第 2 步留下的 `.mcpb`。上傳後不要替換檔案，要改就出新版本。實際日期若和 `CHANGELOG.md` 不同，先改 `CHANGELOG.md`；合併到 `main` 後知識站會自動重新產生並部署。 |
| 8 | 已完成 | 維護者 | 從 Release 下載剛上傳的檔案，核對網址打得開、雜湊和 `server.json` 相同。 |
| 9 | 已完成 | 擁有者 | 依官方文件用 DNS 方式完成 `archwiz.net` 的網域驗證與登入。TXT 紀錄放在網域本身，不是子網域，之後要保留。金鑰由擁有者保管，不進 repo。 |
| 10 | 已完成 | 擁有者 | 用官方的 `mcp-publisher` 送出 `server.json`。它的 `validate` 指令也會把內容傳到登記處，準備好要送件再執行。 |
| 11 | 已完成 | 維護者 | 到登記處查 `net.archwiz/bridge`，核對名稱、版本、網址與雜湊。 |

第 2 步之後，只要 `.mcpb` 裡的檔案（`src/`、`pyproject.toml`、`uv.lock`、`README.md`、`LICENSE`、`THIRD_PARTY_NOTICES.md`、`mcpb/`）有任何改動，就要從第 2 步重做，因為雜湊會變。

## 標籤名稱

`v` 加版本號，例如 `v0.20.0`。Release 用同一個標籤。`server.json` 的下載網址含有標籤名稱，打錯就會下載不到。

## 圖示

已加入，來源是擁有者提供的 Archwiz LOGO，原樣縮成 512×512，沒有改圖案或顏色。同一張圖放兩處，要換就一起換（測試會檢查兩者相同）：

- `mcpb/icon.png`：包進 `.mcpb`，由 `mcpb/manifest.json` 的 `icon` 引用。
- `docs/img/icon/archwiz-bridge-512.png`：隨知識站發布，由 `server.json` 的 `icons` 引用。送件前先確認這個網址打得開。

## 填寫 server.json

雜湊在上傳前就能算好：上傳的必須是算雜湊的那一份檔案。

1. `packages[0].identifier`：Release 裡 `.mcpb` 檔的下載網址，格式是 `https://github.com/Archwiz-boss/ARCHICAD_MCP/releases/download/<標籤>/<檔名>.mcpb`。檔名由打包腳本決定，是 `archwiz-bridge-<版本號>.mcpb`，上傳時不要改。
2. `packages[0].fileSha256`：對要上傳的檔案計算 SHA-256，填 64 個小寫十六進位字元。

   ```bash
   openssl dgst -sha256 <檔名>.mcpb
   ```

3. `version` 要和 `mcpb/manifest.json` 相同。

`server.json` 不在 `.mcpb` 裡面，填它不會改變雜湊。

## 發新版到登記處

先照「步驟」做完新版的打包與 GitHub Release，再依序做：

1. 更新 `server.json` 的版本、下載網址與檔案 SHA-256（見「填寫 server.json」）。
2. 從 Release 下載檔案，自己核對 SHA-256 和 `server.json` 相同。登記處不會替你核對。
3. 由擁有者用 `mcp-publisher` 以 DNS 方式登入。登入憑證只有效幾分鐘，前兩步都做完再登入。
4. 登入後馬上執行 `mcp-publisher publish`。憑證過期就重新登入。
5. 到登記處查 `net.archwiz/bridge`，核對新版本的資料。

`archwiz.net` 根網域的 TXT 紀錄要一直保留，每次登入都會再查。格式是 `v=MCPv1; k=ed25519; p=<公鑰>`。私鑰不進 repo；`.gitignore` 擋了常見的金鑰檔名，但仍應把私鑰放在 repo 以外。

登記處的規則：

- 同一個版本登記後不能修改，也不能永久刪除，只能把狀態設為隱藏（`deleted`）。內容有錯就出新版本。
- 登記的資料以 CC0 釋出。
- 登記處目前是預覽階段，規則可能會變，送件前先看官方文件。

## 版本號的位置

`pyproject.toml`、`src/archicad_study_mcp/__init__.py`、`mcpb/manifest.json`、`server.json` 要一致（測試會檢查），改完執行 `uv lock`。README 中英的狀態段落另外更新，最後執行 `python scripts/gen_site.py`，把更新後的 README 徽章（`docs/img/readme/*.svg`）一起提交。

## 知識站

知識站（mcp.archwiz.net）的網頁由 `scripts/gen_site.py` 產生，不提交進 repo。

- 不提交的檔案：`docs/*.html`、`docs/d/`、`docs/s/`、`docs/p/`、`docs/en/`、`docs/site.css`、`docs/.nojekyll`。這些都列在 `.gitignore`，不要手改，也不要 `git add`。
- 照常提交的檔案：手寫的 `docs/*.md`、`docs/img/` 底下的圖片。其中 `docs/img/readme/*.svg`（README 的按鈕與徽章）也是產生的，但 GitHub 上的 README 要顯示它們，所以留在 repo；版本號、工具數或實機結果變動時重新產生並提交。
- 部署：合併到 `main` 後，`pages` 流程先產生網頁，再連同 `docs/img/` 上傳到 GitHub Pages。PR 上只檢查，不部署。
- 檢查：`uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py --check` 不寫檔，確認網站能完整產生、每份來源都有頁面、站內連結、圖片與段落連結都找得到、README 圖片是最新的。CI 在每份 PR 上執行。
- 本機預覽：執行 `uv run --with pyyaml --with markdown==3.7 python scripts/gen_site.py`，再用瀏覽器開啟 `docs/index.html`。產生的檔案留在本機，git 不會列出。
- 合併後確認：GitHub 的 Actions 頁面上 `pages` 流程成功，網站首頁與任選幾頁打得開。

## repo 不改名

GitHub repo 維持 `ARCHICAD_MCP`，對外名稱是 Archwiz Bridge。文件、設定與登記檔裡指向 repo 的網址都不用換。

舊指令 `archicad-study-mcp`、模組 `archicad_study_mcp` 與 `.mcp.json` 的代號也維持不變，既有使用者的設定靠它們運作。

## 上架說明草稿

以下為貼到外部上架表單的說明草稿。送出前請先核對 `docs/version-support.md`（[版本支援](version-support.md)），把實機測試工具數填入當下的最新數字，不要直接沿用舊紀錄。

中文：

> Archwiz Bridge 是開源的 MCP 伺服器，供 Archicad 軟體使用。AI 可以查詢與檢核模型、計算數量，並在你看過預覽、確認之後才寫入。需要開著 Archicad 25–29，並安裝 Tapir Add-On 3.0.0 以上。實機測試只做過 Windows 的 Archicad 28：〈依 `docs/version-support.md` 填入當下工具總數與各狀態數量〉；其他版本與 macOS 只有離線測試。
>
> 同時安裝 [Archwiz Platform](https://mcp.archwiz.net/platform.html) 時，建議只啟用其中一個。
>
> Graphisoft 與 Archicad 是 Graphisoft SE 的註冊商標。本專案與 Graphisoft SE 沒有隸屬關係，也未經其授權、贊助、背書或核准。

English:

> Archwiz Bridge is an open-source MCP server for use with Archicad software. AI can query and check the model, calculate quantities, and write only after you have seen a preview and confirmed it. It needs a running Archicad 25–29 and the Tapir Add-On 3.0.0 or later. Live tests cover Archicad 28 for Windows only: [fill in the current tool count and live test breakdown from `docs/version-support.md` before submitting]. Other versions and macOS have offline tests only.
>
> If [Archwiz Platform](https://mcp.archwiz.net/platform.html) is also installed, enable only one of the two at a time.
>
> Graphisoft and Archicad are registered trademarks of Graphisoft SE. This project is not affiliated with, authorized, sponsored, endorsed or otherwise approved by Graphisoft SE.
