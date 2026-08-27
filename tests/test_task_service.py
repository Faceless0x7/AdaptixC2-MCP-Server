"""Tests for TaskService polling: attribution by cmdline and timeout."""
import asyncio

import pytest

from services.task_service import TaskService, TaskTimeoutError


class FakeClient:
    """Scripted stand-in for AdaptixClient — no network."""

    def __init__(self, calls):
        self._calls = list(calls)      # list of task-list responses, in order
        self.ws_cond = asyncio.Condition()

    async def list_tasks(self, agent_id, limit=100, offset=0):
        if self._calls:
            self._calls_last = self._calls.pop(0)
            return self._calls_last
        return self._calls_last or []

    async def agent_command_execute(self, **kw):
        pass

    async def agent_command_raw(self, **kw):
        pass


def _task(tid, cmdline, completed=True):
    return {
        "a_task_id": tid,
        "a_cmdline": cmdline,
        "a_completed": completed,
        "a_msg_type": 7,
        "a_message": "ok",
        "a_text": f"output of {cmdline}",
    }


def run(coro):
    return asyncio.run(coro)


def test_returns_only_the_command_issued(monkeypatch):
    # regression: concurrent commands used to swallow each other's results
    snapshot = [_task("t0", "older")]
    after_execute = [_task("t1", "pwd"), _task("t0", "older")]  # pwd, NOT ours
    final = [_task("t2", "getuid"), _task("t1", "pwd"), _task("t0", "older")]

    client = FakeClient([snapshot, after_execute, final])
    svc = TaskService(client)

    monkeypatch.setattr("config.Config.TASK_POLL_INTERVAL", 0.01)
    task = run(svc.run_command_and_wait("agent1", "getuid", {}))
    assert task.task_id == "t2"
    assert "getuid" in task.output


def test_timeout_when_command_never_completes(monkeypatch):
    client = FakeClient([[_task("t0", "older")]])  # only the snapshot; nothing new
    svc = TaskService(client)
    monkeypatch.setattr("config.Config.TASK_POLL_INTERVAL", 0.01)
    monkeypatch.setattr("config.Config.TASK_POLL_TIMEOUT", 0.05)
    with pytest.raises(TaskTimeoutError, match="getuid"):
        run(svc.run_command_and_wait("agent1", "getuid", {}))


def test_incomplete_new_task_is_ignored(monkeypatch):
    snapshot = [_task("t0", "older")]
    running = [_task("t1", "getuid", completed=False)]
    done = [_task("t1", "getuid", completed=True)]

    client = FakeClient([snapshot, running, done])
    svc = TaskService(client)
    monkeypatch.setattr("config.Config.TASK_POLL_INTERVAL", 0.01)
    task = run(svc.run_command_and_wait("agent1", "getuid", {}))
    assert task.completed is True
