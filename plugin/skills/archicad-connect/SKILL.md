---
type: Skill
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
  - id: version-support
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/blob/main/docs/version-support.md
    title: "Archwiz Bridge 版本支援"
name: archicad-connect
description: Finds running Archicad instances, checks their Archicad and Tapir versions against the support matrix, and picks the port for the rest of the session. Use at the start of any Archicad task, or when the user asks which projects are open, which Archicad version is running, or why tools cannot connect. 連線, 開著的專案, Archicad 版本, Tapir 版本, port.
---

# Archicad connect

## Steps

1. Call `list_archicad_instances`.
2. If `ready_count` is 0:
   - `problem: missing_tapir` → tell the user to install Tapir 3.0.0+ from https://github.com/ENZYME-APD/tapir-archicad-automation (the installer matches their Archicad version) and restart Archicad.
   - `problem: unresponsive...` → ask the user to close modal dialogs in Archicad and retry.
   - No rows at all → Archicad is not running or its JSON API port (19723–19743) is blocked.
3. If more than one instance is ready, ask the user which project to use; never guess. Pass that `port` to every later tool.
4. Report `support` and `verification` for the chosen instance. If `verification` is `offline`, say that this Archicad version has not been verified live yet. If it is `partial-windows`, call `get_version_support` and say so when a tool you are about to use is listed under `ran` or `retest`.
5. If `tapir_warning` is present, relay it.

## Acceptance (for live verification)

- Version and Tapir version shown match Archicad's About dialog and the Tapir palette.
- With Tapir removed, the instance shows `missing_tapir`.
- With two projects open, both ports appear and the skill asks which one to use.
