"""Per-user token buckets, kept in memory.

Fine for a single instance. Several instances behind a load balancer would each
count separately, so a shared store (e.g. Redis) would be needed there.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

from helpdesk_mcp.security.auth import Denied
from helpdesk_mcp.security.scopes import TOOL_SCOPES

DESTRUCTIVE_TOOLS = frozenset({"close_ticket", "delete_ticket"})

# Calls per minute; that is also the burst size.
LIMITS = {"read": 60, "write": 20, "destructive": 5}


def tool_class(tool: str) -> str:
    if tool in DESTRUCTIVE_TOOLS:
        return "destructive"
    return "read" if TOOL_SCOPES[tool].endswith(":read") else "write"


@dataclass
class _Bucket:
    tokens: float
    updated: float


class RateLimiter:
    def __init__(
        self, limits: dict[str, int] = LIMITS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._limits = limits
        self._clock = clock
        self._buckets: dict[tuple[str, str], _Bucket] = {}

    def check(self, user: str, tool: str) -> None:
        """Take one token from the user's bucket for this kind of tool, or raise Denied."""
        kind = tool_class(tool)
        per_minute = self._limits[kind]
        now = self._clock()
        bucket = self._buckets.setdefault((user, kind), _Bucket(per_minute, now))
        bucket.tokens = min(per_minute, bucket.tokens + (now - bucket.updated) * per_minute / 60)
        bucket.updated = now
        if bucket.tokens < 1:
            raise Denied("rate limit exceeded, try again shortly")
        bucket.tokens -= 1
