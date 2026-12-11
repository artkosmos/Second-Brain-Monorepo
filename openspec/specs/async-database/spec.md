# async-database Specification

## Purpose

Keeps database work off the process event loop so one slow query cannot stall
other requests, including liveness.

## Requirements

### Requirement: Request database work is awaitable
Production code on a request SHALL access the database only with awaitable
calls. It SHALL NOT use a synchronous database session.

#### Scenario: A notes request does not use a synchronous session
- **WHEN** a client calls an existing notes route
- **THEN** the database work for that request is awaited
- **AND** the request path does not open a synchronous session

### Requirement: One query does not block another
A statement on one database session SHALL NOT delay an independent statement
on another session in the same process.

#### Scenario: Sleep does not stall a parallel query
- **WHEN** one session runs `SELECT pg_sleep(2)` and another session runs
  `SELECT 1` at the same time in one process
- **THEN** `SELECT 1` returns in under 500 milliseconds

### Requirement: Statements time out
A database connection from the application SHALL cancel a statement that runs
longer than 5 seconds.

#### Scenario: Overlong statement is cancelled
- **WHEN** a statement runs longer than 5 seconds
- **THEN** the database cancels that statement
- **AND** the connection is released without waiting for the statement to finish

### Requirement: Pool stays within ten connections
One process SHALL keep at most 10 application database connections, including
overflow. It SHALL check a connection before use and SHALL recycle a connection
after 300 seconds.

#### Scenario: Engine pool bounds
- **WHEN** the application creates its database engine
- **THEN** the pool size is 5
- **AND** the max overflow is 5
- **AND** connections are checked before use and recycled after 300 seconds

### Requirement: Prepared statements are not cached
Each application database connection SHALL disable prepared-statement caching.

#### Scenario: Engine disables the statement cache
- **WHEN** the application creates its database engine
- **THEN** the prepared-statement cache size is 0

### Requirement: Configured TLS is applied
The database URL SHALL NOT carry an `sslmode` query parameter. When `APP_ENV`
is `prod` and `POSTGRES_SSLMODE` is `require`, an application connection SHALL
pass `ssl="require"`. Any other combination SHALL NOT add an `ssl` connect
argument and SHALL NOT raise.

#### Scenario: Production require uses asyncpg TLS
- **WHEN** `APP_ENV` is `prod` and `POSTGRES_SSLMODE` is `require`
- **THEN** the connection arguments include `ssl` equal to `require`
- **AND** the database URL has no `sslmode` query parameter

#### Scenario: TLS is omitted otherwise
- **WHEN** `APP_ENV` is not `prod` or `POSTGRES_SSLMODE` is not `require`
- **THEN** the connection arguments have no `ssl` key
- **AND** no error is raised

### Requirement: Migrations use an unpooled async connection
An online schema migration SHALL use one asynchronous database connection and
SHALL NOT take a connection from the application pool.

#### Scenario: Online upgrade avoids the application pool
- **WHEN** Alembic runs an online upgrade
- **THEN** it uses one asynchronous connection
- **AND** it does not use the application pool

### Requirement: No debug sleep route
The served application SHALL NOT expose a route that sleeps in the database.

#### Scenario: Debug sleep route is absent
- **WHEN** a client requests `GET /debug/slow`
- **THEN** the response status is 404

### Requirement: API tests do not share rows
Each API test SHALL get its own database. Rows committed by one API test SHALL
NOT be visible to another API test.

#### Scenario: The next test starts empty
- **WHEN** one API test commits a user and another API test starts
- **THEN** the second test does not see that user
