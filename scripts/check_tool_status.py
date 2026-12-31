#!/usr/bin/env python3
"""Guard against unacknowledged code changes to tools marked "passed" in versions.py::LIVE_TOOLS.

For every tool whose live status is "passed", this script traces all reachable
code inside ``src/archicad_study_mcp/`` (the tool function itself plus every
function, class, and module-level constant/variable it reaches across modules),
hashes each symbol's AST with comments, docstrings and formatting removed, and
compares the result against ``tests/tool_status_baseline.json``.

When a "passed" tool's code changes, there are only two ways to proceed:
  1. Behaviour changed: set the tool back to "retest" in
     ``src/archicad_study_mcp/versions.py`` (and ``docs/version-support.md``).
  2. Behaviour did NOT change (e.g. refactoring): record an explicit
     ``no_behaviour_change`` entry with a non-empty ``reason`` in
     ``tests/tool_status_baseline.json`` so the rationale is visible in PR diffs.

After live re-testing on Archicad (with evidence in ``docs/version-support.md``),
update the live baseline with ``--record-live``.

Coverage boundaries (changes NOT caught by this guard):
  - ``connection.py`` (``MultiConnGateway``): tools call the connection layer
    through an injected ``ArchicadGateway`` object, so static tracing only sees
    the protocol/dataclass annotations and misses changes to ``MultiConnGateway``.
  - ``versions.py`` command-version gates called only from ``MultiConnGateway``
    (``require_command_version``, ``COMMAND_MIN_ARCHICAD``, ``ArchicadVersionError``).
  - ``tools/base.py`` (``add_tools`` registration wrapper, error handling, and
    empty-plan guard) as well as the outer ``register()`` wiring in each
    ``tools/*.py`` module.
  - ``tools/registry.py`` (``TOOL_POLICY``, ``annotations_for``, ``Access``).
  - ``server.py`` (``build_server``, ``_default_gateway``, ``main``, ``MODULES``,
    ``INSTRUCTIONS``) and ``__init__.py`` (``__version__``).

Authors changing any of the modules above must judge for themselves whether
affected tools need to be set back to ``retest``.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT / "src" / "archicad_study_mcp"
DEFAULT_BASELINE = ROOT / "tests" / "tool_status_baseline.json"
PACKAGE_NAME = "archicad_study_mcp"
SCHEMA_VERSION = 1
HASH_LEN = 16
ALLOWED_OVERRIDE_KEYS = frozenset({"reason", "changed", "added", "removed"})

INITIAL_BASELINE_NOTE = (
    "Initial baseline recorded from main; tracks whether passed tools change from "
    "this point forward, not proof that the current code equals the originally "
    "live-tested revision."
)


class _StripDocstrings(ast.NodeTransformer):
    """Return a deep-copied AST with docstrings removed from classes and functions."""

    @staticmethod
    def _strip_body(body: list[ast.stmt]) -> list[ast.stmt]:
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            body = body[1:]
        return body if body else [ast.Pass()]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.generic_visit(node)
        node.body = self._strip_body(node.body)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        self.generic_visit(node)
        node.body = self._strip_body(node.body)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        self.generic_visit(node)
        node.body = self._strip_body(node.body)
        return node


def _iter_target_names(target: ast.AST) -> Iterable[str]:
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            yield from _iter_target_names(elt)
    elif isinstance(target, ast.Starred):
        yield from _iter_target_names(target.value)


def _module_name(path: Path, src_dir: Path, package_name: str = PACKAGE_NAME) -> str:
    rel = path.relative_to(src_dir).with_suffix("")
    parts = rel.parts[:-1] if rel.parts[-1] == "__init__" else rel.parts
    return ".".join((package_name, *parts)) if parts else package_name


def _short_symbol(mod: str, name: str, package_name: str = PACKAGE_NAME) -> str:
    prefix = f"{package_name}."
    short_mod = mod.removeprefix(prefix) if mod.startswith(prefix) else mod
    return f"{short_mod}.{name}" if short_mod else name


def _resolve_relative_module(current_mod: str, is_pkg: bool, level: int, module: str | None) -> str:
    if level == 0:
        return module or ""
    parts = current_mod.split(".")
    base = parts if is_pkg else parts[:-1]
    up = level - 1
    if up > len(base):
        return module or ""
    prefix = base[: len(base) - up] if up else base
    if module:
        return ".".join((*prefix, module))
    return ".".join(prefix)


@dataclass(frozen=True)
class _ImportBinding:
    kind: str  # "internal_module", "internal_symbol", "external"
    target: Any  # str (mod), (mod, name), or normalized external tag


def _collect_local_bindings(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Names bound locally inside a function body (excluding names declared global)."""
    bound: set[str] = set()
    for arg in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs):
        bound.add(arg.arg)
    if fn.args.vararg:
        bound.add(fn.args.vararg.arg)
    if fn.args.kwarg:
        bound.add(fn.args.kwarg.arg)

    globals_: set[str] = set()

    def walk_body(stmts: list[ast.AST]) -> None:
        stack = list(stmts)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(node.name)
                continue
            if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                continue
            if isinstance(node, ast.Global):
                globals_.update(node.names)
                continue
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    bound.add(alias.asname or alias.name.split(".", 1)[0])
            stack.extend(ast.iter_child_nodes(node))

    walk_body(fn.body)
    return bound - globals_


