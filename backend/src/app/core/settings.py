# openspec: t03-feature-modules 2.1
# openspec: t03-feature-modules 4.1
# openspec: t03-feature-modules 4.2
# openspec: t03-feature-modules 5.1
import os
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import quote_plus

from fastapi import Depends, Request
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_ENV_FILE = _BACKEND_DIR / (
    ".env.supabase" if os.getenv("DB_TARGET") == "supabase" else ".env"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        extra="ignore",
    )

    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    postgres_sslmode: str | None = None
    jwt_secret: str
    jwt_algorithm: str
    jwt_access_expiration_time: int
    jwt_refresh_expiration_time: int
    jwt_cookie_name: str
    jwt_refresh_cookie_name: str
    app_env: Literal["dev", "test", "staging", "prod"]
    jwt_cookie_secure: bool = False

    app_name: str = "Notes API"

    @model_validator(mode="after")
    def _reject_insecure_prod_cookie(self) -> Self:
        if self.app_env == "prod" and self.jwt_cookie_secure is not True:
            raise ValueError("JWT_COOKIE_SECURE must be true when APP_ENV is prod")
        return self

    @property
    def database_url(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        url = (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

        if self.postgres_sslmode:
            return f"{url}?sslmode={self.postgres_sslmode}"

        return url


def load_settings() -> Settings:
    return Settings.model_validate({})


def read_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


type SettingsDep = Annotated[Settings, Depends(read_settings)]
