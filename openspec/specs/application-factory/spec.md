# application-factory Specification

## Purpose

Constructs each HTTP application from explicit settings so the server process and every test run separate instances.

## Requirements

### Requirement: Application is built from explicit settings
The system SHALL construct each HTTP application from an explicit settings object and SHALL return a new instance. Importing the application module SHALL NOT create that application.

#### Scenario: Server starts from explicit settings
- **WHEN** the API process starts
- **THEN** it serves HTTP from an application built with the process settings

#### Scenario: Test uses its own settings
- **WHEN** a test builds an application with settings that differ from the process environment
- **THEN** that application uses the settings given to it
- **AND** the test does not patch a settings object created at import time

### Requirement: HTTP handlers stay off the database
An HTTP handler SHALL NOT import ORM models or a database session. It SHALL delegate the use case and map the result to the HTTP response.

#### Scenario: Notes route delegates the use case
- **WHEN** a client calls an existing notes route
- **THEN** the handler does not open a database session
- **AND** the response status and body match the pre-change contract for that route

### Requirement: Existing feature HTTP contract is preserved
The system SHALL keep the current paths, methods, success status codes, and response bodies for auth, user, and notes.

#### Scenario: Registration still returns created
- **WHEN** a client registers with a new email and password
- **THEN** the response status is 201
- **AND** the access cookie is set

### Requirement: Rudiment status routes are removed
The system SHALL NOT serve `GET /health` or `GET /info`.

#### Scenario: Health route is gone
- **WHEN** a client requests `GET /health`
- **THEN** the response status is 404

#### Scenario: Info route is gone
- **WHEN** a client requests `GET /info`
- **THEN** the response status is 404
