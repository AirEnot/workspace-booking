import os
from datetime import UTC, datetime, timedelta

import jwt

ACCESS_LIFETIME = timedelta(minutes=30)


def signing_key() -> str:
    key = os.environ.get("JWT_SECRET", "")
    if len(key.encode()) < 32:
        raise RuntimeError("JWT_SECRET должен содержать минимум 32 байта")
    return key


def issue_access_token(user_id: int) -> str:
    return jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(UTC) + ACCESS_LIFETIME},
        signing_key(),
        algorithm="HS256",
    )


def read_user_id(token: str) -> int:
    claims = jwt.decode(
        token, signing_key(), algorithms=["HS256"], options={"require": ["sub", "exp"]}
    )
    subject = claims["sub"]
    if (
        not isinstance(subject, str)
        or not subject.isascii()
        or not subject.isdecimal()
        or len(subject) > 19
    ):
        raise jwt.InvalidTokenError("Invalid subject")
    user_id = int(subject)
    if not 0 < user_id < 2**63:
        raise jwt.InvalidTokenError("Invalid subject")
    return user_id
