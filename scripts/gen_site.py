#!/usr/bin/env python3
"""Generate the knowledge site (docs/) from the repository's sources.

The repository is the database; the site is a view of it.

Sources of truth:
  domain/*.md, principles/*.md, .claude/skills/*/SKILL.md  (OKF frontmatter, index.md order)
  docs/*.md guides listed in GUIDES                          (rendered as pages)
  site/platform/{body.html,page.css,page.js}                 (Archwiz Platform page; images in docs/img/platform/)
  registered MCP tools                                       (build_server().list_tools())
  versions.py, CHANGELOG.md, pyproject version               (matrix, updates, version, README badges)

README buttons and badges are written to docs/img/readme/*.svg. The README banners are not generated here:
their sources are site/readme/banner.html and site/readme/banner-en.html.

The site pages (docs/*.html, docs/d, docs/s, docs/p, docs/en, docs/site.css, docs/.nojekyll) are not
committed: .gitignore lists them and the pages workflow generates them when it deploys. Run this script to
preview the site locally, then open docs/index.html. The README images stay committed, because the README on
GitHub shows them.

`--check` writes nothing. It renders the whole site and exits 1 when a required page or a page of a source
is missing, a page is empty or cut off, an internal link, image or section link points nowhere, or a
committed README image differs from what the sources produce.
"""

from __future__ import annotations

import asyncio
import html
import posixpath
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import markdown
from markdown.extensions.toc import slugify_unicode  # same anchors as GitHub for Chinese headings
import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
REPO_URL = "https://github.com/Archwiz-boss/ARCHICAD_MCP"
BLOB = REPO_URL + "/blob/main/"
sys.path.insert(0, str(ROOT / "src"))

GENERATED_DIRS = ("d", "s", "p", "en")
COMMITTED = "img/readme/"  # generated and committed; every other generated file is ignored by git
BILINGUAL_INDEXES = ("index.html", "domain.html", "skills.html", "tools.html")
REQUIRED = ("index.html", "domain.html", "skills.html", "tools.html", "principles.html",
            "platform.html", "site.css", ".nojekyll")
LINK = re.compile(r"^\s*\*\s*\[[^\]]+\]\(([^)]+)\)")
HEAD = re.compile(r"^#\s+(.+)$")
H1 = re.compile(r"^#\s+.+\n+", re.M)

# Guides rendered from docs/*.md: (source, page, sheet, short title)
GUIDES = [
    ("docs/install.md", "install.html", "A-010", "安裝與設定"),
    ("docs/skill-mapping.md", "mapping.html", "A-020", "Skill 轉譯對照"),
    ("docs/version-support.md", "versions.html", "A-030", "版本支援"),
    ("docs/contributing-upstream.md", "contributing.html", "A-040", "回貢獻上游"),
    ("docs/privacy.md", "privacy.html", "A-050", "隱私權說明"),
]
NAV = [
    ("install.html", "安裝"),
    ("domain.html", "Domain"),
    ("skills.html", "Skills"),
    ("tools.html", "Tools"),
    ("principles.html", "原則"),
    ("mapping.html", "轉譯對照"),
    ("platform.html", "Platform"),
]
NAV_EN = [
    ("install.html", "Install"),
    ("domain.html", "Domain"),
    ("skills.html", "Skills"),
    ("tools.html", "Tools"),
    ("principles.html", "Principles"),
    ("mapping.html", "Mapping"),
    ("platform.html", "Platform"),
]
ACCESS_LABEL = {"read": "唯讀", "visual": "暫態視覺", "write": "寫入"}
STATUS_LABEL = {"draft": "draft 草稿", "stable": "stable", "deprecated": "deprecated"}
METHOD_LABELS = {
    "zh-Hant": {"draft": "草稿", "stable": "穩定", "deprecated": "已停用"},
    "en": {"draft": "Draft", "stable": "Stable", "deprecated": "Deprecated"},
}
LIVE_LABELS = {
    "zh-Hant": {"passed": "通過", "ran": "可執行但數值未核對", "retest": "待重測", "offline": "只有離線測試"},
    "en": {"passed": "Passed", "ran": "Ran, values unchecked", "retest": "Needs retesting", "offline": "Offline tests only"},
}
VER_LABEL = {"offline": "離線測試", "partial-windows": "部分工具實機 Windows",
             "live-windows": "實機 Windows", "live-macos": "實機 macOS",
             "live-both": "實機 Win＋Mac"}
VER_LABEL_EN = {"offline": "Offline tests", "partial-windows": "Partial live (Windows)",
                "live-windows": "Live (Windows)", "live-macos": "Live (macOS)",
                "live-both": "Live (Win + Mac)"}


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


# ---------------------------------------------------------------- sources

@dataclass
class Concept:
    kind: str            # domain | skill | principle
    src: Path
    fm: dict
    body: str
    page: str            # e.g. d/zone-numbering.html
    sheet: str
    section: str
    tools: list[str] = field(default_factory=list)
    domains: list[Concept] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.fm.get("name") if self.kind == "skill" else self.fm.get("title")

    @property
    def rel(self) -> str:
        return self.src.relative_to(ROOT).as_posix()


def split_frontmatter(p: Path) -> tuple[dict, str]:
    lines = p.read_text(encoding="utf-8").split("\n")
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end])) or {}, "\n".join(lines[end + 1:])


def bundle(kind: str, root: Path, prefix: str, sheet_base: int) -> list[Concept]:
    out: list[Concept] = []
    section = ""
    for line in (root / "index.md").read_text(encoding="utf-8").splitlines():
        if m := HEAD.match(line):
            section = m.group(1).strip()
        elif m := LINK.match(line):
            p = (root / m.group(1)).resolve()
            fm, body = split_frontmatter(p)
            slug = p.parent.name if kind == "skill" else p.stem
            n = sheet_base + len(out) + 1
            out.append(Concept(kind, p, fm, body, f"{prefix}/{slug}.html", f"A-{n:03d}", section))
    return out


def load_tools():
    from archicad_study_mcp.server import build_server
    from archicad_study_mcp.tools.registry import TOOL_POLICY

    tools = sorted(asyncio.run(build_server(lambda: None).list_tools()), key=lambda t: t.name)
    return tools, TOOL_POLICY


def changelog(limit: int = 3) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    for line in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if len(out) == limit:
                break
            out.append((line[3:].strip(), []))
        elif line.startswith("- ") and out:
            out[-1][1].append(line[2:].strip())
    return out


def project_version() -> str:
    m = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "?"


@dataclass
class Site:
    domain: list[Concept]
    skills: list[Concept]
    principles: list[Concept]
    tools: list
    policy: dict
    version: str

    @property
    def concepts(self) -> list[Concept]:
        return self.domain + self.skills + self.principles

    def page_for_source(self, rel: str) -> str | None:
        for c in self.concepts:
            if c.rel == rel:
                return c.page
        for src, page, _, _ in GUIDES:
            if src == rel:
                return page
        return {"README.md": None}.get(rel)


def load() -> Site:
    tools, policy = load_tools()
    site = Site(
        bundle("domain", ROOT / "domain", "d", 100),
        bundle("skill", ROOT / ".claude" / "skills", "s", 200),
        bundle("principle", ROOT / "principles", "p", 400),
        tools, policy, project_version(),
    )
    names = [t.name for t in tools]
    tool_name = re.compile(r"(?<![a-zA-Z0-9_])(?:" + "|".join(map(re.escape, names)) + r")(?![a-zA-Z0-9_])")
    by_path = {c.rel: c for c in site.domain}
    for c in site.domain + site.skills:
        c.tools = sorted(set(tool_name.findall(c.body)))
    for skill in site.skills:
        references = set(re.findall(r"(?<![\w/.-])domain/[\w-]+\.md(?![\w/.-])", skill.body))
        skill.domains = [domain for path, domain in by_path.items() if path in references]
        # A single explicit primary method can inherit tools. A reference in
        # a multi-method workflow does not identify which tool serves it.
        primary = re.search(r"^Method: `(domain/[\w-]+\.md)`", skill.body, re.M)
        if primary and primary[1] in by_path:
            domain = by_path[primary[1]]
            domain.tools = sorted(set(domain.tools).union(skill.tools))
    return site


# ---------------------------------------------------------------- markdown

MD_EXT = ["tables", "fenced_code", "footnotes", "toc", "sane_lists"]
HREF = re.compile(r'href="([^"#:]+?)(#[^"]*)?"')
CODE_PATH = re.compile(r"<code>((?:domain|principles|docs|\.claude/skills)/[\w./-]+\.md|[\w-]+/SKILL\.md|[\w-]+\.md)</code>")


