# 第三方聲明 / Third-party notices

[繁體中文](#繁體中文) · [English](#english)

## 繁體中文

本檔列出 Archwiz Bridge 改寫自哪個上游專案、用到哪些其他專案，以及它們自述的授權。內容是 2026-12-29 查到的事實，不是法律意見。本專案自己的授權見 [LICENSE](LICENSE)。

### 上游：BIM_MCP_study

| 項目 | 內容 |
|---|---|
| 名稱 | REVIT_MCP_study，本專案文件裡稱為 BIM_MCP_study |
| 網址 | <https://github.com/shuotao/REVIT_MCP_study> |
| 作者帳號 | GitHub 帳號 [shuotao](https://github.com/shuotao)；專案另有其他貢獻者，名單見上游 |
| 查證版本 | `main` 分支的 [`031580c`](https://github.com/shuotao/REVIT_MCP_study/tree/031580c0385384758ea2ee803b3df2fac58dfe5f) |

#### 哪些內容來自上游

上游的作業方法寫給 Revit。本專案把它們轉譯到 Archicad，並做了修改與改寫。

- **Domain（`domain/`）**：56 份方法文件中，52 份在 `sources` 欄位引用上游檔案，逐份的對應檔案就寫在該欄位。這些文件依 Archicad 改寫，部分公式、分類、表格與文句保留上游的寫法。沒有引用上游的 4 份是 `guarded-batch-write-archicad`、`project-standards-archicad`、`zone-contents-archicad`、`height-ratio-archicad`。
- **Skill（`.claude/skills/`）**：46 支中，41 支對應上游的 Skill，其中 38 支沿用上游名稱，另外 3 支改了名稱：`zone-numbering`（上游 `room-numbering`）、`quantity-takeoff`（上游 `quantity-takeoff-excel`）、`excel-workbook-update`（上游 `revit-excel-workbook-update`）。步驟改用本專案的 Archicad 工具。對照見 [docs/skill-mapping.md](docs/skill-mapping.md)。沒有對應上游的 5 支是 `archicad-connect`、`guarded-batch-write`、`project-standards-review`、`zone-contents`、`height-ratio-review`。
- **工具（`src/`）**：75 支工具中，67 支所在的模組依照引用上游的 Domain 文件實作。程式以 Python 針對 Archicad 撰寫；2026-12-29 與上游程式逐行比對，相同的只有 17 種常見的短句，例如 `import` 與迴圈開頭，沒有發現整段相同的程式。綠建材工具沿用上游參數表的 64 個欄位名稱。
- **原則（`principles/`）**：7 份都在 `sources` 欄位引用上游，三層架構（Domain、Skill、工具）也來自上游。

[知識站](https://mcp.archwiz.net/)的方法、Skill 與原則頁面由上述檔案產生，來源相同。

#### 上游的授權狀態

2026-12-29 查到的情況：

- 上游的 `README.md` 與 `README.zh-TW.md` 在 License 段落只寫「MIT License」一行。
- `MCP-Server/package.json` 寫 `"license": "MIT"`、`"author": "shuotao"`。
- 上游沒有授權檔，GitHub 也沒有顯示授權資訊。
- 上游沒有提供適用整個專案的著作權聲明行；作者資訊依上游套件設定檔為 shuotao。

以下是 MIT 授權的標準條文，也就是上游自述採用的授權。上游沒有附上這份條文，也沒有著作權聲明行，所以這裡不列著作權聲明行。

```text
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

上游日後若提供授權檔或著作權聲明，本檔會跟著更新。

### 其他專案：未隨本專案散布，僅列出

以下是相依套件或連結，本專案沒有收錄它們的程式碼或內容。

| 專案 | 用途 | 查到的授權（2026-12-29） |
|---|---|---|
| [Tapir Archicad Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) | 使用者自行安裝的 Archicad 附加元件 | MIT |
| [multiconn_archicad](https://github.com/SzamosiMate/multiconn_archicad) | 相依套件，連接 Archicad | MIT |
| [mcp](https://pypi.org/project/mcp/) | 相依套件，MCP 伺服器 | MIT |
| [ezdxf](https://pypi.org/project/ezdxf/) | 選用的相依套件，讀取 DXF | MIT |
| [tapir-archicad-mcp](https://github.com/SzamosiMate/tapir-archicad-MCP) | 文件提到的另一個 MCP 伺服器，不是相依套件 | MIT |
| [HJPLUS 台灣建築師知識庫](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB) | 延伸閱讀的連結；`domain/height-ratio-archicad.md` 依其「高度比與面前道路認定」條目的作法用自己的話重寫並註明出處，沒有收錄原文 | 內容 CC BY-SA 4.0，腳本 Apache-2.0 |

間接相依的套件與版本見 `uv.lock`。

## English

This file lists the upstream project that Archwiz Bridge is adapted from, the other projects it uses, and the licenses they state. It records facts checked on 2026-12-29 and is not legal advice. For the license of this project, see [LICENSE](LICENSE).

### Upstream: BIM_MCP_study

| Item | Details |
|---|---|
| Name | REVIT_MCP_study, called BIM_MCP_study in the documents of this project |
| URL | <https://github.com/shuotao/REVIT_MCP_study> |
| Author account | GitHub account [shuotao](https://github.com/shuotao). The project also has other contributors, listed upstream |
| Version checked | [`031580c`](https://github.com/shuotao/REVIT_MCP_study/tree/031580c0385384758ea2ee803b3df2fac58dfe5f) on the `main` branch |

#### What comes from upstream

The upstream working methods are written for Revit. This project translated them to Archicad, with modifications and rewriting.

- **Domain guides (`domain/`)**: 52 of the 56 method guides cite upstream files in their `sources` field, which names the files for each guide. The guides are rewritten for Archicad. Some formulas, categories, tables and sentences keep the upstream wording. The 4 guides that do not cite upstream are `guarded-batch-write-archicad`, `project-standards-archicad`, `zone-contents-archicad` and `height-ratio-archicad`.
- **Skills (`.claude/skills/`)**: 41 of the 46 skills correspond to an upstream skill. 38 keep the upstream name and 3 were renamed: `zone-numbering` (upstream `room-numbering`), `quantity-takeoff` (upstream `quantity-takeoff-excel`) and `excel-workbook-update` (upstream `revit-excel-workbook-update`). Their steps use the Archicad tools of this project. See the [skill mapping](docs/skill-mapping.md) (Traditional Chinese). The 5 skills without an upstream counterpart are `archicad-connect`, `guarded-batch-write`, `project-standards-review`, `zone-contents` and `height-ratio-review`.
- **Tools (`src/`)**: 67 of the 75 tools are in modules that follow domain guides citing upstream. The code is written in Python for Archicad. A line-by-line comparison with the upstream code on 2026-12-29 found only 17 distinct short, common lines in both, such as an `import` or the start of a loop, and no identical blocks. The green material tools use the 64 field names of the upstream parameter table.
- **Principles (`principles/`)**: all 7 documents cite upstream in their `sources` field. The three-layer architecture (domain, skill, tool) also comes from upstream.

The guide, skill and principle pages of the [knowledge site](https://mcp.archwiz.net/en/) are generated from these files and have the same origin.

#### License status of upstream

As found on 2026-12-29:

- The License section of the upstream `README.md` and `README.zh-TW.md` consists of one line, "MIT License".
- `MCP-Server/package.json` states `"license": "MIT"` and `"author": "shuotao"`.
- Upstream has no license file, and GitHub shows no license information for it.
- Upstream provides no copyright line for the project as a whole. Its package file names shuotao as the author.

The standard text of the MIT License, the license upstream states it uses, is printed [above](#上游的授權狀態). Upstream includes neither this text nor a copyright line, so no copyright line is shown there.

If upstream later provides a license file or a copyright notice, this file will be updated to match.

### Other projects: not distributed with this project, listed only

These are dependencies or links. This project does not include their code or content.

| Project | Use | License found (2026-12-29) |
|---|---|---|
| [Tapir Archicad Add-On](https://github.com/ENZYME-APD/tapir-archicad-automation) | Archicad add-on that users install themselves | MIT |
| [multiconn_archicad](https://github.com/SzamosiMate/multiconn_archicad) | Dependency, connects to Archicad | MIT |
| [mcp](https://pypi.org/project/mcp/) | Dependency, MCP server | MIT |
| [ezdxf](https://pypi.org/project/ezdxf/) | Optional dependency, reads DXF files | MIT |
| [tapir-archicad-mcp](https://github.com/SzamosiMate/tapir-archicad-MCP) | Another MCP server mentioned in the documents, not a dependency | MIT |
| [HJPLUS Taiwan Architect Knowledge Base](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB) | Linked as further reading; `domain/height-ratio-archicad.md` restates the method of its height ratio entry in its own words with attribution and includes none of its text | Content CC BY-SA 4.0, scripts Apache-2.0 |

For indirect dependencies and versions, see `uv.lock`.
