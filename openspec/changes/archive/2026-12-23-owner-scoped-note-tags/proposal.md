# Proposal

## Why

Tag names are unique across the whole database, so two users who both save `"work"` share one `tags` row. Removing the last link for one user must keep that row while the other user still uses the name. Each user should own a separate tag catalog: the same name on two accounts is two rows, and unused names are deleted per owner.

## What Changes

- Add `tags.owner_id` referencing `users.id`, `NOT NULL`, `ON DELETE CASCADE`.
- Replace the global unique constraint on `tags.name` with unique `(owner_id, name)`.
- Keep `tags_notes` as `(note_id, tag_id)`. A note links only to a tag with the same owner.
- Keep the note JSON contract: `tags` is `string[]`, names are trimmed, lowercased, deduplicated, and returned in alphabetical order. Create, full replace, patch, and delete stay the same for the client.
- Look up, insert, and delete tags only for the current user. When a write or a note delete leaves a tag of that user with no remaining link, delete that tag row in the same transaction. Leave another user's tag with the same name untouched.
- Migrate existing data: drop the global unique on `tags.name`, create per-owner tags from existing links, rewire `tags_notes`, delete tag rows that have no owner, then add unique `(owner_id, name)`.

## Capabilities

### New Capabilities

### Modified Capabilities

- `note-tags`: Tag storage and unused-name cleanup become per owner. Note reads, writes, normalization, and 404 for another user's note stay as they are.

## Impact

- Backend notes models, repository tag lookup and orphan delete, and one Alembic revision after `c4e91a7b2d08`.
- API tests that currently expect one global `"work"` row when two users share the name.
- Frontend stays as it is. No `/tags` route.
- No new dependency.

## Scope

- Execution mode: `hard`. The change adds a data migration, replaces a uniqueness contract, and isolates tag rows by owner.
- Related change: archived `persist-note-tags` stored one global row per name and listed `owner_id` on `tags` as a non-goal.
- Human approval of this plan and mode: yes, hard, 2026-12-23. The owner wrote: «hard подтверждаю».

## Non-goals

- A `/tags` resource, tag rename, or server-side autocomplete.
- Frontend edits.
- A shared tag catalog across users.
- `owner_id` on `tags_notes`, or a separate link table per user.
- An extra `tags.owner_id` filter on note list and get. Reads still load the current user's notes and join tags through `tags_notes`.
- Database rollback, merging per-owner names back to one global row, and a live upgrade/downgrade test of the rewrite.

## Risks

- A tag row with no `tags_notes` link has no note owner. The migration deletes those rows so `owner_id` can be `NOT NULL`.
- After upgrade, two users may store the same name. A later downgrade is unsupported.
- API tests build schema with `Base.metadata.create_all`, so the model unique constraint is what those tests enforce. Deployed databases get the rewrite from Alembic.
- Link isolation is enforced in the repository: a write attaches a note only to a tag whose `owner_id` matches the note owner.
