# openspec: t03-feature-modules 2.2
from typing import Annotated

from fastapi import Depends

from app.modules.auth.repository import RefreshTokensRepository, get_repository

type RefreshTokensRepositoryDep = Annotated[
    RefreshTokensRepository, Depends(get_repository)
]
