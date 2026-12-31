"""Registration helper: wraps errors and derives annotations from TOOL_POLICY."""

from __future__ import annotations

import functools
import inspect
from typing import Callable

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import model_validator

from archicad_study_mcp.tools.registry import TOOL_POLICY, annotations_for
from archicad_study_mcp.tools.write_previews import run_write_preview


def _refuse_undeclared_arguments(server, name: str) -> None:
    """MCP drops arguments a tool does not declare. A write tool refuses them instead: a caller that still sends the
    settings with the apply would otherwise believe they were used, while the write follows the preview."""
    tool = server._tool_manager.get_tool(name)
    declared = tool.fn_metadata.arg_model
    allowed = sorted(field.alias or key for key, field in declared.model_fields.items())

    class Arguments(declared):
        @model_validator(mode="before")
        @classmethod
        def only_declared(cls, data):
            extra = sorted(set(data) - set(allowed)) if isinstance(data, dict) else []
            if extra:
                raise ValueError(
                    f"{name} does not take {', '.join(extra)}. It takes only {', '.join(allowed)} and writes exactly "
                    "what the preview showed. Nothing was written and the plan_token is still unused. To change a "
                    "setting, preview again and ask the user to confirm that preview.")
            return data

    Arguments.__name__ = Arguments.__qualname__ = declared.__name__
    tool.fn_metadata.arg_model = Arguments
    tool.parameters["additionalProperties"] = False


def _is_write_preview(name: str) -> bool:
    return name.startswith("preview_") and TOOL_POLICY.get(name.replace("preview_", "apply_", 1)) == "write"


def add_tools(server, tools: list[tuple[Callable, str]]) -> list[str]:
    names = []
    for fn, title in tools:
        name = fn.__name__
        ann = annotations_for(name)
        run = functools.partial(run_write_preview, fn) if _is_write_preview(name) else fn

        @functools.wraps(fn)
        def wrapper(*args, __fn=run, **kwargs):
            try:
                out = __fn(*args, **kwargs)
                if isinstance(out, dict) and out.get("attempted") == 0 and out.get("success"):
                    # An empty plan is not a successful write.
                    out |= {"success": False, "nothing_to_write": True,
                            "note": "Nothing was written: the plan is empty. Check the story, the filters and the preview."}
                return out
            except ToolError:
                raise
            except LookupError as e:
                raise ToolError(str(e)) from e
            except Exception as e:  # surface Archicad / data errors as tool errors, never as success
                raise ToolError(f"{type(e).__name__}: {e}") from e

        wrapper.__signature__ = inspect.signature(fn)
        # A tool that returns a list mixes text and pictures, which cannot be sent as structured output.
        plain = wrapper.__signature__.return_annotation in (list, "list")
        server.add_tool(wrapper, name=name, title=title, structured_output=False if plain else None,
                        description=inspect.getdoc(fn),
                        annotations=ToolAnnotations(**ann, openWorldHint=False))
        if TOOL_POLICY[name] == "write":
            _refuse_undeclared_arguments(server, name)
        names.append(name)
    return names
