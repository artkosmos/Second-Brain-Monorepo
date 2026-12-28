# Proposal

## Why

Saving a note still depends on an explicit Save button, and create, update, and delete reuse the note-load spinner. The editor should persist as the user writes, show the result immediately, and roll back with a notification when the server rejects the write.

## What Changes

- Remove the Save button and the bottom action bar. Persist note create, update, tag changes, and delete with optimistic UI, rollback, and a sonner toast on failure.
- Create a note as soon as the user starts a new note. Send placeholder title and content from shared constants so the current API still receives non-empty strings.
- Autosave title and content 600 ms after typing pauses. Persist tag add and remove immediately. Skip the write and toast when title or content is empty after trim.
- Keep a load spinner only for the initial notes fetch. Do not show a mutation spinner in the note editor.
- Move Delete into a vertical overflow menu at the top of the note.
- Restyle the add-tag control so it reads as an input, not as faint text on the editor background. Enter and blur both add a tag.
- Render stored placeholder title and content as hint text until the user edits that field.
- Leave the notes HTTP API, backend validation, and tag storage unchanged.

## Capabilities

### New Capabilities

- `note-editing`: Client editing of notes, including optimistic create, autosave, tags, delete, placeholders, loaders, and failure notices.

### Modified Capabilities

## Impact

- Frontend notes screen, editor, list item, notes constants, and small modules for optimistic updates and autosave.
- UI work follows the frontend-design skill and the current paper/moss visual system.
- No backend, OpenAPI, or dependency change. Sonner is already in the app.
- Manual UI verification uses local Chrome DevTools after the owner signs in.

## Scope

- Execution mode: `standard`. The change is frontend editing behavior. It does not migrate data, change auth, or change the public notes API.
- Human approval of this plan and mode: approved by the user, standard, 2026-12-23.

## Non-goals

- Backend changes, including allowing empty title or content.
- Offline drafts or a local-first store.
- Success toasts after a completed save.
- A frontend unit-test runner.
- Confirm-before-delete.
- Server Actions or moving notes fetches onto the Next.js server.

## Risks

- The API still rejects empty title or content. The client must skip those writes and keep the last saved server values.
- Overlapping autosaves can apply a stale response. The client must ignore a response that is not the latest write for that note.
- Placeholder strings are real stored values. Hint styling must key off shared constants so a later copy change stays consistent.
