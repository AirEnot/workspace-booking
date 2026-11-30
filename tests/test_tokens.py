from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.services.tokens import read_user_id


@pytest.mark.parametrize("case", ["expired", "wrong_key", "missing_exp"])
def test_reject_invalid_access_token(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "test-signing-key-" * 3
    monkeypatch.setenv("JWT_SECRET", secret)
    claims: dict[str, object] = {"sub": "1"}
    if case != "missing_exp":
        claims["exp"] = datetime.now(UTC) + timedelta(
            minutes=-1 if case == "expired" else 30
        )
    token = jwt.encode(
        claims, "other-key-" * 4 if case == "wrong_key" else secret, algorithm="HS256"
    )
    with pytest.raises(jwt.InvalidTokenError):
        read_user_id(token)
