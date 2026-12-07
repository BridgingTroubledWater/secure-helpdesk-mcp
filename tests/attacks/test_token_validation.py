"""T1: forged, expired or misdirected access tokens are rejected."""

import base64
import hashlib
import hmac
import json
import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from helpdesk_mcp.config import Settings as McpSettings
from helpdesk_mcp.security.scopes import ROLE_SCOPES
from pydantic import SecretStr, ValidationError

from tests.conftest import (
    ISSUER,
    KID,
    RESOURCE,
    error_text,
    make_token,
    make_verifier,
    mcp_app,
    mcp_over_http,
)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def claims_of(token: str) -> dict[str, object]:
    return jwt.decode(token, options={"verify_signature": False})


async def test_valid_token_is_accepted(signing_key: rsa.RSAPrivateKey) -> None:
    access = await make_verifier(signing_key).verify_token(make_token(signing_key, "agent"))
    assert access is not None
    assert access.subject == "id-melinda.morgan"
    assert "tickets:manage" in access.scopes


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 10},
        {"nbf": int(time.time()) + 600},
        {"aud": "http://other-service.test/mcp"},
        {"iss": "http://evil.test/realms/helpdesk"},
        {"exp": None},
        {"aud": None},
        {"sub": None},
    ],
    ids=["expired", "not-yet-valid", "wrong-aud", "wrong-iss", "no-exp", "no-aud", "no-sub"],
)
async def test_token_with_bad_claims_is_rejected(
    signing_key: rsa.RSAPrivateKey, overrides: dict[str, Any]
) -> None:
    token = make_token(signing_key, **overrides)
    assert await make_verifier(signing_key).verify_token(token) is None


async def test_token_signed_by_another_key_is_rejected(signing_key: rsa.RSAPrivateKey) -> None:
    attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = make_token(attacker_key)
    assert await make_verifier(signing_key).verify_token(token) is None


async def test_tampered_payload_is_rejected(signing_key: rsa.RSAPrivateKey) -> None:
    header, _, signature = make_token(signing_key).split(".")
    claims = claims_of(make_token(signing_key)) | {"realm_access": {"roles": ["admin"]}}
    forged = f"{header}.{b64(json.dumps(claims).encode())}.{signature}"
    assert await make_verifier(signing_key).verify_token(forged) is None


async def test_alg_none_is_rejected(signing_key: rsa.RSAPrivateKey) -> None:
    claims = claims_of(make_token(signing_key))
    token = jwt.encode(claims, "", algorithm="none", headers={"kid": KID})
    assert await make_verifier(signing_key).verify_token(token) is None


async def test_hs256_signed_with_the_public_key_is_rejected(
    signing_key: rsa.RSAPrivateKey,
) -> None:
    # Classic key confusion: a verifier that trusts the header's alg would check this
    # HMAC with the public key it already has, and accept it.
    public_pem = signing_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": KID}).encode())
    payload = b64(json.dumps(claims_of(make_token(signing_key))).encode())
    signature = hmac.new(public_pem, f"{header}.{payload}".encode(), hashlib.sha256).digest()
    token = f"{header}.{payload}.{b64(signature)}"
    assert await make_verifier(signing_key).verify_token(token) is None


@pytest.mark.parametrize("token", ["", "not-a-jwt", "a.b.c"])
async def test_garbage_token_is_rejected(signing_key: rsa.RSAPrivateKey, token: str) -> None:
    assert await make_verifier(signing_key).verify_token(token) is None


async def test_missing_token_gets_401_pointing_at_resource_metadata(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    async with mcp_app(api, signing_key) as http:
        response = await http.post("/mcp", json={})
    assert response.status_code == 401
    assert (
        'resource_metadata="http://mcp.test/.well-known/oauth-protected-resource/mcp"'
        in response.headers["www-authenticate"]
    )


async def test_expired_token_gets_401(api: TestClient, signing_key: rsa.RSAPrivateKey) -> None:
    token = make_token(signing_key, exp=int(time.time()) - 10)
    async with mcp_app(api, signing_key) as http:
        response = await http.post("/mcp", json={}, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_protected_resource_metadata_names_the_issuer(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    async with mcp_app(api, signing_key) as http:
        response = await http.get("/.well-known/oauth-protected-resource/mcp")
    assert response.status_code == 200
    metadata = response.json()
    assert metadata["resource"] == RESOURCE
    assert metadata["authorization_servers"] == [ISSUER]


async def test_protected_resource_metadata_lists_scopes_without_requiring_them(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    async with mcp_app(api, signing_key) as http:
        metadata = (await http.get("/.well-known/oauth-protected-resource/mcp")).json()
    assert metadata["scopes_supported"] == sorted(ROLE_SCOPES["admin"])


async def test_employee_can_search_own_tickets_but_not_delete(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    async with (
        mcp_app(api, signing_key) as http,
        mcp_over_http(http, make_token(signing_key, "employee")) as client,
    ):
        search = await client.call_tool("search_tickets", {})
        delete = await client.call_tool("delete_ticket", {"ticket_id": 1})
    assert not search.is_error
    tickets = search.structured_content["tickets"]
    assert tickets
    assert {t["reporter_id"] for t in tickets} == {tickets[0]["reporter_id"]}
    assert error_text(delete) == "permission denied: delete_ticket requires scope admin:tickets"


async def test_token_without_a_helpdesk_role_is_not_authenticated(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    token = make_token(signing_key, realm_access={"roles": ["offline_access"]})
    async with mcp_app(api, signing_key) as http, mcp_over_http(http, token) as client:
        result = await client.call_tool("search_tickets", {})
    assert error_text(result) == "not authenticated"


async def test_scopes_beyond_the_role_are_ignored(
    api: TestClient, signing_key: rsa.RSAPrivateKey
) -> None:
    token = make_token(signing_key, "employee", scope="tickets:read admin:tickets")
    async with mcp_app(api, signing_key) as http, mcp_over_http(http, token) as client:
        result = await client.call_tool("delete_ticket", {"ticket_id": 1})
    assert error_text(result) == "permission denied: delete_ticket requires scope admin:tickets"


def test_dev_identity_cannot_be_used_over_http() -> None:
    with pytest.raises(ValidationError, match="only be used with the stdio transport"):
        McpSettings(
            service_token=SecretStr("x"),
            transport="streamable-http",
            dev_identity="lisa.lawson:admin",
            resource_url=RESOURCE,
            issuer_url=ISSUER,
            jwks_url=ISSUER,
        )


def test_http_transport_requires_auth_settings() -> None:
    with pytest.raises(ValidationError, match="resource_url, issuer_url, jwks_url"):
        McpSettings(service_token=SecretStr("x"), transport="streamable-http")


@pytest.mark.parametrize(
    ("headers", "status"),
    [({"Host": "evil.test"}, 421), ({"Origin": "http://evil.test"}, 403)],
    ids=["foreign-host", "foreign-origin"],
)
async def test_requests_for_another_host_are_refused(
    api: TestClient, signing_key: rsa.RSAPrivateKey, headers: dict[str, str], status: int
) -> None:
    # DNS rebinding: a page on another site gets the browser to call this server.
    token = make_token(signing_key)
    async with mcp_app(api, signing_key) as http:
        response = await http.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Authorization": f"Bearer {token}", **headers},
        )
    assert response.status_code == status
