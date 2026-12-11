# local-api-runtime Specification

## Purpose

Runs the API from a small non-root image and brings up the local database, migrations, and API with one Compose command.

## Requirements

### Requirement: One command starts the local stack
`docker compose -f infra/compose.yaml up` SHALL start Postgres, apply migrations through the current head, and then serve the API. The same command SHALL still start pgAdmin.

#### Scenario: Stack comes up
- **WHEN** the operator runs `docker compose -f infra/compose.yaml up` with a valid local env file
- **THEN** Postgres accepts connections
- **AND** migrations are applied through head before the API serves traffic
- **AND** the API serves HTTP on port 8000
- **AND** pgAdmin still starts

#### Scenario: Migration failure blocks the API
- **WHEN** the one-shot migration command exits non-zero
- **THEN** the API container does not start

### Requirement: API container is not root and stays under 300 MiB
The API image process SHALL run as a user other than root. The image size SHALL be less than 300 MiB (314572800 bytes).

#### Scenario: Process identity
- **WHEN** the operator runs `docker exec` on the API container and reads `id`
- **THEN** the user id is not 0

#### Scenario: Image size
- **WHEN** the operator inspects the built API image size
- **THEN** the size is less than 300 MiB (314572800 bytes)

### Requirement: Image contains no secrets
The API image SHALL NOT contain a `.env` file or any other env file. Runtime configuration SHALL come from the process environment supplied by Compose.

#### Scenario: Env file is absent from the image
- **WHEN** the operator inspects the API image filesystem
- **THEN** no `.env` file and no file matching `.env*` is present

#### Scenario: Database host inside the stack
- **WHEN** the API and the migration job run inside Compose
- **THEN** they connect to the Compose Postgres service
- **AND** they do not use the laptop `localhost` database host from the developer's env file

### Requirement: Code-only rebuild keeps the dependency layer
A rebuild after a source change that does not change locked dependencies SHALL reuse the cached dependency layer.

#### Scenario: Source edit does not reinstall dependencies
- **WHEN** the operator changes application source and rebuilds the image without changing the lockfile
- **THEN** the dependency-install layer is a cache hit

### Requirement: Container health is a TCP check
The API image SHALL define a `HEALTHCHECK` that succeeds only when something accepts TCP on port 8000. The check SHALL NOT call `GET /health` or `GET /info`. Those routes SHALL stay absent.

#### Scenario: Listener is healthy
- **WHEN** the API process accepts TCP on port 8000
- **THEN** the image health check succeeds

#### Scenario: Missing listener is unhealthy
- **WHEN** nothing accepts TCP on port 8000
- **THEN** the image health check fails

#### Scenario: Removed HTTP status routes stay gone
- **WHEN** a client requests `GET /health` or `GET /info` on the container API
- **THEN** the response status is 404

### Requirement: Frontend is not part of this stack
The Compose file SHALL NOT define a frontend service.

#### Scenario: Compose has no frontend
- **WHEN** the operator lists services in `infra/compose.yaml`
- **THEN** there is no frontend service
