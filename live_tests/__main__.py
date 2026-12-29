"""Command line for the opt-in live suite."""

from __future__ import annotations

import argparse
import logging
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from archicad_study_mcp.connection import MultiConnGateway

from .report import FAILED, MISMATCH, json_text, write_report
from .runner import ALL_CASES, run
from .safety import windows_archicad_pids

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "live_tests" / "reports"


def repo_commit() -> str | None:
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, check=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip()
    return commit if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit) else None


def confirm(case, preview):
    print(f"\n{case.tool}　{case.target}")
    print(json_text(preview))
    print(f"復原方式：{case.cleanup}")
    try:
        answer = input("確認目前為可丟棄的測試副本，且核准這份預覽，請輸入 APPLY：")
    except EOFError:
        return False
    return answer.strip() == "APPLY"


def pause(message):
    try:
        return input(f"{message}（輸入 s 跳過）：").strip().lower() != "s"
    except EOFError:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Archicad 28 實機測試（Windows）")
    names = sorted({name for case in ALL_CASES for name in case.tools})
    parser.add_argument("--tool", choices=names, action="append", help="只選此工具，可重複指定")
    parser.add_argument("--write", action="store_true", help="啟用需要逐份核准預覽的寫入案例")
    parser.add_argument("--list", action="store_true", help="離線列出案例與前置條件")
    args = parser.parse_args(argv)
    if args.list:
        for case in ALL_CASES:
            if not args.tool or set(args.tool).intersection(case.tools):
                print(f"{case.id}　{' / '.join(case.tools)}　{case.preconditions}")
        return 0

    # The transport can log raw project identities and exceptions. Report the structured results instead.
    logging.disable(logging.CRITICAL)
    now = datetime.now(timezone.utc)
    stem = f"{now:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    report = run(MultiConnGateway, windows_archicad_pids, date=now.isoformat(), commit=repo_commit(),
                 selected=args.tool or (), write=args.write, confirm=confirm, pause=pause)
    try:
        write_report(REPORTS, stem, report)
    except OSError:
        print("無法寫入 live_tests/reports/。若已核准寫入，請先檢查測試副本。")
        return 2
    for row in report["scenarios"]:
        print(f"{row['status']}　{row['id']}")
    if report["stop_reason"]:
        print(report["stop_reason"])
    print(f"記錄已寫入 live_tests/reports/{stem}.json 與 .md")
    if report["stop_reason"] or any(row["status"] == FAILED for row in report["scenarios"]):
        return 2
    return int(any(row["status"] == MISMATCH for row in report["scenarios"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