def md_to_html(text: str, src_rel: str, page: str, site: Site, *, lang: str = "zh-Hant") -> str:
    body = markdown.markdown(H1.sub("", text, count=1), extensions=MD_EXT,
                             extension_configs={"toc": {"permalink": False, "slugify": slugify_unicode}})
    src_dir = posixpath.dirname(src_rel)
    up = "../" * page.count("/")

    def target(rel: str) -> str:
        page_ = site.page_for_source(rel)
        return up + localized_page(page_, lang) if page_ else BLOB + rel

    def fix(m: re.Match) -> str:
        path, frag = m.group(1), m.group(2) or ""
        rel = posixpath.normpath(posixpath.join(src_dir, path))
        if rel.startswith(".."):
            return m.group(0)
        return f'href="{esc(target(rel))}{frag}"'

    def code_link(m: re.Match) -> str:
        raw = m.group(1)
        if raw.startswith(("domain/", "principles/", "docs/", ".claude/")):
            rel = raw
        elif raw.endswith("/SKILL.md"):
            rel = ".claude/skills/" + raw
        else:
            rel = posixpath.join(src_dir, raw)
        if (ROOT / rel).exists():
            return f'<a href="{esc(target(rel))}"><code>{raw}</code></a>'
        return m.group(0)

    body = HREF.sub(fix, body)
    body = CODE_PATH.sub(code_link, body)
    return body.replace("<table>", '<div class="table"><table>').replace("</table>", "</table></div>")


# ---------------------------------------------------------------- layout

def has_english_page(page: str) -> bool:
    return page in BILINGUAL_INDEXES or page.startswith(("d/", "s/"))


def localized_page(page: str, lang: str) -> str:
    return f"en/{page}" if lang == "en" and has_english_page(page) else page


def marker(num: str, sheet: str) -> str:
    return f'<span class="marker"><b>{esc(num)}</b><i>{esc(sheet)}</i></span>'


def titleblock(sheet: str, name: str, stage: str, site: Site, *, lang: str = "zh-Hant") -> str:
    from archicad_study_mcp.versions import VERIFICATION

    verified = sum(1 for v in VERIFICATION.values() if v.startswith("live"))
    total = len(VERIFICATION)
    pct = round(100 * verified / total) if total else 0
    if lang == "en":
        aria, k_sheet, k_title, k_stage, live_txt = (
            "Drawing title block", "SHEET", "TITLE", "STAGE", f"Versions fully live-tested {verified}/{total}"
        )
    else:
        aria, k_sheet, k_title, k_stage, live_txt = (
            "圖說標題欄", "圖號", "圖名", "階段", f"全部工具通過實測的版本 {verified}/{total}"
        )
    return f"""<aside class="titleblock" aria-label="{aria}">
<div class="tb-head"><span>ARCHWIZ BRIDGE</span><span>{esc(site.version)}</span></div>
<div class="tb-row"><span>{k_sheet}</span><b>{esc(sheet)}</b></div>
<div class="tb-row"><span>{k_title}</span><b>{esc(name)}</b></div>
<div class="tb-row"><span>{k_stage}</span><b>{esc(stage)}</b></div>
<div class="tb-split"><span>Domain</span><b>{len(site.domain)}</b><span>Skill</span><b>{len(site.skills)}</b><span>Tool</span><b>{len(site.tools)}</b></div>
<div class="tb-bar"><span class="bar"><i style="width:{pct}%"></i></span><em>{live_txt}</em></div>
</aside>"""


def layout(page: str, title: str, sheet: str, body: str, site: Site, *, desc: str = "",
           css: str = "", js: str = "", lang: str = "zh-Hant") -> str:
    up = "../" * page.count("/")
    is_en = lang == "en"
    nav_items = NAV_EN if is_en else NAV
    localized_nav = [(localized_page(href, lang), label) for href, label in nav_items]
    links = "".join(
        f'<a href="{up}{target}"{" aria-current=\"page\"" if target == page else ""}>{esc(label)}</a>'
        for target, label in localized_nav)
    if is_en:
        home_href, sub_label, skip_txt, menu_aria = f"{up}en/index.html", "DOCS", "Skip to main content", "Menu"
        alt = up + page.removeprefix("en/")
        lang_sw = (f'<span class="lang-switch" aria-label="Language">'
                   f'<a href="{alt}" lang="zh-Hant" hreflang="zh-Hant">中</a>'
                   f'<span class="on" aria-current="true">EN</span></span>')
        alt_link = f'\n<link rel="alternate" hreflang="zh-Hant" href="{alt}">'
        foot_html = (
            f'<p><b>Archwiz Bridge</b> · Run architectural workflows in Archicad 25–29 with AI · MIT License</p>\n'
            f'<p class="mono">Sheet {esc(sheet)} · Generated from repository sources by <code>scripts/gen_site.py</code>.</p>\n'
            f'<p>Graphisoft and Archicad are registered trademarks of Graphisoft SE. Other names may be trademarks of their respective owners. '
            f'Archwiz Bridge is an independent project for use with Archicad software and is not affiliated with, authorized, sponsored, endorsed or otherwise approved by Graphisoft SE.</p>\n'
            f'<p><a href="{up}privacy.html#privacy-notice">Privacy</a> · <a href="{BLOB}SECURITY.md">Security</a> · <a href="{REPO_URL}">Source</a> · <a href="{BLOB}README.en.md">English README</a> · '
            f'<a href="https://github.com/shuotao/REVIT_MCP_study">BIM_MCP_study</a> · '
            f'<a href="https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/">HJPLUS KB</a> · '
            f'<a href="https://github.com/ENZYME-APD/tapir-archicad-automation">Tapir</a> · '
            f'<a href="https://archwiz.net">archwiz.net</a></p>'
        )
    else:
        home_href, sub_label, skip_txt, menu_aria = f"{up}index.html", "知識站", "跳到主要內容", "選單"
        alt = f"{up}en/{page if has_english_page(page) else 'index.html'}"
        lang_sw = (f'<span class="lang-switch" aria-label="語言切換">'
                   f'<span class="on" aria-current="true">中</span>'
                   f'<a href="{alt}" lang="en" hreflang="en">EN</a></span>')
        alt_link = f'\n<link rel="alternate" hreflang="en" href="{alt}">' if has_english_page(page) else ""
        foot_html = (
            f'<p><b>Archwiz Bridge</b> · 讓 AI 在 Archicad 25–29 執行建築工作流程 · MIT License</p>\n'
            f'<p class="mono">本頁圖號 {esc(sheet)} · 由 <code>scripts/gen_site.py</code> 從 repo 原始檔產生，改 repo 內容，網頁就跟著更新。</p>\n'
            f'<p>Graphisoft 與 Archicad 是 Graphisoft SE 的註冊商標，其他名稱可能是各自所有人的商標。'
            f'Archwiz Bridge 是獨立專案，供 Archicad 軟體使用，與 Graphisoft SE 沒有隸屬關係，也未經其授權、贊助、背書或核准。</p>\n'
            f'<p><a href="{up}privacy.html">隱私權說明</a> · <a href="{BLOB}SECURITY.md">資安回報</a> · <a href="{REPO_URL}">原始碼</a> · <a href="https://github.com/shuotao/REVIT_MCP_study">BIM_MCP_study</a> · '
            f'<a href="https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/">HJPLUS 知識庫</a> · '
            f'<a href="https://github.com/ENZYME-APD/tapir-archicad-automation">Tapir</a> · '
            f'<a href="https://archwiz.net">archwiz.net</a></p>'
        )
    xs = "".join(f"<span>{i}</span>" for i in range(1, 9))
    ys = "".join(f"<span>{c}</span>" for c in "ABCDE")
    return f"""<!DOCTYPE html>
<html lang="{esc(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Archwiz Bridge</title>
<meta name="description" content="{esc(desc or title)}">{alt_link}
<link rel="stylesheet" href="{up}site.css">{f"<style>{css}</style>" if css else ""}
</head>
<body>
<div class="ruler-x" aria-hidden="true">{xs}</div><div class="ruler-y" aria-hidden="true">{ys}</div>
<div class="frame" aria-hidden="true"></div>
<a class="skip" href="#main">{skip_txt}</a>
<header class="nav">
<a class="logo" href="{home_href}"><span class="aw">AW</span><span class="wordmark">Archwiz Bridge</span><small>{sub_label}</small></a>
<nav class="links">{links}</nav>
{lang_sw}
<a class="cta" href="{REPO_URL}">GitHub</a>
<details class="menu"><summary aria-label="{menu_aria}"><span></span><span></span></summary><nav>{links}<a href="{REPO_URL}">GitHub</a></nav></details>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
<div class="foot-inner">
{foot_html}
</div>
</footer>{f"<script>{js}</script>" if js else ""}
</body>
</html>
"""


def sheet_head(num: str, sheet: str, eyebrow: str, title: str, lead: str, site: Site, stage: str,
               extra: str = "", *, lang: str = "zh-Hant") -> str:
    return f"""<section class="sheet-head">
<div class="sheet-text">
<p class="eyebrow">{marker(num, sheet)}<span>{esc(eyebrow)}</span></p>
<h1>{esc(title)}</h1>
<p class="lead">{lead}</p>
{extra}
</div>
{titleblock(sheet, title, stage, site, lang=lang)}
</section>"""


def tag(text: str, kind: str) -> str:
    return f'<span class="tag {esc(kind)}">{esc(text)}</span>'


def concept_tags(c: Concept, lang: str = "zh-Hant") -> str:
    st = str(c.fm.get("status", "draft"))
    labels = METHOD_LABELS["en"] if lang == "en" else STATUS_LABEL
    tags = [tag(labels.get(st, st), "st-" + st)]
    ver = (c.fm.get("metadata") or {}).get("verification")
    if c.kind == "principle" and ver:
        tags.append(tag(VER_LABEL.get(ver, ver), "ver-" + ver))
    return "".join(tags)


