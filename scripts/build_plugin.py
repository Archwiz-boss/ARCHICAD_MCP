#!/usr/bin/env python3
"""Build or check the standalone Claude plugin folder."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
PACKAGE = Path("src/archicad_study_mcp")
SKILL_NAMES = {b"GM_inject": b"gm-inject", b"GM_query": b"gm-query"}
SKILL_NAME = re.compile(rb"\b(?:GM_inject|GM_query)\b")
DOMAIN_LINK = re.compile(
    rb"(?:https://github\.com/Archwiz-boss/ARCHICAD_MCP/blob/main/"
    rb"|(?<![\w./-])(?:\.{1,2}/)*)domain/([\w-]+(?:/[\w-]+)*\.md)\b"
)


def files_below(directory: Path, *, skip_bytecode: bool = False):
    if directory.is_symlink() or directory.is_junction():
        raise ValueError(f"Linked path: {directory.relative_to(ROOT).as_posix()}")
    for path in sorted(directory.iterdir()):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"Linked path: {path.relative_to(ROOT).as_posix()}")
        if skip_bytecode and (path.name == "__pycache__" or path.suffix in {".pyc", ".pyo"}):
            continue
        if path.is_dir():
            yield from files_below(path, skip_bytecode=skip_bytecode)
        elif path.is_file():
            yield path
        else:
            raise ValueError(f"Unsupported file: {path.relative_to(ROOT).as_posix()}")


def derived_files() -> dict[Path, bytes]:
    bundle = {
        path.relative_to(ROOT): path.read_bytes()
        for path in files_below(ROOT / PACKAGE, skip_bytecode=True)
    }
    for target, source in (
        ("LICENSE", "LICENSE"),
        ("THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
        ("icon.png", "mcpb/icon.png"),
    ):
        bundle[Path(target)] = (ROOT / source).read_bytes()

    for skill in sorted((ROOT / ".claude/skills").glob("*/SKILL.md")):
        original = skill.parent.name.encode("utf-8")
        name = SKILL_NAMES.get(original, original).decode("utf-8")
        target = Path("skills") / name / "SKILL.md"
        if target in bundle:
            raise ValueError(f"Duplicate plugin skill: {name}")

        content = skill.read_bytes()
        for relative in sorted(set(DOMAIN_LINK.findall(content))):
            reference = Path(relative.decode("utf-8"))
            bundle[target.parent / "references" / reference] = (
                ROOT / "domain" / reference
            ).read_bytes()
        content = DOMAIN_LINK.sub(rb"references/\1", content)
        bundle[target] = SKILL_NAME.sub(lambda match: SKILL_NAMES[match[0]], content)
    return bundle


def build(*, check: bool) -> bool:
    expected = derived_files()
    actual = {path.relative_to(PLUGIN) for path in files_below(PLUGIN)} if PLUGIN.exists() else set()
    unexpected = actual - expected.keys()
    for path in sorted(unexpected):
        print(f"Unexpected: {path.as_posix()}", file=sys.stderr)

    differences = False
    for relative, content in sorted(expected.items()):
        path = PLUGIN / relative
        if relative in actual and path.read_bytes() == content:
            continue
        if check:
            kind = "Changed" if relative in actual else "Missing"
            print(f"{kind}: {relative.as_posix()}", file=sys.stderr)
            differences = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    if differences or unexpected:
        return False
    print(f"Plugin bundle {'matches' if check else 'written'}: {len(expected)} files.")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift without writing files")
    args = parser.parse_args()
    try:
        return 0 if build(check=args.check) else 1
    except (OSError, ValueError) as exc:
        print(f"Plugin build failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
