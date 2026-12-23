# Decision log

## Sources

- Owner, 2026-12-23, task text: add `tags.owner_id` to `users.id`; unique `(owner_id, name)`; keep `tags_notes`; same name for two users is two rows; note JSON stays `tags: string[]`; unused tags of that user are deleted in the same transaction; do not touch another user's tag with the same name.
- Owner, 2026-12-23, migration: drop global unique on `tags.name`; create tags for existing links with the note owner's id; rewire `tags_notes`; add unique `(owner_id, name)`.
- Owner, 2026-12-23, out of scope: `/tags`, rename, server autocomplete, frontend, shared catalog.
- Owner, 2026-12-23, grilling: delete unlinked tags on upgrade; `owner_id` `NOT NULL` and `ON DELETE CASCADE`; same-owner links enforced in the repository; mode `hard`; no extra `tags.owner_id` filter on list and get; keep one `tags_notes` table; one stored `"work"` row per owner shared across that owner's notes.
- Owner, 2026-12-23, rollback: this change updates the previous tags work. Do not support database rollback, name merge on downgrade, or a live rewrite test.
- `backend/src/app/modules/notes/models.py`: `TagsORM` unique `tags_name_key`; `tags_notes` has `note_id` and `tag_id`.
- `backend/src/app/modules/notes/repository.py`: tag lookup by `name` only; unused delete by remaining links.
- `backend/alembic/versions/c4e91a7b2d08_unique_index_on_tags_name.py`: current Alembic head.
- `backend/alembic/versions/3a1afb64b26a_add_users_table.py`: `notes.owner_id` is `NOT NULL` with `ON DELETE CASCADE`.
- `backend/tests/conftest.py`: API tests load tables with `Base.metadata.create_all`.
- `openspec/specs/note-tags/spec.md`: current global-name requirements.
- `openspec/specs/feature-use-cases/spec.md`: a writing use case commits once.

## Decisions

- Change id is `owner-scoped-note-tags`. Execution mode is `hard` because the change migrates data, replaces tag uniqueness, and isolates tags by owner. The owner approved this plan and `hard` mode on 2026-12-23 with «hard подтверждаю».
- `tags.owner_id` references `users.id`, is `NOT NULL`, and uses `ON DELETE CASCADE`. Unique constraint is `tags_owner_id_name_key` on `(owner_id, name)`. Foreign key name is `tags_owner_id_fkey`.
- `tags_notes` stays `(note_id, tag_id)`. No per-user link tables. No `owner_id` on `tags_notes`. A write links a note only to a tag of the same owner.
- One owner stores a given normalized name once. Several notes of that owner share that row through `tags_notes`.
- List and get keep loading the current user's notes and joining tags through `tags_notes`. No extra read filter on `tags.owner_id`.
- Upgrade deletes tag rows that have no link, then requires `owner_id`. `downgrade()` drops the new unique, the foreign key, and `owner_id`. It does not merge names or restore unique `tags.name`. Rollback is unsupported.
- Schema checks stay at the model and Alembic head, as in `persist-note-tags`. No live rewrite test.
- Note create, replace, patch, delete, normalization, alphabetical reads, empty-tag 422, and 404 for another user's note stay as they are.