def concept_card(c: Concept, *, lang: str = "zh-Hant") -> str:
    extra = ""
    href = posixpath.relpath(localized_page(c.page, lang), "en" if lang == "en" else ".")
    if c.kind == "skill" and c.tools:
        extra = '<p class="uses">' + " ".join(f'<a class="mono" href="tools.html#{t}">{t}</a>' for t in c.tools) + "</p>"
    words = " ".join([str(c.title), str(c.fm.get("description", "")), " ".join(c.tools)])
    return (f'<article class="card" data-search="{esc(words.lower())}">'
            f'<p class="card-meta"><span class="mono">{esc(c.sheet)}</span>{concept_tags(c, lang)}</p>'
            f'<h3><a href="{href}">{esc(c.title)}</a></h3>'
            f'<p>{esc(c.fm.get("description"))}</p>{extra}</article>')


def search_box(lang: str) -> str:
    placeholder = "Filter by keyword, e.g. zone, story, write" if lang == "en" else "輸入關鍵字篩選，例如 zone、樓層、寫入"
    return f"""<label class="search"><span class="mono">FILTER</span><input type="search" placeholder="{placeholder}" oninput="var q=this.value.trim().toLowerCase();document.querySelectorAll('[data-search]').forEach(function(e){{e.hidden=q&&e.dataset.search.indexOf(q)<0}})"></label>"""


def live_result(name: str) -> str:
    from archicad_study_mcp.versions import LIVE_TOOLS

    return LIVE_TOOLS.get(28, {}).get(name, "offline")


def status_tag(result: str, lang: str, count: int | None = None) -> str:
    label = LIVE_LABELS[lang][result]
    return tag(label if count is None else f"{label} {count}", f"live-{result}")


def status_panel(tools: str, methods: str, scope_href: str, lang: str) -> str:
    if lang == "en":
        tool_label, method_label = "Tool status", "Method status"
        scope = "Live test results apply to Archicad 28 on Windows. Other versions and macOS have offline tests only."
        evidence = "Version support (ZH)"
    else:
        tool_label, method_label = "工具狀態", "方法狀態"
        scope = "實測結果僅適用 Archicad 28 Windows。其他版本與 macOS 只有離線測試。"
        evidence = "版本支援"
    return (f'<dl class="status-panel"><div class="tool-status"><dt>{tool_label}</dt><dd>{tools}</dd></div>'
            f'<div class="method-status"><dt>{method_label}</dt><dd>{methods}</dd></div></dl>'
            f'<p class="status-scope">{scope} <a href="{scope_href}">{evidence}</a></p>')


def method_confirmed(c: Concept) -> bool:
    """A human sign-off in the Domain header that is not older than the content."""
    generated_at = (c.fm.get("generated") or {}).get("at")
    events = c.fm.get("verified") or []
    if isinstance(events, dict):
        events = [events]
    for event in events:
        if not event["by"].startswith("human:"):
            continue
        try:
            reviewed = datetime.fromisoformat(str(event["at"]))
            current = generated_at is None or reviewed >= datetime.fromisoformat(str(generated_at))
        except (TypeError, ValueError):
            continue
        if current:
            return True
    return False


def domain_method_status(c: Concept, lang: str) -> str:
    status = c.fm.get("status", "draft")
    label = METHOD_LABELS[lang].get(status, status)
    if method_confirmed(c):
        review = "Architect reviewed" if lang == "en" else "建築師已確認"
    else:
        review = "Awaiting architect review" if lang == "en" else "尚未經建築師確認"
    return f'{tag(label, "st-" + status)} {review}'


def concept_status(c: Concept, up: str, lang: str) -> str:
    en = lang == "en"
    local = f"{up}en/" if en else up
    tools = ('<ul class="status-items">' + "".join(
        f'<li><a class="mono" href="{local}tools.html#{esc(name)}">{esc(name)}</a>{status_tag(live_result(name), lang)}</li>'
        for name in c.tools) + "</ul>") if c.tools else ("No associated tools" if en else "沒有對應的工具")
    if c.kind == "domain":
        methods = domain_method_status(c, lang)
    elif c.domains:
        methods = '<ul class="status-items">' + "".join(
            f'<li><a lang="zh-Hant" href="{local}{d.page}">{esc(d.title)}</a>{domain_method_status(d, lang)}</li>'
            for d in c.domains) + "</ul>"
    else:
        methods = "No Domain method referenced" if en else "未引用任何 Domain 方法"
    return status_panel(tools, methods, f"{up}versions.html", lang)


# ---------------------------------------------------------------- pages

def list_page(page: str, num: str, sheet: str, eyebrow: str, title: str, lead: str,
              items: list[Concept], site: Site, *, lang: str = "zh-Hant") -> str:
    count = f"{len(items)} entries" if lang == "en" else f"{len(items)} 份"
    parts = [sheet_head(num, sheet, eyebrow, title, lead, site, count, search_box(lang), lang=lang)]
    sections: dict[str, list[Concept]] = {}
    for c in items:
        sections.setdefault(c.section, []).append(c)
    for i, (sec, cs) in enumerate(sections.items(), 1):
        parts.append(f'<section class="block"><h2 class="sec"><span class="mono">{i:02d}</span>{esc(sec)}</h2>'
                     f'<div class="grid">{"".join(concept_card(c, lang=lang) for c in cs)}</div></section>')
    return layout(page, title, sheet, "\n".join(parts), site, desc=lead, lang=lang)


def concept_page(c: Concept, site: Site, kind_label: str, list_page_: str, *, lang: str = "zh-Hant") -> str:
    page = localized_page(c.page, lang)
    up = "../" * page.count("/")
    local = "../"
    en = lang == "en"
    fm = c.fm
    meta = fm.get("metadata") or {}
    rows = [("Source file" if en else "來源檔", f'<a class="mono" href="{BLOB}{esc(c.rel)}">{esc(c.rel)}</a>')]
    if meta.get("archicad_versions"):
        rows.append(("Archicad", esc("、".join(str(v) for v in meta["archicad_versions"]))))
    gen = fm.get("generated") or {}
    if gen:
        rows.append(("Generated" if en else "產生", esc(f'{gen.get("by", "")} · {str(gen.get("at", ""))[:10]}')))
    if c.kind == "principle" and fm.get("verified"):
        rows.append(("確認", esc("；".join(f'{v.get("by")} {str(v.get("at"))[:10]}' for v in fm["verified"]))))
    if c.kind == "domain":
        users = [s for s in site.skills if any(d is c for d in s.domains)]
        if users:
            rows.append(("Referenced by" if en else "被這些 skill 引用",
                         " ".join(f'<a href="{local}{s.page}">{esc(s.title)}</a>' for s in users)))
    if fm.get("sources"):
        rows.append(("Sources" if en else "出處", "<br>".join(
            f'<a href="{esc(s.get("resource"))}">{esc(s.get("title") or s.get("resource"))}</a>' for s in fm["sources"])))
    if meta.get("tags"):
        rows.append(("Tags" if en else "標籤", " ".join(tag(t, "plain") for t in meta["tags"])))
    info = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    lead = esc(fm.get("description"))
    extra = concept_status(c, up, lang) if c.kind != "principle" else ""
    if c.kind == "principle":
        lead += f'<br><span class="tags">{concept_tags(c)}</span>'
    back = f'<p class="crumb"><a href="{local}{list_page_}">← {esc(kind_label)}</a> / <span class="mono">{esc(c.sheet)}</span></p>'
    content_lang = "en" if c.kind == "skill" else "zh-Hant"
    body = (back + sheet_head(c.sheet[-2:], c.sheet, f"{kind_label}｜{c.section}", str(c.title), lead, site, kind_label, extra, lang=lang)
            + f'<section class="doc-wrap"><div class="doc" lang="{content_lang}">{md_to_html(c.body, c.rel, page, site, lang=lang)}</div>'
            + f'<aside class="doc-info"><div class="table"><table class="info">{info}</table></div></aside></section>')
    return layout(page, str(c.title), c.sheet, body, site, desc=str(fm.get("description", "")), lang=lang)


