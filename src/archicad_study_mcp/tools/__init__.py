"""Tool modules. Each module exposes `register(server, gateway_provider) -> list[str]`
returning the names of the tools it registered.

Every tool must be declared in `registry.TOOL_POLICY` with its access level;
`register_all` refuses to start if a registered tool is missing from it.
"""
