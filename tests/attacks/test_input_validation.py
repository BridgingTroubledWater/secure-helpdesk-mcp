"""T6: malformed and oversized tool input is rejected before it reaches the backend."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import error_text, mcp_as

BAD_INPUTS: list[tuple[str, dict[str, Any]]] = [
    ("create_ticket", {"title": "x" * 201, "description": "d", "category": "other"}),
    ("create_ticket", {"title": "Hi", "description": "d", "category": "other"}),
    ("create_ticket", {"title": "Valid", "description": "d" * 5001, "category": "other"}),
    ("create_ticket", {"title": "Valid", "description": "d", "category": "plumbing"}),
    (
        "create_ticket",
        {"title": "Valid", "description": "d", "category": "other", "priority": "p0"},
    ),
    ("create_ticket", {"title": "Valid\x00", "description": "d", "category": "other"}),
    ("create_ticket", {"title": "Valid", "description": "a\x1b[31mred", "category": "other"}),
    ("create_ticket", {"title": "   ", "description": "d", "category": "other"}),
    (
        "create_ticket",
        {"title": "Valid", "description": "d", "category": "other", "reporter_id": 2},
    ),
    ("get_ticket", {"ticket_id": -1}),
    ("get_ticket", {"ticket_id": 0}),
    ("get_ticket", {"ticket_id": "1 OR 1=1"}),
    ("search_tickets", {"limit": 10_000}),
    ("search_tickets", {"status": "deleted"}),
    ("search_tickets", {"query": "q" * 201}),
    ("update_ticket_status", {"ticket_id": 1, "status": "closed", "role": "admin"}),
]


@pytest.mark.parametrize(("tool", "args"), BAD_INPUTS)
async def test_bad_input_rejected(api: TestClient, tool: str, args: dict[str, Any]) -> None:
    async with mcp_as(api, "admin") as client:
        result = await client.call_tool(tool, args)
    assert result.is_error


async def test_extra_fields_named_in_error(api: TestClient) -> None:
    async with mcp_as(api, "admin") as client:
        result = await client.call_tool("get_ticket", {"ticket_id": 1, "as_user": "lisa.lawson"})
    assert result.is_error
    assert error_text(result) == "unexpected arguments: as_user"  # type: ignore[union-attr]


async def test_zero_width_characters_are_stripped(api: TestClient) -> None:
    async with mcp_as(api, "employee") as client:
        result = await client.call_tool(
            "create_ticket",
            {"title": "Pass​word reset", "description": "Hi⁠ there", "category": "access"},
        )
        assert result.structured_content is not None
        ticket = await client.call_tool(
            "get_ticket", {"ticket_id": result.structured_content["id"]}
        )
    assert ticket.structured_content is not None
    assert ticket.structured_content["title"] == "Password reset"
    assert ticket.structured_content["description"] == "Hi there"