def tools_page(site: Site, *, lang: str = "zh-Hant") -> str:
    en = lang == "en"
    access_labels = {"read": "Read-only", "visual": "Temporary visual", "write": "Write"} if en else ACCESS_LABEL
    counts = Counter(site.policy.values())
    confirmed = sum(map(method_confirmed, site.domain))
    pending = len(site.domain) - confirmed
    if en:
        lead = (f"{len(site.tools)} registered tools: {counts['read']} read-only, {counts['visual']} temporary visual, "
                f"{counts['write']} write. Write tools require a preview and user confirmation.")
        method_summary = (f'<a href="domain.html">Domain methods</a>: {pending} awaiting architect review, '
                          f'{confirmed} architect reviewed.')
    else:
        lead = (f"目前註冊 {len(site.tools)} 支工具：唯讀 {counts['read']}、暫態視覺 {counts['visual']}、寫入 {counts['write']}。"
                "寫入工具一律先預覽、經使用者確認才執行。卡片內容直接取自 server 註冊的說明。")
        method_summary = (f'<a href="domain.html">Domain 方法</a>：尚未經建築師確認 {pending} 份，'
                          f'建築師已確認 {confirmed} 份。')
    live_counts = Counter(live_result(t.name) for t in site.tools)
    tool_summary = '<span class="status-counts">' + " ".join(
        status_tag(result, lang, live_counts[result]) for result in LIVE_LABELS[lang] if live_counts[result]
    ) + "</span>"
    required = "<em>Required</em>" if en else "<em>必填</em>"
    used_by: dict[str, list[Concept]] = {}
    for s in site.skills:
        for t in s.tools:
            used_by.setdefault(t, []).append(s)
    cards = []
    for t in site.tools:
        acc = site.policy[t.name]
        schema = t.input_schema or {}
        req = set(schema.get("required", []))
        params = "".join(
            f'<li><code>{esc(k)}</code>{required if k in req else ""}'
            f'<span>{esc(v.get("type") or ("/".join(x.get("type", "") for x in v.get("anyOf", []))))}</span></li>'
            for k, v in schema.get("properties", {}).items())
        desc = "".join(f"<p>{esc(p)}</p>" for p in (t.description or "").split("\n\n") if p.strip())
        skills = " ".join(f'<a href="{s.page}">{esc(s.title)}</a>' for s in used_by.get(t.name, []))
        words = f"{t.name} {t.title} {acc} {access_labels[acc]} {t.description}".lower()
        cards.append(
            f'<article class="card tool" id="{esc(t.name)}" data-search="{esc(words)}">'
            f'<p class="card-meta">{tag(access_labels[acc], "acc-" + acc)}{status_tag(live_result(t.name), lang)}</p>'
            f'<h3 class="mono">{esc(t.name)}</h3><p class="sub">{esc(t.title)}</p>{desc}'
            + (f'<ul class="params">{params}</ul>' if params else "")
            + (f'<p class="uses">{"Skills " if en else "Skill "}{skills}</p>' if skills else "") + "</article>")
    status = status_panel(tool_summary, method_summary, "../versions.html" if en else "versions.html", lang)
    count = f"{len(site.tools)} tools" if en else f"{len(site.tools)} 支"
    body = (sheet_head("03", "A-300", "TOOLS" if en else "TOOLS｜執行層", "Tools", lead, site, count,
                       status + search_box(lang), lang=lang)
            + f'<section class="block"><div class="grid wide">{"".join(cards)}</div></section>')
    return layout(localized_page("tools.html", lang), "Tools", "A-300", body, site, desc=lead, lang=lang)


def guide_page(src: str, page: str, sheet: str, short: str, site: Site) -> str:
    text = (ROOT / src).read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", text, re.M)
    title = m.group(1).strip() if m else short
    first = next((ln for ln in H1.sub("", text, count=1).split("\n\n") if ln.strip() and not ln.startswith(("|", "#", "```"))), "")
    lead = esc(re.sub(r"[`*]|\[([^\]]+)\]\([^)]+\)", r"\1", first.strip()))
    body = (sheet_head("", sheet, "GUIDE｜說明", title, lead, site, short)
            + f'<section class="doc-wrap single"><div class="doc">{md_to_html(text, src, page, site)}</div></section>')
    return layout(page, title, sheet, body, site, desc=lead)


def platform_page(site: Site) -> str:
    """The Archwiz Platform introduction. Screens are the real interface with fictional data."""
    src = {n: (ROOT / "site" / "platform" / n).read_text(encoding="utf-8") for n in ("body.html", "page.css", "page.js")}
    return layout("platform.html", "Archwiz Platform 即將推出", "A-500", src["body.html"], site,
                  desc="Archwiz Platform 是即將推出的 Archicad 28 外掛：面積計算連動、AI 對話、情境圖管理、圖庫物件與專案檢查。",
                  css="\n" + src["page.css"], js="\n" + src["page.js"])


def index_page(site: Site) -> str:
    from archicad_study_mcp.versions import MIN_TAPIR_VERSION, SUPPORTED_ARCHICAD_VERSIONS, VERIFICATION

    vers = f"{SUPPORTED_ARCHICAD_VERSIONS[0]}–{SUPPORTED_ARCHICAD_VERSIONS[-1]}"
    hero = f"""<section class="hero">
<div class="hero-text">
<p class="eyebrow mono">ARCHWIZ BRIDGE｜工作流程 × 方法</p>
<h1>讓 AI，走進 Archicad 的流程。</h1>
<p class="lead">用自然語言查詢、檢核、整理 Archicad 模型。這個站放的是 Archwiz Bridge 的安裝步驟、方法（Domain）、工作流程（Skill）、工具（Tool）與原則，全部由 repo 的原始檔自動產生。</p>
<p class="actions"><a class="btn dark" href="install.html">安裝並完成第一次查詢</a><a class="btn" href="domain.html">依任務找方法</a></p>
<dl class="facts"><div><dt>支援版本</dt><dd>Archicad {vers} · Windows／macOS</dd></div><div><dt>依賴</dt><dd>Tapir Add-On {esc(MIN_TAPIR_VERSION)} 以上</dd></div><div><dt>授權</dt><dd>MIT · 方法可回貢獻 BIM_MCP_study</dd></div></dl>
</div>
{titleblock("A-000", "首頁 · 知識站", "0 總覽", site)}
</section>"""

    steps = [
        ("1 · 認識", "先看懂三層分工", "Domain 定方法、Skill 編排流程、Tool 實際動 Archicad。", "#layers"),
        ("2 · 安裝", "交給 AI 安裝，或手動 clone", "直接貼 repo 網址讓 AI Agent 幫你 clone、裝 Tapir 與設定 MCP，或手動操作。", "install.html"),
        ("3 · 第一次成功", "做一次唯讀查詢", "問 AI「列出目前開著的 Archicad 專案」，不會改動模型。", "install.html#5-確認連線與第一次使用"),
        ("4 · 找方法", "依任務找 Domain 與 Skill", "編號、樓層、內外牆、上色、一致性檢查……先找方法，再找流程。", "domain.html"),
        ("5 · 貢獻", "把方法送回上游", "domain 檔案可直接回貢獻 BIM_MCP_study。", "contributing.html"),
        ("卡住了", "疑難排解", "找不到 Archicad、沒有 Tapir、寫入部分失敗，從症狀找入口。", "install.html#7-疑難排解"),
    ]
    step_cards = "".join(f'<a class="card step" href="{h}"><p class="card-meta mono">{esc(a)}</p><h3>{esc(b)}</h3><p>{esc(c)}</p></a>'
                         for a, b, c, h in steps)

    layers = [
        ("Domain", len(site.domain), "domain.html", "A-100", "方法正本：SOP、判斷規則、邊界。skill 與 domain 衝突時以 domain 為準。"),
        ("Skill", len(site.skills), "skills.html", "A-200", "AI 工作流：先呼叫哪些工具、在哪裡停下來等你確認。"),
        ("Tool", len(site.tools), "tools.html", "A-300", "實際對 Archicad 呼叫的 MCP 工具，分唯讀、暫態視覺、寫入三級。"),
    ]
    layer_cards = "".join(f'<a class="card layer" href="{h}"><p class="card-meta mono">{s}</p><b class="num">{n}</b><h3>{esc(t)}</h3><p>{esc(d)}</p></a>'
                          for t, n, h, s, d in layers)

    refs = [
        ("安裝與排錯", [("install.html", "deploy", "安裝與設定", "Tapir、uv、各 MCP client 的設定與疑難排解。"),
                    ("versions.html", "versions", "版本支援", "Archicad 25–29 各版本的驗證等級與證據。")]),
        ("理解設計理由", [("principles.html", "principles", "原則", f"{len(site.principles)} 份：原則總覽、能力邊界、session 防呆、正反教材。"),
                     ("d/archicad-terminology-map.html", "terminology", "Revit → Archicad 名詞對照", "名詞、資料歸屬、單位基準、Zone 面積邊界。")]),
        ("找方法、流程與工具", [("domain.html", "domain", f"{len(site.domain)} Domain", "由 repo 內 domain/*.md 產生的方法索引。"),
                        ("skills.html", "skills", f"{len(site.skills)} Skills", "AI 工作流索引，列出每支 skill 用到的工具。"),
                        ("tools.html", "tools", f"{len(site.tools)} Tools", "由 server 註冊資料產生，標示哪些會改動模型。")]),
        ("轉譯與貢獻", [("mapping.html", "mapping", "BIM_MCP 70 支 skill 對照", "A／B／C 分級、批次規劃與驗證計畫。"),
                   ("contributing.html", "contribute", "回貢獻上游", "把 Archicad 的方法送回 BIM_MCP_study 的流程。")]),
        ("台灣建築知識庫", [("d/building-code-lookup-tw.html", "codes", "建築法規查證入口", "主題對條號、去哪裡查、怎麼記錄。"),
                     ("d/height-ratio-archicad.html", "codes", "高度比與面前道路檢討",
                      "第 14、16、164 條與地方土管的高度比；方法來自條文與 HJPLUS 知識庫，上游沒有這項。"),
                     ("https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/", "external", "HJPLUS 台灣建築師知識庫",
                      "外部網站：台灣建築法規、建照、綠建材與施工實務。"),
                     ("https://github.com/shuotao/REVIT_MCP_study/tree/main/domain", "external", "BIM_MCP_study domain",
                      "外部網站：Revit 端的作業方法，本站方法的主要來源。")]),
        ("Archwiz 的其他工具", [("platform.html", "soon", "Archwiz Platform（即將推出）",
                        "Archicad 28 外掛，補上面積計算連動、內建圖庫與面板。本專案不需要它也能使用。")]),
    ]
    ref_html = ""
    for g, items in refs:
        ref_html += f'<div class="ref-group"><h3 class="mono">{esc(g)}</h3>' + "".join(
            f'<a class="ref" href="{h}"><span class="mono">{esc(k)}</span><b>{esc(t)}</b><em>{esc(d)}</em></a>' for h, k, t, d in items) + "</div>"

    matrix = "".join(f'<tr><td class="mono">Archicad {v}</td><td>{tag(VER_LABEL.get(lv, lv), "ver-" + lv)}</td></tr>'
                     for v, lv in VERIFICATION.items())
    updates = "".join(
        f'<article class="update"><p class="mono">{esc(head)}</p><ul>{"".join(f"<li>{esc(it.replace("`", ""))}</li>" for it in items)}</ul></article>'
        for head, items in changelog())

    def sec(num: str, sheet: str, title: str, inner: str, sid: str = "") -> str:
        idattr = f' id="{sid}"' if sid else ""
        return (f'<section class="block"{idattr}><p class="eyebrow">{marker(num, sheet)}<span>SECTION {num}</span></p>'
                f'<h2>{esc(title)}</h2>{inner}</section>')

    body = "\n".join([
        hero,
        sec("01", "A-001", "你現在要做什麼", f'<div class="grid">{step_cards}</div>'),
        sec("02", "A-002", "三層分工：方法、流程、工具", f'<div class="grid three">{layer_cards}</div>', "layers"),
        sec("03", "A-003", "依用途找頁面", f'<div class="refs">{ref_html}</div>'),
        sec("04", "A-004", "版本與驗證", '<div class="split"><div class="table"><table class="matrix">' + matrix
            + '</table></div><p class="note">Archicad 28 有部分工具在 Windows 實機通過，其他版本目前只通過離線測試。逐支工具的結果記在<a href="versions.html">版本支援</a>。'
              '標題欄的進度條只計算全部工具都通過實機驗證的版本。</p></div>'),
        sec("05", "A-005", "更新紀錄", f'<div class="updates">{updates}</div><p class="note">完整紀錄見 <a href="{BLOB}CHANGELOG.md">CHANGELOG.md</a>。</p>'),
    ])
    return layout("index.html", "知識站", "A-000", body, site,
                  desc="Archwiz Bridge：讓 AI 在 Archicad 25–29 執行建築工作流程的方法、流程與工具索引。")


