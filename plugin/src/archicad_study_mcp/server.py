"""MCP stdio entry point."""

from __future__ import annotations

import logging
from functools import lru_cache

from mcp.server.mcpserver import MCPServer

from archicad_study_mcp import __version__
from archicad_study_mcp.connection import ArchicadGateway, MultiConnGateway
from archicad_study_mcp.tools import batch, checks, clashes, consistency, design, dxf, edits, egress, greenmaterial, height_ratio, height_ratio_drawings, instances, layers, library, official, openings, query, readiness, review, room_dimensions, sheets, stories, structure, takeoff, visual, walls, zones
from archicad_study_mcp.tools.registry import TOOL_POLICY

MODULES = (instances, query, stories, zones, walls, visual, consistency, clashes, openings, takeoff, review, edits, sheets, room_dimensions, checks, readiness, library, structure, greenmaterial, design, egress, layers, dxf, batch, official, height_ratio, height_ratio_drawings)

INSTRUCTIONS = (
    "Archicad workflow tools. Start with list_archicad_instances and pass the chosen port to other tools. "
    "Every concrete datum you report (GUIDs, names, counts, areas) must come from a tool result in this turn. "
    "Write tools require a preview step and the user's confirmation."
)


@lru_cache(maxsize=1)
def _default_gateway() -> ArchicadGateway:
    return MultiConnGateway()


def build_server(gateway_provider=_default_gateway) -> MCPServer:
    server = MCPServer(name="archwiz-bridge", title="Archwiz Bridge", version=__version__, instructions=INSTRUCTIONS)
    registered: list[str] = []
    for module in MODULES:
        registered.extend(module.register(server, gateway_provider))
    missing = set(registered) - TOOL_POLICY.keys()
    if missing:
        raise RuntimeError(f"Tools missing from TOOL_POLICY: {sorted(missing)}")
    return server


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    build_server().run()


if __name__ == "__main__":
    main()
