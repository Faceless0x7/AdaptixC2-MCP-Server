"""Shared test fixtures — put the project root on sys.path."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _clear_agent_cache():
    """Isolate the agent-resolution TTL cache between tests."""
    import utils.validation as v
    v._agent_cache.clear()
    yield
    v._agent_cache.clear()
