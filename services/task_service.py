"""
AdaptixC2 MCP — Task Service
Handles task execution and polling for results.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from client.adaptix_client import AdaptixClient
from models.task import Task
from config import Config
from utils.logging import get_logger

log = get_logger("task_service")


class TaskTimeoutError(Exception):
    """Raised when polling for a task result exceeds the timeout."""


class TaskService:
    """
    High-level task management service.
    Handles issuing commands and polling until results are available.

    Strategy:
    1. Snapshot the agent's current task IDs before issuing the command.
    2. Issue the command with wait_answer=True so the teamserver validates
       it synchronously: parsing/validation errors (unknown command, bad or
       inactive agent) come back immediately as ok=false instead of silently
       surfacing in the console. NOTE: wait_answer does NOT wait for the
       agent's response — the server only creates the task and returns.
    3. Poll GET /agent/task/list until a new completed task appears. The
       WebSocket condition (ws_cond) wakes pollers early when the teamserver
       pushes new packets, so results return faster than the poll interval.
    """

    def __init__(self, client: AdaptixClient) -> None:
        self._client = client

    async def run_command_and_wait(
        self,
        agent_id: str,
        cmdline: str,
        args: dict[str, Any],
        timeout: Optional[int] = None,
    ) -> Task:
        """Execute a structured command on an agent and poll for its result."""
        log.info("task.execute", agent_id=agent_id, cmdline=cmdline)
        existing_ids = await self._snapshot_task_ids(agent_id)

        await self._client.agent_command_execute(
            agent_id=agent_id,
            cmdline=cmdline,
            args=args,
        )

        return await self._poll_new_task(agent_id, cmdline, existing_ids, timeout)

    async def run_raw_and_wait(
        self, agent_id: str, cmdline: str, timeout: Optional[int] = None
    ) -> Task:
        """Execute a raw cmdline (parsed by the AxScript engine) and poll
        for its result. Parse errors are returned synchronously by the
        server (POST /agent/command/raw)."""
        log.info("task.raw_execute", agent_id=agent_id, cmdline=cmdline)
        existing_ids = await self._snapshot_task_ids(agent_id)

        await self._client.agent_command_raw(agent_id=agent_id, cmdline=cmdline)

        return await self._poll_new_task(agent_id, cmdline, existing_ids, timeout)

    # ── Internals ──────────────────────────────────────────────────────────

    async def _snapshot_task_ids(self, agent_id: str) -> set[str]:
        tasks = await self._client.list_tasks(agent_id, limit=100)
        return {t.get("a_task_id", "") for t in tasks}

    async def _poll_new_task(
        self,
        agent_id: str,
        cmdline: str,
        existing_ids: set[str],
        timeout: Optional[int] = None,
    ) -> Task:
        poll_timeout = timeout or Config.TASK_POLL_TIMEOUT
        poll_interval = Config.TASK_POLL_INTERVAL

        loop = asyncio.get_running_loop()
        deadline = loop.time() + poll_timeout
        unrelated: list[str] = []
        while loop.time() < deadline:
            # Sleep until the WS pushes a packet (early wakeup) or the
            # poll interval elapses, then check the task list.
            async with self._client.ws_cond:
                try:
                    await asyncio.wait_for(
                        self._client.ws_cond.wait(), timeout=poll_interval
                    )
                except asyncio.TimeoutError:
                    pass

            tasks_raw = await self._client.list_tasks(agent_id, limit=100)
            for t_raw in tasks_raw:
                tid = t_raw.get("a_task_id", "")
                if not tid or tid in existing_ids or not t_raw.get("a_completed"):
                    continue
                # Attribute the task by its stored cmdline. Without this,
                # concurrent commands to the same agent would swallow each
                # other's results (the snapshot diff alone cannot tell
                # which new task belongs to which caller).
                if t_raw.get("a_cmdline", "") == cmdline:
                    task = Task.model_validate(t_raw)
                    log.info("task.completed", agent_id=agent_id, task_id=tid,
                             is_error=task.is_error, cmdline=cmdline)
                    return task
                unrelated.append(t_raw.get("a_cmdline") or tid)

        log.error("task.timeout", agent_id=agent_id, cmdline=cmdline,
                  timeout=poll_timeout, unrelated=unrelated[:3])
        hint = ""
        if unrelated:
            hint = (f" Other tasks completed instead: {unrelated[:3]!r} — "
                    f"check list_task_history for this command's result.")
        raise TaskTimeoutError(
            f"Task '{cmdline}' on agent '{agent_id}' did not complete "
            f"within {poll_timeout}s.{hint}"
        )
