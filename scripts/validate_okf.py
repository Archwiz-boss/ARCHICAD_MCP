#!/usr/bin/env python3
"""Validate this repo's OKF v0.3 bundles: domain/, .claude/skills/ and principles/.

Checks OKF v0.3 conformance (frontmatter is a YAML mapping, reserved index.md /
log.md rules, bundle-root okf_version) plus repo conventions:
  - concept type by location (domain/*.md -> Knowledge Entry, SKILL.md -> Skill)
  - domain and principles: title == first H1, name == file stem
  - skill: name == directory, description present
  - status vocabulary, generated/verified/sources entry shapes
  - every concept is listed in its directory index.md, and every index link resolves
    (both directions: a correct count with missing entries must not pass)
  - verified present  <=>  metadata.verification is not 'offline' (domain)

Exit 0 clean, 1 errors. Needs PyYAML.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OKF_VERSION = "0.3"
BUNDLES = {ROOT / "domain": "Knowledge Entry", ROOT / ".claude" / "skills": "Skill", ROOT / "principles": "Principle"}
RESERVED = {"index.md", "log.md"}
EXEMPT = {"README.md"}
STATUS = {"draft", "stable", "deprecated"}
VERIFICATION = {"offline", "live-windows", "live-macos", "live-both"}
TS = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[Tt ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2}))?$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK = re.compile(r"^\s*\*\s*\[[^\]]+\]\(([^)]+)\)")


class _NoDupLoader(yaml.SafeLoader):
    pass


def _mapping(loader, node, deep=False):
    keys = set()
    for k, _ in node.value:
        key = loader.construct_object(k, deep=deep)
        if key in keys:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", k.start_mark)
        keys.add(key)
    return loader.construct_mapping(node, deep)


_NoDupLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


class Report:
    def __init__(self, root: Path):
        self.root = root
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, p: Path, msg: str):
        self.errors.append(f"{p.relative_to(self.root)}: {msg}")

    def warn(self, p: Path, msg: str):
        self.warnings.append(f"{p.relative_to(self.root)}: {msg}")


def frontmatter(p: Path, rep: Report) -> tuple[dict | None, str]:
    text = p.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return None, text
    lines = text.split("\n")
    try:
        end = lines.index("---", 1)
    except ValueError:
        rep.err(p, "§4 frontmatter never closed")
        return None, text
    try:
        data = yaml.load("\n".join(lines[1:end]), Loader=_NoDupLoader)
    except yaml.YAMLError as e:
        rep.err(p, f"§4 frontmatter is not valid YAML: {e}".splitlines()[0])
        return None, text
    if not isinstance(data, dict):
        rep.err(p, "§4 frontmatter must be a YAML mapping")
        return None, text
    return data, "\n".join(lines[end + 1 :])


def _as_list(v):
    if v in (None, "", []):
        return []
    return v if isinstance(v, list) else [v]


def check_concept(p: Path, expected: str, rep: Report):
    fm, body = frontmatter(p, rep)
    if fm is None:
        rep.err(p, "concept without frontmatter")
        return
    if fm.get("type") != expected:
        rep.err(p, f"type {fm.get('type')!r}, expected {expected!r}")
    status = fm.get("status", "stable")
    if status not in STATUS:
        rep.err(p, f"§5.4 status {status!r} not in {sorted(STATUS)}")
    if "stale_after" in fm and fm["stale_after"] not in (None, "") and not TS.match(str(fm["stale_after"])):
        rep.err(p, "§5.5 stale_after is not RFC 3339")
    gen = fm.get("generated")
    if gen is not None and not (isinstance(gen, dict) and gen.get("by")):
        rep.err(p, "§5.2 generated needs 'by'")
    verified = _as_list(fm.get("verified"))
    for v in verified:
        if not (isinstance(v, dict) and v.get("by") and v.get("at")):
            rep.err(p, "§5.2 each verified event needs 'by' and 'at'")
    for s in _as_list(fm.get("sources")):
        if not (isinstance(s, dict) and s.get("resource")):
            rep.err(p, "§5.1 each sources entry needs 'resource'")
    if not _as_list(fm.get("sources")):
        rep.warn(p, "no sources")
    if not fm.get("description"):
        rep.err(p, "missing description")

    if expected in ("Knowledge Entry", "Principle"):
        h1 = next((m.group(1).strip() for m in re.finditer(r"^#\s+(.+)$", body, re.M)), None)
        if fm.get("title") != h1:
            rep.err(p, f"title {fm.get('title')!r} != H1 {h1!r}")
        if fm.get("name") != p.stem:
            rep.err(p, f"name {fm.get('name')!r} != file stem {p.stem!r}")
    if expected == "Knowledge Entry":
        ver = (fm.get("metadata") or {}).get("verification")
        if ver not in VERIFICATION:
            rep.err(p, f"metadata.verification {ver!r} not in {sorted(VERIFICATION)}")
        elif (ver == "offline") == bool(verified):
            rep.err(p, "verified must be present exactly when metadata.verification is not 'offline'")
    elif expected == "Skill":
        if fm.get("name") != p.parent.name:
            rep.err(p, f"name {fm.get('name')!r} != directory {p.parent.name!r}")


def check_index(p: Path, is_root: bool, rep: Report) -> set[Path]:
    fm, body = frontmatter(p, rep)
    if is_root:
        if not fm or str(fm.get("okf_version")) != OKF_VERSION:
            rep.err(p, f"§8.1 bundle root index.md must declare okf_version: \"{OKF_VERSION}\"")
    elif fm is not None:
        rep.err(p, "§8 only the bundle-root index.md may have frontmatter")
    linked = set()
    for line in body.splitlines():
        m = LINK.match(line)
        if not m or m.group(1).startswith(("http://", "https://", "#")):
            continue
        target = (p.parent / m.group(1)).resolve()
        if not target.exists():
            rep.err(p, f"§8 broken link {m.group(1)}")
        linked.add(target)
    return linked


def check_log(p: Path, rep: Report):
    text = p.read_text(encoding="utf-8")
    if text.startswith("---"):
        rep.err(p, "§9 log.md has no frontmatter")
    for line in text.splitlines():
        if line.startswith("## ") and not DATE.match(line[3:].strip()):
            rep.err(p, f"§9 date heading {line[3:].strip()!r} must be YYYY-MM-DD")


def validate(root: Path = ROOT, bundles: dict | None = None) -> Report:
    rep = Report(root)
    for broot, ctype in (bundles or BUNDLES).items():
        if not broot.is_dir():
            rep.errors.append(f"bundle root missing: {broot}")
            continue
        index = broot / "index.md"
        if not index.exists():
            rep.err(broot, "bundle root has no index.md")
        concepts_by_dir: dict[Path, list[Path]] = {}
        for p in sorted(broot.rglob("*.md")):
            rel_parts = p.relative_to(broot).parts
            if any(part.startswith(".") for part in rel_parts):
                continue  # §3.2.4
            if p.name in EXEMPT:
                continue
            if p.name == "index.md":
                continue
            if p.name == "log.md":
                check_log(p, rep)
                continue
            if ctype == "Skill" and p.name != "SKILL.md":
                fm, _ = frontmatter(p, rep)
                if not fm or not fm.get("type"):
                    rep.warn(p, "§3.2 .md without type is not a concept")
                continue
            check_concept(p, ctype, rep)
            concepts_by_dir.setdefault(broot, []).append(p.resolve())
        if index.exists():
            linked = check_index(index, True, rep)
            for sub in sorted(broot.rglob("index.md")):
                if sub != index and not any(x.startswith(".") for x in sub.relative_to(broot).parts):
                    linked |= check_index(sub, False, rep)
            for c in concepts_by_dir.get(broot, []):
                if c not in linked:
                    rep.err(c if c.is_relative_to(root) else index, "concept not listed in index.md")
    return rep


def main() -> int:
    rep = validate()
    for w in rep.warnings:
        print(f"  ~ {w}")
    for e in rep.errors:
        print(f"  x {e}")
    n = sum(1 for b in BUNDLES for _ in b.rglob("*.md"))
    print(f"OKF v{OKF_VERSION}: {len(rep.errors)} errors, {len(rep.warnings)} warnings ({n} .md files in bundles).")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
