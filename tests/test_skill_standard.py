"""Check every skill against the machine-checkable rules of principles/skill-authoring-standard.md.

Each message names the skill, the rule code used in that document, what is wrong and how to fix it.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from archicad_study_mcp.server import build_server
from archicad_study_mcp.tools.registry import TOOL_POLICY

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
DOMAIN = ROOT / "domain"
INDEX = (SKILLS / "index.md").read_text(encoding="utf-8")

# Upstream skill names that are kept as they are.
NAME_EXCEPTIONS = {"GM_inject", "GM_query"}

# (skill, rule) -> why. An entry has to be removed once the skill passes the rule.
EXCEPTIONS = {
    ("archicad-connect", "method"): "固定例外：只做連線與版本確認，沒有建築方法",
    ("archicad-connect", "sources"): "固定例外：同上，沒有對應的 domain 條目",
    ("auto-dimension", "write-gate"): "暫時例外：單一牆試做的步驟沒寫確認後才套用；這支 Skill 另有工作在修改",
    ("beam-slab-alignment", "write-gate"): "暫時例外：校正梁的步驟沒寫確認後才套用；這支 Skill 另有工作在修改",
    ("guarded-batch-write", "write-gate"): "暫時例外：呼叫套用的步驟沒寫確認後才套用；這支 Skill 另有工作在修改",
    ("view-category-visibility", "write-gate"): "暫時例外：還原的步驟沒寫確認後才套用；這支 Skill 另有工作在修改",
    ("dwg-column-import", "port"): "暫時例外：比對軸網在取得 port 的步驟之前；這支 Skill 另有工作在修改",
}

# Result fields that start like a tool name. Add a field here when a skill quotes a new one.
RESULT_FIELDS = {"read_back_mismatch", "read_back_missing", "read_failed"}

RULES = {
    "name", "desc-length", "desc-verb", "desc-archicad", "desc-access", "desc-trigger",
    "desc-trigger-position", "desc-tools", "body-length", "method", "sources", "domain-exists",
    "domain-section", "self-contained", "steps", "port", "tool-exists", "write-gate", "index",
}

CJK = re.compile(r"[㐀-鿿]")
SNAKE = r"[a-z]+(?:_[a-z0-9]+)+"
DOMAIN_FILE = re.compile(r"\bdomain/([\w-]+\.md)\b")
SECTION_REF = re.compile(r"\bdomain/([\w-]+\.md)`?,? section ")
GATE = re.compile(r"\bafter (?:the user |the user's explicit |explicit )?confirm(?:s|ation)\b|確認後", re.I)
TRIGGER = "觸發條件："


@dataclass(frozen=True)
class Catalogue:
    tools: frozenset[str]
    port_tools: frozenset[str]
    write_tools: frozenset[str]


def load_catalogue() -> Catalogue:
    tools = asyncio.run(build_server(lambda: None).list_tools())
    schema = {t.name: getattr(t, "input_schema", None) or getattr(t, "inputSchema") for t in tools}
    return Catalogue(
        tools=frozenset(TOOL_POLICY),
        port_tools=frozenset(name for name, s in schema.items() if "port" in s.get("properties", {})),
        write_tools=frozenset(name for name, access in TOOL_POLICY.items() if access == "write"),
    )


CATALOGUE = load_catalogue()


def first_position(names, text: str) -> int | None:
    found = [m.start() for name in names if (m := re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text))]
    return min(found, default=None)


def numbered_steps(body: str) -> list[str]:
    steps: list[str] = []
    inside = False
    for line in body.splitlines():
        if re.match(r"\d+\. ", line):
            steps.append(line)
            inside = True
        elif inside and line.startswith((" ", "\t")):
            steps[-1] += "\n" + line
        else:
            inside = False
    return steps


def sections_of(text: str) -> list[tuple[str, str]]:
    """(heading, text below it) for every heading of a Domain file."""
    parts = re.split(r"^#{1,6} +(.+?) *$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def section_problems(body: str, domain: Path) -> list[str]:
    problems = []
    for match in SECTION_REF.finditer(body):
        file = domain / match[1]
        if not file.is_file():
            continue  # reported by domain-exists
        headings = sections_of(file.read_text(encoding="utf-8"))
        rest = body[match.end():].split("\n", 1)[0]
        while rest is not None:
            found = None
            for heading, content in headings:
                number = re.match(r"(\d+)\. ", heading)
                short = re.split(r" *[（⚠]", heading)[0]
                names = [heading, short] + ([number[1]] if number else [])
                for name in sorted(names, key=len, reverse=True):
                    # A longer section name must not pass for a shorter heading: 「高度帶面積」 is not 「高度帶」.
                    if rest.startswith(name) and not re.match(r"[\w]", rest[len(name):][:1] or " "):
                        found = (name, content)
                        break
                if found:
                    break
            if not found:
                problems.append(f"domain/{match[1]} 沒有段落「{rest[:30]}」")
                break
            name, content = found
            tail = rest[len(name):]
            point = re.match(r" point (\d+)", tail)
            if point and not re.search(rf"^{point[1]}\. ", content, re.M):
                problems.append(f"domain/{match[1]} 段落「{name}」沒有第 {point[1]} 點")
            chained = re.search(r"^[^`]{0,20}?\band section ", tail)
            rest = tail[chained.end():] if chained else None
    return problems


def check_skill(name: str, text: str, *, domain: Path = DOMAIN, index: str = INDEX,
                catalogue: Catalogue = CATALOGUE) -> dict[str, list[str]]:
    """Return {rule code: [messages]} for one SKILL.md."""
    errors: dict[str, list[str]] = {}

    def fail(rule: str, problem: str, fix: str) -> None:
        errors.setdefault(rule, []).append(f"{name} [{rule}] {problem}。改法：{fix}")

    _, frontmatter, body = text.split("---\n", 2)
    meta = yaml.safe_load(frontmatter)
    description = str(meta.get("description") or "")

    if meta.get("name") != name or (name not in NAME_EXCEPTIONS and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)):
        fail("name", f"name 是 {meta.get('name')!r}，資料夾是 {name!r}", "兩者相同，只用小寫英數和單一連字號")

    if len(description) >= 1024:
        fail("desc-length", f"description 有 {len(description)} 字元", "縮到 1024 字元以內")
    first = description.split(" ", 1)[0]
    if not re.fullmatch(r"[A-Z][A-Za-z-]*s", first) or first in {"This", "Its"}:
        fail("desc-verb", f"description 以 {first!r} 開頭", "用第三人稱動詞開頭，例如 Counts、Creates")
    if "Archicad" not in description:
        fail("desc-archicad", "description 沒有寫出 Archicad", "在功能句寫出 Archicad")

    head, found, triggers = description.partition(TRIGGER)
    items = triggers.removesuffix("。").split("、")
    if (not found or not triggers.endswith("。") or "。" in triggers[:-1] or TRIGGER in triggers
            or not any(CJK.search(i) for i in items) or all(CJK.search(i) for i in items)):
        fail("desc-trigger", "description 結尾不是含中英文關鍵字的「觸發條件：…。」",
             "最後寫「觸發條件：中文詞、english words。」")
    chinese = CJK.search(triggers)
    if found and chinese and (position := len(head) + len(TRIGGER) + chinese.start()) >= 120:
        fail("desc-trigger-position", f"第一個中文觸發詞在第 {position + 1} 個字元",
             "縮短前面的句子，讓它落在前 120 個字元")

    listed = [t for t in sorted(catalogue.tools) if re.search(rf"(?<![\w-]){t}(?![\w-])", description)]
    listed += [t for t in re.findall(rf"(?<![\w-]){SNAKE}(?![\w-])", description) if t not in listed]
    if listed:
        fail("desc-tools", f"description 列了工具名稱 {', '.join(listed)}", "工具名稱改寫到本體的步驟裡")

    # A preview_* tool belongs to the apply_* tool of the same name, also when the skill only says "apply".
    writes = sorted(
        t for t in catalogue.write_tools
        if first_position([t, "preview_" + t.removeprefix("apply_")], body) is not None
    )
    says_write = "confirmation" in description
    says_read = "Read-only" in description or "does not change the model" in description
    if says_write == says_read or (writes and not says_write):
        problem = f"本體用到寫入工具 {', '.join(writes)}" if writes else "沒有用到寫入工具"
        fail("desc-access", f"description 沒有正確寫明唯讀或寫入（{problem}）",
             "唯讀寫 Read-only（暫時標色寫 does not change the model）；會寫入的寫「… after preview and confirmation」")

    if len(body.splitlines()) >= 500:
        fail("body-length", f"本體有 {len(body.splitlines())} 行", "縮到 500 行以內，知識移到 domain")

    reference = re.search(r"^## Reference\b(.*?)(?=^## |\Z)", body, re.M | re.S)
    if not (re.search(r"^Methods?: .*\bdomain/[\w-]+\.md", body, re.M)
            or (reference and DOMAIN_FILE.search(reference[1]))):
        fail("method", "沒有指出方法來源的 domain 檔", "在標題下加一行 Method: `domain/<entry>.md`.")
    resources = [str(s.get("resource", "")) for s in meta.get("sources") or []]
    if not any(DOMAIN_FILE.search(r) for r in resources):
        fail("sources", "frontmatter 的 sources 沒有指向 domain 條目", "加一筆 resource 指向該 domain 檔")
    for file in sorted(set(DOMAIN_FILE.findall(body + "\n" + "\n".join(resources)))):
        if not (domain / file).is_file():
            fail("domain-exists", f"引用的 domain/{file} 不存在", "改成現有的檔名")
    for problem in section_problems(body, domain):
        fail("domain-section", problem, "照抄目前的段落標題：`domain/<entry>.md` section <標題>")
    for path in sorted(set(re.findall(r"(?<![\w./-])(?:principles|docs|src|scripts|tests|live_tests)/[\w./-]*", body))):
        fail("self-contained", f"本體引用打包帶不走的路徑 {path}", "把需要的內容寫進 domain 後改引用 domain")

    steps = numbered_steps(body)
    if not steps:
        fail("steps", "本體沒有編號步驟", "把流程寫成 1. 2. 3.")

    used = first_position(catalogue.port_tools, body)
    connected = first_position(["archicad-connect", "list_archicad_instances"], body)
    if used is not None and (connected is None or connected > used):
        fail("port", "用到需要 port 的工具之前沒有取得 port", "在那一步之前寫 `archicad-connect` → `port`")

    quoted = re.findall(rf"(?<![\w.]){SNAKE}(?=\()", body)
    verbs = {t.split("_", 1)[0] for t in catalogue.tools}
    quoted += [t for t in re.findall(rf"`({SNAKE})[`\s]", body) if t.split("_", 1)[0] in verbs]
    for tool in sorted(set(quoted) - catalogue.tools - RESULT_FIELDS):
        fail("tool-exists", f"本體提到的工具 {tool} 不存在", "改成實際的工具名；若是回傳欄位，加進 RESULT_FIELDS")

    if writes or says_write:
        previews = ["preview_" + t.removeprefix("apply_") for t in writes]
        apply = re.compile("|".join([rf"\b{t}\b" for t in writes] + [r"\bpreview and apply\b", r"\bapply with\b"]))
        applying = [(i, m) for i, step in enumerate(steps) if (m := apply.search(step))]
        if not writes:
            # Writes a user file instead of the model: the gated step is the write itself.
            applying = [(i, m) for i, step in enumerate(steps) if (m := GATE.search(step))]
        if not applying:
            fail("write-gate", "寫入類 Skill 沒有「確認後才套用」的步驟",
                 "寫一步 After confirmation: apply …")
        else:
            shown = "\n".join(steps[: applying[0][0] + 1])
            missing = [p for p in previews if not re.search(rf"\b{p}\b", shown)]
            if missing or (not previews and not re.search(r"preview|dry-?run", shown, re.I)):
                fail("write-gate", "套用之前沒有預覽步驟",
                     f"在套用之前加上 {', '.join(missing) or 'dry-run'} 並把結果給使用者看")
        for i, match in applying:
            gate = GATE.search(steps[i])
            if writes and (not gate or gate.start() > match.start()):
                fail("write-gate", f"步驟「{steps[i][:40]}…」套用前沒有寫使用者確認",
                     "在同一步的套用之前寫 After confirmation")

    if f"]({name}/SKILL.md)" not in index:
        fail("index", "沒有列入 .claude/skills/index.md", f"加一行 * [{name}]({name}/SKILL.md) - 簡述")

    return errors


def check_file(name: str) -> dict[str, list[str]]:
    return check_skill(name, (SKILLS / name / "SKILL.md").read_text(encoding="utf-8"))


SKILL_NAMES = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_follows_the_standard(name):
    problems = [m for rule, messages in check_file(name).items() if (name, rule) not in EXCEPTIONS for m in messages]
    assert not problems, "\n" + "\n".join(problems)


@pytest.mark.parametrize("name,rule", sorted(EXCEPTIONS))
def test_exception_is_still_needed(name, rule):
    assert name in SKILL_NAMES and rule in RULES, f"EXCEPTIONS 裡的 ({name}, {rule}) 指到不存在的 Skill 或規則"
    assert rule in check_file(name), f"{name} 已經符合 [{rule}]，請從 EXCEPTIONS 移除這一筆"


def test_the_standard_names_every_rule():
    text = (ROOT / "principles" / "skill-authoring-standard.md").read_text(encoding="utf-8")
    assert {code for code in re.findall(r"`\[([a-z-]+)\]`", text)} == RULES


# ---------------------------------------------------------------- broken on purpose

DEMO_DOMAIN = """# Demo

