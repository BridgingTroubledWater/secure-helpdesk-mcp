"""End to end against `docker compose up`: real Keycloak tokens, real HTTP."""

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tests.conftest import error_text

KEYCLOAK = "http://localhost:8080/realms/helpdesk"
MCP_URL = "http://localhost:8000/mcp"


def stack_is_up() -> bool:
    try:
        return httpx.get(f"{KEYCLOAK}/.well-known/openid-configuration", timeout=2).is_success
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not stack_is_up(), reason="compose stack is not running"),
]


def login(username: str) -> str:
    response = httpx.post(
        f"{KEYCLOAK}/protocol/openid-connect/token",
        data={
            "grant_type": "password",
            "client_id": "helpdesk-dev-cli",
            "username": username,
            "password": "demo-password",
        },
    )
    response.raise_for_status()
    token: str = response.json()["access_token"]
    return token


def connect(username: str) -> Client:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {login(username)}"})
    return Client(streamable_http_client(MCP_URL, http_client=http))


async def test_request_without_token_is_turned_away() -> None:
    response = httpx.post(MCP_URL, json={})
    assert response.status_code == 401
    metadata = httpx.get("http://localhost:8000/.well-known/oauth-protected-resource/mcp").json()
    assert metadata["authorization_servers"] == [KEYCLOAK]


async def test_employee_can_search_own_tickets_but_not_delete() -> None:
    async with connect("sam.sullivan") as client:
        search = await client.call_tool("search_tickets", {})
        delete = await client.call_tool("delete_ticket", {"ticket_id": 1})
    assert not search.is_error
    assert error_text(delete) == "permission denied: delete_ticket requires scope admin:tickets"


async def test_agent_can_look_up_users() -> None:
    async with connect("melinda.morgan") as client:
        result = await client.call_tool("get_user", {"user_id": 1})
    assert not result.is_error
