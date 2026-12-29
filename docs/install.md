# 安裝與設定

這份說明帶你從零開始，把 Archwiz Bridge（repo 名稱 `ARCHICAD_MCP`）clone 到本機、裝好 Tapir Add-On，並讓 AI 透過 MCP 讀寫 Archicad。最快的做法是直接把 repo 網址貼給 AI Agent 幫你安裝，也可以依下方步驟手動完成。

## 快速開始：直接貼給 AI Agent 幫你裝

如果你正在使用支援終端機與讀寫檔案的 AI Agent（如 Claude Code、Codex、Cursor、Gemini CLI、Antigravity 等），直接把下面這段貼給它即可：

```text
請幫我安裝並設定 https://github.com/Archwiz-boss/ARCHICAD_MCP.git ：
1. 把這個 repo clone 到本機，並完成 Python 環境同步（uv sync）
2. 檢查我電腦上安裝的 Archicad 版本（25–29），下載並安裝對應的 Tapir Add-On（3.0.0 以上）
3. 把 archwiz-bridge MCP server 設定到我正在使用的 AI client，指向剛 clone 下來的本機 repo
4. 完成後帶我做第一次連線測試（list_archicad_instances）
請依照該 repo 的 docs/install.md 執行；需要我輸入密碼、點選安裝程式或重開 Archicad／client 時再提醒我。
```

### 給 AI Agent 的安裝檢核步驟

當使用者貼上本 repo 網址並要求自動安裝時，請依以下順序執行，不要跳過驗證：

