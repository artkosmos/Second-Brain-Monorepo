# openspec: t03-feature-modules 3.3
from dataclasses import dataclass
from uuid import UUID

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import TokenPayload, create_refresh_token
from app.core.settings import Settings
from app.modules.auth.errors import InvalidCredentials, UserAlreadyExists
from app.modules.auth.repository import RefreshTokensRepository
from app.modules.users.repository import UsersRepository

_password_hash = PasswordHash.recommended()


@dataclass
class AuthService:
    users: UsersRepository
    refresh_tokens: RefreshTokensRepository
    session: Session

    def register(
        self, email: str, password: str, settings: Settings
    ) -> tuple[int, str]:
        if self.users.get_by_email(email) is not None:
            raise UserAlreadyExists

        hashed_password = _password_hash.hash(password)
        try:
            user = self.users.add(email, hashed_password)
            refresh_token = create_refresh_token(
                TokenPayload(user_id=user.id), settings
            )
            self.refresh_tokens.add(
                refresh_token.jti, user.id, refresh_token.expires_at
            )
            self.session.commit()
        except IntegrityError as error:
            self.session.rollback()
            raise UserAlreadyExists from error
        except Exception:
            self.session.rollback()
            raise

        return user.id, refresh_token.token

    def login(self, email: str, password: str, settings: Settings) -> tuple[int, str]:
        user = self.users.get_by_email(email)
        if user is None or not _password_hash.verify(password, user.hashed_password):
            raise InvalidCredentials

        try:
            refresh_token = create_refresh_token(
                TokenPayload(user_id=user.id), settings
            )
            self.refresh_tokens.add(
                refresh_token.jti, user.id, refresh_token.expires_at
            )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

        return user.id, refresh_token.token

    def refresh(self, user_id: int, old_jti: UUID, settings: Settings) -> str | None:
        try:
            refresh_token = create_refresh_token(
                TokenPayload(user_id=user_id), settings
            )
            rotated = self.refresh_tokens.rotate(
                old_jti=old_jti,
                new_jti=refresh_token.jti,
                user_id=user_id,
                expires_at=refresh_token.expires_at,
            )
            if not rotated:
                self.session.rollback()
                return None
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

        return refresh_token.token

    def logout(self, jti: UUID) -> None:
        try:
            self.refresh_tokens.delete(jti)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
