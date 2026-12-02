"""T2: scope and privilege escalation through the MCP tools."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from helpdesk_mcp.security.scopes import ROLE_SCOPES, TOOL_SCOPES

from tests.conftest import error_text, mcp_as

# Minimal valid arguments per tool, so the call reaches the scope check.
ARGS: dict[str, dict[str, Any]] = {
    "search_tickets": {},
    "get_ticket": {"ticket_id": 1},
    "create_ticket": {"title": "Test", "description": "x", "category": "other"},
    "add_comment": {"ticket_id": 1, "body": "x"},
    "update_ticket_status": {"ticket_id": 1, "status": "closed"},
    "close_ticket": {"ticket_id": 1},
    "delete_ticket": {"ticket_id": 1},
    "get_user": {"user_id": 1},
    "search_kb": {},
}


async def test_every_registered_tool_has_a_scope(api: TestClient) -> None:
    async with mcp_as(api, "admin") as client:
        names = {t.name for t in (await client.list_tools()).tools}
    assert names == set(TOOL_SCOPES)
    assert names == set(ARGS)


def test_every_scope_is_granted_by_some_role() -> None:
    granted = set().union(*ROLE_SCOPES.values())
    assert set(TOOL_SCOPES.values()) <= granted


@pytest.mark.parametrize("tool", sorted(TOOL_SCOPES))
async def test_unauthenticated_caller_is_denied(api: TestClient, tool: str) -> None:
    async with mcp_as(api, None) as client:
        result = await client.call_tool(tool, ARGS[tool])
    assert result.is_error
    assert error_text(result) == "not authenticated"


@pytest.mark.parametrize(
    ("role", "tool"),
    [
        ("employee", "update_ticket_status"),
        ("employee", "close_ticket"),
        ("employee", "delete_ticket"),
        ("employee", "get_user"),
        ("agent", "delete_ticket"),
    ],
)
async def test_role_cannot_use_tool(api: TestClient, role: str, tool: str) -> None:
    async with mcp_as(api, role) as client:
        result = await client.call_tool(tool, ARGS[tool])
    assert result.is_error
    text = error_text(result)
    assert text == f"permission denied: {tool} requires scope {TOOL_SCOPES[tool]}"


async def test_employee_cannot_post_internal_note(api: TestClient) -> None:
    async with mcp_as(api, "employee") as client:
        mine = await client.call_tool("search_tickets", {"limit": 1})
        assert mine.structured_content is not None
        ticket_id = mine.structured_content["tickets"][0]["id"]
        result = await client.call_tool(
            "add_comment", {"ticket_id": ticket_id, "body": "x", "internal": True}
        )
    assert result.is_error
