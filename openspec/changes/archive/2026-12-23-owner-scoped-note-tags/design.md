# Design

## Context

See proposal.md for why. `TagsORM` stores `name` with unique constraint `tags_name_key`. `SqlNotesRepository._get_or_insert_tag` selects by `TagsORM.name` only. `_delete_unused_tags` drops a tag when no `tags_notes` row remains, including a link from another user. Alembic head is `c4e91a7b2d08`. API tests load `Base.metadata.create_all`. `notes.owner_id` is `NOT NULL` with `notes_owner_id_fkey` and `ON DELETE CASCADE`. `tags_notes` is `(note_id, tag_id)` with cascade from both sides. Note list and get already filter `notes.owner_id`.

## Goals / Non-Goals

**Goals:**

- One stored tag row per `(owner_id, name)`.
- Tag lookup, insert, and unused-row delete scoped to the note owner.
- A data migration that splits shared names.
- Keep the current single-commit notes write and the current note JSON.

**Non-Goals:**

- A `relationship` on `NotesORM`.
- Filtering list and get by `tags.owner_id`. Reads keep the current join through `tags_notes`.
- A database trigger that checks `notes.owner_id = tags.owner_id`.
- Changing frontend tag handling.
- A supported downgrade, a merge of per-owner names, and a live rewrite test.

## Decisions

### Put `owner_id` on `tags`, leave `tags_notes` unchanged

`TagsORM` gains `owner_id` with `ForeignKey("users.id", ondelete="CASCADE")` and unique `(owner_id, name)`. Constraint name: `tags_owner_id_name_key`. Foreign key name: `tags_owner_id_fkey`. `tags_notes` stays `(note_id, tag_id)`.

A separate link table per user was rejected. Users appear at registration, so that design needs dynamic DDL and dynamic SQL. One `tags_notes` table matches `notes` and `tags`: rows of every user share the table, and ownership comes from the note and the tag.

`owner_id` on `tags_notes` was rejected. It would copy the owner already stored on the note and on the tag.

### Resolve tags by owner and name

`_sync_tags` and `delete_note` already know the note. Pass `note.owner_id` into tag lookup. `_get_or_insert_tag(owner_id, name)` selects `TagsORM.owner_id == owner_id` and `TagsORM.name == name`. Insert sets both columns. A concurrent insert of the same pair still uses a savepoint, then reloads by `(owner_id, name)`.

The write attaches the note only to tags returned for that owner. That is the same-owner link rule.

List and get stay as they are: load notes for the current user, outer-join `tags_notes` and `tags`, order names by `tags.name`.

### Delete an unused tag only for that owner

`_delete_unused_tags` still deletes a candidate id when no `tags_notes` row references it. After the split, that id belongs to one owner, so another user's `"work"` is a different id and is left alone.

### Rewrite existing rows in one Alembic revision

`down_revision = "c4e91a7b2d08"`. Upgrade order:

1. Drop `tags_name_key`.
2. Add nullable `tags.owner_id`.
3. For each distinct `(notes.owner_id, tags.id)` that appears in `tags_notes` joined to `notes`, insert a new tag with that owner, the same `name`, and the original `created_at`. Point those `tags_notes` rows at the new tag id.
4. Delete every tag whose `owner_id` is still null, including unused originals and tags that never had a link.
5. Set `owner_id` `NOT NULL`, add `tags_owner_id_fkey`, add `tags_owner_id_name_key`.

Always inserting new owned rows keeps the rewrite uniform when one old tag is linked to notes of several owners.

`downgrade()` drops `tags_owner_id_name_key`, `tags_owner_id_fkey`, and `owner_id`. It does not merge rows and does not restore `tags_name_key`. Rollback of this revision is unsupported.

### Check the schema the same way as the previous tags change

Keep a model assertion for unique `(owner_id, name)`. Point the Alembic head test at the new revision and assert that upgrade adds `owner_id` and unique `(owner_id, name)`. Do not add a live database rewrite test. API tests still use `create_all`; they must count `"work"` per owner, and two users together must produce two rows.

## Risks / Trade-offs

- [Unlinked tags disappear on upgrade] → Spec requires that delete. The API already removes unused tags after each write.
- [Downgrade unsupported] → After two owners store the same name, unique `tags.name` cannot return without a merge this change does not do.
- [Same-owner links live in application code] → Writes resolve tags by the note owner. Reads stay behind `notes.owner_id`.
- [`create_all` hides Alembic] → The model constraint is what API tests enforce. The revision is checked as the Alembic head, as in the previous tags change.

## Migration Plan

1. Deploy the revision, then the app that writes `owner_id` on tags. The previous app inserts tags by name only and would fail `NOT NULL` after upgrade, so ship them together or stop writes during the revision.
2. Do not roll this revision back.

## Open Questions

None.
