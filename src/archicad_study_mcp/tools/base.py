"""Registration helper: wraps errors and derives annotations from TOOL_POLICY."""

from __future__ import annotations

import functools
import inspect
from typing import Callable

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from archicad_study_mcp.tools.registry import annotations_for


def add_tools(server, tools: list[tuple[Callable, str]]) -> list[str]:
    names = []
    for fn, title in tools:
        name = fn.__name__
        ann = annotations_for(name)

        @functools.wraps(fn)
        def wrapper(*args, __fn=fn, **kwargs):
            try:
                return __fn(*args, **kwargs)
            except ToolError:
                raise
            except LookupError as e:
                raise ToolError(str(e)) from e
            except Exception as e:  # surface Archicad / data errors as tool errors, never as success
                raise ToolError(f"{type(e).__name__}: {e}") from e

        wrapper.__signature__ = inspect.signature(fn)
        server.add_tool(wrapper, name=name, title=title,
                        description=inspect.getdoc(fn),
                        annotations=ToolAnnotations(**ann, openWorldHint=False))
        names.append(name)
    return names
