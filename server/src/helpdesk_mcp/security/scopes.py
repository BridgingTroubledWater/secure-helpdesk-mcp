"""Single source of truth for which scope each tool needs and which roles grant it."""

from typing import Final

TOOL_SCOPES: Final[dict[str, str]] = {
    "search_tickets": "tickets:read",
    "get_ticket": "tickets:read",
    "create_ticket": "tickets:write",
    "add_comment": "tickets:write",
    "update_ticket_status": "tickets:manage",
    "close_ticket": "tickets:manage",
    "delete_ticket": "admin:tickets",
    "get_user": "users:read",
    "search_kb": "kb:read",
}

_EMPLOYEE = frozenset({"tickets:read", "tickets:write", "kb:read"})
_AGENT = _EMPLOYEE | {"tickets:manage", "users:read"}
_ADMIN = _AGENT | {"admin:tickets"}

ROLE_SCOPES: Final[dict[str, frozenset[str]]] = {
    "employee": _EMPLOYEE,
    "agent": _AGENT,
    "admin": _ADMIN,
}
