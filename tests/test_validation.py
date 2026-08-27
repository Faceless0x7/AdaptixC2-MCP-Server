"""Tests for input validation helpers and the agent-resolution cache."""
import asyncio

import pytest

from utils.validation import (
    ValidationError,
    validate_agent_id,
    validate_nonempty,
    validate_port,
    resolve_agent_id,
)


class FakeClient:
    def __init__(self, agents):
        self._agents = agents
        self.list_calls = 0

    async def list_agents_raw(self):
        self.list_calls += 1
        return self._agents


AGENTS = [
    {"a_id": "d4660a86", "a_crc": "be4c0149"},
    {"a_id": "2d60547f", "a_crc": "be4c0149"},
]


def test_validate_agent_id_rejects_empty():
    with pytest.raises(ValidationError):
        validate_agent_id("   ")
    assert validate_agent_id(" abc ") == "abc"


def test_validate_port_bounds():
    assert validate_port(443) == 443
    for bad in (0, -1, 65536):
        with pytest.raises(ValidationError):
            validate_port(bad)


def test_validate_nonempty():
    assert validate_nonempty("x", "field") == "x"
    with pytest.raises(ValidationError, match="field"):
        validate_nonempty("  ", "field")


def test_resolve_accepts_both_id_and_crc():
    run = asyncio.run
    assert run(resolve_agent_id(FakeClient(AGENTS), "d4660a86")) == "d4660a86"
    assert run(resolve_agent_id(FakeClient(AGENTS), "be4c0149")) == "d4660a86"


def test_resolve_unknown_raises_with_available_list():
    with pytest.raises(ValidationError, match="d4660a86"):
        asyncio.run(resolve_agent_id(FakeClient(AGENTS), "nope"))


def test_resolution_is_cached_within_ttl():
    async def main():
        client = FakeClient(AGENTS)
        await resolve_agent_id(client, "d4660a86")
        await resolve_agent_id(client, "d4660a86")
        await resolve_agent_id(client, "d4660a86")
        return client.list_calls

    assert asyncio.run(main()) == 1  # one /agent/list for the whole burst
