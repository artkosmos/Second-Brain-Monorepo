# openspec: t03-feature-modules 2.2
from typing import Annotated

from fastapi import Depends

from app.modules.notes.repository import NotesRepository, get_repository

type RepositoryDep = Annotated[NotesRepository, Depends(get_repository)]
