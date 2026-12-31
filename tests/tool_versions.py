"""Derive the lowest Archicad version of each tool from the code: which Tapir commands can a tool reach?"""

from __future__ import annotations

import ast
from pathlib import Path

from archicad_study_mcp.tools.registry import TOOL_POLICY
from archicad_study_mcp.versions import COMMAND_MIN_ARCHICAD

SRC = Path(__file__).parents[1] / "src" / "archicad_study_mcp"
# Called inside a try block that falls back when the command is missing, so it does not limit the tool.
OPTIONAL: set[str] = set()
# The same for one function: its caller still works when its commands are missing.
OPTIONAL_FUNCTIONS = {("takeoff", "_walls_above_zone_tops"), ("room_dimensions", "_bordering")}


def _functions():
    """{(module, name): node} for every function, nested ones included, plus each module's import aliases."""
    funcs, names = {}, {}
    for path in [*SRC.glob("tools/*.py"), *SRC.glob("archicad/*.py")]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        mod, alias = path.stem, {}
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                funcs[(mod, node.name)] = node
            elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("archicad_study_mcp"):
                for a in node.names:
                    alias[a.asname or a.name] = (node.module.rsplit(".", 1)[1] if "." in node.module else "", a.name)
        names[mod] = alias
    return funcs, names


def derive() -> dict[str, int]:
    funcs, names = _functions()

    def reach(key, seen):
        if key in seen or key not in funcs or key in OPTIONAL_FUNCTIONS:
            return set()
        seen.add(key)
        mod, out = key[0], set()
        for node in ast.walk(funcs[key]):
            if isinstance(node, ast.Constant) and node.value in COMMAND_MIN_ARCHICAD:
                out.add(node.value)
            elif isinstance(node, ast.Name):
                out |= reach(names[mod].get(node.id, (mod, node.id)), seen)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                target = names[mod].get(node.value.id)
                if target:
                    out |= reach((target[1], node.attr), seen)
        return out

    result = {}
    for tool in TOOL_POLICY:
        keys = [k for k in funcs if k[1] == tool]
        assert len(keys) == 1, (tool, keys)
        need = [COMMAND_MIN_ARCHICAD[c] for c in reach(keys[0], set()) - OPTIONAL]
        if need:
            result[tool] = max(need)
    return result
