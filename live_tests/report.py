"""Stable comparisons and JSON/Markdown output for each live run."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

MATCH = "相符"
MISMATCH = "不符"
FAILED = "執行失敗"
SKIPPED = "沒測"
OUTCOMES = (MATCH, MISMATCH, FAILED, SKIPPED)
MISSING = object()


def compare(expected, actual, tolerance: float = 0.0) -> bool:
    """Compare complete projected structures. Only finite floats use absolute tolerance."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and expected.keys() == actual.keys()
                and all(compare(value, actual[key], tolerance) for key, value in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(expected) == len(actual)
                and all(compare(left, right, tolerance) for left, right in zip(expected, actual)))
    if type(expected) in (int, float) and type(actual) in (int, float):
        if type(expected) is int:
            return expected == actual
        return math.isfinite(actual) and math.isclose(expected, actual, rel_tol=0, abs_tol=tolerance)
    return type(expected) is type(actual) and expected == actual


def project(shape, value):
    """Select declared fields, retaining extra or missing rows as mismatches."""
    if isinstance(shape, dict) and isinstance(value, dict):
        return {key: project(child, value.get(key, MISSING)) for key, child in shape.items()}
    if isinstance(shape, list) and shape and isinstance(value, list):
        return [project(shape[min(i, len(shape) - 1)], row) for i, row in enumerate(value)]
    return value


# Tapir's own names of the text anchors: not model text, and needed to see why a placed text differs.
TAPIR_WORDS = frozenset(f"{x}{y}" for x in ("Left", "Middle", "Right") for y in ("Top", "Middle", "Bottom"))


def public_value(value, allowed):
    """Record numbers and declared fixture vocabulary. Unexpected model text is private by default."""
    if isinstance(value, dict):
        cleaned = {k: public_value(v, allowed) for k, v in value.items() if k in allowed}
        if len(cleaned) != len(value):
            cleaned["未列出的欄位數"] = len(value) - len(cleaned)
        return cleaned
    if isinstance(value, list):
        return [public_value(item, allowed) for item in value]
    if value is MISSING:
        return "（缺欄位）"
    if isinstance(value, str):
        return value if value in allowed or value in TAPIR_WORDS else "（已隱去模型文字）"
    if type(value) is float and not math.isfinite(value):
        return "（非有限數值）"
    if value is None or type(value) in (bool, int, float):
        return value
    return "（無法記錄的值）"


def vocabulary(value) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(vocabulary(v) for v in value.values()))
    if isinstance(value, list):
        return set().union(*(vocabulary(v) for v in value))
    return {value} if isinstance(value, str) else set()


def json_text(data) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)


def markdown(report: dict) -> str:
    metadata = report["environment"]
    lines = ["# Archicad 28 實機測試", "", f"- 日期　{report['date']}",
             f"- Archicad　{metadata['archicad']}（build {metadata['build']}）",
             f"- Tapir　{metadata['tapir']}", f"- Repo 提交　{report['commit']}", ""]
    counts = Counter(row["status"] for row in report["scenarios"])
    lines += [" | ".join(f"{status} {counts[status]}" for status in OUTCOMES), ""]
    if report["stop_reason"]:
        lines += [report["stop_reason"], ""]
    skipped = []
    for row in report["scenarios"]:
        if row["status"] == SKIPPED:
            skipped.append(f"- `{row['id']}`（{'、'.join(row['tools'])}） — {row['reason']}")
            continue
        lines += [f"## {row['id']} · {row['status']}", "",
                  f"- 工具　{'、'.join(row['tools'])}", f"- 前置條件　{row['preconditions']}",
                  f"- 預期來源　{row['oracle']}", f"- 浮點數絕對容許差　{row['tolerance']}"]
        if row["reason"]:
            lines.append(f"- {row['reason']}")
        for label, key in (("輸入", "input"), ("預期", "expected"), ("讀回", "observed")):
            lines += ["", f"**{label}**", "", "```json", json_text(row[key]), "```"]
        lines.append("")
    written = [row for row in report["scenarios"] if row.get("wrote")]
    lines += ["## 復原與殘留", ""]
    if written:
        lines += ["依下列順序（和寫入相反）復原，或不存檔、由操作者重新開啟乾淨副本。", ""]
        lines += [f"{n}. `{row['id']}` — {row['cleanup']}" for n, row in enumerate(reversed(written), 1)]
    else:
        lines.append("本次沒有送出寫入。")
    lines += ["", "## 沒測", "", *skipped, "", "## 待補工具", ""]
    lines.extend(f"- `{tool}` — {reason}" for tool, reason in report["deferred_tools"].items())
    return "\n".join(lines) + "\n"


def write_report(root: Path, stem: str, report: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{stem}.json").write_text(json_text(report) + "\n", encoding="utf-8")
    (root / f"{stem}.md").write_text(markdown(report), encoding="utf-8")
