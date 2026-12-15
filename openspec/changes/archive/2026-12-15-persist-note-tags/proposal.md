# Proposal

## Why

The notes UI already sends and filters tags, but the API drops `tags` on write and omits them on read. A saved note comes back with an empty tag list, so the sidebar filter and the search box cannot see tags after reload.

## What Changes

- Accept `tags` on note create, full replace, and partial update, and return the stored names on list and get.
- Normalize each name (trim, lowercase, collapse case-insensitive duplicates) and return the set in alphabetical order. A name that is empty after trim rejects the request.
- Store names in the existing `tags` table and links in `tags_notes`. One row per name, shared across notes. Isolate visibility through `notes.owner_id`.
- Add a unique index on `tags.name`.
- Delete a tag row in the same write when no `tags_notes` link remains.
- Leave note search on the client. No new search route.

## Capabilities

### New Capabilities

- `note-tags`: Tag names on a note, how they are normalized and returned, how a full replace differs from a partial update, and when an unused tag row is removed.

### Modified Capabilities

## Impact

- Backend notes module: schemas, drafts, repository, service, and the notes HTTP handlers.
- One Alembic revision after `8f86063b4746`.
- API tests for create, replace, patch, shared names, other users, and orphan removal.
- Frontend stays as it is. `Note.tags` is already `string[]`, and the screen already filters on the returned list.
- No new dependency.

## Scope

- Execution mode: `hard`. The note JSON contract changes, and the change adds a schema revision. Both are hard-mode triggers.
- No roadmap parent. Tags are not a roadmap task.
- Human approval of this plan and mode: yes, hard, 2026-12-15. The owner wrote: «да, режим hard approved».

## Non-goals

- A `/tags` resource or a server search endpoint.
- `owner_id` on `tags`, or a `position` column on `tags_notes`.
- Preserving the order the client sent.
- Frontend edits.
- Using `parse_unique_tags`. That helper splits a comma string and sorts; the API takes a list.

## Risks

- `PUT` and `POST` treat a missing `tags` field as an empty list, so a client that omits `tags` clears stored tags. The current UI always sends the field. Existing rows have no links, because the API has never written them.
- Tag rows are global. Removing the last link for one user must not delete a name that another user's note still uses.
- The unique index fails if `tags.name` already contains duplicates. The API has no writer for that table today.
- Stored names are lowercase, so `"Work"` is returned as `"work"`.
