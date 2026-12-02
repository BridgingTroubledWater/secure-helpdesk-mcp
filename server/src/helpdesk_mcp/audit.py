"""One JSON line per tool call, for whoever has to reconstruct what happened."""

from typing import Any

import structlog

from helpdesk_mcp.security.auth import Identity
from helpdesk_mcp.security.redaction import redact_text

log = structlog.get_logger("audit")

# Ticket and comment bodies are never logged, only their length.
LENGTH_ONLY = frozenset({"description", "body"})
MAX_ARG_CHARS = 50


def sanitise(args: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in args.items():
        if isinstance(value, str) and key in LENGTH_ONLY:
            clean[key] = f"<{len(value)} chars>"
        elif isinstance(value, str):
            clean[key] = redact_text(value, "employee")[:MAX_ARG_CHARS]
        else:
            clean[key] = value
    return clean


def security_flags(content: dict[str, Any] | None) -> list[str]:
    if not content:
        return []
    items = content.get("tickets") or content.get("articles") or [content]
    return [flag for item in items for flag in item.get("security_flags", [])]


def record(
    *,
    request_id: str,
    identity: Identity | None,
    tool: str,
    args: dict[str, Any],
    outcome: str,
    flags: list[str],
    latency_ms: float,
) -> None:
    log.info(
        "tool_call",
        request_id=request_id,
        user=identity.username if identity else None,
        role=identity.role if identity else None,
        tool=tool,
        args=sanitise(args),
        outcome=outcome,
        security_flags=flags,
        latency_ms=round(latency_ms, 1),
    )