def _iter_free_references(
    node: ast.AST,
    enclosing_locals: frozenset[str] = frozenset(),
) -> tuple[set[str], set[tuple[str, str]], list[ast.stmt]]:
    """Return (free Name loads, (base_name, attr) loads, inner import statements)."""
    names: set[str] = set()
    attrs: set[tuple[str, str]] = set()
    inner_imports: list[ast.stmt] = []

    def visit(n: ast.AST, bound: frozenset[str]) -> None:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            inner_imports.append(n)
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # Decorators, defaults, and annotations are evaluated in the outer scope.
            for dec in n.decorator_list:
                visit(dec, bound)
            for expr in (*n.args.defaults, *(d for d in n.args.kw_defaults if d is not None)):
                visit(expr, bound)
            for arg in (*n.args.posonlyargs, *n.args.args, *n.args.kwonlyargs):
                if arg.annotation is not None:
                    visit(arg.annotation, bound)
            if n.args.vararg and n.args.vararg.annotation is not None:
                visit(n.args.vararg.annotation, bound)
            if n.args.kwarg and n.args.kwarg.annotation is not None:
                visit(n.args.kwarg.annotation, bound)
            if n.returns is not None:
                visit(n.returns, bound)
            inner_bound = bound | _collect_local_bindings(n)
            for stmt in n.body:
                visit(stmt, inner_bound)
            return
        if isinstance(n, ast.Lambda):
            for expr in (*n.args.defaults, *(d for d in n.args.kw_defaults if d is not None)):
                visit(expr, bound)
            lbound = {a.arg for a in (*n.args.posonlyargs, *n.args.args, *n.args.kwonlyargs)}
            if n.args.vararg:
                lbound.add(n.args.vararg.arg)
            if n.args.kwarg:
                lbound.add(n.args.kwarg.arg)
            visit(n.body, bound | lbound)
            return
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            comp_bound = set(bound)
            for gen in n.generators:
                visit(gen.iter, frozenset(comp_bound))
                comp_bound.update(_iter_target_names(gen.target))
                for cond in gen.ifs:
                    visit(cond, frozenset(comp_bound))
            if isinstance(n, ast.DictComp):
                visit(n.key, frozenset(comp_bound))
                visit(n.value, frozenset(comp_bound))
            else:
                visit(n.elt, frozenset(comp_bound))
            return
        if isinstance(n, ast.ClassDef):
            for dec in n.decorator_list:
                visit(dec, bound)
            for base in n.bases:
                visit(base, bound)
            for kw in n.keywords:
                visit(kw, bound)
            for stmt in n.body:
                visit(stmt, bound)
            return
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and isinstance(n.value.ctx, ast.Load):
            if n.value.id not in bound:
                attrs.add((n.value.id, n.attr))
                names.add(n.value.id)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            if n.id not in bound:
                names.add(n.id)
            return
        for child in ast.iter_child_nodes(n):
            visit(child, bound)

    visit(node, enclosing_locals)
    return names, attrs, inner_imports


def _hash_ast_nodes(nodes: list[ast.AST], external_imports: Iterable[str]) -> str:
    stripper = _StripDocstrings()
    parts = [ast.dump(stripper.visit(copy.deepcopy(n)), include_attributes=False) for n in nodes]
    ext = sorted(set(external_imports))
    payload = "\n".join((*parts, *(f"EXT:{item}" for item in ext)))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:HASH_LEN]


