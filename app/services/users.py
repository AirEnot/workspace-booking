from hashlib import scrypt
from hmac import compare_digest
from secrets import token_bytes
from typing import Literal

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.booking import User
from app.repositories.users import UserRepository
from app.schemas.users import Registration, UserResponse


def digest(password: str, salt: bytes) -> bytes:
    return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2)


class UserService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = UserRepository(session)

    def register(
        self, data: Registration, *, role: Literal["user", "admin"] = "user"
    ) -> UserResponse:
        salt = token_bytes(16)
        user = User(
            email=data.email.lower(),
            role=role,
            full_name=data.full_name.strip(),
            password_hash=salt.hex()
            + ":"
            + digest(data.password.get_secret_value(), salt).hex(),
        )
        self.session.add(user)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if (
                getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
                == "users_email_ci"
            ):
                raise HTTPException(409, "email_in_use") from exc
            raise
        return UserResponse.model_validate(user)

    def authenticate(self, email: str, password: str) -> User:
        user = self.users.by_email(email)
        if user and user.is_active:
            salt, sep, expected = user.password_hash.partition(":")
            if sep and compare_digest(
                digest(password, bytes.fromhex(salt)).hex(), expected
            ):
                return user
        raise HTTPException(
            401, "Неверные учётные данные", headers={"WWW-Authenticate": "Bearer"}
        )
