# openspec: t03-feature-modules 3.3
# openspec: t21-async-sqlalchemy 2.1
from dataclasses import dataclass
from uuid import UUID

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import TokenPayload, create_refresh_token
from app.core.settings import Settings
from app.modules.auth.errors import InvalidCredentials, UserAlreadyExists
from app.modules.auth.repository import RefreshTokensRepository
from app.modules.users.repository import UsersRepository

_password_hash = PasswordHash.recommended()


class _RefreshNotRotated(Exception):
    pass


@dataclass
class AuthService:
    users: UsersRepository
    refresh_tokens: RefreshTokensRepository
    session: AsyncSession

    async def register(
        self, email: str, password: str, settings: Settings
    ) -> tuple[int, str]:
        hashed_password = _password_hash.hash(password)
        try:
            async with self.session.begin():
                if await self.users.get_by_email(email) is not None:
                    raise UserAlreadyExists

                user = await self.users.add(email, hashed_password)
                refresh_token = create_refresh_token(
                    TokenPayload(user_id=user.id), settings
                )
                await self.refresh_tokens.add(
                    refresh_token.jti, user.id, refresh_token.expires_at
                )
        except IntegrityError as error:
            raise UserAlreadyExists from error

        return user.id, refresh_token.token

    async def login(
        self, email: str, password: str, settings: Settings
    ) -> tuple[int, str]:
        async with self.session.begin():
            user = await self.users.get_by_email(email)
            if user is None or not _password_hash.verify(
                password, user.hashed_password
            ):
                raise InvalidCredentials

            refresh_token = create_refresh_token(
                TokenPayload(user_id=user.id), settings
            )
            await self.refresh_tokens.add(
                refresh_token.jti, user.id, refresh_token.expires_at
            )

        return user.id, refresh_token.token

    async def refresh(
        self, user_id: int, old_jti: UUID, settings: Settings
    ) -> str | None:
        try:
            async with self.session.begin():
                refresh_token = create_refresh_token(
                    TokenPayload(user_id=user_id), settings
                )
                rotated = await self.refresh_tokens.rotate(
                    old_jti=old_jti,
                    new_jti=refresh_token.jti,
                    user_id=user_id,
                    expires_at=refresh_token.expires_at,
                )
                if not rotated:
                    raise _RefreshNotRotated
        except _RefreshNotRotated:
            return None

        return refresh_token.token

    async def logout(self, jti: UUID) -> None:
        async with self.session.begin():
            await self.refresh_tokens.delete(jti)
