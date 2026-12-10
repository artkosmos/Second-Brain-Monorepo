# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import dataclass, field
from types import TracebackType
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.modules.notes.drafts import NoteDraft, NotePatchDraft, NoteUpdateDraft
from app.modules.notes.models import NotesORM
from app.modules.notes.repository import NotesRepository
from app.modules.notes.service import NotesService


@dataclass
class _Begin:
    events: list[str]

    async def __aenter__(self) -> _Begin:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        self.events.append("rollback" if exc_type is not None else "commit")
        return False


@dataclass
class FakeSession:
    events: list[str] = field(default_factory=list)

    def begin(self) -> _Begin:
        return _Begin(self.events)


class FakeNotesRepository:
    def __init__(self, calls: list[str], error: Exception | None = None) -> None:
        self.calls = calls
        self.error = error

    async def get_notes(self, user_id: int) -> list[NotesORM]:
        return []

    async def get_note_by_id(self, id: int, user_id: int) -> NotesORM:
        raise NotFoundError(f"Note with id {id} was not found")

    async def add_note(self, user_id: int, draft: NoteDraft) -> NotesORM:
        self.calls.append("add_note")
        if self.error is not None:
            raise self.error
        return NotesORM(title=draft.title, content=draft.content, owner_id=user_id)

    async def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NotesORM:
        self.calls.append("update_note")
        if self.error is not None:
            raise self.error
        return NotesORM(title=draft.title, content=draft.content, owner_id=user_id)

    async def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NotesORM:
        raise NotFoundError(f"Note with id {id} was not found")

    async def delete_note(self, user_id: int, id: int) -> None:
        return None


def _service(repository: NotesRepository, session: FakeSession) -> NotesService:
    return NotesService(repository, cast(AsyncSession, session))


@pytest.mark.asyncio
async def test_add_note_commits_once_without_rollback() -> None:
    events: list[str] = []
    session = FakeSession(events)
    repository = FakeNotesRepository(events)
    draft = NoteDraft(title="Test", content="Content")

    await _service(repository, session).add_note(1, draft)

    assert events == ["add_note", "commit"]


@pytest.mark.asyncio
async def test_repository_not_found_rolls_back_without_commit() -> None:
    events: list[str] = []
    session = FakeSession(events)
    error = NotFoundError("Note with id 1 was not found")
    repository = FakeNotesRepository(events, error=error)
    draft = NoteDraft(title="Test", content="Content")

    with pytest.raises(NotFoundError) as raised:
        await _service(repository, session).add_note(1, draft)

    assert raised.value is error
    assert events == ["add_note", "rollback"]