class CodeIndex:
    """AST index of all modules and reachable symbols under a package source tree."""

    def __init__(self, src_dir: Path = DEFAULT_SRC, package_name: str = PACKAGE_NAME) -> None:
        self.src_dir = src_dir
        self.package_name = package_name
        self.modules: set[str] = set()
        self.is_pkg: dict[str, bool] = {}
        self.trees: dict[str, ast.Module] = {}
        self.defs: dict[tuple[str, str], list[ast.AST]] = {}
        self.imports: dict[str, dict[str, _ImportBinding]] = {}
        self.tool_entries: dict[str, tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, frozenset[str]]] = {}
        self._symbol_hash_cache: dict[tuple[str, str], str] = {}
        self._build()

    def _parse_imports(
        self,
        mod: str,
        stmts: Iterable[ast.stmt],
    ) -> dict[str, _ImportBinding]:
        bindings: dict[str, _ImportBinding] = {}
        is_pkg = self.is_pkg[mod]
        for stmt in stmts:
            if isinstance(stmt, ast.ImportFrom):
                target_mod = _resolve_relative_module(mod, is_pkg, stmt.level, stmt.module)
                for alias in stmt.names:
                    local = alias.asname or alias.name
                    if target_mod == self.package_name or target_mod.startswith(f"{self.package_name}."):
                        cand_mod = f"{target_mod}.{alias.name}" if target_mod else alias.name
                        if cand_mod in self.modules:
                            bindings[local] = _ImportBinding("internal_module", cand_mod)
                        else:
                            bindings[local] = _ImportBinding("internal_symbol", (target_mod, alias.name))
                    else:
                        bindings[local] = _ImportBinding("external", f"from {target_mod} import {alias.name}")
            elif isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    local = alias.asname or alias.name.split(".", 1)[0]
                    if alias.name == self.package_name or alias.name.startswith(f"{self.package_name}."):
                        if alias.name in self.modules:
                            bindings[local] = _ImportBinding("internal_module", alias.name)
                        else:
                            bindings[local] = _ImportBinding("external", f"import {alias.name}")
                    else:
                        bindings[local] = _ImportBinding("external", f"import {alias.name}")
        return bindings

    def _build(self) -> None:
        paths = sorted(self.src_dir.rglob("*.py"))
        for path in paths:
            mod = _module_name(path, self.src_dir, self.package_name)
            self.modules.add(mod)
            self.is_pkg[mod] = path.name == "__init__.py"
            self.trees[mod] = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

        for mod, tree in self.trees.items():
            self.imports[mod] = self._parse_imports(mod, tree.body)
            for stmt in tree.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    self.defs.setdefault((mod, stmt.name), []).append(stmt)
                    if mod.startswith(f"{self.package_name}.tools.") and stmt.name == "register":
                        reg_params = frozenset(
                            a.arg for a in (*stmt.args.posonlyargs, *stmt.args.args, *stmt.args.kwonlyargs)
                        )
                        for inner in stmt.body:
                            if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                self.tool_entries[inner.name] = (mod, inner, reg_params)
                elif isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        for name in _iter_target_names(target):
                            self.defs.setdefault((mod, name), []).append(stmt)
                elif isinstance(stmt, ast.AnnAssign):
                    for name in _iter_target_names(stmt.target):
                        self.defs.setdefault((mod, name), []).append(stmt)

    def _resolve_symbol(self, key: tuple[str, str]) -> tuple[str, str] | None:
        """Follow re-exports until we land on a defining (module, name) key."""
        seen: set[tuple[str, str]] = set()
        cur = key
        while cur not in seen:
            if cur in self.defs:
                return cur
            seen.add(cur)
            binding = self.imports.get(cur[0], {}).get(cur[1])
            if binding and binding.kind == "internal_symbol":
                cur = binding.target
            else:
                return None
        return None

    def _node_dependencies(
        self,
        mod: str,
        node: ast.AST,
        enclosing_locals: frozenset[str] = frozenset(),
    ) -> tuple[set[tuple[str, str]], set[str]]:
        free_names, free_attrs, inner_imports = _iter_free_references(node, enclosing_locals)
        bindings = dict(self.imports.get(mod, {}))
        if inner_imports:
            bindings.update(self._parse_imports(mod, inner_imports))

        deps: set[tuple[str, str]] = set()
        ext_imports: set[str] = set()

        for base, attr in free_attrs:
            binding = bindings.get(base)
            if binding and binding.kind == "internal_module":
                resolved = self._resolve_symbol((binding.target, attr))
                if resolved:
                    deps.add(resolved)
            elif binding and binding.kind == "external":
                ext_imports.add(binding.target)

        for name in free_names:
            binding = bindings.get(name)
            if binding:
                if binding.kind == "internal_symbol":
                    resolved = self._resolve_symbol(binding.target)
                    if resolved:
                        deps.add(resolved)
                elif binding.kind == "external":
                    ext_imports.add(binding.target)
            elif (mod, name) in self.defs:
                deps.add((mod, name))

        return deps, ext_imports

    def _symbol_hash(self, key: tuple[str, str], enclosing_locals: frozenset[str] = frozenset()) -> str:
        if not enclosing_locals and key in self._symbol_hash_cache:
            return self._symbol_hash_cache[key]
        nodes = self.defs[key]
        ext_imports: set[str] = set()
        for node in nodes:
            _, ext = self._node_dependencies(key[0], node, enclosing_locals)
            ext_imports.update(ext)
        digest = _hash_ast_nodes(nodes, ext_imports)
        if not enclosing_locals:
            self._symbol_hash_cache[key] = digest
        return digest

    def tool_symbols(self, tool_name: str) -> dict[str, str]:
        """Return {short_symbol_name: ast_hash} for the tool and every internal symbol it reaches."""
        if tool_name not in self.tool_entries:
            raise KeyError(f"Tool {tool_name!r} not found in {self.src_dir / 'tools'}")
        entry_mod, entry_node, reg_params = self.tool_entries[tool_name]

        deps, entry_ext = self._node_dependencies(entry_mod, entry_node, reg_params)
        result: dict[str, str] = {
            _short_symbol(entry_mod, tool_name, self.package_name): _hash_ast_nodes([entry_node], entry_ext)
        }
        seen: set[tuple[str, str]] = set()
        stack = list(deps)
        while stack:
            key = stack.pop()
            if key in seen:
                continue
            seen.add(key)
            result[_short_symbol(key[0], key[1], self.package_name)] = self._symbol_hash(key)
            for def_node in self.defs[key]:
                for nxt in self._node_dependencies(key[0], def_node)[0]:
                    if nxt not in seen:
                        stack.append(nxt)
        return dict(sorted(result.items()))