def index_page_en(site: Site) -> str:
    from archicad_study_mcp.versions import LIVE_TOOLS, MIN_TAPIR_VERSION, SUPPORTED_ARCHICAD_VERSIONS, VERIFICATION

    vers = f"{SUPPORTED_ARCHICAD_VERSIONS[0]}–{SUPPORTED_ARCHICAD_VERSIONS[-1]}"
    ac28 = Counter(LIVE_TOOLS.get(28, {}).values())
    passed, ran, retest = ac28["passed"], ac28["ran"], ac28["retest"]
    hero = f"""<section class="hero">
<div class="hero-text">
<p class="eyebrow mono">ARCHWIZ BRIDGE｜WORKFLOWS × METHODS</p>
<h1>Bring AI into Archicad workflows.</h1>
<p class="lead">Query, check, and organize Archicad models in plain language. This site indexes the setup guide, domain SOPs, AI skills, named MCP tools, and governance principles—all generated from repository sources. Skills and tool definitions are in English; domain guides and reference docs are primarily in Traditional Chinese.</p>
<p class="actions"><a class="btn dark" href="{BLOB}README.en.md#installation">Install &amp; Quick Start (EN)</a><a class="btn" href="tools.html">Browse {len(site.tools)} Tools</a></p>
<dl class="facts"><div><dt>Supported</dt><dd>Archicad {vers} · Windows / macOS</dd></div><div><dt>Requires</dt><dd>Tapir Add-On {esc(MIN_TAPIR_VERSION)}+</dd></div><div><dt>License</dt><dd>MIT · Upstream-ready for BIM_MCP_study</dd></div></dl>
</div>
{titleblock("A-000", "Home · Knowledge Site", "0 Overview", site, lang="en")}
</section>"""

    steps = [
        ("1 · Overview", "Understand the three layers", "Domain defines the method, Skill orchestrates the workflow, Tool calls Archicad.", "#layers"),
        ("2 · Install", "Clone repo, Tapir & MCP", "Paste the repo URL to let an AI agent install everything, or follow the manual guide.", f"{BLOB}README.en.md#installation"),
        ("3 · First query", "Run a read-only check", "Ask AI to “list open Archicad projects” to verify the connection without touching the model.", "../install.html#5-確認連線與第一次使用"),
        ("4 · Workflows", "Browse Skills & Tools", f"{len(site.skills)} AI skills in English and {len(site.tools)} named tools with dry-run previews before writes.", "skills.html"),
        ("5 · Terminology", "Archicad EN ↔ ZH glossary", "Map official Archicad English and Traditional Chinese UI terms and Revit equivalents.", f"{BLOB}README.en.md#archicad-terminology"),
        ("Need help?", "Troubleshooting (ZH)", "Archicad not found, Tapir missing, or partial write failures—look up by symptom.", "../install.html#7-疑難排解"),
    ]
    step_cards = "".join(f'<a class="card step" href="{h}"><p class="card-meta mono">{esc(a)}</p><h3>{esc(b)}</h3><p>{esc(c)}</p></a>'
                         for a, b, c, h in steps)

    layers = [
        ("Domain", len(site.domain), "domain.html", "A-100", "Canonical methods (ZH): SOPs, judgment rules, and boundaries. Domain wins over skill on conflicts."),
        ("Skill", len(site.skills), "skills.html", "A-200", "AI workflows (EN): which tools to call first and where to pause for user confirmation."),
        ("Tool", len(site.tools), "tools.html", "A-300", "Named MCP tools calling Archicad, classified as read, visual, or write."),
    ]
    layer_cards = "".join(f'<a class="card layer" href="{h}"><p class="card-meta mono">{s}</p><b class="num">{n}</b><h3>{esc(t)}</h3><p>{esc(d)}</p></a>'
                          for t, n, h, s, d in layers)

    refs = [
        ("Install & Support", [(f"{BLOB}README.en.md", "readme", "English README", "Overview, quick install, all 81 tools, and Archicad EN ↔ ZH terminology."),
                               ("../install.html", "deploy", "Install & setup (ZH)", "Tapir, uv, per-client MCP configs, macOS notes, and troubleshooting."),
                               ("../versions.html", "versions", "Version support (ZH)", "Verification levels and live test evidence across Archicad 25–29.")]),
        ("Design Principles", [("../principles.html", "principles", "Principles (ZH)", f"{len(site.principles)} docs: core principles, capability boundaries, session guard, and lessons."),
                               ("d/archicad-terminology-map.html", "terminology", "Revit → Archicad mapping (ZH)", "Terminology, data ownership, SI unit rules, and Zone area boundaries.")]),
        ("Methods, Skills & Tools", [("domain.html", "domain", f"{len(site.domain)} Domain guides (ZH)", "Method index generated from domain/*.md."),
                                     ("skills.html", "skills", f"{len(site.skills)} AI Skills (EN)", "Workflow index listing the tools used by each skill."),
                                     ("tools.html", "tools", f"{len(site.tools)} MCP Tools", "Generated from server registrations, with access levels and parameters.")]),
        ("Mapping & Upstream", [("../mapping.html", "mapping", "70 BIM_MCP skills mapping (ZH)", "A/B/C classification, batch plan, and verification plan."),
                                ("../contributing.html", "contribute", "Contributing upstream (ZH)", "How to contribute Archicad domain methods back to BIM_MCP_study.")]),
        ("Taiwan Architecture KB", [("d/building-code-lookup-tw.html", "codes", "Building code lookup entry (ZH)", "Topics mapped to Taiwanese code articles, lookup sources, and recording rules."),
                                    ("d/height-ratio-archicad.html", "codes", "Height ratio and front roads (ZH)",
                                     "Articles 14, 16 and 164 and local height ratios; from the code and the HJPLUS knowledge base, not from upstream."),
                                    ("https://h30190.github.io/HJPLUS_Taiwan_Architect_KB/", "external", "HJPLUS Taiwan Architect KB",
                                     "External site (ZH): Taiwanese building codes, permits, green materials, and practice."),
                                    ("https://github.com/shuotao/REVIT_MCP_study/tree/main/domain", "external", "BIM_MCP_study domain",
                                     "External repo (ZH): Revit workflow methods that inspired this project.")]),
        ("More from Archwiz", [("../platform.html", "soon", "Archwiz Platform (Upcoming, ZH)",
                                "Upcoming Archicad 28 add-on with area sync, libraries, and UI panels. Not required by this project.")]),
    ]
    ref_html = ""
    for g, items in refs:
        ref_html += f'<div class="ref-group"><h3 class="mono">{esc(g)}</h3>' + "".join(
            f'<a class="ref" href="{h}"><span class="mono">{esc(k)}</span><b>{esc(t)}</b><em>{esc(d)}</em></a>' for h, k, t, d in items) + "</div>"

    matrix = "".join(f'<tr><td class="mono">Archicad {v}</td><td>{tag(VER_LABEL_EN.get(lv, lv), "ver-" + lv)}</td></tr>'
                     for v, lv in VERIFICATION.items())
    updates = "".join(
        f'<article class="update"><p class="mono">{esc(head)}</p><ul>{"".join(f"<li>{esc(it.replace("`", ""))}</li>" for it in items)}</ul></article>'
        for head, items in changelog())

    def sec(num: str, sheet: str, title: str, inner: str, sid: str = "") -> str:
        idattr = f' id="{sid}"' if sid else ""
        return (f'<section class="block"{idattr}><p class="eyebrow">{marker(num, sheet)}<span>SECTION {num}</span></p>'
                f'<h2>{esc(title)}</h2>{inner}</section>')

    body = "\n".join([
        hero,
        sec("01", "A-001", "Where to start", f'<div class="grid">{step_cards}</div>'),
        sec("02", "A-002", "Three layers: Domain, Skill, Tool", f'<div class="grid three">{layer_cards}</div>', "layers"),
        sec("03", "A-003", "Browse by purpose", f'<div class="refs">{ref_html}</div>'),
        sec("04", "A-004", "Versions & verification", '<div class="split"><div class="table"><table class="matrix">' + matrix
            + f'</table></div><p class="note">On Archicad 28 (Windows), {passed} of {len(site.tools)} tools passed live testing, {ran} ran without output value verification and {retest} need retesting. Other versions are offline-tested only. See per-tool evidence in <a href="../versions.html">Version support (ZH)</a>. The title block progress bar counts only versions with full live verification.</p></div>'),
        sec("05", "A-005", "Recent updates", f'<div class="updates">{updates}</div><p class="note">Full history in <a href="{BLOB}CHANGELOG.md">CHANGELOG.md</a>.</p>'),
    ])
    return layout("en/index.html", "Knowledge Site", "A-000", body, site,
                  desc="Archwiz Bridge: domain SOPs, AI skills, and named MCP tools for architectural workflows in Archicad 25–29.",
                  lang="en")


