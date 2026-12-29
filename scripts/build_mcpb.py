#!/usr/bin/env python3
"""Build the .mcpb bundle: python scripts/build_mcpb.py <output folder>

The bundle holds the server source, pyproject.toml and uv.lock. The client's uv downloads the dependencies.
Only the files listed here go in. Timestamps, order and line endings are fixed, so the same commit gives the
same SHA-256 with the same Python and zlib. Write the output outside the repository and never commit it.
"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = {
    "manifest.json": "mcpb/manifest.json",
    "icon.png": "mcpb/icon.png",
    "run_server.py": "mcpb/run_server.py",
    "pyproject.toml": "pyproject.toml",
    "uv.lock": "uv.lock",
    "README.md": "README.md",
    "LICENSE": "LICENSE",
    "THIRD_PARTY_NOTICES.md": "THIRD_PARTY_NOTICES.md",
}


def bundle_files() -> dict[str, Path]:
    files = {name: ROOT / src for name, src in FILES.items()}
    files |= {p.relative_to(ROOT).as_posix(): p for p in (ROOT / "src" / "archicad_study_mcp").rglob("*.py")}
    return dict(sorted(files.items()))


def build(out_dir: Path) -> Path:
    manifest = json.loads((ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{manifest['name']}-{manifest['version']}.mcpb"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in bundle_files().items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            data = path.read_bytes()
            z.writestr(info, data if path.suffix == ".png" else data.replace(b"\r\n", b"\n"))
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out = build(Path(sys.argv[1]))
    for item in zipfile.ZipFile(out).infolist():
        print(f"{item.file_size:>9}  {item.filename}")
    print(f"{out.name}: {out.stat().st_size} bytes")
    print("sha256:", hashlib.sha256(out.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
