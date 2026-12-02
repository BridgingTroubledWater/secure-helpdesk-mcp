from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELPDESK_MCP_", env_file=".env", extra="ignore")

    transport: Literal["stdio", "streamable-http"] = "stdio"
    backend_url: str = "http://localhost:8001"
    service_token: SecretStr
    # Local development only: "username:role", e.g. "sam.sullivan:employee".
    dev_identity: str | None = None

    # Streamable HTTP only.
    host: str = "127.0.0.1"
    port: int = 8000
    resource_url: str = ""  # this server's public /mcp URL, expected as token audience
    issuer_url: str = ""
    # Usually the issuer's certs endpoint, but inside Docker the server reaches Keycloak
    # under a different host name than the one in the token's `iss`.
    jwks_url: str = ""

    @model_validator(mode="after")
    def _check_transport(self) -> Self:
        if self.transport == "stdio":
            return self
        if self.dev_identity:
            raise ValueError("HELPDESK_MCP_DEV_IDENTITY can only be used with the stdio transport")
        missing = [
            name for name in ("resource_url", "issuer_url", "jwks_url") if not getattr(self, name)
        ]
        if missing:
            raise ValueError(f"streamable-http needs: {', '.join(missing)}")
        return self
