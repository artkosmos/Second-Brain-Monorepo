# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
# openspec: persist-note-tags 1.3
# openspec: persist-note-tags 3.1
# openspec: persist-note-tags 3.3
# openspec: owner-scoped-note-tags 2.1
# openspec: owner-scoped-note-tags final-review
# openspec: owner-scoped-note-tags reuse-cleanup-race
# openspec: owner-scoped-note-tags insert-order-deadlock
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Protocol

from sqlalchemy import ColumnElement, delete, or_, select
from sqlalchemy.engine import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import catch_storage_error, raise_not_found_note_error
from app.modules.notes.models import NotesORM, TagsORM, TagsToNoteORM
from app.modules.notes.types import (
    NoteDraft,
    NotePatchDraft,
    NoteRecord,
    NoteUpdateDraft,
)

_TAG_OWNER_NAME_UNIQUE = "tags_owner_id_name_key"


def _is_tag_owner_name_unique_conflict(error: IntegrityError) -> bool:
    # openspec: owner-scoped-note-tags insert-order-deadlock
    pending: list[BaseException | None] = [error, error.orig]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if getattr(current, "constraint_name", None) == _TAG_OWNER_NAME_UNIQUE:
            return True
        pending.append(current.__cause__)
        orig = getattr(current, "orig", None)
        if isinstance(orig, BaseException):
            pending.append(orig)
    return False


class NotesRepository(Protocol):
    async def get_notes(self, user_id: int) -> list[NoteRecord]: ...

    async def get_note_by_id(self, id: int, user_id: int) -> NoteRecord: ...

    async def add_note(self, user_id: int, draft: NoteDraft) -> NoteRecord: ...

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NoteRecord: ...

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NoteRecord: ...

    async def delete_note(self, user_id: int, id: int) -> None: ...


def _note_record(note: NotesORM, tags: list[str]) -> NoteRecord:
    # openspec: persist-note-tags 3.1
    return NoteRecord(
        id=note.id,
        title=note.title,
        content=note.content,
        owner_id=note.owner_id,
        created_at=note.created_at,
        updated_at=note.updated_at,
        tags=tags,
    )


def _records_from_rows(
    rows: Sequence[Row[NotesORM, str | None]],
) -> list[NoteRecord]:
    # openspec: persist-note-tags 3.1
    records: dict[int, NoteRecord] = {}
    for note, tag_name in rows:
        record = records.get(note.id)
        if record is None:
            record = _note_record(note, [])
            records[note.id] = record
        if tag_name is not None:
            record.tags.append(tag_name)
    return list(records.values())


