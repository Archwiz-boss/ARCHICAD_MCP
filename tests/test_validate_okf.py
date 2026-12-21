import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("vokf", ROOT / "scripts" / "validate_okf.py")
vokf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vokf)

GOOD = """---
type: Knowledge Entry
title: "Demo"
status: draft
generated: { by: tool/x, at: "2026-12-21T00:00:00Z" }
sources:
  - id: s
    resource: https://example.org
name: demo
description: "d"
metadata:
  verification: offline
---

# Demo
"""
INDEX = '---\nokf_version: "0.3"\n---\n\n# A\n\n* [Demo](demo.md) - d\n'


def make(tmp_path, entry=GOOD, index=INDEX):
    b = tmp_path / "domain"
    b.mkdir()
    (b / "demo.md").write_text(entry, encoding="utf-8")
    (b / "index.md").write_text(index, encoding="utf-8")
    return vokf.validate(tmp_path, {b: "Knowledge Entry"})


def test_repo_bundles_are_valid():
    rep = vokf.validate()
    assert rep.errors == []


def test_good_bundle(tmp_path):
    assert make(tmp_path).errors == []


def test_missing_from_index(tmp_path):
    rep = make(tmp_path, index='---\nokf_version: "0.3"\n---\n\n# A\n')
    assert any("not listed in index.md" in e for e in rep.errors)


def test_broken_index_link_and_version(tmp_path):
    rep = make(tmp_path, index='---\nokf_version: "0.2"\n---\n\n* [Demo](demo.md) - d\n* [X](x.md) - gone\n')
    assert any("okf_version" in e for e in rep.errors)
    assert any("broken link" in e for e in rep.errors)


def test_title_must_match_h1_and_status_vocab(tmp_path):
    rep = make(tmp_path, entry=GOOD.replace('title: "Demo"', 'title: "Other"').replace("status: draft", "status: verified"))
    assert any("!= H1" in e for e in rep.errors)
    assert any("status" in e for e in rep.errors)


def test_verified_requires_live_level(tmp_path):
    entry = GOOD.replace("status: draft", 'status: stable\nverified: { by: "human:x", at: "2026-12-22T00:00:00Z" }')
    assert any("verified must be present" in e for e in make(tmp_path, entry=entry).errors)


def test_duplicate_keys_rejected(tmp_path):
    rep = make(tmp_path, entry=GOOD.replace("status: draft", "status: draft\nstatus: stable"))
    assert any("duplicate key" in e for e in rep.errors)
