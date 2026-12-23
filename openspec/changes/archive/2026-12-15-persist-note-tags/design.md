# Design

## Context

See proposal.md for why. `tags` and `tags_notes` already exist. `TagsORM` and `TagsToNoteORM` exist. `NotesORM` is a `MappedAsDataclass` with no tag link. Commented `tags` fields on the note schemas are unused. The repository writes `title` and `content` only. `NotesService` commits once with `session.begin()`. Repository methods must not commit. API tests build the schema with `Base.metadata.create_all`, so a constraint that exists only in Alembic is invisible to those tests. Alembic head is `8f86063b4746`.

## Goals / Non-Goals

**Goals:**

- Round-trip normalized tag names on the existing note routes.
- One stored row per name, unique in the database.
- Remove a name in the same transaction when its last link goes away.
- Keep the current single-commit use case.

**Non-Goals:**

- A `relationship` on `NotesORM`.
- A search route, including a server tag search through `tags_notes`. Delete `find_notes_by_query` and the commented `find_notes_by_tag`. Search stays on the client, which filters the loaded note list. `find_notes_by_query` is not on the service or the router. `find_notes_by_tag` is an old in-memory filter over `self._notes` and `has_tag`, which the SQL repository does not have.
- Changing the frontend.

## Decisions

### Return a note record that carries tag names

The repository returns a small dataclass with the note columns plus `tags: list[str]`. The router still builds `NoteResponse` from that object.

`relationship` plus lazy load was rejected. `NotesORM` is a dataclass, and touching `note.tags` after the session closes raises `MissingGreenlet` in async. The HTTP body needs strings, not tag rows.

### Normalize before the repository

Pydantic `Tag` trims and rejects a name that is empty after trim, which produces 422 and no write. A new list normalizer lowercases, drops duplicates, and sorts. Create, replace, and patch drafts store that list. Do not add it to `notes/tags.py`. That file only holds `parse_unique_tags`, which splits a comma string, came in with the training template in `b79a2d3`, and has no callers. Delete the file. The API takes a list, not that string.

The read query orders by `tags.name`, so the response order does not depend on insert order.

### Upsert by name inside the open transaction

Sync loads or inserts `TagsORM` by the normalized name, deletes `tags_notes` rows for that note that are not in the new set, and inserts the missing links. Patch runs sync only when `tags` was sent. The patch loop must not `setattr` `tags` onto `NotesORM`.

A concurrent insert of the same name hits the unique index. Insert the tag in a savepoint. On conflict, roll the savepoint back and select the existing row. The note transaction stays open.

Alternative considered: catch the conflict on the outer transaction. That aborts the note write too.

### Delete a name only when no link remains

After sync, delete tag rows that this write detached and that have no `tags_notes` row left. After deleting a note, do the same for the tags that note used. The note delete already cascades the links. Another note, including another user's note, keeps the row.

### Unique name in the model and in Alembic

`UniqueConstraint` on `TagsORM.name`, and an Alembic unique index with `down_revision = "8f86063b4746"`. Tests load metadata, so the model constraint is what they enforce. Deployed databases get the index from Alembic.

No `owner_id` and no `position`. Isolation is `notes.owner_id` on every note query. Alphabetical order is `ORDER BY tags.name`.

## Risks / Trade-offs

- [Missing `tags` on create or full replace clears tags] → Documented in the spec. The UI always sends the field.
- [Global rows] → Orphan delete counts every link, not only the caller's notes.
- [Duplicate `tags.name` already in a database] → Upgrade fails. The API has never inserted tags. Do not add a data rewrite in this revision.
- [Lowercase storage] → `"Work"` is returned as `"work"`.

## Migration Plan

1. Add the revision. Upgrade creates the unique index. Downgrade drops it.
2. Run the migration before the app that writes tags. The previous app does not read or write tags, so the extra index is safe to apply first.
3. Rollback of the app leaves tag rows unused. Downgrade drops only the index.

## Open Questions

None.
