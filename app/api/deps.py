from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models.booking import User
from app.repositories.catalog import CatalogRepository
from app.services.catalog import CatalogService
from app.services.tokens import read_user_id


def get_catalog_service(
    session: Annotated[Session, Depends(get_session)],
) -> CatalogService:
    return CatalogService(CatalogRepository(session))


DB = Annotated[Session, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


def current_user(
    db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> User:
    unauthorized = HTTPException(
        401,
        "Требуется действующий access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        user_id = read_user_id(credentials.credentials)
    except InvalidTokenError as exc:
        raise unauthorized from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_user_id(user: CurrentUser) -> int:
    return user.id


def require_admin(user: CurrentUser) -> None:
    if user.role != "admin":
        raise HTTPException(403, "admin_required")


Owner = Annotated[int, Depends(current_user_id)]
