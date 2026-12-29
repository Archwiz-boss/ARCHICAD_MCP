#!/usr/bin/env python3
"""Build or check the standalone Claude plugin folder."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
PACKAGE = Path("src/archicad_study_mcp")
LOCK = Path("uv.lock")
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


def configuration_files() -> dict[Path, bytes]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    listing = json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    manifest = {
        "name": project["name"],
        "displayName": listing["display_name"],
        "version": project["version"],
        "description": listing["description"],
        "author": listing["author"],
        "homepage": listing["homepage"],
        "repository": registry["repository"]["url"],
        "license": listing["license"],
        "keywords": listing["keywords"],
        "icon": "./icon.png",
        "documentationUrl": listing["documentation"],
        "supportUrl": listing["support"],
        "privacyPolicyUrl": listing["privacy_policies"][0],
    }
    mcp = {
        "mcpServers": {
            "archwiz-bridge": {
                "command": "uv",
                "args": [
                    "run",
                    "--directory", "${CLAUDE_PLUGIN_ROOT}",
                    "--project", "${CLAUDE_PLUGIN_ROOT}",
                    "--frozen", "--isolated", "--no-dev", "--no-build", "--no-config", "--no-python-downloads",
                    "${CLAUDE_PLUGIN_ROOT}/server.py",
                ],
            }
        }
    }
    dependencies = project["dependencies"] + project["optional-dependencies"]["dxf"]
    pyproject = (
        "[project]\n"
        f"name = {json.dumps(project['name'])}\n"
        f"version = {json.dumps(project['version'])}\n"
        f"requires-python = {json.dumps(project['requires-python'])}\n"
        f"dependencies = {json.dumps(dependencies, indent=4)}\n"
    )
    launcher = f'''\
"""Start the bundled MCP server from its local source tree."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / {PACKAGE.parts[0]!r}))

from archicad_study_mcp.server import main


if __name__ == "__main__":
    main()
'''
    return {
        Path(".claude-plugin/plugin.json"): (json.dumps(manifest, indent=2) + "\n").encode(),
        Path(".mcp.json"): (json.dumps(mcp, indent=2) + "\n").encode(),
        Path("pyproject.toml"): pyproject.encode(),
        Path("server.py"): launcher.encode(),
        Path("README.md"): f"# {listing['display_name']}\n\n說明待補\n".encode(),
    }


def check_lock() -> bool:
    if not (PLUGIN / LOCK).is_file():
        print(f"Missing: {LOCK}", file=sys.stderr)
        return False
    result = subprocess.run(
        ["uv", "lock", "--check", "--offline", "--no-config", "--no-python-downloads"],
        cwd=PLUGIN,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        print(f"Invalid: {LOCK}\n{result.stderr}", file=sys.stderr)
    return result.returncode == 0


def build(*, check: bool) -> bool:
    configuration = configuration_files()
    expected = derived_files() | configuration
    actual = (
        {path.relative_to(PLUGIN) for path in files_below(PLUGIN)}
        if PLUGIN.exists() or PLUGIN.is_symlink() else set()
    )
    unexpected = actual - expected.keys() - {LOCK}
    for path in sorted(unexpected):
        print(f"Unexpected: {path.as_posix()}", file=sys.stderr)

    differences = False
    for relative, content in sorted(expected.items()):
        path = PLUGIN / relative
        if relative in actual:
            current = path.read_bytes()
            if relative in configuration:
                current = current.replace(b"\r\n", b"\n")
            if current == content:
                continue
        if check:
            kind = "Changed" if relative in actual else "Missing"
            print(f"{kind}: {relative.as_posix()}", file=sys.stderr)
            differences = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    lock_matches = check_lock() if check else True
    if differences or unexpected or not lock_matches:
        return False
    count = len(expected) + int(LOCK in actual)
    print(f"Plugin bundle {'matches' if check else 'written'}: {count} files.")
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
