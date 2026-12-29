# Archwiz Bridge

Archwiz Bridge provides open-source architectural workflow tools for use with Archicad. The plugin bundles 75 MCP tools and 45 skills for querying models, preparing checks and takeoffs, and making edits. Every write starts with a preview and runs only after you confirm it.

## Requirements and where it runs

- Start Archicad with a project open and install the Tapir Add-On 3.0.0 or later. The facade panel preview and apply tools require Tapir 3.2.0 or later. Some tools also require a newer Archicad version. See the [version support table](https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/docs/version-support.md).
- Have `uv` available and Python 3.12, 3.13 or 3.14 installed. The plugin does not download Python automatically. If the server fails to connect, run `uv --version` first to confirm that `uv` is installed and on your PATH.
- Use an environment that can run the local MCP server on the same computer as Archicad. Claude Code and Cowork support local MCP servers in plugins. Regular Claude chat does not start this local server, so its tools are unavailable to the skills in chat. See [Claude's guidance on local MCP](https://support.claude.com/en/articles/11725091-when-to-use-desktop-and-web-connectors).

## Try these requests

- **“How many furniture objects and lights are in each Zone on 1F?”** The `zone-contents` skill uses `get_zone_contents` to return one row per Zone and distinct totals. This is read-only.
- **“Show the fire rating properties for the doors I have selected.”** The `element-query` skill uses `list_properties` to identify the property, `find_elements` to scope the query to selected doors, and `get_element_table` to report values and any missing data. This is read-only.
- **“Can you renumber the Zones on 1F starting at 101?”** The `zone-numbering` skill uses `preview_zone_numbering` to show the proposed order, old and new numbers, and any conflicts or skipped Zones. If the preview passes the checks, `apply_zone_numbering` changes the project only after you confirm. The tool then reads the values back.

The checks help gather and organize model data. They do not determine building-code compliance. A qualified professional must review the results and confirm how current regulations apply.

## Data, network and local files

- The plugin uses `uv` to start its bundled Python server. On first launch, `uv` downloads locked dependencies from PyPI if they are not already cached. Package downloads do not send model data.
- By default, the server connects only to Archicad at `127.0.0.1`, ports 19723–19743. A configured proxy, such as `HTTP_PROXY` or the Windows system proxy, can carry this traffic, including model data, unless `NO_PROXY` includes `127.0.0.1`. `localhost` alone is insufficient. The macOS system proxy has not been tested. If you add `--host` to your own server configuration, the connection library sends model data to the host you specify.
- The tools pass requested model data and results from the DXF files you specify to your AI client over MCP. How the client or model provider transmits, stores or uses this data depends on its terms. The server has no telemetry or update checks.
- The server holds previews in memory and logs to stderr. Your AI client may save those logs, and errors can include model data from Archicad. The `ezdxf` library writes a font-list cache to `~/.cache/ezdxf/` on first load and leaves it there. Confirmed writes change your Archicad project.

See the [privacy notice](https://mcp.archwiz.net/privacy.html) for details.

## Test coverage

On Archicad 28 for Windows, 57 of 75 tools passed live testing. The other 18 ran, and their output values still need checking. No tools are awaiting a retest. Coverage for Archicad 25, 26, 27 and 29 and for macOS is limited to offline tests. This plugin was trial-installed in Claude Code on Windows without connecting to Archicad. It has not been tried in Cowork or on macOS.

## License, attribution and support

Archwiz Bridge is distributed under the [MIT License](LICENSE). The working methods were translated and adapted from [BIM_MCP_study](https://github.com/shuotao/REVIT_MCP_study). See [Third-party notices](THIRD_PARTY_NOTICES.md) for provenance and licenses.

Graphisoft and Archicad are registered trademarks of Graphisoft SE. Other names may be trademarks of their respective owners. Archwiz Bridge is an independent open-source project for use with Archicad software. It is not affiliated with, authorized, sponsored, endorsed or otherwise approved by Graphisoft SE. Tapir, Revit and the names of AI clients are used only to describe origin and compatibility and do not imply affiliation, sponsorship or endorsement.

For general questions, use [GitHub Issues](https://github.com/Archwiz-boss/ARCHICAD_MCP/issues). Issues are public, so keep project and personal data out of reports. Follow [SECURITY.md](https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/SECURITY.md) to report security issues privately.

## 繁體中文摘要

Archwiz Bridge 是供 Archicad 使用的開源工作流程外掛，內含 75 支工具與 45 支 Skill，可查詢模型、整理檢討資料、算量及修改專案。所有寫入都先預覽，經你確認才執行。檢討結果由專業者確認，工具不判定法規合規。

使用前請開啟 Archicad 專案，安裝 Tapir 3.0.0 以上版本（立面板需 3.2.0 以上）、`uv` 與 Python 3.12 至 3.14。外掛不會自動下載 Python。連不上伺服器時，先執行 `uv --version` 確認 `uv` 已安裝。Claude Code 與 Cowork 可啟動本機 MCP 伺服器，一般 Claude 聊天無法使用這些本機工具。首次啟動需要時由 `uv` 從 PyPI 下載鎖定套件。伺服器預設只連本機 Archicad，沒有遙測。代理伺服器、`--host`、DXF 字型快取與資料流向請見 [隱私權說明](https://mcp.archwiz.net/privacy.html)。

Archicad 28（Windows）有 57 支工具通過實機測試，另 18 支可執行但數值未核對。Archicad 25、26、27、29 與 macOS 只有離線測試。這個外掛已在 Windows 的 Claude Code 離線試裝（未連 Archicad）；Cowork 與 macOS 尚未試裝。
