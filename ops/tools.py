"""Read-only MCP server. Accepts category labels, never financial records."""

import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Operations playbooks")
BOOK = json.loads(
    Path(__file__).with_name("playbooks.json").read_text(encoding="utf-8")
)


@mcp.tool()
def investigation_checks(categories: list[str]) -> dict:
    """Return two candidate checks for each recognized exception category."""
    return {name: BOOK[name] for name in sorted(set(categories)) if name in BOOK}


@mcp.tool()
def available_categories() -> list[str]:
    """List exception categories covered by the local desk."""
    return sorted(BOOK)


if __name__ == "__main__":
    mcp.run(transport="stdio")
