# Tasks

## 1. Note tag contract

- [x] 1.1 Add `tags` to `NoteCreate`, `NoteUpdate`, `NotePatch`, and `NoteResponse`. Default create and replace to an empty list. Patch uses `None` when the field is absent. Drafts carry the normalized list, and patch keeps `None` when `model_dump(exclude_unset=True)` has no `tags` key. Add a list normalizer that trims, lowercases, collapses duplicates, and sorts. Do not put it in `notes/tags.py` and do not call `parse_unique_tags`. Covers scenarios "Case and surrounding space collapse", "Input order is not preserved", and "Whitespace-only tag" at the schema and normalizer. Verify with `cd backend && uv run pytest tests/test_note_tags.py -q && uv run ruff check . && uv run mypy`.

- [x] 1.2 Delete `backend/src/app/modules/notes/tags.py`. Its only function, `parse_unique_tags`, splits a comma-separated string, arrived with the training template in commit `b79a2d3`, and has no callers. The API takes a list of tag names, not that string. This removes dead code and covers no note-tags scenario. Verify `rg -n "parse_unique_tags" backend` finds nothing and `test -f backend/src/app/modules/notes/tags.py` fails.

- [x] 1.3 Delete `find_notes_by_query` and the commented `find_notes_by_tag` from `backend/src/app/modules/notes/repository.py`, and drop the `or_` import if nothing else uses it. `find_notes_by_query` is not on the service or the router. The frontend filters the loaded list on the client. `find_notes_by_tag` is fully commented: an old in-memory filter over `self._notes` and `has_tag`, which the SQL repository does not have. This removes dead code and covers no note-tags scenario. Verify `rg -n "find_notes_by_query|find_notes_by_tag" backend` finds nothing and `cd backend && uv run ruff check . && uv run mypy`.

## 2. Unique tag name

- [x] 2.1 Add `UniqueConstraint` on `TagsORM.name` and an Alembic revision with `down_revision = "8f86063b4746"` that creates and drops that unique index. No `owner_id` and no `position` column. Covers the storage rule behind scenario "Two notes share one name". Verify the new revision is the only Alembic head with `cd backend && uv run alembic heads`, and verify existing notes tests still pass with `cd backend && uv run pytest tests/api/test_api.py -q`.

## 3. Persist and read tags

- [x] 3.1 Return a note record with `tags: list[str]` from the repository. On create and full replace, sync `tags` and `tags_notes` inside the open transaction: get or insert by name, replace that note's links, and use a savepoint when the unique name conflicts. Read list and get with names ordered by `tags.name`. Do not add a `relationship` on `NotesORM`. Wire the service and the note routes. Covers scenarios "List and get return the saved tags", "Create without tags returns an empty list", "Case and surrounding space collapse", "Input order is not preserved", "Full replace swaps the names", "Full replace without tags clears them", "Two notes share one name", "Another user cannot read the note", and "Whitespace-only tag". Verify with `cd backend && uv run pytest tests/api/test_api.py tests/test_note_tags.py -q && uv run ruff check . && uv run mypy`.

- [x] 3.2 Run tag sync on patch only when `tags` is not `None`. Do not copy `tags` onto `NotesORM` with `setattr`. Covers scenarios "Patching the title keeps tags" and "An empty tag list clears tags". Verify with `cd backend && uv run pytest tests/api/test_api.py -q && uv run ruff check . && uv run mypy`.

- [x] 3.3 After a tag sync or a note delete, delete a tag row that has no `tags_notes` link left, including when the remaining link belongs to another user. A failed replace leaves the previous tags committed. Covers scenarios "The last link removes the name", "Another note keeps the name", "Another user's link keeps the name", and "A failed replace keeps the previous tags". Verify with `cd backend && uv run pytest tests/api/test_api.py -q && uv run ruff check . && uv run mypy`.

## Workflow follow-up

- After a clean final review, archive this change before any feature pull request.
