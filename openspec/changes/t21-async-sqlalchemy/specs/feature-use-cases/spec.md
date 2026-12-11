# Spec Delta

## MODIFIED Requirements

### Requirement: A writing use case commits at most once
A feature use case that writes SHALL commit the database transaction at most
once, after every write in that use case. It SHALL do that by awaiting one
transaction context on its database session. A repository method SHALL be a
coroutine and SHALL NOT commit. An HTTP handler SHALL NOT commit.

#### Scenario: Registration writes user and refresh token together
- **WHEN** registration creates a user and a refresh token
- **THEN** both rows commit in one transaction
- **AND** a failure before the use case finishes leaves neither row committed

#### Scenario: Repository add does not commit
- **WHEN** a repository adds a note row
- **THEN** the row stays uncommitted until the use case commits

#### Scenario: A failed write rolls back
- **WHEN** a writing use case raises before its transaction context exits cleanly
- **THEN** the session rolls back
- **AND** the use case does not commit

### Requirement: A service accepts any matching repository
A feature service SHALL accept any object that provides the feature repository
methods as coroutines. That object SHALL NOT need to subclass the production
repository.

#### Scenario: Unit test supplies a fake repository
- **WHEN** a test awaits a feature service called with an object that implements
  the repository methods and is not the SQL repository
- **THEN** the service uses that object
- **AND** the test opens no database connection