def compute_delta(live: dict[str, str], current: dict[str, str]) -> dict[str, Any]:
    """Compute minimal {changed, added, removed} diff from live to current."""
    changed = {k: v for k, v in sorted(current.items()) if k in live and live[k] != v}
    added = {k: v for k, v in sorted(current.items()) if k not in live}
    removed = sorted(k for k in live if k not in current)
    delta: dict[str, Any] = {}
    if changed:
        delta["changed"] = changed
    if added:
        delta["added"] = added
    if removed:
        delta["removed"] = removed
    return delta


@dataclass(frozen=True)
class ToolIssue:
    version: int
    tool: str
    kind: str  # "missing_baseline" | "invalid_override" | "code_changed" | "unknown_tool"
    message: str
    changed: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()


def _apply_override(
    version: int,
    tool: str,
    live: dict[str, str],
    override: Any,
) -> tuple[dict[str, str] | None, list[ToolIssue]]:
    issues: list[ToolIssue] = []
    if not isinstance(override, dict):
        issues.append(ToolIssue(version, tool, "invalid_override", "no_behaviour_change must be a JSON object."))
        return None, issues

    extra_keys = sorted(set(override) - ALLOWED_OVERRIDE_KEYS)
    if extra_keys:
        issues.append(
            ToolIssue(version, tool, "invalid_override", f"no_behaviour_change has unknown key(s): {', '.join(extra_keys)}.")
        )

    reason = override.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        issues.append(
            ToolIssue(
                version,
                tool,
                "invalid_override",
                "no_behaviour_change.reason must be a non-empty explanation of why behaviour did not change.",
            )
        )

    changed = override.get("changed", {})
    added = override.get("added", {})
    removed = override.get("removed", [])

    if not isinstance(changed, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in changed.items()):
        issues.append(ToolIssue(version, tool, "invalid_override", "no_behaviour_change.changed must map symbol names to hashes."))
        return None, issues
    if not isinstance(added, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in added.items()):
        issues.append(ToolIssue(version, tool, "invalid_override", "no_behaviour_change.added must map symbol names to hashes."))
        return None, issues
    if not isinstance(removed, list) or not all(isinstance(k, str) for k in removed):
        issues.append(ToolIssue(version, tool, "invalid_override", "no_behaviour_change.removed must be a list of symbol names."))
        return None, issues

    if not changed and not added and not removed:
        issues.append(
            ToolIssue(
                version,
                tool,
                "invalid_override",
                "no_behaviour_change has no changed/added/removed symbols; remove it if code matches the live baseline.",
            )
        )

    if len(removed) != len(set(removed)):
        issues.append(ToolIssue(version, tool, "invalid_override", "no_behaviour_change.removed contains duplicate symbol names."))

    overlap = (set(changed) & set(added)) | (set(changed) & set(removed)) | (set(added) & set(removed))
    if overlap:
        issues.append(
            ToolIssue(
                version,
                tool,
                "invalid_override",
                f"no_behaviour_change lists symbol(s) in multiple sections: {', '.join(sorted(overlap))}.",
            )
        )

    for sym, digest in sorted(changed.items()):
        if sym not in live:
            issues.append(
                ToolIssue(version, tool, "invalid_override", f"no_behaviour_change.changed references {sym!r}, which is not in live.")
            )
        elif live[sym] == digest:
            issues.append(
                ToolIssue(version, tool, "invalid_override", f"no_behaviour_change.changed[{sym!r}] matches live hash; remove redundant entry.")
            )

    for sym in sorted(added):
        if sym in live:
            issues.append(
                ToolIssue(version, tool, "invalid_override", f"no_behaviour_change.added references {sym!r}, which is already in live.")
            )

    for sym in sorted(removed):
        if sym not in live:
            issues.append(
                ToolIssue(version, tool, "invalid_override", f"no_behaviour_change.removed references {sym!r}, which is not in live.")
            )

    if issues:
        return None, issues

    expected = dict(live)
    expected.update(changed)
    expected.update(added)
    for sym in removed:
        expected.pop(sym, None)
    return expected, []


