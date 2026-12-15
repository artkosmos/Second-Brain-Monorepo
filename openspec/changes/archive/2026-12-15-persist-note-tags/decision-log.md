# Decision log

## Sources

- Owner, 2026-12-15, on search: client filter, no new endpoint.
- Owner, 2026-12-15, on names: trim, lowercase, collapse duplicates.
- Owner, 2026-12-15, on order: return names alphabetically. Do not add `position`.
- Owner, 2026-12-15, on writes: create and full replace set the whole list. A missing `tags` field means empty. Patch changes tags only when the field is present. An empty list clears them.
- Owner, 2026-12-15, on ownership: one global `tags` row per name. No `owner_id`. Visibility stays on `notes.owner_id`.
- Owner, 2026-12-15, on unused names: delete the tag row when no link remains.
- `backend/src/app/modules/notes/schemas.py`: `Tag` trims and requires at least one character. `tags` on the note bodies is commented out.
- `backend/src/app/modules/notes/models.py`: `NotesORM` is a `MappedAsDataclass`. `tags_notes` has only `note_id` and `tag_id`.
- `backend/alembic/versions/8f86063b4746_restore_authenticated_grants.py`: current Alembic head.
- `openspec/specs/feature-use-cases/spec.md`: a writing use case commits once. A repository method does not commit.
- `backend/tests/conftest.py`: API tests load tables with `Base.metadata.create_all`.

## Decisions

- Change id is `persist-note-tags`. Execution mode is `hard` because the note JSON contract changes and the change adds a schema revision. The owner approved this plan and `hard` mode on 2026-12-15 with «да, режим hard approved».
- No `/tags` route and no server search. The existing client filter uses tags returned on the note.
- Stored names are trimmed and lowercased. Duplicates collapse. Reads return names in ascending order. Input order is not stored.
- Create and full replace replace the whole set. An omitted `tags` field is an empty list. Patch leaves tags unchanged when the field is absent and replaces them when it is present.
- A tag that is empty after trim is a 422, and the note is not written. This follows the existing `Tag` constraint.
- `tags.name` is unique across all users. Notes stay private through `notes.owner_id`.
- A name with no remaining link is deleted in that same write. A link from any note, including another user's note, keeps the row.
- The repository returns a note record that includes `tags`. `NotesORM` grows no `relationship`. A conflicting insert of the same name uses a savepoint and then reloads the existing row, so the note transaction is not aborted.
- Tag inserts, link changes, and tag deletes happen inside the one `session.begin()` the notes use case already opens.
