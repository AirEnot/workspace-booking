from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.models.booking import User
from app.schemas.bookings import BookingResponse, CreateBooking, Interval
from app.schemas.users import Login, Registration, TokenResponse, UserResponse
from app.services.bookings import BookingService
from app.services.tokens import ACCESS_LIFETIME, issue_access_token, read_user_id
from app.services.users import UserService

router = APIRouter()
DB = Annotated[Session, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


def current_user_id(
    db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> int:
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
    return user_id


Owner = Annotated[int, Depends(current_user_id)]


@router.post("/auth/register", status_code=201)
def register(data: Registration, db: DB) -> UserResponse:
    return UserService(db).register(data)


@router.post("/auth/login")
def login(data: Login, db: DB, response: Response) -> TokenResponse:
    user = UserService(db).authenticate(data.email, data.password.get_secret_value())
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=issue_access_token(user.id),
        expires_in=int(ACCESS_LIFETIME.total_seconds()),
    )


@router.post("/bookings", status_code=201)
def create_booking(data: CreateBooking, owner: Owner, db: DB) -> BookingResponse:
    return BookingService(db).create(owner, data)


@router.get("/bookings")
def list_bookings(
    owner: Owner,
    db: DB,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[BookingResponse]:
    return BookingService(db).list_owned(owner, limit, offset)


@router.get("/bookings/{booking_id}")
def booking(booking_id: int, owner: Owner, db: DB) -> BookingResponse:
    return BookingService(db).detail(owner, booking_id)


@router.patch("/bookings/{booking_id}")
def move_booking(
    booking_id: int, data: Interval, owner: Owner, db: DB
) -> BookingResponse:
    return BookingService(db).move(owner, booking_id, data)


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, owner: Owner, db: DB) -> BookingResponse:
    return BookingService(db).cancel(owner, booking_id)