@dataclass
class SqlNotesRepository:
    session: AsyncSession

    async def get_notes(self, user_id: int) -> list[NoteRecord]:
        # openspec: persist-note-tags 3.1
        with catch_storage_error():
            return await self._load_notes(NotesORM.owner_id == user_id)

    async def get_note_by_id(self, id: int, user_id: int) -> NoteRecord:
        # openspec: persist-note-tags 3.1
        with catch_storage_error():
            return await self._load_owned_note(id, user_id)

    async def add_note(self, user_id: int, draft: NoteDraft) -> NoteRecord:
        # openspec: persist-note-tags 3.1
        # openspec: owner-scoped-note-tags 2.1
        with catch_storage_error():
            note = NotesORM(title=draft.title, content=draft.content, owner_id=user_id)
            self.session.add(note)
            await self.session.flush()
            await self._sync_tags(note.id, note.owner_id, draft.tags)

            return await self._load_owned_note(note.id, user_id)

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NoteRecord:
        # openspec: persist-note-tags 3.1
        # openspec: owner-scoped-note-tags 2.1
        with catch_storage_error():
            note = await self._owned_note(draft.id, user_id)
            note.title = draft.title
            note.content = draft.content
            await self.session.flush()
            await self._sync_tags(note.id, note.owner_id, draft.tags)

            return await self._load_owned_note(note.id, user_id)

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NoteRecord:
        # openspec: persist-note-tags 3.1
        # openspec: persist-note-tags 3.2
        # openspec: owner-scoped-note-tags 2.1
        with catch_storage_error():
            note = await self._owned_note(id, user_id)

            for key, value in asdict(draft_fields).items():
                if key == "tags":
                    continue
                if value is not None and hasattr(note, key):
                    setattr(note, key, value)

            await self.session.flush()
            if draft_fields.tags is not None:
                await self._sync_tags(note.id, note.owner_id, draft_fields.tags)

            return await self._load_owned_note(note.id, user_id)

    async def delete_note(self, user_id: int, id: int) -> None:
        # openspec: persist-note-tags 3.3
        with catch_storage_error():
            note = await self._owned_note(id, user_id)
            used_tag_ids = set(
                await self.session.scalars(
                    select(TagsToNoteORM.tag_id).where(TagsToNoteORM.note_id == note.id)
                )
            )
            await self.session.delete(note)
            await self.session.flush()
            await self._delete_unused_tags(used_tag_ids)

    async def _owned_note(self, note_id: int, user_id: int) -> NotesORM:
        # openspec: persist-note-tags 3.1
        note = await self.session.get(NotesORM, note_id)
        if note is None or note.owner_id != user_id:
            raise_not_found_note_error(note_id)

        return note

    async def _load_notes(self, *criteria: ColumnElement[bool]) -> list[NoteRecord]:
        # openspec: persist-note-tags 3.1
        stmt = (
            select(NotesORM, TagsORM.name)
            .outerjoin(TagsToNoteORM, TagsToNoteORM.note_id == NotesORM.id)
            .outerjoin(TagsORM, TagsORM.id == TagsToNoteORM.tag_id)
            .where(*criteria)
            .order_by(NotesORM.id, TagsORM.name)
        )
        result = await self.session.execute(stmt)

        return _records_from_rows(result.all())

    async def _load_owned_note(self, note_id: int, user_id: int) -> NoteRecord:
        # openspec: persist-note-tags 3.1
        records = await self._load_notes(
            NotesORM.id == note_id,
            NotesORM.owner_id == user_id,
        )
        if not records:
            raise_not_found_note_error(note_id)

        return records[0]

    async def _sync_tags(self, note_id: int, owner_id: int, names: list[str]) -> None:
        # openspec: persist-note-tags 3.1
        # openspec: persist-note-tags 3.3
        # openspec: owner-scoped-note-tags 2.1
        # openspec: owner-scoped-note-tags reuse-cleanup-race
        # openspec: owner-scoped-note-tags insert-order-deadlock
        previous_tag_ids = set(
            await self.session.scalars(
                select(TagsToNoteORM.tag_id).where(TagsToNoteORM.note_id == note_id)
            )
        )
        await self._lock_tags_for_sync(owner_id, names, previous_tag_ids)
        tag_ids: list[int] = []
        # Insert missing names in sorted order so concurrent reverse-order
        # writes take unique-index locks in the same sequence.
        for name in sorted(names):
            tag_ids.append((await self._get_or_insert_tag(owner_id, name)).id)

        if tag_ids:
            await self.session.execute(
                delete(TagsToNoteORM).where(
                    TagsToNoteORM.note_id == note_id,
                    TagsToNoteORM.tag_id.not_in(tag_ids),
                )
            )
        else:
            await self.session.execute(
                delete(TagsToNoteORM).where(TagsToNoteORM.note_id == note_id)
            )

        linked = set(
            await self.session.scalars(
                select(TagsToNoteORM.tag_id).where(TagsToNoteORM.note_id == note_id)
            )
        )
        for tag_id in tag_ids:
            if tag_id not in linked:
                self.session.add(TagsToNoteORM(note_id=note_id, tag_id=tag_id))
                linked.add(tag_id)
        await self.session.flush()
        await self._delete_unused_tags(previous_tag_ids - set(tag_ids))

    async def _delete_unused_tags(self, tag_ids: set[int]) -> None:
        # openspec: persist-note-tags 3.3
        # openspec: owner-scoped-note-tags 2.2
        # openspec: owner-scoped-note-tags final-review
        if not tag_ids:
            return

        await self.session.execute(
            select(TagsORM.id)
            .where(TagsORM.id.in_(tag_ids))
            .order_by(TagsORM.id)
            .with_for_update()
        )

        still_linked = set(
            await self.session.scalars(
                select(TagsToNoteORM.tag_id).where(TagsToNoteORM.tag_id.in_(tag_ids))
            )
        )
        unused = tag_ids - still_linked
        if not unused:
            return

        await self.session.execute(delete(TagsORM).where(TagsORM.id.in_(unused)))

    async def _lock_tags_for_sync(
        self, owner_id: int, names: list[str], previous_tag_ids: set[int]
    ) -> None:
        # openspec: owner-scoped-note-tags reuse-cleanup-race
        filters: list[ColumnElement[bool]] = []
        if names:
            filters.append((TagsORM.owner_id == owner_id) & TagsORM.name.in_(names))
        if previous_tag_ids:
            filters.append(TagsORM.id.in_(previous_tag_ids))
        if not filters:
            return

        await self.session.execute(
            select(TagsORM.id)
            .where(or_(*filters))
            .order_by(TagsORM.id)
            .with_for_update()
        )

    async def _locked_tag(self, owner_id: int, name: str) -> TagsORM | None:
        # openspec: owner-scoped-note-tags reuse-cleanup-race
        return await self.session.scalar(
            select(TagsORM)
            .where(
                TagsORM.owner_id == owner_id,
                TagsORM.name == name,
            )
            .with_for_update()
        )

    async def _get_or_insert_tag(self, owner_id: int, name: str) -> TagsORM:
        # openspec: persist-note-tags 3.1
        # openspec: owner-scoped-note-tags 2.1
        # openspec: owner-scoped-note-tags reuse-cleanup-race
        # openspec: owner-scoped-note-tags insert-order-deadlock
        # Retry until a row is locked or inserted. A unique conflict on
        # tags_owner_id_name_key whose locked reload finds no row means
        # cleanup deleted the winner; try again instead of stopping after a
        # fixed attempt count. Other integrity errors are re-raised.
        while True:
            existing = await self._locked_tag(owner_id, name)
            if existing is not None:
                return existing

            try:
                async with self.session.begin_nested():
                    tag = TagsORM(name=name, owner_id=owner_id)
                    self.session.add(tag)
                    await self.session.flush()
            except IntegrityError as error:
                if not _is_tag_owner_name_unique_conflict(error):
                    raise
                conflict = await self._locked_tag(owner_id, name)
                if conflict is not None:
                    return conflict
                continue

            return tag
