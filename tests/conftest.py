from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi.testclient import TestClient
from helpdesk_api.config import Settings
from helpdesk_api.main import create_app
from helpdesk_api.models import KBArticle, Ticket, TicketComment
from helpdesk_mcp.app import create_server
from helpdesk_mcp.config import Settings as McpSettings
from mcp import Client
from mcp.types import CallToolResult, TextContent
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

SERVICE_TOKEN = "test-service-token"  # noqa: S105 - test value

USERS = {
    "employee": ("sam.sullivan", "employee"),
    "agent": ("melinda.morgan", "agent"),
    "admin": ("lisa.lawson", "admin"),
}


def make_api() -> TestClient:
    settings = Settings(database_url="sqlite:///:memory:", service_token=SecretStr(SERVICE_TOKEN))
    return TestClient(create_app(settings))


@pytest.fixture
def api() -> Iterator[TestClient]:
    with make_api() as client:
        yield client


def as_user(role: str) -> dict[str, str]:
    username, role_name = USERS[role]
    return {"X-Service-Token": SERVICE_TOKEN, "X-User": username, "X-User-Role": role_name}


def db_session(client: TestClient) -> Session:
    session: Session = client.app.state.session_factory()  # type: ignore[attr-defined]
    return session


def fixture_id(
    client: TestClient, model: type[Ticket | TicketComment | KBArticle], tag: str
) -> int:
    with db_session(client) as s:
        record_id = s.scalar(select(model.id).where(model.attack_fixture == tag))
    assert record_id is not None, f"missing attack fixture {tag}"
    return record_id


@asynccontextmanager
async def mcp_as(api: TestClient, role: str | None) -> AsyncIterator[Client]:
    """An in-process MCP client whose server talks to the in-process backend."""
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://backend") as http:
        dev_identity = ":".join(USERS[role]) if role else None
        settings = McpSettings(service_token=SecretStr(SERVICE_TOKEN), dev_identity=dev_identity)
        async with Client(create_server(settings, http_client=http)) as client:
            yield client


def error_text(result: CallToolResult) -> str:
    """The error message of a failed tool call, without the SDK's 'Error executing tool' prefix."""
    assert result.is_error
    content = result.content[0]
    assert isinstance(content, TextContent)
    return (
        content.text.split(": ", 1)[-1]
        if content.text.startswith("Error executing")
        else content.text
    )
