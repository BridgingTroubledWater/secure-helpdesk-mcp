from dataclasses import dataclass
from typing import Any

from mcp.server.mcpserver import Context

from helpdesk_mcp.backend_client import BackendClient
from helpdesk_mcp.security.auth import Identity, authorize


@dataclass(frozen=True)
class AppState:
    backend: BackendClient
    identity: Identity | None


AppContext = Context[AppState, Any]


def authorized(ctx: AppContext, tool: str) -> tuple[BackendClient, Identity]:
    """Return the backend client and caller, after checking the caller may use `tool`."""
    state = ctx.request_context.lifespan_context
    return state.backend, authorize(state.identity, tool)