# ---------------------------------------------------------------- css

CSS = """/* Generated by scripts/gen_site.py — do not edit. Visual language follows archwiz.net. */
:root{--paper:#e8e5de;--paper-2:#dedad2;--paper-3:#f2f0eb;--ink:#1d1f20;--ink-2:#4a4d4f;--ink-3:#7c7e7d;
--line:rgba(29,31,32,.13);--line-2:rgba(29,31,32,.28);--oxide:#9e5a42;--slate:#262d31;
--sans:"GlowSans TC","PingFang TC","Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif;
--mono:"Cascadia Mono","SFMono-Regular",Menlo,Consolas,ui-monospace,monospace;
--frame:14px;--nav-h:60px;--gutter:clamp(20px,4.2vw,72px);--max:1240px}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:calc(var(--nav-h) + 24px)}
body{margin:0;background:var(--paper);color:var(--ink);font:400 16px/1.8 var(--sans);letter-spacing:.015em;-webkit-font-smoothing:antialiased;
background-image:linear-gradient(rgba(29,31,32,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(29,31,32,.045) 1px,transparent 1px);background-size:96px 96px;background-attachment:fixed}
a{color:inherit}
.mono,code,pre{font-family:var(--mono)}
code{font-size:.86em;background:var(--paper-2);padding:1px 5px;overflow-wrap:anywhere}
pre{background:var(--slate);color:#e8e5de;padding:16px 18px;overflow:auto;font-size:.85rem;line-height:1.6}
pre code{background:none;padding:0;color:inherit}
.skip{position:absolute;left:-999px}.skip:focus{left:24px;top:70px;z-index:50;background:var(--ink);color:var(--paper);padding:8px 12px}
/* drawing frame */
.frame{position:fixed;inset:var(--nav-h) var(--frame) var(--frame) var(--frame);border:1px solid var(--line-2);border-top-color:var(--ink);pointer-events:none;z-index:1}
.ruler-x{position:fixed;top:0;left:var(--frame);right:var(--frame);display:flex;justify-content:space-around;font:10px var(--mono);color:var(--ink-3);z-index:21;pointer-events:none}
.ruler-y{position:fixed;left:0;top:var(--nav-h);bottom:var(--frame);width:var(--frame);display:flex;flex-direction:column;justify-content:space-around;align-items:center;font:10px var(--mono);color:var(--ink-3);z-index:2;pointer-events:none}
/* nav */
.nav{position:sticky;top:0;z-index:20;height:var(--nav-h);display:flex;align-items:center;gap:24px;padding:0 calc(var(--gutter) + var(--frame));background:var(--paper)}
.logo{display:flex;align-items:center;gap:10px;text-decoration:none;white-space:nowrap}
.aw{display:grid;place-items:center;width:28px;height:28px;border:1px solid var(--ink);font:700 10px var(--mono);letter-spacing:.04em}
.wordmark{font-weight:700;letter-spacing:.12em;font-size:15px}
.logo small{font-size:11px;color:var(--ink-2);letter-spacing:.1em}
.links{display:flex;gap:22px;margin-left:auto;font-size:14px}
.links a{text-decoration:none;position:relative;padding:4px 0}
.links a[aria-current]::after,.links a:hover::after{content:"";position:absolute;left:0;right:0;bottom:-2px;height:1px;background:var(--oxide)}
.lang-switch{display:inline-flex;align-items:stretch;border:1px solid var(--ink);background:var(--paper-3);font:600 12px/1 var(--mono);white-space:nowrap}
.lang-switch a,.lang-switch .on{padding:10px 9px;text-decoration:none}
.lang-switch .on{background:var(--ink);color:var(--paper)}
.lang-switch a{color:var(--ink-2)}
.lang-switch a:hover{color:var(--oxide)}
.cta{background:var(--ink);color:var(--paper);text-decoration:none;padding:9px 14px;font-size:14px}
.menu{display:none}
/* layout */
main{position:relative;z-index:3;max-width:var(--max);margin:0 auto;padding:0 calc(var(--gutter) + var(--frame)) 40px}
.eyebrow{display:flex;align-items:center;gap:14px;font:12px var(--mono);letter-spacing:.12em;color:var(--ink-2);margin:0 0 14px}
.marker{display:inline-grid;place-items:center;width:46px;height:46px;border:1px solid var(--ink);border-radius:50%;background:var(--paper-3);line-height:1.1;flex:none}
.marker b{font:600 13px var(--mono);border-bottom:1px solid var(--ink);padding:0 4px 2px}
.marker i{font:normal 8px var(--mono);color:var(--ink-2)}
h1{font-weight:800;font-size:clamp(34px,5.2vw,62px);line-height:1.18;letter-spacing:.01em;margin:0 0 18px}
h2{font-size:clamp(24px,3vw,34px);line-height:1.3;margin:0 0 22px}
h3{font-size:17px;margin:0 0 6px;line-height:1.45}
.lead{color:var(--ink-2);font-size:17px;max-width:640px;margin:0 0 24px}
.hero,.sheet-head{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:40px;align-items:end;padding:80px 0 44px;border-bottom:1px solid var(--line-2)}
.sheet-head{padding-top:48px}.sheet-head h1{font-size:clamp(30px,4.2vw,48px)}
.actions{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 34px}
.btn{display:inline-block;padding:13px 24px;border:1px solid var(--ink);text-decoration:none;background:var(--paper-3)}
.btn.dark{background:var(--ink);color:var(--paper)}
.btn:hover{border-color:var(--oxide)}
.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin:0;padding-top:16px;border-top:1px solid var(--line-2)}
.facts dt{font:12px var(--mono);color:var(--ink-3)}.facts dd{margin:4px 0 0;font-size:14px}
/* title block */
.titleblock{background:var(--paper-3);border:1px solid var(--ink);font-size:13px;align-self:end}
.tb-head{display:flex;justify-content:space-between;background:var(--ink);color:var(--paper);font:11px var(--mono);letter-spacing:.12em;padding:6px 10px}
.tb-row{display:grid;grid-template-columns:58px 1fr;border-top:1px solid var(--line-2)}
.tb-row span,.tb-split span{font-size:11px;color:var(--ink-3);padding:6px 10px;border-right:1px solid var(--line-2)}
.tb-row b{font-weight:500;padding:6px 10px;overflow-wrap:anywhere}
.tb-split{display:grid;grid-template-columns:auto 1fr auto 1fr auto 1fr;border-top:1px solid var(--line-2)}
.tb-split b{font:500 13px var(--mono);padding:6px 8px;text-align:right;border-right:1px solid var(--line-2)}.tb-split b:last-child{border-right:0}
.tb-bar{display:flex;align-items:center;gap:10px;padding:9px 10px;border-top:1px solid var(--line-2)}
.bar{flex:1;height:2px;background:var(--line-2)}.bar i{display:block;height:2px;background:var(--oxide);min-width:4px}
.tb-bar em{font:normal 11px var(--mono);color:var(--ink-2)}
/* blocks & cards */
.block{padding:56px 0 8px}
.sec{display:flex;gap:14px;align-items:baseline;font-size:22px;border-bottom:1px solid var(--line-2);padding-bottom:10px}
.sec .mono{font-size:13px;color:var(--oxide)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px}
.grid.three{grid-template-columns:repeat(3,minmax(0,1fr))}
.grid.wide{grid-template-columns:repeat(auto-fill,minmax(360px,1fr))}
.card{position:relative;display:block;background:var(--paper-3);border:1px solid var(--line-2);padding:18px 20px;text-decoration:none;color:inherit}
.card::before{content:"";position:absolute;left:-1px;top:-1px;width:10px;height:10px;border-left:1px solid var(--ink);border-top:1px solid var(--ink)}
a.card:hover,.card:hover{border-color:var(--ink)}
.card h3 a{text-decoration:none}.card h3 a:hover{color:var(--oxide)}
.card p{margin:6px 0 0;color:var(--ink-2);font-size:14px}
.card-meta{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px!important;font-size:12px!important;color:var(--ink-3)!important}
.step .card-meta{color:var(--oxide)!important;letter-spacing:.08em}
.layer .num{display:block;font:600 44px/1 var(--mono);margin:4px 0 10px}
.uses{font-size:12px!important}.uses a{margin-right:8px;color:var(--oxide)}
.sub{font-weight:600;color:var(--ink)!important}
.tool h3{font-size:15px;overflow-wrap:anywhere}
.params{list-style:none;margin:12px 0 0;padding:10px 0 0;border-top:1px dashed var(--line-2);font-size:13px}
.params li{display:flex;gap:8px;align-items:baseline;padding:2px 0}.params em{font-style:normal;font-size:11px;color:var(--oxide)}
.params span{margin-left:auto;font:12px var(--mono);color:var(--ink-3)}
.tag{display:inline-block;font:11px var(--mono);padding:1px 7px;border:1px solid var(--line-2);color:var(--ink-2);background:var(--paper)}
.tag.acc-write{background:var(--oxide);border-color:var(--oxide);color:var(--paper-3)}
.tag.acc-visual{border-color:var(--oxide);color:var(--oxide)}
.tag.ver-offline,.tag.st-draft{border-style:dashed}
.tag.ver-live-windows,.tag.ver-live-macos,.tag.ver-live-both,.tag.st-stable{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.tag.st-deprecated{text-decoration:line-through}
.tags{display:inline-flex;gap:8px;margin-top:10px}
.tag.live-passed{background:var(--ink);border-color:var(--ink);color:var(--paper)}
.tag.live-ran,.tag.live-retest{border-color:var(--oxide);color:var(--oxide)}
.tag.live-offline{border-style:dashed}
.status-panel{margin:0;font-size:14px;border-block:1px solid var(--line-2)}
.status-panel>div{display:grid;grid-template-columns:7.5em minmax(0,1fr);gap:10px;padding:8px 0}
.status-panel>div+div{border-top:1px solid var(--line-2)}
.status-panel dt{font-weight:600}
.status-panel dd{margin:0;overflow-wrap:anywhere}
.status-panel .tag{vertical-align:baseline}
.status-counts{display:flex;flex-wrap:wrap;gap:4px 8px}
.status-items{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.status-items li{display:flex;flex-wrap:wrap;gap:2px 8px;align-items:baseline}
.status-panel a,.status-scope a{color:var(--oxide)}
.status-scope{margin:8px 0 16px;color:var(--ink-2);font-size:13px}
.search{display:flex;align-items:center;gap:12px;max-width:520px;border:1px solid var(--ink);background:var(--paper-3);padding:0 0 0 12px}
.search span{font-size:11px;color:var(--ink-3);letter-spacing:.12em}
.search input{flex:1;border:0;background:transparent;font:15px var(--sans);padding:11px 12px 11px 0;outline:none;color:var(--ink)}
/* refs, matrix, updates */
.refs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 40px}
.ref-group h3{font-size:12px;letter-spacing:.12em;color:var(--ink-3);border-bottom:1px solid var(--ink);padding-bottom:8px;margin-bottom:0}
.ref{display:grid;grid-template-columns:96px 1fr;gap:2px 16px;padding:12px 0;border-bottom:1px solid var(--line-2);text-decoration:none}
.ref span{grid-row:span 2;font-size:12px;color:var(--oxide);padding-top:3px}.ref em{font-style:normal;font-size:13px;color:var(--ink-2)}
.ref:hover b{color:var(--oxide)}
.split{display:grid;grid-template-columns:minmax(0,420px) 1fr;gap:40px;align-items:start}
.note{color:var(--ink-2);font-size:14px}
.updates{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.update{border-top:2px solid var(--ink);padding-top:10px}.update .mono{font-size:13px;color:var(--oxide);margin:0}
.update ul{margin:8px 0 0;padding-left:18px;font-size:14px;color:var(--ink-2)}
.table{overflow-x:auto;margin:0 0 20px}
table{border-collapse:collapse;width:100%;font-size:14px;background:var(--paper-3)}
th,td{border:1px solid var(--line-2);padding:7px 12px;text-align:left;vertical-align:top}
th{background:var(--paper-2);font-weight:600;white-space:nowrap}
/* documents */
.crumb{margin:28px 0 0;font-size:13px;color:var(--ink-3)}.crumb a{text-decoration:none}
.doc-wrap{display:grid;grid-template-columns:minmax(0,1fr) 320px;gap:48px;padding-top:40px;align-items:start}
.doc-wrap.single{grid-template-columns:minmax(0,860px)}
.doc{max-width:820px;font-size:16px}
.doc h2{font-size:24px;margin:44px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line-2)}
.doc h3{font-size:18px;margin:30px 0 10px}
.doc a{color:var(--oxide)}
.doc blockquote{margin:16px 0;padding:4px 18px;border-left:2px solid var(--oxide);background:var(--paper-3)}
.doc li{margin:4px 0}
.doc-info{position:sticky;top:calc(var(--nav-h) + 24px)}
.info th{width:96px;font-size:12px;white-space:normal}.info td{font-size:13px;overflow-wrap:anywhere}.info .tag{margin:2px 2px 0 0}
.footnote{font-size:13px;color:var(--ink-2);border-top:1px solid var(--line-2);margin-top:40px}
/* footer */
.foot{position:relative;z-index:3;margin:48px calc(var(--frame) + 1px) calc(var(--frame) + 1px);background:var(--ink);color:var(--paper)}
.foot-inner{max-width:var(--max);margin:0 auto;padding:30px calc(var(--gutter))}
.foot p{margin:4px 0;font-size:13px;color:#b9b6ae}.foot b{color:var(--paper);letter-spacing:.1em}
.foot code{background:#33393d;color:var(--paper)}
.foot a{color:var(--paper)}
[hidden]{display:none!important}
@media (max-width:520px){
.status-panel>div{grid-template-columns:minmax(0,1fr);gap:4px}
}
@media (max-width:980px){
.hero,.sheet-head,.doc-wrap,.split{grid-template-columns:1fr}
.titleblock{max-width:420px}
.doc-info{position:static}
.grid.three,.refs{grid-template-columns:1fr}
}
@media (max-width:920px){
.links,.nav>.cta{display:none}
.nav{gap:12px}
.lang-switch{margin-left:auto}
.menu{display:block}
.menu summary{list-style:none;display:grid;gap:5px;width:40px;height:40px;place-content:center;border:1px solid var(--line-2);cursor:pointer}
.menu summary::-webkit-details-marker{display:none}
.menu summary span{width:16px;height:1px;background:currentColor}
.menu nav{position:fixed;top:var(--nav-h);left:0;right:0;display:flex;flex-direction:column;background:var(--paper);border-bottom:1px solid var(--line-2);padding:6px 18px 18px}
.menu nav a{padding:13px 0;border-bottom:1px solid var(--line);text-decoration:none}
}
@media (max-width:760px){
:root{--frame:0px;--nav-h:56px;--gutter:18px}
body{font-size:15.5px;background-size:64px 64px}
.frame,.ruler-x,.ruler-y{display:none}
.nav{padding:0 16px;border-bottom:1px solid var(--line-2)}
.hero{padding-top:36px}.facts{grid-template-columns:1fr}
.grid,.grid.wide{grid-template-columns:1fr}
.ref{grid-template-columns:1fr}.ref span{grid-row:auto}
.foot{margin:32px 0 0}
}
@media (max-width:520px){
.logo small{display:none}
.lang-switch a,.lang-switch .on{padding:8px 7px}
}
"""


