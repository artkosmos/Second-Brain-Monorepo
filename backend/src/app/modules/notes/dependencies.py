# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
from typing import Annotated

from fastapi import Depends

from app.core.db import SessionDep
from app.modules.notes.repository import SqlNotesRepository
from app.modules.notes.service import NotesService


def get_notes_service(session: SessionDep) -> NotesService:
    repository = SqlNotesRepository(session)
    return NotesService(repository, session)


type ServiceDep = Annotated[NotesService, Depends(get_notes_service)]
