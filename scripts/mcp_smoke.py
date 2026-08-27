"""
scripts/mcp_smoke.py — Live smoke-test runner for the AdaptixC2 MCP server.

Launches server.py as a real MCP stdio subprocess and calls tools through
the MCP protocol (exactly what an LLM client does).

Usage:
    python scripts/mcp_smoke.py <tool> [key=value ...]
    python scripts/mcp_smoke.py --list
    python scripts/mcp_smoke.py --batch smoke

Values are parsed as JSON when possible (int/bool/string):
    python scripts/mcp_smoke.py list_processes agent_id=2d60547f...
    python scripts/mcp_smoke.py bof_sal agent_id=... command=whoami
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def parse_value(raw: str):
    """Try JSON first (ints, bools, quoted strings), fall back to raw string."""
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return raw


def _split_top(body: str) -> list[str]:
    """Split on commas that are not inside quotes or braces/brackets."""
    parts, buf, depth, quote = [], [], 0, None
    for ch in body:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch in "{[(":
            depth += 1
            buf.append(ch)
        elif ch in "}])":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


async def run_tools(calls: list[tuple[str, dict]]) -> int:
    """Start the server once, run every (tool, args) call, report results."""
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "server.py")],
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )

    failures = 0
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            for tool_name, args in calls:
                print(f"\n{'=' * 70}\n>>> TOOL: {tool_name}  ARGS: {args}\n{'-' * 70}")
                try:
                    result = await session.call_tool(tool_name, args)
                    for block in result.content:
                        text = getattr(block, "text", None)
                        print(text if text is not None else repr(block))
                    status = "ERROR(isError=true)" if result.isError else "OK"
                    print(f"<<< {status}")
                    if result.isError:
                        failures += 1
                except Exception as exc:  # protocol-level failure
                    failures += 1
                    print(f"<<< EXCEPTION: {exc}")

    print(f"\n{'=' * 70}\nSUMMARY: {len(calls) - failures}/{len(calls)} succeeded")
    return failures


async def main() -> int:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0

    if argv[0] == "--list":
        calls = [("__list__", {})]
        # handled below via list_tools
        server_params = StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "server.py")]
        )
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                for t in tools.tools:
                    print(f"{t.name:32s} {t.description.splitlines()[0][:80]}")
        return 0

    if argv[0] == "--agent":
        print("--agent is not implemented; pass agent_id=<a_id> explicitly")
        return 2

    calls: list[tuple[str, dict]] = []
    for chunk in argv:
        tool_name, _, rest = chunk.partition("(")
        args: dict = {}
        if rest:
            body = rest.rstrip(")")
            for kv in _split_top(body):
                if "=" in kv:
                    k, _, v = kv.partition("=")
                    args[k.strip()] = parse_value(v.strip())
        calls.append((tool_name, args))

    failures = await run_tools(calls)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
