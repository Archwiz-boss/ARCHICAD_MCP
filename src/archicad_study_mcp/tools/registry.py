"""Tool policy registry: every tool's access level, declared in one place.

access:
  read   - reads model data only
  visual - transient selection / highlight, no model data change
  write  - changes the Archicad model (must go through a preview first)
"""

from __future__ import annotations

from typing import Literal

Access = Literal["read", "visual", "write"]

TOOL_POLICY: dict[str, Access] = {
    "list_archicad_instances": "read",
    "get_version_support": "read",
}


def annotations_for(name: str) -> dict[str, bool]:
    if name not in TOOL_POLICY:
        raise RuntimeError(f"Tool {name!r} is missing from TOOL_POLICY; declare its access level first.")
    access = TOOL_POLICY[name]
    return {
        "readOnlyHint": access == "read",
        "destructiveHint": access == "write",
    }
