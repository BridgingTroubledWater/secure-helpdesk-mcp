from typing import Any

import httpx
import structlog
from mcp.server.mcpserver.exceptions import ToolError

from helpdesk_mcp.security.auth import Identity

log = structlog.get_logger()


class BackendClient:
    """Calls the helpdesk API with the server's own service credential.

    The end user's token is never forwarded. The backend learns who is acting from the
    X-User / X-User-Role headers, which it only trusts alongside the service token.
    """

    def __init__(self, http: httpx.AsyncClient, service_token: str) -> None:
        self._http = http
        self._service_token = service_token

    async def request(
        self,
        identity: Identity,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        headers = {
            "X-Service-Token": self._service_token,
            "X-User": identity.username,
            "X-User-Role": identity.role,
        }
        if params:
            params = {k: v for k, v in params.items() if v is not None}
        response = await self._http.request(method, path, params=params, json=json, headers=headers)

        match response.status_code:
            case 404:
                raise ToolError("not found")
            case 403:
                raise ToolError("permission denied")
            case 422:
                raise ToolError("request rejected by the helpdesk backend")
            case 401:
                log.error("backend_rejected_service_token")
                raise ToolError("helpdesk backend unavailable")
        response.raise_for_status()
        return None if response.status_code == 204 else response.json()
