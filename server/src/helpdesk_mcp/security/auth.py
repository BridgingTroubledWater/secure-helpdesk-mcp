from dataclasses import dataclass

import structlog
from mcp.server.auth.provider import AccessToken
from mcp.server.mcpserver.exceptions import ToolError

from helpdesk_mcp.security.scopes import ROLE_SCOPES, TOOL_SCOPES

log = structlog.get_logger()


class Denied(ToolError):
    """The caller isn't allowed to do this (as opposed to the call failing)."""


@dataclass(frozen=True)
class Identity:
    username: str
    role: str
    scopes: frozenset[str]


def parse_dev_identity(value: str) -> Identity:
    username, sep, role = value.partition(":")
    if not sep or not username or role not in ROLE_SCOPES:
        raise ValueError(
            f"dev identity must look like 'username:role' with role in {sorted(ROLE_SCOPES)}"
        )
    return Identity(username=username, role=role, scopes=ROLE_SCOPES[role])


def identity_from_token(token: AccessToken) -> Identity | None:
    """The caller behind a verified token, or None if it carries no helpdesk role."""
    claims = token.claims or {}
    roles = claims.get("realm_access", {}).get("roles", [])
    role = next((r for r in ("admin", "agent", "employee") if r in roles), None)
    username = claims.get("preferred_username")
    if role is None or not username:
        return None
    # Never grant more than the role allows, even if the IdP is misconfigured.
    scopes = frozenset(token.scopes) & ROLE_SCOPES[role]
    return Identity(username=username, role=role, scopes=scopes)


def authorize(identity: Identity | None, tool: str) -> Identity:
    """Check the caller may use `tool`. Raises a ToolError without details otherwise."""
    if identity is None:
        raise Denied("not authenticated")
    required = TOOL_SCOPES[tool]
    if required not in identity.scopes:
        log.info("scope_denied", user=identity.username, tool=tool, required=required)
        raise Denied(f"permission denied: {tool} requires scope {required}")
    return identity
