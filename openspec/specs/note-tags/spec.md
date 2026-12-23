# note-tags Specification

## Purpose

Stores tag names on notes and returns those names on later reads, so a client can show and filter them after reload.

## Requirements

### Requirement: Note reads return tags
Every note read SHALL include `tags` as a list of strings. A note with no tags SHALL return an empty list.

#### Scenario: List and get return the saved tags
- **WHEN** a note is created with tags `["work"]`
- **THEN** the list of notes includes that note with tags `["work"]`
- **AND** reading the note by id returns tags `["work"]`

#### Scenario: Create without tags returns an empty list
- **WHEN** a client creates a note and omits `tags`
- **THEN** the created note has tags `[]`

### Requirement: Tag names are normalized and sorted
The system SHALL trim each tag and lowercase it. It SHALL collapse names that match after that. It SHALL return the remaining names in ascending alphabetical order.

#### Scenario: Case and surrounding space collapse
- **WHEN** a client creates a note with tags `["Work", " work ", "WORK", "a"]`
- **THEN** the response tags are `["a", "work"]`

#### Scenario: Input order is not preserved
- **WHEN** a client creates a note with tags `["b", "a"]`
- **THEN** the response tags are `["a", "b"]`

### Requirement: Create and full replace set the tag list
Creating a note and fully replacing a note SHALL set that note's tags to the normalized list from the request. An omitted `tags` field SHALL mean an empty list.

#### Scenario: Full replace swaps the names
- **WHEN** a note has tags `["work"]` and the client replaces the note with tags `["home"]`
- **THEN** a later read returns tags `["home"]`

#### Scenario: Full replace without tags clears them
- **WHEN** a note has tags `["work"]` and the client replaces the note without a `tags` field
- **THEN** a later read returns tags `[]`

### Requirement: Partial update changes tags only when sent
A partial update SHALL leave tags unchanged when `tags` is absent. A partial update SHALL set tags to the normalized list when `tags` is present, including an empty list.

#### Scenario: Patching the title keeps tags
- **WHEN** a note has tags `["work"]` and the client patches only the title
- **THEN** the title is the patched value
- **AND** tags remain `["work"]`

#### Scenario: An empty tag list clears tags
- **WHEN** a note has tags `["work"]` and the client patches `tags` to `[]`
- **THEN** a later read returns tags `[]`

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

### Requirement: An empty tag is rejected
A tag that is empty after trim SHALL be rejected. The system MUST NOT create or update the note.

#### Scenario: Whitespace-only tag
- **WHEN** a client creates a note with tags `["   "]`
- **THEN** the response status is 422
- **AND** the note is not created

### Requirement: Tag changes commit with the note
A note write that changes tags SHALL commit the note, its links, and any tag insert or delete together. A failure before that write finishes SHALL leave the previous tags in place.

#### Scenario: A failed replace keeps the previous tags
- **WHEN** a note has tags `["work"]` and a full replace that would set tags `["home"]` fails before it finishes
- **THEN** a later read returns tags `["work"]`
- **AND** `"home"` is not stored

### Requirement: Existing shared names split by owner
An upgrade SHALL give each existing note-tag link a tag owned by that note's owner. Notes that already return a name SHALL still return that name. A stored tag with no note link SHALL be removed.

#### Scenario: Upgrade splits a shared name
- **WHEN** two users each have a note linked to one stored tag named `"work"` and the schema is upgraded
- **THEN** each note still returns tags `["work"]`
- **AND** each owner has a separate stored tag named `"work"`

#### Scenario: Upgrade drops a tag with no links
- **WHEN** a stored tag has no note link and the schema is upgraded
- **THEN** that stored tag is gone
