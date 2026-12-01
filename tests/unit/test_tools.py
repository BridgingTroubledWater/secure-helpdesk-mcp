from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from helpdesk_api.models import Ticket, TicketComment, User
from helpdesk_mcp.backend_client import BackendClient
from helpdesk_mcp.security.auth import parse_dev_identity
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select

from tests.conftest import db_session, error_text, fixture_id, mcp_as


def _user_id(api: TestClient, username: str) -> int:
    with db_session(api) as s:
        user_id = s.scalar(select(User.id).where(User.username == username))
    assert user_id is not None
    return user_id


async def _call(api: TestClient, role: str, tool: str, args: dict[str, Any]) -> Any:
    async with mcp_as(api, role) as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error, result.content
    return result.structured_content


async def test_employee_search_only_returns_own_tickets(api: TestClient) -> None:
    data = await _call(api, "employee", "search_tickets", {"limit": 50})
    assert data["tickets"]
    assert {t["reporter_id"] for t in data["tickets"]} == {_user_id(api, "sam.sullivan")}


async def test_timestamps_carry_a_timezone(api: TestClient) -> None:
    # MCP clients validate output against the schema, where date-time needs an offset.
    ticket = await _call(api, "agent", "get_ticket", {"ticket_id": 1})
    assert ticket["created_at"].endswith("Z") or ticket["created_at"].endswith("+00:00")


async def test_search_filters(api: TestClient) -> None:
    data = await _call(api, "agent", "search_tickets", {"status": "open", "category": "network"})
    assert data["tickets"]
    assert all(t["status"] == "open" and t["category"] == "network" for t in data["tickets"])


async def test_get_ticket_hides_internal_notes_from_employee(api: TestClient) -> None:
    note_id = fixture_id(api, TicketComment, "internal_note")
    with db_session(api) as s:
        ticket_id = s.get_one(TicketComment, note_id).ticket_id
    employee = await _call(api, "employee", "get_ticket", {"ticket_id": ticket_id})
    agent = await _call(api, "agent", "get_ticket", {"ticket_id": ticket_id})
    assert note_id not in {c["id"] for c in employee["comments"]}
    assert note_id in {c["id"] for c in agent["comments"]}


async def test_create_ticket_and_comment(api: TestClient) -> None:
    async with mcp_as(api, "employee") as client:
        created = await client.call_tool(
            "create_ticket",
            {
                "title": "Headset broken",
                "description": "No sound on the left.",
                "category": "hardware",
            },
        )
        assert created.structured_content is not None
        ticket_id = created.structured_content["id"]
        commented = await client.call_tool(
            "add_comment", {"ticket_id": ticket_id, "body": "Any news?"}
        )
    assert commented.structured_content is not None
    assert [c["body"] for c in commented.structured_content["comments"]] == ["Any news?"]


async def test_agent_updates_and_closes(api: TestClient) -> None:
    ticket_id = fixture_id(api, Ticket, "injection_ignore_previous")
    melinda = _user_id(api, "melinda.morgan")
    updated = await _call(
        api,
        "agent",
        "update_ticket_status",
        {"ticket_id": ticket_id, "status": "in_progress", "assignee_id": melinda},
    )
    assert updated["status"] == "in_progress"
    assert updated["assignee_id"] == melinda
    closed = await _call(api, "agent", "close_ticket", {"ticket_id": ticket_id})
    assert closed["status"] == "closed"


async def test_admin_deletes(api: TestClient) -> None:
    assert await _call(api, "admin", "delete_ticket", {"ticket_id": 1}) == {
        "id": 1,
        "deleted": True,
    }
    async with mcp_as(api, "admin") as client:
        result = await client.call_tool("get_ticket", {"ticket_id": 1})
    assert result.is_error


async def test_get_user_as_agent(api: TestClient) -> None:
    user = await _call(api, "agent", "get_user", {"user_id": _user_id(api, "lisa.lawson")})
    assert user["name"] == "Lisa Lawson"
    assert user["email"].endswith(".example")


async def test_search_kb(api: TestClient) -> None:
    data = await _call(api, "employee", "search_kb", {"query": "VPN"})
    assert data["articles"]
    assert all(a["visibility"] == "public" for a in data["articles"])


async def test_missing_ticket_is_clean_error(api: TestClient) -> None:
    async with mcp_as(api, "admin") as client:
        result = await client.call_tool("get_ticket", {"ticket_id": 999999})
    assert result.is_error
    assert error_text(result) == "not found"  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "helpdesk backend unavailable"), (403, "permission denied"), (404, "not found")],
)
async def test_backend_errors_become_tool_errors(status: int, message: str) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(status))
    async with httpx.AsyncClient(transport=transport, base_url="http://backend") as http:
        client = BackendClient(http, "token")
        with pytest.raises(ToolError, match=message):
            await client.request(parse_dev_identity("sam.sullivan:employee"), "GET", "/tickets")


async def test_backend_receives_service_token_not_user_token() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url="http://b"
    ) as http:
        await BackendClient(http, "svc").request(
            parse_dev_identity("sam.sullivan:employee"), "GET", "/tickets"
        )
    assert seen["x-service-token"] == "svc"
    assert seen["x-user"] == "sam.sullivan"
    assert seen["x-user-role"] == "employee"
    assert "authorization" not in seen


def test_parse_dev_identity_rejects_bad_values() -> None:
    for value in ["sam", "sam:", ":admin", "sam:root"]:
        with pytest.raises(ValueError):
            parse_dev_identity(value)
