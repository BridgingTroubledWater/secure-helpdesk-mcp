from dataclasses import dataclass

import structlog
from mcp.server.mcpserver.exceptions import ToolError

from helpdesk_mcp.security.scopes import ROLE_SCOPES, TOOL_SCOPES

log = structlog.get_logger()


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


def authorize(identity: Identity | None, tool: str) -> Identity:
    """Check the caller may use `tool`. Raises a ToolError without details otherwise."""
    if identity is None:
        raise ToolError("not authenticated")
    required = TOOL_SCOPES[tool]
    if required not in identity.scopes:
        log.info("scope_denied", user=identity.username, tool=tool, required=required)
        raise ToolError(f"permission denied: {tool} requires scope {required}")
    return identity
