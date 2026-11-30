# openspec: t03-feature-modules 3.1
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from sqlalchemy.orm import Session

from app.modules.notes.drafts import NoteDraft, NotePatchDraft, NoteUpdateDraft
from app.modules.notes.models import NotesORM
from app.modules.notes.repository import NotesRepository

T = TypeVar("T")


@dataclass
class NotesService:
    repository: NotesRepository
    session: Session

    def get_notes(self, user_id: int) -> list[NotesORM]:
        return self.repository.get_notes(user_id)

    def get_note_by_id(self, id: int, user_id: int) -> NotesORM:
        return self.repository.get_note_by_id(id, user_id)

    def add_note(self, user_id: int, draft: NoteDraft) -> NotesORM:
        return self._commit_write(lambda: self.repository.add_note(user_id, draft))

    def update_note(self, user_id: int, draft: NoteUpdateDraft) -> NotesORM:
        return self._commit_write(lambda: self.repository.update_note(user_id, draft))

    def patch_update_note(
        self, user_id: int, id: int, draft_fields: NotePatchDraft
    ) -> NotesORM:
        return self._commit_write(
            lambda: self.repository.patch_update_note(user_id, id, draft_fields)
        )

    def delete_note(self, user_id: int, id: int) -> None:
        self._commit_write(lambda: self.repository.delete_note(user_id, id))

    def _commit_write(self, write: Callable[[], T]) -> T:
        try:
            result = write()
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return result
