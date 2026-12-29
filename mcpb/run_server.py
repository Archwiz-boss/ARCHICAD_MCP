"""Entry point of the .mcpb bundle.

Running src/archicad_study_mcp/server.py directly would put that folder first on the import path, where its
`archicad` subpackage hides the `archicad` package that the connection library needs.
"""

from archicad_study_mcp.server import main

if __name__ == "__main__":
    main()
