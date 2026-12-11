# openspec: t21-async-sqlalchemy 2.1
import inspect
from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.pool import QueuePool

from app.core.db import create_engine_and_session_factory
from app.core.settings import load_settings


def _connect_params(engine: AsyncEngine) -> Mapping[str, object]:
    pool = engine.pool
    seen: set[int] = set()
    stack: list[object] = [pool._creator]
    while stack:
        current = stack.pop()
        if not callable(current) or id(current) in seen:
            continue
        seen.add(id(current))
        closure = inspect.getclosurevars(current)
        for value in closure.nonlocals.values():
            if isinstance(value, Mapping) and "statement_cache_size" in value:
                return value
            if callable(value):
                stack.append(value)
    raise AssertionError("engine connect arguments have no statement cache setting")


def test_engine_pool_bounds() -> None:
    settings = load_settings().model_copy(update={"postgres_sslmode": None})
    engine, _session_factory = create_engine_and_session_factory(settings)
    pool = engine.pool
    assert isinstance(pool, QueuePool)

    assert pool.size() == 5
    assert pool._max_overflow == 5
    assert pool._pre_ping is True
    assert pool._recycle == 300
    assert engine.echo is True


def test_engine_disables_the_statement_cache() -> None:
    settings = load_settings().model_copy(update={"postgres_sslmode": None})
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)

    assert params["prepared_statement_cache_size"] == 0
    assert params["statement_cache_size"] == 0
    assert params["server_settings"] == {"statement_timeout": "5000"}


def test_prod_require_adds_ssl_require_and_url_has_no_sslmode() -> None:
    settings = load_settings().model_copy(
        update={
            "app_env": "prod",
            "postgres_sslmode": "require",
            "jwt_cookie_secure": True,
        }
    )
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)

    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in settings.database_url
    assert "sslmode" not in engine.url.query
    assert params["ssl"] == "require"


def test_dev_require_omits_ssl_connect_arg() -> None:
    settings = load_settings().model_copy(
        update={"app_env": "dev", "postgres_sslmode": "require"}
    )
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)

    assert "ssl" not in params


def test_prod_without_sslmode_omits_ssl_connect_arg() -> None:
    settings = load_settings().model_copy(
        update={"app_env": "prod", "postgres_sslmode": None, "jwt_cookie_secure": True}
    )
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)

    assert "ssl" not in params


def test_dev_without_sslmode_omits_ssl_connect_arg() -> None:
    settings = load_settings().model_copy(
        update={"app_env": "dev", "postgres_sslmode": None}
    )
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)

    assert "ssl" not in params
