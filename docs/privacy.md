# 隱私權說明

Archwiz Bridge 在你自己的電腦上執行，沒有使用者帳號，也不蒐集或回傳使用資料。這一頁說明它會讀什麼、連到哪裡、留下什麼。

[English version](#privacy-notice)

## 資料會去哪裡

- **使用資料**：伺服器不蒐集、不回傳任何使用資料，沒有遙測，也不檢查更新。
- **Archicad 模型資料**：你要求 AI 做事時，工具會從 Archicad 讀取專案名稱、元件、屬性與數量等資料，經由 MCP 交給**你自己選的 AI 用戶端與模型**。這些資料之後如何傳送、保存或使用，依那個用戶端與模型供應者的條款，本專案管不到。
- **DXF 檔**：3 支讀取 DXF 的工具（`read_dxf_layers`、`read_dxf_columns`、`read_dxf_beams`）只讀取你或 AI 指定路徑的 `.dxf` 檔，結果同樣交給你的 AI 用戶端。

## 會連到哪裡

- 預設只連這台電腦上的 Archicad：`127.0.0.1` 的 19723 到 19743 埠。
- **代理伺服器**：如果設定了代理伺服器（環境變數如 `HTTP_PROXY`，或 Windows 的系統代理），而且沒有用 `NO_PROXY` 把本機排除，連到本機 Archicad 的流量目前也可能經過那個代理，其中包含模型資料。要避免，請在環境變數 `NO_PROXY` 加上 `127.0.0.1`；只寫 `localhost` 無效。macOS 的系統代理沒有測過。
- **啟動參數 `--host`**：連線套件接受 `--host`，可以把連線主機改成別台電腦。預設不使用；只有你自己在設定裡加上時才會生效，模型資料就會往那台主機傳送。
- 安裝與更新時，uv 會從 GitHub 與 PyPI 下載程式與套件。這是安裝工具的行為，不會送出模型資料。

## 會留下什麼

- 伺服器本身不寫入任何檔案。預覽的內容只暫存在記憶體，伺服器關閉就消失。
- **例外**：上述 3 支 DXF 工具使用的 ezdxf 套件，第一次載入時會在使用者家目錄寫一個字型快取（`~/.cache/ezdxf/`），內容是這台電腦的字型清單，不會自動刪除。
- 伺服器把執行訊息輸出到 stderr，不存檔；你的 AI 用戶端可能會把它存成紀錄。指令失敗時，訊息裡可能含有 Archicad 回應的模型內容。
- 你確認過的寫入會改動你的 Archicad 專案，這是工具的用途。

## 問題回報

一般問題請開 [GitHub issue](https://github.com/Archwiz-boss/ARCHICAD_MCP/issues)，內容是公開的，請不要貼上專案或個人資料。資安問題請看 [SECURITY.md](../SECURITY.md)。

## Privacy notice

Archwiz Bridge runs on your own computer. It has no user accounts and does not collect or send usage data. This section describes what it reads, what it connects to and what it leaves behind.

### Where data goes

- **Usage data**: the server collects none and sends none. There is no telemetry and no update check.
- **Archicad model data**: when you ask your AI client to do something, the tools read data such as the project name, elements, properties and quantities from Archicad and hand it over MCP to **the AI client and model you chose**. How that data is then transmitted, stored or used is governed by the terms of that client and model provider. This project has no control over it.
- **DXF files**: the three DXF tools (`read_dxf_layers`, `read_dxf_columns`, `read_dxf_beams`) only read the `.dxf` file at the path you or the AI gives. The result also goes to your AI client.

### What it connects to

- By default only Archicad on this computer: `127.0.0.1`, ports 19723 to 19743.
- **Proxies**: if a proxy is configured (through environment variables such as `HTTP_PROXY`, or as the Windows system proxy) and `NO_PROXY` does not exclude the local machine, traffic to your local Archicad may currently pass through that proxy, including model data. To avoid this, add `127.0.0.1` to the `NO_PROXY` environment variable; `localhost` alone does not work. The macOS system proxy has not been tested.
- **The `--host` start argument**: the connection library accepts `--host`, which changes the host it connects to. It is not used by default. If you add it to your own settings, model data travels to that host.
- During installation and updates, uv downloads code and packages from GitHub and PyPI. This is done by the installer and sends no model data.

### What it leaves behind

- The server itself writes no files. Previews are held in memory and are gone when the server stops.
- **Exception**: the ezdxf package used by the three DXF tools writes a font cache to your home folder (`~/.cache/ezdxf/`) when it is first loaded. It lists the fonts on this computer and is not deleted automatically.
- The server prints log messages to stderr and does not save them. Your AI client may keep them as logs. When a command fails, a message can contain model content from Archicad's reply.
- Writes that you confirm change your Archicad project. That is what the write tools are for.

### Questions

For general questions open a [GitHub issue](https://github.com/Archwiz-boss/ARCHICAD_MCP/issues). Issues are public, so do not post project or personal data. For security problems see [SECURITY.md](../SECURITY.md).
