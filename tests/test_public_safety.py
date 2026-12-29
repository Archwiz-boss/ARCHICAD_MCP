import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cps", ROOT / "scripts" / "check_public_safety.py")
cps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cps)


def test_generic_patterns(tmp_path, monkeypatch):
    monkeypatch.setattr(cps, "ROOT", tmp_path)
    f = tmp_path / "a.md"
    f.write_text("C:\\Users\\alice\\x\n/Users/bob/y\nmail me@example.org\nC:\\Users\\<YOUR_USERNAME>\\ok\n")  # public-safety: allow
    kinds = [x.split(": ")[1] for x in cps.scan([f], [])]
    # Only the first three lines are hits; the placeholder path is allowed.
    assert kinds == ["windows-user-path", "macos-user-path", "email"]


def test_denylist_terms_case_insensitive(tmp_path, monkeypatch):
    monkeypatch.setattr(cps, "ROOT", tmp_path)
    f = tmp_path / "b.md"
    f.write_text("this mentions SecretProduct here\n")
    out = cps.scan([f], ["secretproduct"])
    assert out and "denylist term" in out[0]
    assert "SecretProduct" not in out[0]  # the term itself is never printed


def test_allow_marker_skips_line(tmp_path, monkeypatch):
    monkeypatch.setattr(cps, "ROOT", tmp_path)
    f = tmp_path / "c.md"
    f.write_text("x@example.org " + cps.ALLOW_MARKER + "\n")  # public-safety: allow
    assert cps.scan([f], []) == []


def test_plugin_copy_is_excluded_only_with_a_tracked_source_and_matching_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(cps, "ROOT", tmp_path)
    source = tmp_path / "source.md"
    source.write_bytes(b"original")
    copy = tmp_path / "plugin" / "copy.md"
    copy.parent.mkdir()
    copy.write_bytes(b"generated")
    derived = {Path("copy.md"): (source, b"generated")}

    assert cps.exclude_plugin_copies([source, copy], derived) == [source]
    assert cps.exclude_plugin_copies([copy], derived) == [copy]
    copy.write_bytes(b"edited")
    assert cps.exclude_plugin_copies([source, copy], derived) == [source, copy]