def check_baseline(
    baseline: dict[str, Any],
    live_tools: dict[int, dict[str, str]],
    index: CodeIndex,
) -> list[ToolIssue]:
    """Validate all passed tools in live_tools against the baseline dict."""
    issues: list[ToolIssue] = []
    if not isinstance(baseline, dict) or baseline.get("schema_version") != SCHEMA_VERSION:
        return [ToolIssue(0, "<baseline>", "invalid_override", f"Baseline must have schema_version == {SCHEMA_VERSION}.")]

    versions_data = baseline.get("versions")
    if not isinstance(versions_data, dict):
        return [ToolIssue(0, "<baseline>", "invalid_override", "Baseline must contain a 'versions' object.")]

    for ver_str, ver_entries in sorted(versions_data.items()):
        try:
            ver_num = int(ver_str)
        except ValueError:
            issues.append(ToolIssue(0, "<baseline>", "invalid_override", f"Invalid version key {ver_str!r}."))
            continue
        known_tools = live_tools.get(ver_num, {})
        if not isinstance(ver_entries, dict):
            issues.append(ToolIssue(ver_num, "<baseline>", "invalid_override", f"versions[{ver_str!r}] must be an object."))
            continue
        for tool in sorted(ver_entries):
            if tool not in known_tools:
                issues.append(
                    ToolIssue(ver_num, tool, "unknown_tool", f"Baseline lists unknown tool {tool!r} not in LIVE_TOOLS[{ver_num}].")
                )

    for version, tools in sorted(live_tools.items()):
        ver_entries = versions_data.get(str(version))
        if not isinstance(ver_entries, dict):
            ver_entries = {}
        for tool, status in sorted(tools.items()):
            if status != "passed":
                continue
            current = index.tool_symbols(tool)
            entry = ver_entries.get(tool)
            if not isinstance(entry, dict) or not isinstance(entry.get("live"), dict):
                issues.append(
                    ToolIssue(
                        version,
                        tool,
                        "missing_baseline",
                        "Tool is marked 'passed' but has no recorded live baseline.",
                        added=tuple(sorted(current)),
                    )
                )
                continue

            live = entry["live"]
            if not all(isinstance(k, str) and isinstance(v, str) for k, v in live.items()):
                issues.append(ToolIssue(version, tool, "invalid_override", "live must map symbol names to hash strings."))
                continue

            if "no_behaviour_change" in entry:
                expected, override_issues = _apply_override(version, tool, live, entry["no_behaviour_change"])
                if override_issues:
                    issues.extend(override_issues)
                    continue
                if current == live:
                    issues.append(
                        ToolIssue(
                            version,
                            tool,
                            "invalid_override",
                            "Code matches the live baseline again; remove the stale no_behaviour_change entry.",
                        )
                    )
                    continue
            else:
                expected = live

            delta = compute_delta(expected, current)
            if delta:
                issues.append(
                    ToolIssue(
                        version,
                        tool,
                        "code_changed",
                        "Code reachable from this passed tool changed since the recorded baseline.",
                        changed=tuple(delta.get("changed", ())),
                        added=tuple(delta.get("added", ())),
                        removed=tuple(delta.get("removed", ())),
                    )
                )

    return issues


