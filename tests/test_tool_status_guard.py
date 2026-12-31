"""Tests for the passed-tool status guard (scripts/check_tool_status.py)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from archicad_study_mcp.versions import LIVE_TOOLS

ROOT = Path(__file__).resolve().parent.parent


def _load_script(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


guard = _load_script("check_tool_status", "scripts/check_tool_status.py")


def _make_mini_pkg(tmp_path: Path) -> tuple[Path, dict[int, dict[str, str]]]:
    """Create a small self-contained package mirroring src/archicad_study_mcp/."""
    pkg = tmp_path / "archicad_study_mcp"
    (pkg / "archicad").mkdir(parents=True)
    (pkg / "tools").mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "archicad" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "tools" / "__init__.py").write_text("", encoding="utf-8")

    (pkg / "archicad" / "common.py").write_text(
        '''"""Shared helpers."""

SCALE = 1.0


class HelperError(RuntimeError):
    """Error docstring."""


def shared_calc(x: float) -> float:
    """Multiply x by SCALE."""
    return x * SCALE
''',
        encoding="utf-8",
    )

    (pkg / "tools" / "alpha.py").write_text(
        '''"""Alpha tools."""

from archicad_study_mcp.archicad import common as ac

OFFSET = 2


def tool_a_impl(gw, value: float) -> float:
    """Compute tool_a."""
    return ac.shared_calc(value) + OFFSET


def tool_b_impl(gw, value: float) -> float:
    """Compute tool_b."""
    return ac.shared_calc(value) * 3


def tool_ran_impl(gw, value: float) -> float:
    """Compute tool_ran."""
    return ac.shared_calc(value) - 1


def tool_isolated_impl(gw, value: float) -> float:
    """Does not use shared_calc."""
    return value + 10


def register(server, gateway_provider):
    def tool_a(value: float) -> float:
        """Tool A docstring."""
        return tool_a_impl(gateway_provider(), value)

    def tool_b(value: float) -> float:
        """Tool B docstring."""
        return tool_b_impl(gateway_provider(), value)

    def tool_ran(value: float) -> float:
        """Tool ran docstring."""
        return tool_ran_impl(gateway_provider(), value)

    def tool_isolated(value: float) -> float:
        """Tool isolated docstring."""
        return tool_isolated_impl(gateway_provider(), value)

    return [tool_a, tool_b, tool_ran, tool_isolated]
''',
        encoding="utf-8",
    )

    live_tools = {
        28: {
            "tool_a": "passed",
            "tool_b": "passed",
            "tool_isolated": "passed",
            "tool_ran": "ran",
        }
    }
    return pkg, live_tools


def test_repo_passed_tools_match_baseline():
    """CI guard: every tool marked 'passed' in versions.py must match tests/tool_status_baseline.json."""
    baseline = guard.load_baseline()
    index = guard.CodeIndex()
    issues = guard.check_baseline(baseline, LIVE_TOOLS, index)
    assert issues == [], "\n" + guard.format_report(issues)


def test_behaviour_change_fails_and_reports_tool_symbol_and_options(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)
    assert guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg)) == []

    # Change tool_a_impl behaviour.
    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("return ac.shared_calc(value) + OFFSET", "return ac.shared_calc(value) + OFFSET + 1"),
        encoding="utf-8",
    )
    issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    assert len(issues) == 1
    assert issues[0].tool == "tool_a"
    assert issues[0].kind == "code_changed"
    assert issues[0].changed == ("tools.alpha.tool_a_impl",)

    report = guard.format_report(issues)
    assert "tool_a" in report
    assert "tools.alpha.tool_a_impl" in report
    assert "retest" in report
    assert "no_behaviour_change" in report

    # Changing a module constant used by tool_a also fails.
    alpha.write_text(
        alpha.read_text(encoding="utf-8")
        .replace("return ac.shared_calc(value) + OFFSET + 1", "return ac.shared_calc(value) + OFFSET")
        .replace("OFFSET = 2", "OFFSET = 5"),
        encoding="utf-8",
    )
    const_issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    assert [(i.tool, i.changed) for i in const_issues] == [("tool_a", ("tools.alpha.OFFSET",))]


def test_comments_docstrings_and_formatting_do_not_fail(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)

    # Rewrite comments, docstrings, blank lines, quotes, and line wrapping without changing AST semantics.
    (pkg / "archicad" / "common.py").write_text(
        '''"""Completely rewritten module docstring."""

# Added comment before constant
SCALE = (
    1.0  # inline comment
)


class HelperError(RuntimeError):
    """Updated error docstring with much more detail."""


def shared_calc(
    x: float,  # parameter comment
) -> float:
    """Different docstring text."""
    # Another comment
    return (
        x
        * SCALE
    )
''',
        encoding="utf-8",
    )
    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8")
        .replace('"""Tool A docstring."""', '"""Updated MCP tool description for Tool A."""')
        .replace('"""Compute tool_a."""', '"""Rewritten helper docstring."""\n    # comment inside body'),
        encoding="utf-8",
    )

    assert guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg)) == []


def test_shared_helper_change_lists_all_affected_passed_tools(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)

    common = pkg / "archicad" / "common.py"
    common.write_text(
        common.read_text(encoding="utf-8").replace("return x * SCALE", "return (x * SCALE) + 0.5"),
        encoding="utf-8",
    )

    issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    # Both tool_a and tool_b are 'passed' and reach shared_calc; tool_ran is not 'passed'; tool_isolated does not reach it.
    assert [i.tool for i in issues] == ["tool_a", "tool_b"]
    for issue in issues:
        assert issue.changed == ("archicad.common.shared_calc",)

    report = guard.format_report(issues)
    assert "tool_a" in report and "tool_b" in report
    assert "archicad.common.shared_calc" in report
    assert "tool_isolated" not in report and "tool_ran" not in report


def test_no_behaviour_change_with_reason_passes_and_subsequent_change_fails(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)
    original_live = json.dumps(baseline["versions"]["28"]["tool_a"]["live"], sort_keys=True)

    # Refactor tool_a_impl to call a new internal helper without changing behaviour.
    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace(
            'def tool_a_impl(gw, value: float) -> float:\n    """Compute tool_a."""\n    return ac.shared_calc(value) + OFFSET',
            'def _add_offset(x: float) -> float:\n    return x + OFFSET\n\n\ndef tool_a_impl(gw, value: float) -> float:\n    """Compute tool_a."""\n    return _add_offset(ac.shared_calc(value))',
        ),
        encoding="utf-8",
    )

    # Without an explicit reason, the guard fails.
    assert len(guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))) == 1

    # Recording no_behaviour_change keeps 'live' intact and records the exact delta + reason.
    updated, tools_updated = guard.record_no_behaviour_change(
        baseline,
        live_tools,
        guard.CodeIndex(pkg),
        reason="Extracted _add_offset helper; return value is identical.",
    )
    assert tools_updated == ["tool_a"]
    assert json.dumps(updated["versions"]["28"]["tool_a"]["live"], sort_keys=True) == original_live
    override = updated["versions"]["28"]["tool_a"]["no_behaviour_change"]
    assert override["reason"] == "Extracted _add_offset helper; return value is identical."
    assert set(override["changed"]) == {"tools.alpha.tool_a_impl"}
    assert set(override["added"]) == {"tools.alpha._add_offset"}
    assert guard.check_baseline(updated, live_tools, guard.CodeIndex(pkg)) == []

    # A later unacknowledged edit to _add_offset fails again.
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("return x + OFFSET", "return x + OFFSET + 2"),
        encoding="utf-8",
    )
    later_issues = guard.check_baseline(updated, live_tools, guard.CodeIndex(pkg))
    assert [(i.tool, i.changed) for i in later_issues] == [("tool_a", ("tools.alpha._add_offset",))]


@pytest.mark.parametrize("bad_reason", ["", "   ", "\t\n", None])
def test_blank_or_missing_reason_fails(tmp_path, bad_reason):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)

    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("OFFSET = 2", "OFFSET = 2 + 0"),
        encoding="utf-8",
    )
    index = guard.CodeIndex(pkg)

    # CLI helper refuses blank reasons.
    if isinstance(bad_reason, str):
        with pytest.raises(ValueError, match="non-empty"):
            guard.record_no_behaviour_change(baseline, live_tools, index, reason=bad_reason)

    # Hand-edited JSON with blank or missing reason also fails check_baseline.
    current = index.tool_symbols("tool_a")
    delta = guard.compute_delta(baseline["versions"]["28"]["tool_a"]["live"], current)
    override = dict(delta)
    if bad_reason is not None:
        override["reason"] = bad_reason
    baseline["versions"]["28"]["tool_a"]["no_behaviour_change"] = override

    issues = guard.check_baseline(baseline, live_tools, index)
    assert len(issues) == 1
    assert issues[0].tool == "tool_a"
    assert issues[0].kind == "invalid_override"
    assert "reason" in issues[0].message


def test_stale_override_is_rejected(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)

    # Override with no symbol delta fails.
    baseline["versions"]["28"]["tool_a"]["no_behaviour_change"] = {"reason": "Nothing changed."}
    issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    assert len(issues) == 1 and issues[0].kind == "invalid_override"

    # Override whose hash differs from live, while current code reverted to live, also fails.
    baseline["versions"]["28"]["tool_a"]["no_behaviour_change"] = {
        "reason": "Old refactor.",
        "changed": {"tools.alpha.OFFSET": "0000000000000000"},
    }
    issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    assert len(issues) == 1 and issues[0].kind == "invalid_override"


def test_retest_status_passes_and_newly_passed_tool_requires_baseline(tmp_path):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline = guard.record_live(None, live_tools, guard.CodeIndex(pkg), all_passed=True)

    # Change tool_a and mark it 'retest': guard passes without editing baseline.
    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("OFFSET = 2", "OFFSET = 9"),
        encoding="utf-8",
    )
    live_tools[28]["tool_a"] = "retest"
    assert guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg)) == []

    # Upgrading tool_ran to 'passed' without recording its baseline fails.
    live_tools[28]["tool_ran"] = "passed"
    issues = guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg))
    assert [(i.tool, i.kind) for i in issues] == [("tool_ran", "missing_baseline")]

    # Recording live baseline for tool_ran makes it pass.
    baseline = guard.record_live(baseline, live_tools, guard.CodeIndex(pkg), tools=["tool_ran"])
    assert guard.check_baseline(baseline, live_tools, guard.CodeIndex(pkg)) == []


def test_cli_workflow_end_to_end(tmp_path, monkeypatch, capsys):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline_path = tmp_path / "baseline.json"
    monkeypatch.setattr(guard, "_load_live_tools", lambda: live_tools)

    assert guard.main(["--src", str(pkg), "--baseline", str(baseline_path), "--record-live", "--all"]) == 0
    assert guard.main(["--src", str(pkg), "--baseline", str(baseline_path)]) == 0

    alpha = pkg / "tools" / "alpha.py"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("return value + 10", "return 10 + value"),
        encoding="utf-8",
    )
    assert guard.main(["--src", str(pkg), "--baseline", str(baseline_path)]) == 1
    assert "tool_isolated" in capsys.readouterr().out

    # Blank reason fails with exit code 2.
    assert guard.main(["--src", str(pkg), "--baseline", str(baseline_path), "--no-behaviour-change", "--reason", "  "]) == 2

    # Valid reason updates baseline and subsequent check passes.
    assert (
        guard.main(
            [
                "--src",
                str(pkg),
                "--baseline",
                str(baseline_path),
                "--no-behaviour-change",
                "--reason",
                "Swapped commutative addition operands.",
            ]
        )
        == 0
    )
    assert guard.main(["--src", str(pkg), "--baseline", str(baseline_path)]) == 0


def test_cli_preserves_already_recorded_reasons(tmp_path, monkeypatch):
    pkg, live_tools = _make_mini_pkg(tmp_path)
    baseline_path = tmp_path / "baseline.json"
    monkeypatch.setattr(guard, "_load_live_tools", lambda: live_tools)
    args = ["--src", str(pkg), "--baseline", str(baseline_path)]
    assert guard.main(args + ["--record-live", "--all"]) == 0

    alpha = pkg / "tools" / "alpha.py"
    with alpha.open("a", encoding="utf-8") as stream:
        stream.write("\n\ndef tool_isolated_impl(gw, value):\n    return 10 + value\n")
    record = args + ["--no-behaviour-change", "--reason"]
    assert guard.main(record + ["Reordered isolated addition."]) == 0
    previous = guard.load_baseline(baseline_path)["versions"]["28"]["tool_isolated"]
    assert previous["no_behaviour_change"]["reason"] == "Reordered isolated addition."

    with alpha.open("a", encoding="utf-8") as stream:
        stream.write("\n\ndef tool_a_impl(gw, value):\n    return OFFSET + ac.shared_calc(value)\n")
    assert guard.main(record + ["Reordered shared addition."]) == 0
    entries = guard.load_baseline(baseline_path)["versions"]["28"]
    assert entries["tool_a"]["no_behaviour_change"]["reason"] == "Reordered shared addition."
    assert entries["tool_isolated"] == previous


def test_baseline_file_is_excluded_from_wheel_mcpb_and_plugin():
    baseline = guard.DEFAULT_BASELINE
    assert baseline.is_file()
    assert not baseline.is_relative_to(ROOT / "src" / "archicad_study_mcp")

    build_mcpb = _load_script("build_mcpb", "scripts/build_mcpb.py")
    assert baseline not in build_mcpb.bundle_files().values()
    assert all("tool_status_baseline" not in name for name in build_mcpb.bundle_files())

    build_plugin = _load_script("build_plugin", "scripts/build_plugin.py")
    derived = build_plugin.derived_files()
    assert all(src != baseline for src, _ in derived.values())
    assert all("tool_status_baseline" not in p.as_posix() for p in derived)
