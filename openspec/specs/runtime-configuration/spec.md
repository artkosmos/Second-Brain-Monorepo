# runtime-configuration Specification

## Purpose

Validates named runtime environments at startup and keeps schema checks off staging and production startup.

## Requirements

### Requirement: Environment is one of three named values
Settings construction SHALL accept `APP_ENV` as exactly `dev`, `staging`, or `prod`. Any other value SHALL fail settings construction before the application serves requests.

#### Scenario: Unknown environment fails
- **WHEN** `APP_ENV` is `development`
- **THEN** settings construction fails
- **AND** the application does not serve requests

#### Scenario: Staging environment is accepted
- **WHEN** `APP_ENV` is `staging`
- **THEN** settings construction succeeds

### Requirement: Prod refuses an insecure JWT cookie
When `APP_ENV` is `prod`, settings construction SHALL fail unless `JWT_COOKIE_SECURE` is true. The error SHALL name `JWT_COOKIE_SECURE`. Other environments SHALL accept `JWT_COOKIE_SECURE=false`.

#### Scenario: Prod with the secure flag
- **WHEN** `APP_ENV` is `prod` and `JWT_COOKIE_SECURE` is true
- **THEN** settings construction succeeds

#### Scenario: Prod without the secure flag
- **WHEN** `APP_ENV` is `prod` and `JWT_COOKIE_SECURE` is false
- **THEN** settings construction fails with an error that names `JWT_COOKIE_SECURE`

#### Scenario: Dev allows an insecure cookie
- **WHEN** `APP_ENV` is `dev` and `JWT_COOKIE_SECURE` is false
- **THEN** settings construction succeeds

#### Scenario: Staging allows an insecure cookie
- **WHEN** `APP_ENV` is `staging` and `JWT_COOKIE_SECURE` is false
- **THEN** settings construction succeeds

### Requirement: Schema check runs only for dev startup
The system SHALL run the Alembic schema check only when `APP_ENV` is `dev`. Staging and prod startup SHALL NOT run that check and SHALL NOT apply migrations.

#### Scenario: Prod startup skips the schema check
- **WHEN** a prod application starts
- **THEN** startup does not invoke the Alembic schema check

#### Scenario: Dev startup checks the schema
- **WHEN** a dev application starts
- **THEN** startup runs the Alembic schema check before serving requests
