# Spec Delta

## MODIFIED Requirements

### Requirement: One name is shared and stays private to each note owner
The system SHALL store each normalized name once per note owner. Notes of that owner that use the name SHALL return it. The system SHALL store the same name for another owner as a separate tag. A user SHALL see tags only on notes that user owns. A note SHALL link only to a tag owned by that note's owner.

#### Scenario: Two notes share one name
- **WHEN** the same user creates two notes that both include `"work"`
- **THEN** both notes return tags `["work"]`
- **AND** that owner has one stored tag named `"work"`

#### Scenario: Another user cannot read the note
- **WHEN** a different authenticated user lists notes or reads the note by id
- **THEN** the list does not include that note
- **AND** reading it by id responds not found

#### Scenario: Two users store the same name independently
- **WHEN** two users each create a note tagged `"work"`
- **THEN** each note returns tags `["work"]`
- **AND** each owner has a separate stored tag named `"work"`

### Requirement: A name with no links is removed
When a write leaves one owner's normalized name with no note link, the system SHALL remove that owner's stored tag in the same write. A tag that another note of the same owner still uses SHALL remain. Another owner's tag with the same name SHALL remain.

#### Scenario: The last link removes the name
- **WHEN** the only note of that owner using `"work"` is updated so that it no longer has that tag
- **THEN** that owner has no stored tag named `"work"`

#### Scenario: Another note keeps the name
- **WHEN** two notes of the same owner use `"work"` and one of them drops that tag
- **THEN** the other note still returns `"work"`
- **AND** that owner still has a stored tag named `"work"`

#### Scenario: Another user's link keeps the name
- **WHEN** two users each have a note tagged `"work"` and one user clears that tag
- **THEN** the other user's note still returns `"work"`
- **AND** the other owner still has a stored tag named `"work"`
- **AND** the user who cleared the tag has no stored tag named `"work"`

#### Scenario: Deleting a note keeps another user's name
- **WHEN** two users each have a note tagged `"work"` and one user deletes that note
- **THEN** the other user's note still returns `"work"`
- **AND** the other owner still has a stored tag named `"work"`
- **AND** the user who deleted the note has no stored tag named `"work"`

## ADDED Requirements

### Requirement: Existing shared names split by owner
An upgrade SHALL give each existing note-tag link a tag owned by that note's owner. Notes that already return a name SHALL still return that name. A stored tag with no note link SHALL be removed.

#### Scenario: Upgrade splits a shared name
- **WHEN** two users each have a note linked to one stored tag named `"work"` and the schema is upgraded
- **THEN** each note still returns tags `["work"]`
- **AND** each owner has a separate stored tag named `"work"`

#### Scenario: Upgrade drops a tag with no links
- **WHEN** a stored tag has no note link and the schema is upgraded
- **THEN** that stored tag is gone