## 方法（說明）

1. one
2. two

## 高度帶

text
"""
DEMO_INDEX = "* [demo](demo/SKILL.md) - d\n"
DEMO_HEAD = """---
type: Skill
sources:
  - resource: https://example.org/blob/main/domain/demo.md
name: demo
description: {description}
---

# Demo

Method: `domain/demo.md`.

## Steps

"""
READ = DEMO_HEAD.format(description="Counts Archicad zones. Read-only. 觸發條件：房間、zones。") + """\
1. `archicad-connect` → `port`.
2. `get_stories(port)`; read `domain/demo.md` section 方法 point 2 and section 高度帶 first.
"""
WRITE = DEMO_HEAD.format(
    description="Renumbers Archicad zones. Writes after preview and confirmation. 觸發條件：編號、renumber。"
) + """\
1. `archicad-connect` → `port`.
2. `preview_zone_numbering(port, story, start_number)`; show the list.
3. After confirmation: `apply_zone_numbering(port, story, start_number, plan_token)`.
"""


def check_demo(tmp_path, text: str, index: str = DEMO_INDEX, name: str = "demo") -> dict[str, list[str]]:
    (tmp_path / "demo.md").write_text(DEMO_DOMAIN, encoding="utf-8")
    return check_skill(name, text, domain=tmp_path, index=index)


@pytest.mark.parametrize("text", [READ, WRITE])
def test_the_demo_skills_pass(tmp_path, text):
    assert check_demo(tmp_path, text) == {}


BROKEN = [
    ("name", READ, "name: demo", "name: other"),
    ("desc-length", READ, "Counts Archicad zones.", "Counts Archicad zones" + " and zones" * 120 + "."),
    ("desc-verb", READ, "description: Counts", "description: This skill counts"),
    ("desc-archicad", READ, "Counts Archicad zones", "Counts zones"),
    ("desc-access", READ, " Read-only.", ""),
    ("desc-access", WRITE, "Writes after preview and confirmation.", "Read-only."),
    ("desc-trigger", READ, "觸發條件：房間、zones。", "Use for 房間."),
    ("desc-trigger", READ, "房間、zones", "房間"),
    ("desc-trigger-position", READ, "Counts Archicad zones.", "Counts Archicad zones" + " and zones" * 12 + "."),
    ("desc-tools", READ, "Counts Archicad zones", "Counts Archicad zones with get_stories"),
    ("body-length", READ, "## Steps", "\n" * 500 + "## Steps"),
    ("method", READ, "Method: `domain/demo.md`.", ""),
    ("sources", READ, "blob/main/domain/demo.md", "blob/main/README.md"),
    ("domain-exists", READ, "Method: `domain/demo.md`.", "Method: `domain/demo.md`, `domain/gone.md`."),
    ("domain-section", READ, "section 方法 point 2", "section 作法"),
    ("domain-section", READ, "point 2", "point 7"),
    ("domain-section", READ, "and section 高度帶", "and section 高度帶面積"),
    ("self-contained", READ, "first.", "first; see `docs/version-support.md`."),
    ("steps", READ, "1. `archicad-connect` → `port`.\n2. ", "`archicad-connect` → `port`.\n\n"),
    ("port", READ, "1. `archicad-connect` → `port`.\n", ""),
    ("tool-exists", READ, "get_stories(port)", "get_storeys(port)"),
    ("tool-exists", READ, "first.", "first, then `find_rooms`."),
    ("write-gate", WRITE, "After confirmation: ", ""),
    ("write-gate", WRITE, "`preview_zone_numbering(port, story, start_number)`; show the list.", "List the zones."),
    ("write-gate", WRITE, "show the list.", "show the list, then preview and apply with one zone."),
    ("write-gate", WRITE, "3. After confirmation: `apply_zone_numbering(port, story, start_number, plan_token)`.\n", ""),
]


@pytest.mark.parametrize("rule,text,old,new", BROKEN, ids=[f"{b[0]}-{i}" for i, b in enumerate(BROKEN)])
def test_breaking_a_rule_is_caught(tmp_path, rule, text, old, new):
    assert old in text
    errors = check_demo(tmp_path, text.replace(old, new, 1))
    assert rule in errors, errors
    assert errors[rule][0].startswith(f"demo [{rule}] ") and "改法：" in errors[rule][0]


def test_every_rule_has_a_broken_case():
    assert {b[0] for b in BROKEN} | {"index"} == RULES


def test_a_skill_missing_from_the_index_is_caught(tmp_path):
    assert "index" in check_demo(tmp_path, READ, index="")


def test_only_the_upstream_names_may_break_the_name_form(tmp_path):
    for name, caught in (("GM_query", False), ("GM_other", True)):
        errors = check_demo(tmp_path, READ.replace("name: demo", f"name: {name}"),
                            index=f"* [{name}]({name}/SKILL.md) - d\n", name=name)
        assert ("name" in errors) is caught


def test_a_file_writing_skill_needs_a_dry_run_and_confirmation(tmp_path):
    text = DEMO_HEAD.format(
        description="Writes Archicad results into an Excel file; dry-run and confirmation first. 觸發條件：回寫、excel。"
    ) + "1. Dry-run: show old and new values.\n2. After confirmation: write the values.\n"
    assert check_demo(tmp_path, text) == {}
    assert "write-gate" in check_demo(tmp_path, text.replace("After confirmation: w", "W"))
    assert "write-gate" in check_demo(tmp_path, text.replace("Dry-run: show", "Show"))
