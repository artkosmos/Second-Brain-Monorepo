# openspec: t03-feature-modules 4.2
# openspec: t03-feature-modules 5.1
from typing import Literal, cast

import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsConfigDict

from app.core.settings import Settings

type AppEnv = Literal["dev", "staging", "prod"]


class _FileFreeSettings(Settings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")


def _settings(
    monkeypatch: pytest.MonkeyPatch,
    *,
    app_env: str,
    jwt_cookie_secure: bool,
) -> Settings:
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv(
        "JWT_COOKIE_SECURE",
        "true" if jwt_cookie_secure else "false",
    )
    return _FileFreeSettings(
        postgres_host="localhost",
        postgres_port=5433,
        postgres_db="notes",
        postgres_user="notes",
        postgres_password="notes",
        jwt_secret="test-secret",
        jwt_algorithm="HS256",
        jwt_access_expiration_time=900,
        jwt_refresh_expiration_time=259200,
        jwt_cookie_name="access_token",
        jwt_refresh_cookie_name="refresh_token",
        jwt_cookie_secure=jwt_cookie_secure,
        app_env=cast(AppEnv, app_env),
    )


def test_app_env_development_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        _settings(monkeypatch, app_env="development", jwt_cookie_secure=False)


def test_prod_with_secure_cookie_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, app_env="prod", jwt_cookie_secure=True)

    assert settings.app_env == "prod"
    assert settings.jwt_cookie_secure is True


def test_prod_with_insecure_cookie_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="JWT_COOKIE_SECURE"):
        _settings(monkeypatch, app_env="prod", jwt_cookie_secure=False)


def test_dev_with_insecure_cookie_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, app_env="dev", jwt_cookie_secure=False)

    assert settings.app_env == "dev"
    assert settings.jwt_cookie_secure is False


def test_staging_with_insecure_cookie_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, app_env="staging", jwt_cookie_secure=False)

    assert settings.app_env == "staging"
    assert settings.jwt_cookie_secure is False