# ---------------------------------------------------------------- README buttons and badges

README_BUTTONS = [  # file, label, primary
    ("btn-site", "開啟知識站", True),
    ("btn-install", "安裝說明", False),
    ("btn-tools", "工具列表", False),
    ("btn-versions", "版本支援", False),
    ("btn-readme-en", "English", False),
    ("btn-site-en", "Knowledge Site", True),
    ("btn-install-en", "Installation", False),
    ("btn-tools-en", "Tools", False),
    ("btn-versions-en", "Versions", False),
    ("btn-readme-zh", "繁體中文", False),
]
SVG_FONT = "'Noto Sans TC','PingFang TC','Microsoft JhengHei',system-ui,sans-serif"


def text_width(text: str, size: float) -> float:
    return sum(size if ord(ch) > 0x2E7F else size * 0.6 for ch in text)


def svg_button(label: str, primary: bool) -> str:
    w, h = round(text_width(label, 16) + 48), 44
    fill, ink = ("#9e5a42", "#ffffff") if primary else ("#f2f0eb", "#1d1f20")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" role="img" aria-label="{esc(label)}">'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" fill="{fill}" stroke="{fill if primary else ink}"/>'
            f'<text x="{w / 2}" y="28" text-anchor="middle" font-family="{SVG_FONT}" font-size="16" font-weight="600" '
            f'fill="{ink}">{esc(label)}</text></svg>\n')


