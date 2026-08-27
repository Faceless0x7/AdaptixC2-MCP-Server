"""
AdaptixC2 MCP Server — Entrypoint

Thin orchestrator: builds dependencies once, injects them into every
tool group, then hands control to FastMCP.

Architecture:
  server.py → ToolContext (DI) → tool files → tools registered on FastMCP
"""

from __future__ import annotations

import logging
import sys
import os

# ── CRITICAL: redirect ALL logging to stderr BEFORE any other imports ─────────
# MCP uses stdio transport: stdout is reserved for JSON-RPC framing.
# Any text on stdout (logs, warnings, debug output) will corrupt the stream
# and cause the AI client to throw "Connection closed" during discovery.
logging.basicConfig(
    format="%(message)s",
    stream=sys.stderr,
    level=logging.WARNING,
    force=True,
)
for _noisy in ("httpx", "httpcore", "uvicorn", "uvicorn.access",
               "uvicorn.error", "asyncio", "anyio", "mcp", "websockets"):
    logging.getLogger(_noisy).setLevel(logging.ERROR)
    logging.getLogger(_noisy).propagate = False

# Redirect stray print() calls to stderr (defensive)
_real_print = print
def _safe_print(*args, **kwargs):
    kwargs.setdefault("file", sys.stderr)
    _real_print(*args, **kwargs)

import builtins
builtins.print = _safe_print  # noqa: E402
# ─────────────────────────────────────────────────────────────────────────────

sys.path.insert(0, os.path.dirname(__file__))

import asyncio
from contextlib import asynccontextmanager

from mcp.server.fastmcp import FastMCP
from config              import Config
from utils.logging       import setup_logging, get_logger
from client.adaptix_client import AdaptixClient

log = get_logger("server")


# ── Module-level AdaptixClient (needed by _lifespan closure) ──────────────────
client = AdaptixClient()


@asynccontextmanager
async def _lifespan(server: FastMCP):
    """FastMCP lifespan: authenticate on startup, clean up on shutdown."""
    import asyncio
    ws_task: asyncio.Task | None = None
    try:
        await client.start()
        log.info("server.logged_in", username=Config.USERNAME)
        print(
            f"[AdaptixC2 MCP] Logged in as {Config.USERNAME} @ {Config.base_url()}",
            file=sys.stderr,
        )
        
        # Open persistent WebSocket /connect so this MCP operator
        # appears online in the AdaptixC2 GUI.
        ws_task = asyncio.create_task(client.ws_connect_operator())
        
    except Exception as e:
        print(f"[AdaptixC2 MCP] Login failed: {e}", file=sys.stderr)
        log.error("server.login_failed", error=str(e))

    try:
        yield
    finally:
        if ws_task:
            ws_task.cancel()
        try:
            await client.close()
        except Exception:
            pass
        log.info("server.shutdown")


def create_server(client: AdaptixClient) -> FastMCP:
    """Build the FastMCP server with all tool groups registered.

    Services are constructed ONCE here and injected via ToolContext — no
    service is ever instantiated inside a tool call closure.
    """
    from tools._context    import ToolContext
    from tools.agents      import register_agent_tools
    from tools.recon       import register_recon_tools
    from tools.execution   import register_execution_tools
    from tools.filesystem  import register_filesystem_tools
    from tools.networking  import register_networking_tools
    from tools.reporting   import register_reporting_tools
    from tools.extensions  import register_extensions_tools

    # Build dependency-injection container once
    ctx = ToolContext.build(client)

    mcp = FastMCP(
        name=Config.MCP_SERVER_NAME,
        lifespan=_lifespan,
        instructions=Config.MCP_INSTRUCTIONS,
    )

    # ── Register all tool groups (order = display order in AI tool list) ──────
    register_agent_tools(mcp, ctx)       # agent management
    register_recon_tools(mcp, ctx)       # native recon
    register_execution_tools(mcp, ctx)   # native exec 
    register_filesystem_tools(mcp, ctx)  # native filesystem ops
    register_networking_tools(mcp, ctx)  # tunnels, port-forwards
    register_reporting_tools(mcp, ctx)   # local reporting tools
    register_extensions_tools(mcp, ctx)  # BOF extensions

    tools = mcp._tool_manager.list_tools() if hasattr(mcp, "_tool_manager") else []
    log.info("server.tools_registered", count=len(tools))
    bof_groups = ctx.bof_registry.group_names()
    print(
        f"[AdaptixC2 MCP] {len(tools)} tools registered "
        f"(BOF groups enabled: {', '.join(bof_groups) if bof_groups else 'none - edit bofs.yaml to allow BOF tools'}).",
        file=sys.stderr,
    )
    return mcp


def main() -> None:
    """Synchronous entrypoint — called by `python -m AdaptixC2-MCP-Server` or the CLI script."""
    setup_logging()
    log.info("server.start", name=Config.MCP_SERVER_NAME,
             host=Config.HOST, port=Config.PORT)

    for warning in Config.security_warnings():
        print(f"[AdaptixC2 MCP][WARNING] {warning}", file=sys.stderr)
        log.warning("server.config_warning", warning=warning)

    mcp = create_server(client)

    log.info("server.ready", username=Config.USERNAME)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
