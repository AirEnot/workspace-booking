from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.bookings import BookingResponse, CreateBooking, Interval
from app.schemas.users import Registration, UserResponse
from app.services.bookings import BookingService
from app.services.users import UserService

router = APIRouter()
DB = Annotated[Session, Depends(get_session)]
basic = HTTPBasic()


def current_user_id(
    db: DB, credentials: Annotated[HTTPBasicCredentials, Depends(basic)]
) -> int:
    return UserService(db).authenticate(credentials.username, credentials.password).id


Owner = Annotated[int, Depends(current_user_id)]


@router.post("/auth/register", status_code=201)
def register(data: Registration, db: DB) -> UserResponse:
    return UserService(db).register(data)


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
