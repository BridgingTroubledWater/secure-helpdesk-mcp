from dataclasses import dataclass
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import Context

from helpdesk_mcp.backend_client import BackendClient
from helpdesk_mcp.security.auth import Identity, authorize, identity_from_token


@dataclass(frozen=True)
class AppState:
    backend: BackendClient
    identity: Identity | None


AppContext = Context[AppState, Any]


def current_identity(ctx: AppContext) -> Identity | None:
    identity = ctx.request_context.lifespan_context.identity  # the fixed dev identity on stdio
    if identity is None and (token := get_access_token()) is not None:
        identity = identity_from_token(token)
    return identity


def authorized(ctx: AppContext, tool: str) -> tuple[BackendClient, Identity]:
    """Return the backend client and caller, after checking the caller may use `tool`."""
    backend = ctx.request_context.lifespan_context.backend
    return backend, authorize(current_identity(ctx), tool)
