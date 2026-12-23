# Tasks

## 1. Per-owner tag schema

- [x] 1.1 Add `owner_id` to `TagsORM` with `ForeignKey("users.id", ondelete="CASCADE")`. Replace `UniqueConstraint("name", name="tags_name_key")` with unique `(owner_id, name)` named `tags_owner_id_name_key`. Leave `tags_notes` as `(note_id, tag_id)`. Update `backend/tests/test_tags_name_unique.py` so the model assertion expects the new unique pair and no longer expects unique `name` alone. Covers the storage rule behind scenarios "Two notes share one name" and "Two users store the same name independently". Repository writes still omit `owner_id` until task 2.1, so do not run the API suite or `mypy` here. Verify with `cd backend && uv run pytest tests/test_tags_name_unique.py -q && uv run ruff check .`.

- [x] 1.2 Add an Alembic revision with `down_revision = "c4e91a7b2d08"` that follows the upgrade order in `design.md`: drop `tags_name_key`, add nullable `owner_id`, insert owned tags from existing links, rewire `tags_notes`, delete tags whose `owner_id` is still null, set `NOT NULL`, add `tags_owner_id_fkey` and `tags_owner_id_name_key`. `downgrade()` drops the new unique, the foreign key, and `owner_id`, and does not merge rows or restore `tags_name_key`. Update `tests/test_tags_name_unique.py` so the Alembic head is the new revision and upgrade adds `owner_id` plus unique `(owner_id, name)`. Do not add a live rewrite test. Covers scenarios "Upgrade splits a shared name" and "Upgrade drops a tag with no links" at the revision text. Verify the new revision is the only Alembic head with `cd backend && uv run alembic heads`, and run `uv run pytest tests/test_tags_name_unique.py -q && uv run ruff check . && uv run mypy`.

## 2. Owner-scoped tag writes

- [ ] 2.1 Pass the note `owner_id` into tag sync. Look up and insert by `(owner_id, name)`. Keep the savepoint reload on unique conflict, keyed by that pair. Attach the note only to tags resolved for that owner. Leave list and get joins unchanged. Update `_count_tag_name` helpers and `test_unique_name_conflict_reuses_the_existing_row` so counts and reloads are per owner. Covers scenarios "List and get return the saved tags", "Two notes share one name", "Two users store the same name independently", and "Another user cannot read the note". Verify with `cd backend && uv run pytest tests/api/test_api.py tests/test_note_tags.py -q && uv run ruff check . && uv run mypy`.

- [ ] 2.2 Keep unused-tag delete on tag ids detached by that write or note delete. After the split those ids belong to one owner. Update `test_another_users_link_keeps_the_name` and `test_deleting_a_note_keeps_another_users_name` so two users start with two `"work"` rows, and clearing or deleting one user's note leaves the other owner's row. Keep same-owner cleanup tests. Covers scenarios "The last link removes the name", "Another note keeps the name", "Another user's link keeps the name", "Deleting a note keeps another user's name", and "A failed replace keeps the previous tags". Verify with `cd backend && uv run pytest tests/api/test_api.py -q && uv run ruff check . && uv run mypy`.

## Workflow follow-up

- After a clean final review, archive this change before any feature pull request.
