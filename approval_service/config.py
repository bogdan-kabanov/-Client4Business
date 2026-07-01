from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App
    APP_ENV: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./approval_service.db"

    # Auth stub — comma-separated list of static tokens for local dev.
    # Format of each token: "<token>:<workspace_id>:<user_id>:<actions>"
    # where <actions> is a '+'-joined list of permission strings.
    # Example: "secret1:ws_1:usr_1:approval:read+approval:create+approval:decide+approval:cancel"
    # In production this would be replaced by a real JWT / introspection endpoint.
    AUTH_TOKENS: str = (
        "devtoken:ws_1:usr_1:approval:read+approval:create+approval:decide+approval:cancel,"
        "devtoken2:ws_2:usr_2:approval:read+approval:create+approval:decide+approval:cancel"
    )

    # Events
    EVENTS_BACKEND: Literal["log", "noop"] = "log"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