def svg_badge(key: str, value: str) -> str:
    a, b = round(text_width(key, 12) + 18), round(text_width(value, 12) + 18)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{a + b}" height="24" role="img" '
            f'aria-label="{esc(key)}: {esc(value)}">'
            f'<rect width="{a}" height="24" fill="#4a4d4f"/><rect x="{a}" width="{b}" height="24" fill="#e8e5de"/>'
            f'<g text-anchor="middle" font-family="{SVG_FONT}" font-size="12">'
            f'<text x="{a / 2}" y="16.5" fill="#ffffff">{esc(key)}</text>'
            f'<text x="{a + b / 2}" y="16.5" fill="#1d1f20" font-weight="600">{esc(value)}</text></g></svg>\n')


def readme_images(site: Site) -> dict[str, str]:
    from archicad_study_mcp.versions import LIVE_TOOLS, MIN_TAPIR_VERSION, SUPPORTED_ARCHICAD_VERSIONS

    out = {f"img/readme/{name}.svg": svg_button(label, primary) for name, label, primary in README_BUTTONS}
    versions = sorted(SUPPORTED_ARCHICAD_VERSIONS)
    out["img/readme/badge-version.svg"] = svg_badge("版本", site.version)
    out["img/readme/badge-archicad.svg"] = svg_badge("Archicad", f"{versions[0]}–{versions[-1]}")
    out["img/readme/badge-tapir.svg"] = svg_badge("Tapir", f"{MIN_TAPIR_VERSION} 以上")
    out["img/readme/badge-license.svg"] = svg_badge("授權", "MIT")
    out["img/readme/badge-version-en.svg"] = svg_badge("Version", site.version)
    out["img/readme/badge-tapir-en.svg"] = svg_badge("Tapir", f"{MIN_TAPIR_VERSION}+")
    out["img/readme/badge-license-en.svg"] = svg_badge("License", "MIT")
    for version, results in LIVE_TOOLS.items():
        passed = sum(r == "passed" for r in results.values())
        out[f"img/readme/badge-live-{version}.svg"] = svg_badge(f"Archicad {version} 實機通過",
                                                                f"{passed} / {len(site.tools)} 支工具")
        out[f"img/readme/badge-live-{version}-en.svg"] = svg_badge(f"Archicad {version} live",
                                                                   f"{passed} / {len(site.tools)} tools")
    return out


# ---------------------------------------------------------------- build

def render() -> dict[str, str]:
    site = load()
    pages: dict[str, str] = {
        "index.html": index_page(site),
        "en/index.html": index_page_en(site),
        "domain.html": list_page("domain.html", "01", "A-100", "DOMAIN｜方法正本", "Domain 方法",
                                 "建築作業的方法正本。AI 執行工作流前先讀對應條目；skill 與 domain 衝突時以 domain 為準。",
                                 site.domain, site),
        "skills.html": list_page("skills.html", "02", "A-200", "SKILL｜AI 工作流", "Skills",
                                 "AI 工作流：先呼叫哪些工具、在哪裡停下來等你確認。卡片下方列出這支 skill 用到的工具。",
                                 site.skills, site),
        "tools.html": tools_page(site),
        "en/domain.html": list_page("en/domain.html", "01", "A-100", "DOMAIN", "Domain methods",
                                    "Architectural methods and review procedures in Traditional Chinese.",
                                    site.domain, site, lang="en"),
        "en/skills.html": list_page("en/skills.html", "02", "A-200", "SKILL", "Skills",
                                    "AI workflows describe when to call tools and when to ask for confirmation.",
                                    site.skills, site, lang="en"),
        "en/tools.html": tools_page(site, lang="en"),
        "principles.html": list_page("principles.html", "04", "A-400", "PRINCIPLE｜治理", "原則",
                                     "本專案的原則、撰寫標準、工具能力邊界、session 防呆與正反教材。上游理念文件以連結引用。",
                                     site.principles, site),
        "platform.html": platform_page(site),
        "site.css": CSS,
        ".nojekyll": "",
        **readme_images(site),
    }
    for concepts, label, listing in ((site.domain, "Domain", "domain.html"), (site.skills, "Skill", "skills.html")):
        for c in concepts:
            for lang in ("zh-Hant", "en"):
                pages[localized_page(c.page, lang)] = concept_page(c, site, label, listing, lang=lang)
    for c in site.principles:
        pages[c.page] = concept_page(c, site, "原則", "principles.html")
    for src, page, sheet, short in GUIDES:
        pages[page] = guide_page(src, page, sheet, short, site)
    return pages


def orphans(pages: dict[str, str], out: Path = OUT) -> list[str]:
    found = []
    for d in GENERATED_DIRS:
        for p in sorted((out / d).rglob("*.html")):
            rel = p.relative_to(out).as_posix()
            if rel not in pages:
                found.append(rel)
    return found


def expected_pages() -> list[str]:
    """The pages the sources call for, counted from the files and not from the rendered site."""
    skip = ("index.md", "log.md", "README.md")
    pages = list(REQUIRED) + [page for _, page, _, _ in GUIDES]
    pages += [f"d/{p.stem}.html" for p in sorted((ROOT / "domain").glob("*.md")) if p.name not in skip]
    pages += [f"p/{p.stem}.html" for p in sorted((ROOT / "principles").glob("*.md")) if p.name not in skip]
    pages += [f"s/{p.parent.name}.html" for p in sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md"))]
    return pages + [f"en/{page}" for page in pages if has_english_page(page)]


def problems(pages: dict[str, str], static: Path = OUT) -> list[str]:
    """What is wrong with the rendered site. `static` holds the committed images the pages use."""
    from urllib.parse import unquote

    found = [f"missing page {name}" for name in expected_pages() if name not in pages]
    site_pages = [name for name in pages if not name.startswith(COMMITTED)]
    wanted = len(set(expected_pages()))
    if len(site_pages) != wanted:
        found.append(f"{len(site_pages)} site files rendered, the sources call for {wanted}")
    html_pages = {name: content for name, content in pages.items() if name.endswith(".html")}
    ids = {name: set(re.findall(r'\bid="([^"]+)"', content)) for name, content in html_pages.items()}
    for name, content in html_pages.items():
        if not content.lstrip().lower().startswith("<!doctype html>") or not content.rstrip().endswith("</html>"):
            found.append(f"{name} is empty or cut off")
        here = posixpath.dirname(name)
        for href in re.findall(r'href="([^"#:]+)(?:#[^"]*)?"', content):
            if posixpath.normpath(posixpath.join(here, href)) not in pages:
                found.append(f"{name} links to missing {href}")
        for href, anchor in re.findall(r'href="([^"#:]*)#([^"]+)"', content):
            target = posixpath.normpath(posixpath.join(here, href)) if href else name
            if target in ids and unquote(html.unescape(anchor)) not in ids[target]:
                found.append(f"{name}: no section {anchor} in {target}")
        for src in re.findall(r'(?:src|srcset)="([^":]+)"', content):
            target = posixpath.normpath(posixpath.join(here, src))
            if target not in pages and not (static / target).is_file():
                found.append(f"{name} shows missing image {src}")
    if not pages.get("site.css", "").strip():
        found.append("site.css is empty")
    for name, content in pages.items():
        if name.startswith(COMMITTED):
            path = static / name
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                found.append(f"committed README image {name} is stale (run python scripts/gen_site.py and commit it)")
    return found


def write(pages: dict[str, str], out: Path = OUT) -> list[str]:
    """Write every generated file below `out` and remove pages whose source is gone."""
    for name, content in pages.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    extra = orphans(pages, out)
    for rel in extra:
        (out / rel).unlink()
    return extra


def main() -> int:
    pages = render()
    if "--check" in sys.argv:
        found = problems(pages)
        for line in found:
            print(line)
        if found:
            return 1
        count = sum(not name.startswith(COMMITTED) for name in pages)
        print(f"site builds: {count} site files, links and images resolve, README images up to date")
        return 0
    extra = write(pages)
    print(f"wrote {len(pages)} files to docs/" + (f", removed {len(extra)}" if extra else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
