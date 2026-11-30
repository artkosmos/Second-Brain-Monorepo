# openspec: t03-feature-modules 2.2
from fastapi import APIRouter

from app.modules.users.dependencies import CurrentUserDep
from app.modules.users.schemas import UserResponse

router = APIRouter(prefix="/user", tags=["User 🧑"])


@router.get("/me", summary="Current user 🧑")
async def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)
