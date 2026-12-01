from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELPDESK_MCP_", env_file=".env", extra="ignore")

    transport: Literal["stdio"] = "stdio"
    backend_url: str = "http://localhost:8001"
    service_token: SecretStr
    # Local development only: "username:role", e.g. "sam.sullivan:employee".
    dev_identity: str | None = None

    @model_validator(mode="after")
    def _dev_identity_only_on_stdio(self) -> Self:
        if self.dev_identity and self.transport != "stdio":
            raise ValueError("HELPDESK_MCP_DEV_IDENTITY can only be used with the stdio transport")
        return self