def format_report(issues: list[ToolIssue]) -> str:
    if not issues:
        return "All passed tools match the recorded baseline."

    lines = [f"Tool status guard failed ({len(issues)} issue(s)):"]
    for issue in issues:
        prefix = f"[Archicad {issue.version}] " if issue.version else ""
        lines.append(f"- {prefix}{issue.tool}: {issue.message}")
        if issue.changed:
            lines.append(f"    changed: {', '.join(issue.changed)}")
        if issue.added:
            lines.append(f"    added:   {', '.join(issue.added)}")
        if issue.removed:
            lines.append(f"    removed: {', '.join(issue.removed)}")

    lines.extend(
        [
            "",
            "How to resolve (choose one):",
            '  1. Behaviour changed: set the affected tool(s) back to "retest" in',
            "     src/archicad_study_mcp/versions.py (LIVE_TOOLS) and update",
            "     docs/version-support.md (plus README/manifest counts).",
            "  2. Behaviour did NOT change (refactor only): record an explicit",
            "     no_behaviour_change entry with a non-empty reason in",
            "     tests/tool_status_baseline.json, for example:",
            '       python scripts/check_tool_status.py --no-behaviour-change --reason "<why behaviour is unchanged>"',
            "  3. Already re-tested on a live Archicad (with evidence in docs/version-support.md):",
            "       python scripts/check_tool_status.py --record-live <tool> [<tool> ...]",
        ]
    )
    return "\n".join(lines)


def _load_live_tools() -> dict[int, dict[str, str]]:
    src_parent = str(ROOT / "src")
    if src_parent not in sys.path:
        sys.path.insert(0, src_parent)
    from archicad_study_mcp.versions import LIVE_TOOLS

    return LIVE_TOOLS


def load_baseline(path: Path = DEFAULT_BASELINE) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_baseline(data: dict[str, Any], path: Path = DEFAULT_BASELINE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def record_live(
    baseline: dict[str, Any] | None,
    live_tools: dict[int, dict[str, str]],
    index: CodeIndex,
    *,
    tools: list[str] | None = None,
    all_passed: bool = False,
    version: int | None = None,
) -> dict[str, Any]:
    """Update the 'live' symbol hashes for the selected passed tools and clear overrides."""
    if not all_passed and not tools:
        raise ValueError("Specify tool name(s) or --all with --record-live.")

    if baseline is None:
        data: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "baseline_note": INITIAL_BASELINE_NOTE,
            "versions": {},
        }
    else:
        data = copy.deepcopy(baseline)
        data.setdefault("schema_version", SCHEMA_VERSION)
        data.setdefault("versions", {})

    target_versions = [version] if version is not None else sorted(live_tools)
    requested = set(tools or ())

    for ver in target_versions:
        if ver not in live_tools:
            raise ValueError(f"Archicad version {ver} is not in LIVE_TOOLS.")
        ver_tools = live_tools[ver]
        if all_passed:
            selected = sorted(t for t, st in ver_tools.items() if st == "passed")
        else:
            unknown = sorted(t for t in requested if t not in ver_tools)
            if unknown:
                raise ValueError(f"Unknown tool(s) for Archicad {ver}: {', '.join(unknown)}")
            not_passed = sorted(t for t in requested if ver_tools[t] != "passed")
            if not_passed:
                raise ValueError(f"Tool(s) not marked 'passed' in LIVE_TOOLS[{ver}]: {', '.join(not_passed)}")
            selected = sorted(requested)

        ver_map = data["versions"].setdefault(str(ver), {})
        for tool in selected:
            ver_map[tool] = {"live": index.tool_symbols(tool)}
        data["versions"][str(ver)] = dict(sorted(ver_map.items()))

    data["versions"] = dict(sorted(data["versions"].items(), key=lambda kv: int(kv[0])))
    return data


