#!/usr/bin/env python3
"""Generate the knowledge site (docs/*.html) from the repository's sources.

Sources of truth:
  domain/*.md, principles/*.md, .claude/skills/*/SKILL.md  (OKF frontmatter + index.md order)
  registered MCP tools                                       (build_server().list_tools())
  versions.py                                                (version matrix)

Never hand-edit the generated pages. `--check` exits 1 when a page differs
from what the sources produce (used by tests and CI).
"""

from __future__ import annotations

import asyncio
import html
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
REPO = "https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/"
sys.path.insert(0, str(ROOT / "src"))

PAGES = [
    ("index.html", "首頁"),
    ("domain.html", "Domain 方法"),
    ("skills.html", "Skills"),
    ("tools.html", "Tools"),
    ("principles.html", "原則"),
]
LINK = re.compile(r"^\s*\*\s*\[[^\]]+\]\(([^)]+)\)")
HEAD = re.compile(r"^#\s+(.+)$")


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def frontmatter(p: Path) -> dict:
    t = p.read_text(encoding="utf-8")
    end = t.split("\n").index("---", 1)
    return yaml.safe_load("\n".join(t.split("\n")[1:end])) or {}


def bundle(root: Path) -> list[tuple[str, list[tuple[Path, dict]]]]:
    """Sections in index.md order: [(heading, [(path, frontmatter)])]."""
    sections: list[tuple[str, list]] = []
    for line in (root / "index.md").read_text(encoding="utf-8").splitlines():
        if m := HEAD.match(line):
            sections.append((m.group(1).strip(), []))
        elif (m := LINK.match(line)) and sections:
            p = (root / m.group(1)).resolve()
            sections[-1][1].append((p, frontmatter(p)))
    return sections


def badge(text: str, kind: str) -> str:
    return f'<span class="badge {esc(kind)}">{esc(text)}</span>'


def card(title, desc, href, badges, extra="") -> str:
    return (f'<article class="card"><h3><a href="{esc(href)}">{esc(title)}</a></h3>'
            f'<div class="badges">{"".join(badges)}</div><p>{esc(desc)}</p>{extra}</article>')


def layout(fname: str, title: str, body: str) -> str:
    nav = "".join(f'<a href="{f}"{" class=\"here\"" if f == fname else ""}>{esc(t)}</a>' for f, t in PAGES)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · ARCHICAD_MCP</title>
<link rel="stylesheet" href="site.css">
</head>
<body>
<header><div class="wrap"><a class="brand" href="index.html">ARCHICAD_MCP</a><nav>{nav}</nav></div></header>
<main class="wrap">
<h1>{esc(title)}</h1>
{body}
</main>
<footer><div class="wrap">本頁由 <code>scripts/gen_site.py</code> 從原始檔產生，請勿手改。 · <a href="{REPO}">原始碼</a></div></footer>
</body>
</html>
"""


def concept_badges(fm: dict) -> list[str]:
    b = [badge(fm.get("status", "stable"), "status-" + str(fm.get("status", "stable")))]
    ver = (fm.get("metadata") or {}).get("verification")
    if ver:
        b.append(badge(ver, "ver-" + ver))
    return b


def concept_page(root: Path, fname: str, title: str, intro: str, label=lambda p, fm: fm.get("title")) -> str:
    parts = [f'<p class="lead">{intro}</p>']
    for heading, items in bundle(root):
        parts.append(f"<h2>{esc(heading)}</h2><div class=\"grid\">")
        for p, fm in items:
            href = REPO + p.relative_to(ROOT).as_posix()
            parts.append(card(label(p, fm), fm.get("description"), href, concept_badges(fm)))
        parts.append("</div>")
    return layout(fname, title, "\n".join(parts))


def tools_page() -> str:
    from archicad_study_mcp.server import build_server
    from archicad_study_mcp.tools.registry import TOOL_POLICY

    tools = asyncio.run(build_server(lambda: None).list_tools())
    counts = {a: sum(1 for v in TOOL_POLICY.values() if v == a) for a in ("read", "visual", "write")}
    parts = [f'<p class="lead">目前註冊 {len(tools)} 支工具：read {counts["read"]}、visual {counts["visual"]}、'
             f'write {counts["write"]}。write 工具一律先預覽、經使用者確認才執行。</p><div class="grid">']
    for t in sorted(tools, key=lambda t: t.name):
        acc = TOOL_POLICY[t.name]
        params = ", ".join(sorted((t.input_schema or {}).get("properties", {}).keys()))
        extra = f'<p class="mono">{esc(t.name)}({esc(params)})</p>'
        parts.append(card(t.title or t.name, (t.description or "").split("\n\n")[0], "#" + t.name,
                          [badge(acc, "acc-" + acc)], extra).replace('<article class="card">', f'<article class="card" id="{esc(t.name)}">', 1))
    parts.append("</div>")
    return layout("tools.html", "Tools", "\n".join(parts))


def index_page() -> str:
    from archicad_study_mcp.versions import MIN_TAPIR_VERSION, SUPPORTED_ARCHICAD_VERSIONS, VERIFICATION

    def count(root):
        return sum(len(items) for _, items in bundle(root))

    rows = "".join(f"<tr><td>Archicad {v}</td><td>{badge(VERIFICATION[v], 'ver-' + VERIFICATION[v])}</td></tr>"
                   for v in SUPPORTED_ARCHICAD_VERSIONS)
    body = f"""<p class="lead">讓 AI 透過 MCP 在 Archicad 25–29 完成具體的建築工作流。三層結構沿用 BIM_MCP_study：domain 定義方法，skill 編排工具，tool 只做一件事。</p>
