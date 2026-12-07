"""T5: closing or deleting a ticket needs an explicit yes from the user, not the model."""

from typing import Literal

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from helpdesk_api.models import Ticket
from mcp.shared.exceptions import MCPError
from mcp.types import ElicitResult, InputRequiredResult

from tests.conftest import (
    answering,
    db_session,
    error_text,
    make_token,
    mcp_app,
    mcp_as,
    mcp_over_http,
)

ACCEPT = ElicitResult(action="accept", content={"confirm": True})


def still_there(api: TestClient, ticket_id: int) -> bool:
    with db_session(api) as s:
        return s.get(Ticket, ticket_id) is not None


async def test_confirmed_delete_goes_ahead(api: TestClient) -> None:
    asked: list[str] = []
    async with mcp_as(api, "admin", answering("accept", asked=asked)) as client:
        result = await client.call_tool("delete_ticket", {"ticket_id": 3})
    assert not result.is_error
    assert asked == ["Permanently delete ticket 3? This can't be undone."]
    assert not still_there(api, 3)


@pytest.mark.parametrize(
    ("action", "confirm"),
    [("decline", True), ("cancel", True), ("accept", False)],
    ids=["declined", "cancelled", "accepted-but-unticked"],
)
async def test_anything_but_a_clear_yes_stops_the_delete(
    api: TestClient, action: Literal["accept", "decline", "cancel"], confirm: bool
) -> None:
    async with mcp_as(api, "admin", answering(action, confirm)) as client:
        result = await client.call_tool("delete_ticket", {"ticket_id": 3})
    assert error_text(result) == "not confirmed by the user"
    assert still_there(api, 3)


async def test_close_also_needs_confirmation(api: TestClient) -> None:
    async with mcp_as(api, "agent", answering("decline")) as client:
        result = await client.call_tool("close_ticket", {"ticket_id": 3})
    assert error_text(result) == "not confirmed by the user"
    with db_session(api) as s:
        assert s.get_one(Ticket, 3).status != "closed"


async def test_client_without_elicitation_cannot_delete(api: TestClient) -> None:
    async with mcp_as(api, "admin") as client:
        with pytest.raises(MCPError):
            await client.call_tool("delete_ticket", {"ticket_id": 3})
    assert still_there(api, 3)


async def test_caller_without_the_scope_is_never_asked(api: TestClient) -> None:
    asked: list[str] = []
    async with mcp_as(api, "agent", answering("accept", asked=asked)) as client:
        result = await client.call_tool("delete_ticket", {"ticket_id": 3})
    assert error_text(result).startswith("permission denied")
    assert asked == []


async def test_a_yes_for_one_ticket_cannot_delete_another(api: TestClient) -> None:
    # The retry is driven by hand here, so the callback only declares elicitation support.
    async with mcp_as(api, "admin", answering("decline")) as client:
        first = await client.session.call_tool(
            "delete_ticket", {"ticket_id": 3}, allow_input_required=True
        )
        assert isinstance(first, InputRequiredResult)
        assert first.input_requests
        responses = dict.fromkeys(first.input_requests, ACCEPT)
        with pytest.raises(MCPError):
            await client.session.call_tool(
                "delete_ticket",
                {"ticket_id": 4},
                input_responses=responses,  # type: ignore[arg-type]
                request_state=first.request_state,
            )
        # The same yes with the original arguments does go through.
        retry = await client.session.call_tool(
            "delete_ticket",
            {"ticket_id": 3},
            input_responses=responses,  # type: ignore[arg-type]
            request_state=first.request_state,
        )
    assert not retry.is_error
    assert not still_there(api, 3)
    assert still_there(api, 4)


async def test_a_yes_cannot_be_reused_by_another_user(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    lisa = make_token(signing_key, "admin")
    other_admin = make_token(signing_key, "admin", sub="id-someone-else")
    async with mcp_app(api, signing_key) as http:
        async with mcp_over_http(http, lisa, answering("decline")) as client:
            first = await client.session.call_tool(
                "delete_ticket", {"ticket_id": 3}, allow_input_required=True
            )
        assert isinstance(first, InputRequiredResult)
        assert first.input_requests
        responses = dict.fromkeys(first.input_requests, ACCEPT)
        async with mcp_over_http(http, other_admin, answering("decline")) as client:
            with pytest.raises(MCPError):
                await client.session.call_tool(
                    "delete_ticket",
                    {"ticket_id": 3},
                    input_responses=responses,  # type: ignore[arg-type]
                    request_state=first.request_state,
                )
    assert still_there(api, 3)
