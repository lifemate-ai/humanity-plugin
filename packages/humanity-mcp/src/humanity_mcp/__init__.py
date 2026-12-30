"""humanity-mcp: MCP server package for humanity-plugin."""

from .server import INSTRUCTIONS, build_mcp, main, reset_runtime_cache

__all__ = [
    "__version__",
    "INSTRUCTIONS",
    "build_mcp",
    "main",
    "reset_runtime_cache",
]
__version__ = "0.1.0"
