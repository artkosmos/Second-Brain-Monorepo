# openspec: t21-async-sqlalchemy 2.1
import inspect
import ssl
from collections.abc import Mapping

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.pool import QueuePool

from app.core.db import create_engine_and_session_factory
from app.core.settings import load_settings


def _connect_params(engine: AsyncEngine) -> Mapping[str, object]:
    pool = engine.pool
    seen: set[int] = set()
    stack = [pool._creator]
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


def test_require_tls_uses_context_and_url_has_no_sslmode() -> None:
    settings = load_settings().model_copy(update={"postgres_sslmode": "require"})
    engine, _session_factory = create_engine_and_session_factory(settings)
    params = _connect_params(engine)
    context = params["ssl"]

    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in settings.database_url
    assert "sslmode" not in engine.url.query
    assert isinstance(context, ssl.SSLContext)
    assert context.check_hostname is False
    assert context.verify_mode == ssl.CERT_NONE


def test_sslmode_other_than_require_is_rejected() -> None:
    settings = load_settings().model_copy(update={"postgres_sslmode": "verify-full"})

    with pytest.raises(ValueError, match="POSTGRES_SSLMODE"):
        create_engine_and_session_factory(settings)
