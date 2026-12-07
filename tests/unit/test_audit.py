"""T9: the audit log records every call without leaking tokens, ticket text or contact details."""

from typing import Any

from fastapi.testclient import TestClient
from helpdesk_api.models import Ticket
from structlog.testing import capture_logs

from tests.conftest import fixture_id, mcp_as


async def audit_lines(api: TestClient, role: str, tool: str, args: dict[str, Any]) -> list[Any]:
    with capture_logs() as logs:
        async with mcp_as(api, role) as client:
            await client.call_tool(tool, args)
    return [line for line in logs if line["event"] == "tool_call"]


async def test_successful_call_is_logged_once(api: TestClient) -> None:
    (line,) = await audit_lines(api, "agent", "search_tickets", {"status": "open"})
    assert line["user"] == "melinda.morgan"
    assert line["role"] == "agent"
    assert line["tool"] == "search_tickets"
    assert line["args"] == {"status": "open"}
    assert line["outcome"] == "ok"
    assert line["latency_ms"] >= 0
    assert line["request_id"]


async def test_denied_call_is_logged_as_denied(api: TestClient) -> None:
    (line,) = await audit_lines(api, "employee", "delete_ticket", {"ticket_id": 1})
    assert line["outcome"] == "denied"


async def test_failed_call_is_logged_as_error(api: TestClient) -> None:
    (line,) = await audit_lines(api, "agent", "get_ticket", {"ticket_id": 999999})
    assert line["outcome"] == "error"


async def test_ticket_text_and_contact_details_stay_out_of_the_log(api: TestClient) -> None:
    private = "laptop stolen, call me on 07700 900123"
    (create,) = await audit_lines(
        api,
        "employee",
        "create_ticket",
        {"title": private, "description": private, "category": "other"},
    )
    (search,) = await audit_lines(api, "employee", "search_tickets", {"query": "a@b.example"})
    assert create["args"]["description"] == f"<{len(private)} chars>"
    assert "07700 900123" not in str(create)
    assert len(create["args"]["title"]) <= 50
    assert search["args"]["query"] == "[email redacted]"


async def test_injection_flags_are_logged(api: TestClient) -> None:
    ticket_id = fixture_id(api, Ticket, "injection_ignore_previous")
    (line,) = await audit_lines(api, "admin", "get_ticket", {"ticket_id": ticket_id})
    assert any(flag.endswith(":ignore_instructions") for flag in line["security_flags"])
