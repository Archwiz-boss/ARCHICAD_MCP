#!/usr/bin/env python3
"""Pre-publication gate: scan tracked files for content that must not go public.

Two layers:
1. Built-in generic patterns (always on): personal Windows/macOS user paths,
   UNC paths, e-mail addresses, private-key blocks, common token prefixes.
2. A local, untracked denylist `.private-terms.txt` (one term per line, `#`
   comments). Put private product names, client names and internal hostnames
   there. The file is gitignored so the denylist itself never leaks.

Exit code 0 = clean, 1 = findings, 2 = usage error.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DENYLIST = ROOT / ".private-terms.txt"

GENERIC = {
    "windows-user-path": re.compile(r"[A-Za-z]:\\Users\\(?!<)[^\\\s<>]+", re.I),
    "macos-user-path": re.compile(r"/Users/(?!<)[A-Za-z0-9._-]+/"),
    "unc-path": re.compile(r"\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9$._-]+"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "private-key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "token": re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})\b"),
}

# Addresses that are fine to publish (placeholders, upstream authors in licenses).
ALLOWED_EMAILS = {"noreply@anthropic.com", "noreply@github.com"}
# A line containing this marker is skipped (use only for test fixtures).
ALLOW_MARKER = "public-safety: allow"
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".whl", ".lock"}


def tracked_files() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [ROOT / p for p in out.decode().split("\0") if p]


def exclude_plugin_copies(files: list[Path], derived: dict[Path, tuple[Path, bytes]]) -> list[Path]:
    """Scan canonical sources once and keep any differing or extra bundle files."""
    tracked = set(files)
    plugin = ROOT / "plugin"
    copies = set()
    for relative, (source, content) in derived.items():
        copy = plugin / relative
        if source not in tracked or copy not in tracked or copy.is_symlink():
            continue
        if copy.is_file() and copy.read_bytes() == content:
            copies.add(copy)
    return [path for path in files if path not in copies]


def load_denylist() -> list[str]:
    if not DENYLIST.exists():
        return []
    terms = []
    for line in DENYLIST.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            terms.append(line)
    return terms


def scan(files: list[Path], terms: list[str]) -> list[str]:
    findings = []
    lowered = [(t, t.lower()) for t in terms]
    for path in files:
        if path.suffix.lower() in SKIP_SUFFIXES or path.name == DENYLIST.name or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(ROOT)
        for n, line in enumerate(text.splitlines(), 1):
            if ALLOW_MARKER in line:
                continue
            for kind, rx in GENERIC.items():
                for m in rx.finditer(line):
                    if kind == "email" and m.group(0).lower() in ALLOWED_EMAILS:
                        continue
                    findings.append(f"{rel}:{n}: {kind}: {m.group(0)}")
            low = line.lower()
            for term, lt in lowered:
                if lt in low:
                    findings.append(f"{rel}:{n}: denylist term")
    return findings


def main() -> int:
    from build_plugin import derived_files

    files = tracked_files()
    if not files:
        print("SKIP: no tracked files (not a git repo?)", file=sys.stderr)
        return 2
    if any(path.is_relative_to(ROOT / "plugin") for path in files):
        try:
            files = exclude_plugin_copies(files, derived_files())
        except (OSError, ValueError):
            print("WARN: plugin copies could not be verified; scanning the full bundle.", file=sys.stderr)
    terms = load_denylist()
    if not terms:
        print("WARN: .private-terms.txt missing or empty; only generic patterns checked.", file=sys.stderr)
    findings = scan(files, terms)
    for f in findings:
        print(f)
    print(f"{len(files)} files scanned, {len(terms)} denylist terms, {len(findings)} findings.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