<div class="grid stats">
<a class="stat" href="domain.html"><b>{count(ROOT / "domain")}</b><span>Domain 方法</span></a>
<a class="stat" href="skills.html"><b>{count(ROOT / ".claude" / "skills")}</b><span>Skills</span></a>
<a class="stat" href="tools.html"><b>{len(__import__("archicad_study_mcp.tools.registry", fromlist=["x"]).TOOL_POLICY)}</b><span>Tools</span></a>
<a class="stat" href="principles.html"><b>{count(ROOT / "principles")}</b><span>原則</span></a>
</div>
<h2>版本驗證</h2>
<p>最低 Tapir 版本 {esc(MIN_TAPIR_VERSION)}。<code>offline</code> 代表只跑過離線測試，不代表該版本可用。</p>
<table><thead><tr><th>版本</th><th>驗證等級</th></tr></thead><tbody>{rows}</tbody></table>
<h2>格式</h2>
<p>domain、skills、principles 三個目錄都是 <a href="https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md">Open Knowledge Format v0.3</a> bundle，同時保留 BIM_MCP_study 的欄位，可直接回貢獻 BIM_MCP_study 或 HJPLUS 台灣建築師知識庫。</p>
"""
    return layout("index.html", "ARCHICAD_MCP 知識站", body)


CSS = """:root{--bg:#fafaf7;--fg:#1d1d1b;--muted:#5f5f58;--card:#fff;--line:#e4e2da;--accent:#0b6e4f}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--muted:#a3a29b;--card:#1d1d1b;--line:#33332f;--accent:#5cc29a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 system-ui,-apple-system,"Noto Sans TC","Microsoft JhengHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px}a{color:var(--accent)}
header{border-bottom:1px solid var(--line);background:var(--card)}header .wrap{display:flex;gap:24px;align-items:center;min-height:56px;flex-wrap:wrap}
.brand{font-weight:700;text-decoration:none;color:var(--fg)}nav a{margin-right:16px;text-decoration:none;color:var(--muted)}nav a.here{color:var(--fg);font-weight:600}
h1{margin:32px 0 8px}h2{margin:32px 0 12px;font-size:1.2rem}.lead{color:var(--muted);max-width:760px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}.card h3{margin:0 0 6px;font-size:1rem}.card p{margin:6px 0 0;color:var(--muted);font-size:.92rem}
.badges{display:flex;gap:6px;flex-wrap:wrap}.badge{font-size:.75rem;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted)}
.badge.acc-write,.badge.status-deprecated{border-color:#c0392b;color:#c0392b}.badge.acc-visual{border-color:#b7791f;color:#b7791f}
.badge.ver-live-windows,.badge.ver-live-macos,.badge.ver-live-both,.badge.status-stable{border-color:var(--accent);color:var(--accent)}
.mono{overflow-wrap:anywhere}.stats{grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
.mono,code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85rem}
.stats .stat{display:block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;text-decoration:none;color:var(--fg)}.stat b{display:block;font-size:2rem}.stat span{color:var(--muted)}
table{border-collapse:collapse}td,th{border-bottom:1px solid var(--line);padding:6px 14px 6px 0;text-align:left}
footer{margin-top:48px;border-top:1px solid var(--line);padding:16px 0;color:var(--muted);font-size:.85rem}
"""


def render() -> dict[str, str]:
    return {
        "index.html": index_page(),
        "domain.html": concept_page(ROOT / "domain", "domain.html", "Domain 方法",
                                    "建築作業的方法正本。AI 執行工作流前先讀對應條目；skill 與 domain 衝突時以 domain 為準。"),
        "skills.html": concept_page(ROOT / ".claude" / "skills", "skills.html", "Skills",
                                    "AI 工作流：先呼叫哪些工具、在哪裡停下來等使用者確認。", label=lambda p, fm: fm.get("name")),
        "tools.html": tools_page(),
        "principles.html": concept_page(ROOT / "principles", "principles.html", "原則",
                                        "本專案的原則、撰寫標準、工具能力邊界與正反教材。上游理念文件以連結引用。"),
        "site.css": CSS,
        ".nojekyll": "",
    }


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for name, content in render().items():
        path = OUT / name
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
        else:
            path.write_text(content, encoding="utf-8")
    if check and stale:
        print("stale site pages (run python scripts/gen_site.py):", ", ".join(stale))
        return 1
    print("site up to date" if check else f"wrote {len(render())} files to docs/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