1. **檢查本機環境**：確認作業系統（Windows／macOS）、已安裝的 Archicad 版本（25–29），以及是否已安裝 `git` 與 `uv`。缺少 `uv` 時先依 [uv 官方說明](https://docs.astral.sh/uv/getting-started/installation/) 安裝。

2. **Clone 本 repo 並同步依賴**：與使用者確認存放路徑（或放在目前工作區），執行 `git clone https://github.com/Archwiz-boss/ARCHICAD_MCP.git`，進入 `ARCHICAD_MCP` 資料夾執行 `uv sync`（若使用者需要 DXF 柱梁匯入工具 `read_dxf_*`，改用 `uv sync --extra dxf`）。

3. **安裝 Tapir Add-On（3.0.0 以上）**：

    - 前往 [ENZYME-APD/tapir-archicad-automation Releases](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 下載最新版的 `TapirInstaller_Win.exe`（Windows）或 `TapirInstaller_Mac.zip`（macOS）。
    - 為本機已安裝的每一個 Archicad 25–29 版本安裝 Tapir（Windows 可選「Install for me」免系統管理員權限，或在系統管理員終端機以 `--console` 執行；macOS 解壓後執行 `TapirInstaller.app` 或用 `sudo ... --console`）。
    - 牽涉系統權限、圖形安裝視窗或需重開 Archicad 時，請停下來告知使用者確認。安裝後請使用者重新啟動 Archicad，並在「選項 → 附加程式管理員」確認 Tapir 已載入。

4. **設定 MCP server（指向已 clone 的本機 repo）**：

    - 若使用者使用 Claude Code 並直接開啟本 repo 資料夾，根目錄的 `.mcp.json` 已內建設定，可直接使用。
    - 其他 client（Claude Desktop、Cursor、VS Code、Codex、Gemini CLI 等），將 `archwiz-bridge` 加入對應設定檔（使用下方「方式 A」的 `uv --directory <repo> run archwiz-bridge`），並**保留原本既有的其他 server**。
    - 僅在使用者明確要求時，才額外加裝通用指令 server `tapir-archicad-mcp`（非必要）。

5. **重啟並驗證連線**：提醒使用者重新啟動 MCP client（或重載 MCP 設定），確認 Archicad 已開啟專案後，呼叫 `list_archicad_instances` 確認回傳 `ready_count >= 1` 且 Tapir 版本為 3.0.0 以上。

## 1. 需求

| 項目 | 版本 | 說明 |
|---|---|---|
| Archicad | 25、26、27、28、29 | 要開著，且開啟要處理的專案 |
| [Tapir Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) | 3.0.0 以上 | 依 Tapir 的說明，為你使用的每一個 Archicad 版本各裝一次 |
| [Git](https://git-scm.com/) | 最新版 | 用來 clone 本 repo；用 `uvx` 免 clone 啟動也需要，因為 uv 靠 Git 從 GitHub 取得套件 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | 最新版 | 負責建立虛擬環境與執行本 server；會自動準備 Python 3.12–3.14 |
| MCP client | — | Claude Code、Claude Desktop、Cursor、Codex、Gemini CLI、VS Code 等支援 MCP 的 AI 應用程式 |

各 Archicad 版本的實機驗證進度見 [version-support.md](version-support.md)。目前只有 Archicad 28（Windows）的部分工具在實機通過，其他版本只有離線測試。

## 2. Clone 本 repo 並準備環境（建議）

Archwiz Bridge 不只是 MCP server（75 支工具），還包含 `domain/`（55 份建築作業 SOP）、`.claude/skills/`（45 支 AI 工作流）、`principles/`（原則與能力邊界）以及現成的 `.mcp.json`。**建議把整個 repo clone 到本機使用**，AI 才能讀到完整的方法與 skill；若只用 `uvx` 啟動，AI 只看得到 MCP 工具，讀不到 `domain/` 與 `skills/`。

```bash
git clone https://github.com/Archwiz-boss/ARCHICAD_MCP.git
cd ARCHICAD_MCP
uv sync
```

若要使用 DXF 柱梁匯入工具（`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`），補裝選用的 DXF 套件：

```bash
uv sync --extra dxf
```

### Clone 後如何使用

- **在支援工作區的 AI Agent 中開啟**（Claude Code、Cursor、Codex、Gemini CLI、Antigravity 等）：直接開啟剛 clone 下來的 `ARCHICAD_MCP` 資料夾。Agent 會自動讀取 `CLAUDE.md`（`AGENTS.md` 會導向它）、`domain/`、`.claude/skills/` 與 `principles/`；Claude Code 也會自動載入根目錄的 `.mcp.json`。
- **日後更新**：在 repo 資料夾內執行 `git pull` 與 `uv sync`，再到 client 重新啟動 MCP server。

## 3. 安裝 Tapir Add-On

### 使用官方安裝程式（推薦）

1. 到 Tapir 的 [Releases](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 下載最新版的 `TapirInstaller_Win.exe`（Windows）或 `TapirInstaller_Mac.zip`（macOS）。
2. 執行安裝程式，選擇你要安裝的 Archicad 版本（Windows 選擇「Install for me」可免系統管理員權限）。

如需在終端機靜默安裝（例如批次部署或由 AI Agent 協助執行），可使用 `--console` 參數（將 `28,29` 換成你實際安裝的版本）：

Windows（系統管理員終端機）：

```cmd
TapirInstaller_Win.exe --console --allUsers --versions 28,29
```

macOS（解壓 `TapirInstaller_Mac.zip` 後於終端機執行）：

```bash
sudo TapirInstaller.app/Contents/MacOS/TapirInstaller --console --allUsers --versions 28,29
```

### 手動載入單一版本附加程式

也可以從同一個 [Releases](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 頁面下載對應 Archicad 版本的 `.apx`（Windows）或 `.zip`（macOS），在 Archicad 的「選項 → 附加程式管理員 → 編輯可用附加程式列表 → 添加」手動載入。

### 確認已載入

安裝完成後重新啟動 Archicad，在「選項 → 附加程式管理員」確認 Tapir 已載入。有好幾個 Archicad 版本時，每個版本都要裝。沒裝 Tapir 的執行個體，`list_archicad_instances` 會標示出來。

## 4. 設定 MCP client

### 方式 A：使用已 clone 的本機 repo（推薦）

將下面設定中的 `<repo>` 換成你 clone 下來的 `ARCHICAD_MCP` 絕對路徑。

#### Claude Code

- **直接在本 repo 資料夾開啟 Claude Code**：根目錄已內建 `.mcp.json`（代號 `archicad-study`，指令 `uv run archicad-study-mcp`，兩者都沿用舊名），開啟後確認信任專案即可直接使用。
- **想在其他資料夾也呼叫這套 MCP server**：執行以下指令註冊：

```bash
claude mcp add archwiz-bridge -- uv --directory <repo> run archwiz-bridge
```

#### Claude Desktop

設定檔位置：

- Windows：`%APPDATA%\Claude\claude_desktop_config.json`
- macOS：`~/Library/Application Support/Claude/claude_desktop_config.json`

在 `mcpServers` 裡加入下面這段，保留原本已有的 server：

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uv",
      "args": ["--directory", "<repo>", "run", "archwiz-bridge"]
    }
  }
}
```

存檔後完全結束 Claude Desktop 再開。Microsoft Store 版的 Claude Desktop 不讀上面那個 `%APPDATA%` 路徑，設定方式請看該版本的說明。

#### 其他 client（Cursor、VS Code、Codex、Gemini CLI 等）

支援標準 `mcpServers` 設定的 client，用同樣的 `command`（`uv`）與 `args`（`["--directory", "<repo>", "run", "archwiz-bridge"]`）即可。設定檔位置依各 client 的說明。

#### 備用：直接指定 `.venv` 內的 Python

如果圖形介面 client 的 PATH 找不到 `uv`，可把指令直接指到 `uv sync` 建立的虛擬環境：

| 設定 | Windows | macOS |
|---|---|---|
| command | `<repo>\.venv\Scripts\python.exe` | `<repo>/.venv/bin/python` |
| args | `-m`, `archicad_study_mcp.server` | `-m`, `archicad_study_mcp.server` |

改了 repo 程式碼或 `git pull` 後，要在 client 裡重新啟動 server。

### 方式 B：免 clone 直接用 `uvx` 啟動（僅含 MCP 工具）

如果只想在 Claude Desktop 或其他 client 快速試用 75 支工具、暫時不需要本機的 `domain/` SOP 與 `.claude/skills/`，可以用 `uvx` 直接從 GitHub 啟動。電腦上仍要有 Git 與 uv。`--with ezdxf` 會加裝讀取 DXF 的套件，供 `read_dxf_*` 這 3 支工具使用；用不到可以拿掉，下載量會小很多：

```json
{
  "mcpServers": {
    "archwiz-bridge": {
      "command": "uvx",
      "args": ["--with", "ezdxf", "--from", "git+https://github.com/Archwiz-boss/ARCHICAD_MCP", "archwiz-bridge"]
    }
  }
}
```

Claude Code 指令版：

```bash
claude mcp add archwiz-bridge -- uvx --with ezdxf --from git+https://github.com/Archwiz-boss/ARCHICAD_MCP archwiz-bridge
```

### 從舊名稱升級

本專案原名 ARCHICAD_MCP，套件與指令原名 `archicad-study-mcp`，現在改為 Archwiz Bridge 與 `archwiz-bridge`。**已經在用的人不必改設定**：

- 舊指令 `archicad-study-mcp` 保留為別名，和 `archwiz-bridge` 啟動同一個 server；`python -m archicad_study_mcp.server` 也照舊。
- 設定裡的代號（`archicad-study`）由你自己決定，可以一直用。多數 client 的工具允許清單跟著這個代號走，改代號後要重新允許工具。
- VS Code 使用者：server 回報的名稱改了，先前按過「永遠允許」的個別工具會重新詢問一次。連線、設定檔、工具名稱，以及對整台 server 的允許都不受影響。
- 想換成新代號時，直接改原本那一段，不要新舊兩段並存，否則會同時啟動兩份。
- clone 的使用者照常 `git pull` 與 `uv sync`。repo 內建的 `.mcp.json` 沿用原本的代號與指令，直接開啟本 repo 的人不受影響。
- 例外：如果你自己用套件名稱指定來源（例如 `archicad-study-mcp[dxf] @ git+…`），要把套件名稱換成 `archwiz-bridge`，因為一個套件只能有一個名稱。

## 5. 確認連線與第一次使用

開著 Archicad 並開啟要處理的專案，問 AI：

> 列出目前開著的 Archicad 專案

AI 會呼叫 `list_archicad_instances`，回傳每個執行個體的 port、Archicad 版本、Tapir 版本、專案名稱與支援狀態。開了好幾個專案時，之後的要求請指明 port 或專案名稱。

連線成功後，可以先試幾個不會改動模型的唯讀或預覽工作流：

- 「列出這個專案的樓層清單和各類元件數量概況」
- 「檢查同類型門窗有沒有重複編號」
- 「預覽把 1F 的房間從 101 開始重新編號（先不要寫入）」

## 6. 和 tapir-archicad-mcp 一起用

[tapir-archicad-mcp](https://github.com/SzamosiMate/tapir-archicad-MCP) 把 Tapir 的全部指令開放給 AI，適合探索和一次性的操作。本 repo 提供的是有固定步驟、預覽與驗證的工作流程工具。兩個 server 可以同時裝在同一個 client 裡；要做本 repo 有對應 skill 的工作時，優先用本 repo 的工具。

沒有專用工具的寫入，請用本 repo 的 `preview_command_batch` 與 `apply_command_batch`：Archicad 先試跑並還原，你確認後才寫入。tapir-archicad-mcp 的執行工具沒有強制預覽，用它寫入前請先在 client 裡開啟逐次核准。

## 7. 疑難排解

| 狀況 | 處理 |
|---|---|
| 找不到 `git`，或 `uvx` 出現「Git executable not found」 | 安裝 [Git](https://git-scm.com/) 後重新開啟終端機與 AI client。 |
| client 找不到 `uv` 或 `uvx` | 安裝 uv 後重開 client。圖形介面程式的 PATH 可能和終端機不同，必要時在設定裡寫 `uv` 的絕對路徑，或改用上方「直接指定 `.venv` 內的 Python」。 |
| 找不到任何 Archicad | 確認 Archicad 開著、專案已開啟、Tapir 已載入。 |
| 有 Archicad 但標示沒有 Tapir 或版本太舊 | 為該 Archicad 版本安裝或更新 Tapir 3.0.0 以上。 |
| 大量查詢後突然找不到 Archicad | 上游曾觀察到 Tapir 在短時間大量請求後停止回應。停止重試，關閉 client 裡的 server，等幾分鐘再試；不要把它當成某個功能做不到。見 [principles/tool-capability-boundary.md](../principles/tool-capability-boundary.md) A11。 |
| 執行 DXF 工具時缺少 `ezdxf` | 在 clone 下來的 repo 資料夾執行 `uv sync --extra dxf`，再重新啟動 MCP server。用 `uvx` 啟動的，在 `args` 的 `--from` 前面加上 `"--with", "ezdxf"`。 |
| 網路或權限導致 `uvx --from git+https://…` 失敗 | 改用上方「2. Clone 本 repo」＋「方式 A」從本機執行。 |
| 寫入工具回報部分失敗 | 樓層鎖定、Teamwork 未保留、熱連結內的元素不能寫，會列在 skipped。這是預期行為。 |

## 8. 安全提醒

- 讓 AI Agent 協助安裝時，涉及下載執行檔、系統管理員權限或修改 client 設定檔前，先確認指令內容。
- 讀取工具會把專案名稱與模型資料送給你的 AI client。詳見[隱私權說明](privacy.md)。
- 寫入工具一律先預覽，經你確認才寫。仍建議第一次使用時在專案副本上試。
