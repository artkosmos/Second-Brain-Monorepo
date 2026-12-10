# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.3
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import catch_storage_error
from app.modules.auth.models import RefreshTokensORM


def _naive_utc(value: datetime) -> datetime:
    # asyncpg rejects an aware value for TIMESTAMP WITHOUT TIME ZONE.
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


class RefreshTokensRepository(Protocol):
    async def add(
        self, jti: UUID, user_id: int, expires_at: datetime
    ) -> RefreshTokensORM: ...

    async def rotate(
        self, old_jti: UUID, new_jti: UUID, user_id: int, expires_at: datetime
    ) -> bool: ...

    async def delete(self, jti: UUID) -> None: ...


@dataclass
class SqlRefreshTokensRepository:
    session: AsyncSession

    async def add(
        self, jti: UUID, user_id: int, expires_at: datetime
    ) -> RefreshTokensORM:
        with catch_storage_error():
            token = RefreshTokensORM(
                jti=jti,
                user_id=user_id,
                expires_at=_naive_utc(expires_at),
            )
            self.session.add(token)

            return token

    async def rotate(
        self, old_jti: UUID, new_jti: UUID, user_id: int, expires_at: datetime
    ) -> bool:
        with catch_storage_error():
            deleted_jti = await self.session.scalar(
                delete(RefreshTokensORM)
                .where(
                    RefreshTokensORM.jti == old_jti, RefreshTokensORM.user_id == user_id
                )
                .returning(RefreshTokensORM.jti)
            )

            if deleted_jti is None:
                return False

            self.session.add(
                RefreshTokensORM(
                    jti=new_jti,
                    user_id=user_id,
                    expires_at=_naive_utc(expires_at),
                )
            )
            await self.session.flush()

            return True

    async def delete(self, jti: UUID) -> None:
        with catch_storage_error():
            await self.session.execute(
                delete(RefreshTokensORM).where(RefreshTokensORM.jti == jti)
            )
            await self.session.flush()

    async def consume(self, jti: UUID) -> bool:
        with catch_storage_error():
            deleted_jti = await self.session.scalar(
                delete(RefreshTokensORM)
                .where(RefreshTokensORM.jti == jti)
                .returning(RefreshTokensORM.jti)
            )
            await self.session.flush()

            return deleted_jti is not None

    async def delete_garbage(self) -> None:
        with catch_storage_error():
            await self.session.execute(
                delete(RefreshTokensORM).where(
                    RefreshTokensORM.expires_at < _naive_utc(datetime.now(UTC))
                )
            )
            await self.session.flush()
