import time
from typing import Any

import httpx
import jwt
import structlog
from mcp.server.auth.provider import AccessToken

log = structlog.get_logger()

ALGORITHMS = ["RS256"]
# An unknown `kid` triggers a JWKS refetch; this stops garbage tokens from hammering the IdP.
MIN_REFRESH_INTERVAL = 60.0


class JwtVerifier:
    """Validates OAuth access tokens issued for this server, against the issuer's JWKS."""

    def __init__(self, http: httpx.AsyncClient, jwks_url: str, issuer: str, audience: str) -> None:
        self._http = http
        self._jwks_url = jwks_url
        self._issuer = issuer
        self._audience = audience
        self._keys: dict[str, jwt.PyJWK] = {}
        self._last_refresh = float("-inf")

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = await self._signing_key(jwt.get_unverified_header(token).get("kid"))
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.InvalidTokenError as e:
            log.info("token_rejected", reason=str(e))
            return None

        return AccessToken(
            token=token,
            client_id=claims.get("azp", ""),
            scopes=claims.get("scope", "").split(),
            expires_at=claims["exp"],
            resource=self._audience,
            subject=claims["sub"],
            claims=claims,
        )

    async def _signing_key(self, kid: str | None) -> jwt.PyJWK:
        if not kid:
            raise jwt.InvalidTokenError("token has no kid")
        if kid not in self._keys and time.monotonic() - self._last_refresh > MIN_REFRESH_INTERVAL:
            await self._refresh()
        if kid not in self._keys:
            raise jwt.InvalidTokenError(f"unknown signing key {kid}")
        return self._keys[kid]

    async def _refresh(self) -> None:
        self._last_refresh = time.monotonic()
        try:
            response = await self._http.get(self._jwks_url)
            response.raise_for_status()
            keys = jwt.PyJWKSet.from_dict(response.json()).keys
        except (httpx.HTTPError, ValueError, jwt.PyJWKSetError) as e:
            log.error("jwks_fetch_failed", url=self._jwks_url, error=str(e))
            return
        self._keys = {k.key_id: k for k in keys if k.key_id}
