import json
import re
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any, Literal

import httpx
import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from helpdesk_api.config import Settings
from helpdesk_api.main import create_app
from helpdesk_api.models import KBArticle, Ticket, TicketComment, User
from helpdesk_mcp.app import create_server, transport_security
from helpdesk_mcp.config import Settings as McpSettings
from helpdesk_mcp.security.scopes import ROLE_SCOPES
from helpdesk_mcp.security.tokens import JwtVerifier
from jwt.algorithms import RSAAlgorithm
from mcp import Client
from mcp.client.session import ElicitationFnT
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, ElicitRequestParams, ElicitResult, TextContent
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

SERVICE_TOKEN = "test-service-token"  # noqa: S105 - test value
ISSUER = "http://idp.test/realms/helpdesk"
JWKS_URL = f"{ISSUER}/protocol/openid-connect/certs"
RESOURCE = "http://mcp.test/mcp"
KID = "test-key"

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


def user_id(client: TestClient, username: str) -> int:
    with db_session(client) as s:
        record_id = s.scalar(select(User.id).where(User.username == username))
    assert record_id is not None
    return record_id


@asynccontextmanager
async def mcp_as(
    api: TestClient, role: str | None, elicitation_callback: ElicitationFnT | None = None
) -> AsyncIterator[Client]:
    """An in-process MCP client whose server talks to the in-process backend."""
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://backend") as http:
        dev_identity = ":".join(USERS[role]) if role else None
        settings = McpSettings(service_token=SecretStr(SERVICE_TOKEN), dev_identity=dev_identity)
        server = create_server(settings, http_client=http)
        async with Client(server, elicitation_callback=elicitation_callback) as client:
            yield client


def answering(
    action: Literal["accept", "decline", "cancel"],
    confirm: bool = True,
    asked: list[str] | None = None,
) -> ElicitationFnT:
    """An elicitation callback that gives the same answer to every question."""

    async def callback(context: Any, params: ElicitRequestParams) -> ElicitResult:
        if asked is not None:
            asked.append(params.message)
        content = {"confirm": confirm} if action == "accept" else None
        return ElicitResult(action=action, content=content)

    return callback


async def call_as(
    api: TestClient,
    role: str,
    tool: str,
    args: dict[str, Any],
    elicitation_callback: ElicitationFnT | None = None,
) -> Any:
    """Call a tool as `role` and return its structured result, failing on a tool error."""
    async with mcp_as(api, role, elicitation_callback) as client:
        result = await client.call_tool(tool, args)
    assert not result.is_error, result.content
    return result.structured_content


def error_text(result: CallToolResult) -> str:
    """The message of a failed tool call, without the SDK's "Error executing tool X: " prefix."""
    assert result.is_error
    content = result.content[0]
    assert isinstance(content, TextContent)
    if content.text.startswith("Error executing tool"):
        return content.text.split(": ", 1)[1]
    return content.text


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks(key: rsa.RSAPrivateKey, kid: str = KID) -> dict[str, Any]:
    jwk = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    return {"keys": [jwk | {"kid": kid, "alg": "RS256", "use": "sig"}]}


def make_token(key: rsa.RSAPrivateKey, role: str = "employee", **overrides: Any) -> str:
    """A signed access token as Keycloak would issue it. Pass a claim as None to drop it."""
    now = int(time.time())
    username = USERS[role][0]
    claims = {
        "iss": ISSUER,
        "aud": RESOURCE,
        "sub": f"id-{username}",
        "azp": "helpdesk-client",
        "iat": now,
        "exp": now + 300,
        "preferred_username": username,
        "realm_access": {"roles": [role]},
        "scope": " ".join(sorted(ROLE_SCOPES[role])),
    } | overrides
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": KID})


def make_verifier(key: rsa.RSAPrivateKey) -> JwtVerifier:
    idp = httpx.MockTransport(lambda _: httpx.Response(200, json=jwks(key)))
    return JwtVerifier(httpx.AsyncClient(transport=idp), JWKS_URL, ISSUER, RESOURCE)


@asynccontextmanager
async def mcp_app(api: TestClient, key: rsa.RSAPrivateKey) -> AsyncIterator[httpx2.AsyncClient]:
    """HTTP client for the server's Streamable HTTP app, backed by the in-process API."""
    settings = McpSettings(
        service_token=SecretStr(SERVICE_TOKEN),
        transport="streamable-http",
        resource_url=RESOURCE,
        issuer_url=ISSUER,
        jwks_url=JWKS_URL,
    )
    backend = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=backend, base_url="http://backend") as http:
        server = create_server(settings, http_client=http, token_verifier=make_verifier(key))
        app = server.streamable_http_app(
            stateless_http=True, json_response=True, transport_security=transport_security(settings)
        )
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app), base_url="http://mcp.test"
            ) as client,
        ):
            yield client


@asynccontextmanager
async def mcp_over_http(
    http: httpx2.AsyncClient, token: str, elicitation_callback: ElicitationFnT | None = None
) -> AsyncIterator[Client]:
    http.headers["Authorization"] = f"Bearer {token}"
    transport = streamable_http_client(RESOURCE, http_client=http)
    async with Client(transport, elicitation_callback=elicitation_callback) as client:
        yield client


WRAPPED = re.compile(r'<untrusted_content source="[^"]+">\n(.*)\n</untrusted_content>', re.DOTALL)


def unwrap(text: str) -> str:
    """The user text inside an untrusted_content wrapper."""
    match = WRAPPED.fullmatch(text)
    assert match, f"not wrapped: {text!r}"
    return match.group(1)
