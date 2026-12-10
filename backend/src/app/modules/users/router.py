# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.2
# openspec: t21-async-sqlalchemy 2.1
from fastapi import APIRouter, HTTPException

from app.core.security import TokenPayloadDep
from app.modules.users.dependencies import UsersServiceDep
from app.modules.users.schemas import UserResponse

router = APIRouter(prefix="/user", tags=["User 🧑"])


@router.get("/me", summary="Current user 🧑")
async def me(payload: TokenPayloadDep, service: UsersServiceDep) -> UserResponse:
    user = await service.get_by_id(payload["user_id"])
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return UserResponse.model_validate(user)
