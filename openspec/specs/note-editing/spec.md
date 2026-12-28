# note-editing Specification

## Purpose

Lets a signed-in user create, edit, tag, and delete notes in the browser with immediate UI updates, autosave, and a visible rollback when a write fails.

## Requirements

### Requirement: Notes persist without a Save control
The notes editor SHALL persist create, title, content, and tag changes without a Save button or a bottom action bar. A successful write SHALL NOT show a success toast.

#### Scenario: Save control is absent
- **GIVEN** a signed-in user has a note open
- **WHEN** the editor is shown
- **THEN** the editor has no Save button
- **AND** the editor has no bottom action bar

#### Scenario: Successful autosave is silent
- **GIVEN** a note is open with a non-empty title and content
- **WHEN** the user pauses after editing the title and the write succeeds
- **THEN** the note stays updated
- **AND** no success toast appears

### Requirement: A new note is created immediately with placeholder text
Starting a new note SHALL create it on the server at once. The create request SHALL send the shared placeholder title and placeholder content constants. Those stored values SHALL be non-empty after trim.

#### Scenario: New note appears before the create response
- **GIVEN** the notes list has finished loading
- **WHEN** the user starts a new note
- **THEN** a note with the placeholder title appears in the list immediately
- **AND** the editor opens that note
- **AND** the client sends a create request with the placeholder title and placeholder content constants

#### Scenario: Failed create rolls back
- **GIVEN** the user started a new note and the create request fails
- **WHEN** the failure is received
- **THEN** the temporary note disappears from the list
- **AND** the previous selection or the empty editor returns
- **AND** an error toast is shown

### Requirement: Placeholder values render as hint text
While a title or content value equals its placeholder constant, the editor SHALL render that field as hint text in the muted color. The same constants SHALL supply empty-field placeholder copy. Hint text SHALL stay readable and SHALL NOT use a fainter color than muted. The first edit of that field SHALL render the new value as ordinary ink text. A list card whose title still equals the placeholder constant SHALL render that title as hint text.

#### Scenario: Fresh note shows hint styling
- **GIVEN** a note whose title and content still equal the placeholder constants
- **WHEN** the editor shows that note
- **THEN** the title and content appear as muted hint text

#### Scenario: Editing a placeholder field uses ink text
- **GIVEN** a note whose title still equals the placeholder constant
- **WHEN** the user changes the title
- **THEN** the title appears as ordinary ink text

#### Scenario: Reloaded placeholder note keeps hint styling
- **GIVEN** a saved note whose title and content still equal the placeholder constants
- **WHEN** the user reloads and opens that note
- **THEN** the title and content appear as muted hint text

### Requirement: Title and content autosave after a typing pause
The client SHALL show title and content edits immediately. It SHALL send an update 600 ms after the user stops typing, and only when both title and content are non-empty after trim.

#### Scenario: Pause persists the latest text
- **GIVEN** a saved note is open
- **WHEN** the user edits the content and then pauses for 600 ms
- **THEN** the editor already shows the new content
- **AND** the client sends an update with the trimmed title, content, and current tags

#### Scenario: Empty title or content is not written
- **GIVEN** a saved note is open
- **WHEN** the user clears the title or the content and the pause elapses
- **THEN** the client does not send an update
- **AND** the editor keeps the empty field
- **AND** an error toast is shown
- **AND** a later successful read still returns the last saved non-empty values

### Requirement: Tag changes persist immediately
Adding or removing a tag SHALL update the open note immediately and SHALL send an update without waiting for the typing pause. Enter and blur on the add-tag field SHALL both add a trimmed tag. An empty add-tag field SHALL add nothing. A duplicate tag SHALL NOT be added.

#### Scenario: Enter adds a tag
- **GIVEN** a saved note is open
- **WHEN** the user types a new tag and presses Enter
- **THEN** the tag chip appears immediately
- **AND** the client sends an update that includes that tag

#### Scenario: Blur adds a tag
- **GIVEN** a saved note is open
- **WHEN** the user types a new tag and leaves the add-tag field
- **THEN** the tag chip appears immediately
- **AND** the client sends an update that includes that tag

#### Scenario: Removing a tag persists at once
- **GIVEN** a saved note has a tag
- **WHEN** the user removes that tag chip
- **THEN** the chip disappears immediately
- **AND** the client sends an update without that tag

#### Scenario: Failed tag write rolls back
- **GIVEN** the user added a tag and the update fails
- **WHEN** the failure is received
- **THEN** the tag list returns to the last saved tags
- **AND** an error toast is shown

### Requirement: Delete lives in a vertical overflow menu
The open note SHALL expose Delete only from a vertical overflow control at the top of the note. Choosing Delete SHALL remove the note from the list immediately and SHALL then send the delete request. The editor SHALL select another remaining note or show the empty state. A failed delete SHALL restore the note, reopen it, and show an error toast. Delete SHALL NOT ask for confirmation.

#### Scenario: Overflow delete removes the note immediately
- **GIVEN** a saved note is open
- **WHEN** the user opens the vertical overflow menu and chooses Delete
- **THEN** the note disappears from the list immediately
- **AND** the client sends a delete request for that note

#### Scenario: Failed delete restores the note
- **GIVEN** the user deleted a note and the delete request fails
- **WHEN** the failure is received
- **THEN** the note returns to the list
- **AND** that note is open again
- **AND** an error toast is shown

### Requirement: Failed updates restore the last saved note
When an update of title, content, or tags fails, the client SHALL restore the last saved values of that note and SHALL show an error toast. A later response from an older write of the same note SHALL NOT overwrite a newer local edit.

#### Scenario: Failed text update rolls back
- **GIVEN** the user edited a saved note and the update fails
- **WHEN** the failure is received
- **THEN** the editor shows the last saved title, content, and tags
- **AND** an error toast is shown

#### Scenario: Stale update response is ignored
- **GIVEN** two updates for the same note are in flight
- **WHEN** the older response arrives after a newer local edit
- **THEN** the editor keeps the newer local title, content, and tags

### Requirement: Load spinner is limited to the initial fetch
The notes list and the note editor SHALL show a load spinner only while the initial notes list is loading. Create, update, tag, and delete operations SHALL NOT show a spinner in the note editor.

#### Scenario: Initial load shows a spinner
- **GIVEN** the notes screen has just opened
- **WHEN** the notes list request is in flight
- **THEN** the list and the editor show a load spinner

#### Scenario: Mutation does not show an editor spinner
- **GIVEN** the notes list has finished loading
- **WHEN** the user edits, tags, creates, or deletes a note
- **THEN** the editor does not show a load spinner

### Requirement: Note UI follows the current visual system
Note editor UI changes SHALL follow the frontend-design skill. They SHALL keep the current paper, sheet, recessed, ink, muted, moss, and line tokens, and the current Geist and Newsreader type roles. The add-tag field SHALL be visually distinct from the editor background: chip height, sheet background, and a dashed strong line border.

#### Scenario: Add-tag field is a distinct control
- **GIVEN** a note is open
- **WHEN** the tag row is shown
- **THEN** the add-tag field is visible as a dashed chip-height control
- **AND** its placeholder uses muted hint styling
