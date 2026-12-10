# ADR 0001: Async SQLAlchemy

## Status

Accepted

## Context

Request handlers are async, and the database pooler runs in transaction mode.
A synchronous driver call blocks the process event loop. The pooler also
rejects named prepared statements, and asyncpg does not accept libpq's
`sslmode` query parameter.

## Decision

- The application driver is asyncpg. The URL is `postgresql+asyncpg` and it
  has no query string. psycopg stays only for the test schema loader.
- Prepared-statement caching is off: `prepared_statement_cache_size` and
  `statement_cache_size` are both 0.
- `POSTGRES_SSLMODE=require` is a connect argument, not a URL parameter. It
  is an `SSLContext` with `check_hostname = False` and `verify_mode = CERT_NONE`.
- The application pool is 5 connections plus overflow 5. Connections are
  checked before use and recycled after 300 seconds.

## Consequences

One slow statement does not stall other requests in the process. A statement
longer than 5 seconds is cancelled. Online migrations use their own async
connection with `NullPool` and the same connect arguments.
