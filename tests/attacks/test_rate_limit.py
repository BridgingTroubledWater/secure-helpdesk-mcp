"""T5: one user can't flood the helpdesk through the MCP server."""

import pytest
from fastapi.testclient import TestClient
from helpdesk_mcp.security.auth import Denied
from helpdesk_mcp.security.ratelimit import LIMITS, RateLimiter

from tests.conftest import answering, error_text, mcp_as


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_burst_beyond_the_limit_is_rejected() -> None:
    limiter = RateLimiter(clock=FakeClock())
    for _ in range(LIMITS["read"]):
        limiter.check("sam.sullivan", "search_tickets")
    with pytest.raises(Denied, match="rate limit"):
        limiter.check("sam.sullivan", "search_tickets")


def test_limits_are_per_user() -> None:
    limiter = RateLimiter(clock=FakeClock())
    for _ in range(LIMITS["write"]):
        limiter.check("sam.sullivan", "create_ticket")
    limiter.check("melinda.morgan", "create_ticket")


def test_tokens_refill_over_time() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock)
    for _ in range(LIMITS["destructive"]):
        limiter.check("lisa.lawson", "delete_ticket")
    clock.now += 60 / LIMITS["destructive"]
    limiter.check("lisa.lawson", "delete_ticket")
    with pytest.raises(Denied):
        limiter.check("lisa.lawson", "delete_ticket")


def test_destructive_tools_have_the_strictest_limit() -> None:
    limiter = RateLimiter(clock=FakeClock())
    for _ in range(LIMITS["destructive"]):
        limiter.check("lisa.lawson", "close_ticket")
    with pytest.raises(Denied):
        limiter.check("lisa.lawson", "delete_ticket")
    limiter.check("lisa.lawson", "search_tickets")
    assert LIMITS["destructive"] < LIMITS["write"] < LIMITS["read"]


async def test_mcp_client_gets_a_clean_error_when_limited(api: TestClient) -> None:
    async with mcp_as(api, "agent", answering("accept")) as client:
        for _ in range(LIMITS["destructive"]):
            await client.call_tool("close_ticket", {"ticket_id": 999999})
        result = await client.call_tool("close_ticket", {"ticket_id": 999999})
    assert error_text(result) == "rate limit exceeded, try again shortly"
