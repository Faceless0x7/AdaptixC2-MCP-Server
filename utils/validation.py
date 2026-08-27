"""
AdaptixC2 MCP — Validation Utilities
Input validation helpers for MCP tools.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from client.adaptix_client import AdaptixClient


class ValidationError(ValueError):
    """Raised when MCP tool input fails validation."""


def validate_agent_id(agent_id: str) -> str:
    """Ensure agent_id is a non-empty string."""
    if not isinstance(agent_id, str) or not agent_id.strip():
        raise ValidationError("agent_id must be a non-empty string")
    return agent_id.strip()


def validate_port(port: int, name: str = "port") -> int:
    """Ensure port is in valid range 1-65535."""
    if not isinstance(port, int) or not (1 <= port <= 65535):
        raise ValidationError(f"{name} must be an integer between 1 and 65535, got: {port!r}")
    return port


def validate_nonempty(value: str, name: str) -> str:
    """Ensure a string field is non-empty."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value.strip()


# Short-lived cache for agent id resolution. Every tool call used to hit
# GET /agent/list; a 10s TTL collapses bursts of tool calls into one list
# request while staying fresh enough for newly connected agents.
_AGENT_CACHE_TTL = 10.0
_agent_cache: dict[str, tuple[float, str]] = {}


def _cache_get(agent_id: str) -> str | None:
    hit = _agent_cache.get(agent_id)
    if hit and (time.monotonic() - hit[0]) < _AGENT_CACHE_TTL:
        return hit[1]
    return None


def _cache_put(agent_id: str, canonical: str) -> None:
    _agent_cache[agent_id] = (time.monotonic(), canonical)


async def resolve_agent_id(client: "AdaptixClient", agent_id: str) -> str:
    """Validate agent and return the canonical a_id (internal ID).

    Accepts both a_id (internal) and a_crc (GUI-visible 8-char hex).
    Raises ValidationError if the agent is not found.

    Results are cached briefly to avoid an /agent/list request per tool call.
    """
    agent_id = validate_agent_id(agent_id)
    cached = _cache_get(agent_id)
    if cached:
        return cached
    agents = await client.list_agents_raw()
    for a in agents:
        aid  = a.get("a_id", "")
        acrc = a.get("a_crc", "")
        if agent_id in (aid, acrc):
            _cache_put(agent_id, aid)
            return aid  # always return canonical a_id
    ids = [a.get("a_id", "") for a in agents]
    raise ValidationError(
        f"Agent '{agent_id}' not found. Available agents: {ids}"
    )


async def validate_agent_exists(client: "AdaptixClient", agent_id: str) -> str:
    """Backwards-compatible alias of resolve_agent_id — returns canonical id."""
    return await resolve_agent_id(client, agent_id)
