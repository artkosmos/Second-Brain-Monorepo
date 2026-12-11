# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import asdict, dataclass
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import or_, select

from app.core.errors import catch_storage_error, raise_not_found_note_error
from app.modules.notes.drafts import NoteDraft, NotePatchDraft, NoteUpdateDraft
from app.modules.notes.models import NotesORM


class NotesRepository(Protocol):
    async def get_notes(self, user_id: int) -> list[NotesORM]: ...

    async def get_note_by_id(self, id: int, user_id: int) -> NotesORM: ...

    async def add_note(self, user_id: int, draft: NoteDraft) -> NotesORM: ...

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NotesORM: ...

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NotesORM: ...

    async def delete_note(self, user_id: int, id: int) -> None: ...


@dataclass
class SqlNotesRepository:
    session: AsyncSession

    async def get_notes(self, user_id: int) -> list[NotesORM]:
        with catch_storage_error():
            stmt = select(NotesORM).where(NotesORM.owner_id == user_id)
            rows = await self.session.scalars(stmt)

            return list(rows)

    async def get_note_by_id(self, id: int, user_id: int) -> NotesORM:
        with catch_storage_error():
            note = await self.session.get(NotesORM, id)

            if note is None or note.owner_id != user_id:
                raise_not_found_note_error(id)

            return note

    async def add_note(self, user_id: int, draft: NoteDraft) -> NotesORM:
        with catch_storage_error():
            note = NotesORM(title=draft.title, content=draft.content, owner_id=user_id)
            self.session.add(note)
            await self.session.flush()

            return note

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NotesORM:
        with catch_storage_error():
            note = await self.session.get(NotesORM, draft.id)

            if note is None or note.owner_id != user_id:
                raise_not_found_note_error(draft.id)

            note.title = draft.title
            note.content = draft.content
            await self.session.flush()
            await self.session.refresh(note)

            return note

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NotesORM:
        with catch_storage_error():
            note = await self.session.get(NotesORM, id)

            if note is None or note.owner_id != user_id:
                raise_not_found_note_error(id)

            for key, value in asdict(draft_fields).items():
                if value is not None and hasattr(note, key):
                    setattr(note, key, value)

            await self.session.flush()
            await self.session.refresh(note)

            return note

    async def delete_note(self, user_id: int, id: int) -> None:
        with catch_storage_error():
            note = await self.session.get(NotesORM, id)

            if note is None or note.owner_id != user_id:
                raise_not_found_note_error(id)

            await self.session.delete(note)
            await self.session.flush()

    async def find_notes_by_query(
        self, user_id: int, query: str
    ) -> list[NotesORM] | None:
        search_query = query.strip().lower()

        if not search_query:
            return None

        with catch_storage_error():
            stmt = (
                select(NotesORM)
                .select_from(NotesORM)
                .where(
                    NotesORM.owner_id == user_id,
                    or_(
                        NotesORM.title.icontains(search_query),
                        NotesORM.content.icontains(search_query),
                    ),
                )
            )
            result = await self.session.scalars(stmt)

            return list(result)

    # SELECT FROM EXTERNAL TABLE IN DB
    # def find_notes_by_tag(self, tag: str) -> list[NotesORM] | None:
    #     prepared_query = tag.strip().lower()

    #     if not prepared_query:
    #         return None

    #     return [note for note in self._notes if note.has_tag(prepared_query)]
