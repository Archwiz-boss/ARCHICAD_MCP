# 安裝與設定

這份說明帶你從零開始，讓 AI 透過 ARCHICAD_MCP 讀寫 Archicad。Windows 和 macOS 步驟相同，只有設定檔位置不同。

## 1. 需求

| 項目 | 版本 | 說明 |
|---|---|---|
| Archicad | 25、26、27、28、29 | 要開著，且開啟要處理的專案 |
| [Tapir Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) | 3.0.0 以上 | 依 Tapir 的說明，為你使用的每一個 Archicad 版本各裝一次 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | 最新版 | 負責下載並執行本 server；會自動準備 Python 3.12–3.14 |
| MCP client | — | Claude Desktop、Claude Code、VS Code 等支援 MCP 的 AI 應用程式 |

各 Archicad 版本的實機驗證進度見 [version-support.md](version-support.md)。目前只有 Archicad 28（Windows）的部分工具在實機通過，其他版本只有離線測試。

## 2. 安裝 Tapir

1. 到 Tapir 的 [Releases](https://github.com/ENZYME-APD/tapir-archicad-automation/releases) 下載符合你 Archicad 版本與作業系統的版本。
2. 依 Tapir 的說明安裝，重新啟動 Archicad。
3. 在 Archicad 的「選項 → 附加程式管理員」確認 Tapir 已載入。

有好幾個 Archicad 版本時，每個版本都要裝。沒裝 Tapir 的執行個體，`list_archicad_instances` 會標示出來。

## 3. 設定 MCP client

### Claude Desktop

設定檔位置：

- Windows：`%APPDATA%\Claude\claude_desktop_config.json`
- macOS：`~/Library/Application Support/Claude/claude_desktop_config.json`

在 `mcpServers` 裡加入下面這段，保留原本已有的 server：

```json
{
  "mcpServers": {
    "archicad-study": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/Archwiz-boss/ARCHICAD_MCP", "archicad-study-mcp"]
    }
  }
}
```

存檔後完全結束 Claude Desktop 再開。Microsoft Store 版的 Claude Desktop 不讀上面那個 `%APPDATA%` 路徑，設定方式請看該版本的說明。

### Claude Code

在要使用的資料夾執行：

```bash
claude mcp add archicad-study -- uvx --from git+https://github.com/Archwiz-boss/ARCHICAD_MCP archicad-study-mcp
```

或把上面 Claude Desktop 那段 `mcpServers` 寫進專案的 `.mcp.json`。

### 其他 client

支援標準 `mcpServers` 設定的 client，用同樣的 `command` 與 `args` 即可。設定檔位置依各 client 的說明。

### 從原始碼執行（開發用）

```bash
git clone https://github.com/Archwiz-boss/ARCHICAD_MCP
cd ARCHICAD_MCP
uv sync
```

client 的指令改成：

| 設定 | Windows | macOS |
|---|---|---|
| command | `<repo>\.venv\Scripts\python.exe` | `<repo>/.venv/bin/python` |
| args | `-m`, `archicad_study_mcp.server` | `-m`, `archicad_study_mcp.server` |

`<repo>` 換成 clone 下來的絕對路徑。改了程式碼要在 client 裡重新啟動 server。

## 4. 確認連線

開著 Archicad，問 AI：

> 列出目前開著的 Archicad 專案

AI 會呼叫 `list_archicad_instances`，回傳每個執行個體的 port、Archicad 版本、Tapir 版本、專案名稱與支援狀態。開了好幾個專案時，之後的要求請指明 port 或專案名稱。

## 5. 和 tapir-archicad-mcp 一起用

[tapir-archicad-mcp](https://github.com/SzamosiMate/tapir-archicad-MCP) 把 Tapir 的全部指令開放給 AI，適合探索和一次性的操作。本 repo 提供的是有固定步驟、預覽與驗證的工作流程工具。兩個 server 可以同時裝在同一個 client 裡；要做本 repo 有對應 skill 的工作時，優先用本 repo 的工具。

沒有專用工具的寫入，請用本 repo 的 `preview_command_batch` 與 `apply_command_batch`：Archicad 先試跑並還原，你確認後才寫入。tapir-archicad-mcp 的執行工具沒有強制預覽，用它寫入前請先在 client 裡開啟逐次核准。

## 6. 疑難排解

| 狀況 | 處理 |
|---|---|
| client 找不到 `uv` 或 `uvx` | 安裝 uv 後重開 client。圖形介面程式的 PATH 可能和終端機不同，必要時在設定裡寫 `uvx` 的絕對路徑。 |
| 找不到任何 Archicad | 確認 Archicad 開著、專案已開啟、Tapir 已載入。 |
| 有 Archicad 但標示沒有 Tapir 或版本太舊 | 為該 Archicad 版本安裝或更新 Tapir 3.0.0 以上。 |
| 大量查詢後突然找不到 Archicad | 上游曾觀察到 Tapir 在短時間大量請求後停止回應。停止重試，關閉 client 裡的 server，等幾分鐘再試；不要把它當成某個功能做不到。見 [principles/tool-capability-boundary.md](../principles/tool-capability-boundary.md) A11。 |
| repo 還是私人時 `uvx --from git+https://…` 失敗 | 私人 repo 需要本機的 git 有權限，或改用「從原始碼執行」。 |
| 寫入工具回報部分失敗 | 樓層鎖定、Teamwork 未保留、熱連結內的元素不能寫，會列在 skipped。這是預期行為。 |

## 7. 安全提醒

- 讀取工具會把專案名稱與模型資料送給你的 AI client。
- 寫入工具一律先預覽，經你確認才寫。仍建議第一次使用時在專案副本上試。