def record_no_behaviour_change(
    baseline: dict[str, Any],
    live_tools: dict[int, dict[str, str]],
    index: CodeIndex,
    *,
    reason: str,
    tools: list[str] | None = None,
    version: int | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Record an explicit no_behaviour_change delta for affected passed tools without changing 'live'."""
    cleaned = reason.strip() if isinstance(reason, str) else ""
    if not cleaned:
        raise ValueError("--reason must be a non-empty explanation of why behaviour did not change.")

    data = copy.deepcopy(baseline)
    versions_data = data.get("versions", {})
    target_versions = [version] if version is not None else sorted(live_tools)
    requested = set(tools or ())
    updated: list[str] = []

    for ver in target_versions:
        ver_tools = live_tools[ver]
        ver_entries = versions_data.get(str(ver), {})
        candidates = sorted(requested) if requested else sorted(t for t, st in ver_tools.items() if st == "passed")
        for tool in candidates:
            if tool not in ver_tools:
                raise ValueError(f"Unknown tool {tool!r} for Archicad {ver}.")
            if ver_tools[tool] != "passed":
                raise ValueError(f"Tool {tool!r} is not marked 'passed' in LIVE_TOOLS[{ver}].")
            entry = ver_entries.get(tool)
            if not isinstance(entry, dict) or not isinstance(entry.get("live"), dict):
                raise ValueError(f"Tool {tool!r} has no recorded live baseline; run --record-live first.")
            current = index.tool_symbols(tool)
            delta = compute_delta(entry["live"], current)
            if not delta:
                if requested:
                    raise ValueError(f"Tool {tool!r} already matches its live baseline; no override needed.")
                if "no_behaviour_change" in entry:
                    del entry["no_behaviour_change"]
                    updated.append(tool)
                continue
            if "no_behaviour_change" in entry:
                expected, _ = _apply_override(ver, tool, entry["live"], entry["no_behaviour_change"])
                if current == expected:
                    continue
            override: dict[str, Any] = {"reason": cleaned}
            override.update(delta)
            entry["no_behaviour_change"] = override
            updated.append(tool)

    return data, updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE, help="Path to baseline JSON file.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Path to archicad_study_mcp source dir.")
    parser.add_argument("--version", type=int, default=None, help="Limit update commands to one Archicad version.")

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--record-live",
        nargs="*",
        metavar="TOOL",
        help="Update live hashes for the given passed tool(s) (or pass --all for all passed tools).",
    )
    mode.add_argument(
        "--no-behaviour-change",
        nargs="*",
        metavar="TOOL",
        help="Record a no_behaviour_change delta + --reason for changed passed tools (all changed if none named).",
    )
    parser.add_argument("--all", action="store_true", help="With --record-live, record every currently passed tool.")
    parser.add_argument("--reason", type=str, default="", help="With --no-behaviour-change, explain why behaviour did not change.")

    args = parser.parse_args(argv)
    live_tools = _load_live_tools()
    index = CodeIndex(args.src)

    try:
        if args.record_live is not None:
            existing = load_baseline(args.baseline) if args.baseline.exists() else None
            updated = record_live(
                existing,
                live_tools,
                index,
                tools=args.record_live,
                all_passed=args.all,
                version=args.version,
            )
            save_baseline(updated, args.baseline)
            count = sum(len(v) for v in updated["versions"].values())
            print(f"Updated live baseline in {args.baseline.name} ({count} tool entries).")
            return 0

        if args.no_behaviour_change is not None:
            if not args.baseline.exists():
                raise ValueError(f"Baseline file does not exist: {args.baseline}")
            existing = load_baseline(args.baseline)
            updated, changed_tools = record_no_behaviour_change(
                existing,
                live_tools,
                index,
                reason=args.reason,
                tools=args.no_behaviour_change or None,
                version=args.version,
            )
            if not changed_tools:
                print("No new changes to record for passed tools.")
                return 0
            save_baseline(updated, args.baseline)
            print(f"Recorded no_behaviour_change for {len(changed_tools)} tool(s): {', '.join(changed_tools)}")
            return 0
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if not args.baseline.exists():
        print(f"Error: baseline file not found: {args.baseline}", file=sys.stderr)
        return 1

    issues = check_baseline(load_baseline(args.baseline), live_tools, index)
    print(format_report(issues))
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
