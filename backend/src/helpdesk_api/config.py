from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELPDESK_API_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./helpdesk.db"
    service_token: SecretStr
    seed_on_startup: bool = True
