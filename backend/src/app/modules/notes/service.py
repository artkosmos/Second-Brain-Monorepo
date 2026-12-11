# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notes.drafts import NoteDraft, NotePatchDraft, NoteUpdateDraft
from app.modules.notes.models import NotesORM
from app.modules.notes.repository import NotesRepository

T = TypeVar("T")


@dataclass
class NotesService:
    repository: NotesRepository
    session: AsyncSession

    async def get_notes(self, user_id: int) -> list[NotesORM]:
        return await self.repository.get_notes(user_id)

    async def get_note_by_id(self, id: int, user_id: int) -> NotesORM:
        return await self.repository.get_note_by_id(id, user_id)

    async def add_note(self, user_id: int, draft: NoteDraft) -> NotesORM:
        return await self._commit_write(
            lambda: self.repository.add_note(user_id, draft)
        )

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NotesORM:
        return await self._commit_write(
            lambda: self.repository.update_note(user_id, draft)
        )

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NotesORM:
        return await self._commit_write(
            lambda: self.repository.patch_update_note(user_id, id, draft_fields)
        )

    async def delete_note(self, user_id: int, id: int) -> None:
        await self._commit_write(lambda: self.repository.delete_note(user_id, id))

    async def _commit_write(self, write: Callable[[], Awaitable[T]]) -> T:
        async with self.session.begin():
            return await write()
