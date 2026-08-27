"""
tools/_helpers.py — Shared execution and tool registration utilities.

Key exported functions:
  exec_cmd() — native beacon command execution (structured args)
  exec_raw() — raw AxScript cmdline execution (execute_raw, BOF tools)

Error policy:
  - ValidationError / AdaptixAPIError and other infrastructure failures
    propagate → FastMCP reports the tool call with isError=true.
  - Agent-side command errors ([ERROR] output) and task timeouts are
    returned as normal strings: they are operational data for the LLM,
    not tool failures.
"""
from __future__ import annotations

from typing import Any

from services.task_service import TaskTimeoutError
from utils.logging    import get_logger
from utils.validation import resolve_agent_id

from tools._context import ToolContext

log = get_logger(__name__)

_TIMEOUT_HINT = (
    " The agent may be asleep or busy — use list_task_history to check "
    "for a late result."
)


async def exec_cmd(
    ctx: ToolContext,
    agent_id: str,
    cmdline: str,
    args: dict[str, Any],
    log_name: str,
) -> str:
    """Shared execution path for native beacon commands."""
    agent_id = await resolve_agent_id(ctx.client, agent_id)
    log.info(f"tool.{log_name}", agent_id=agent_id, cmdline=cmdline[:80])
    try:
        task = await ctx.task_svc.run_command_and_wait(
            agent_id=agent_id,
            cmdline=cmdline,
            args=args,
        )
    except TaskTimeoutError:
        return f"Timeout waiting for '{cmdline}' to complete.{_TIMEOUT_HINT}"
    if task.is_error:
        return f"[ERROR] {task.output}"
    return task.output or "(no output)"


async def exec_raw(
    ctx: ToolContext,
    agent_id: str,
    cmdline: str,
    log_name: str = "raw",
) -> str:
    """Shared execution path for raw AxScript cmdlines."""
    agent_id = await resolve_agent_id(ctx.client, agent_id)
    log.info(f"tool.{log_name}", agent_id=agent_id, cmdline=cmdline[:80])
    try:
        task = await ctx.task_svc.run_raw_and_wait(
            agent_id=agent_id,
            cmdline=cmdline,
        )
    except TaskTimeoutError:
        return f"Timeout waiting for '{cmdline}' to complete.{_TIMEOUT_HINT}"
    if task.is_error:
        return f"[ERROR] {task.output}"
    return task.output or "(no output)"
