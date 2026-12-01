from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.api.deps import DB, CurrentUser, Owner
from app.schemas.bookings import (
    BookingResponse,
    CreateBooking,
    Interval,
    PaymentResponse,
)
from app.schemas.users import Login, Registration, TokenResponse, UserResponse
from app.services.bookings import BookingService
from app.services.tokens import ACCESS_LIFETIME, issue_access_token
from app.services.users import UserService

router = APIRouter()


@router.get("/users/me")
def me(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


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


@router.post(
    "/bookings/{booking_id}/payments/mock",
    responses={402: {"description": "Демонстрационный отказ банка: payment_declined"}},
)
def pay_booking(
    booking_id: int,
    owner: Owner,
    db: DB,
    outcome: Annotated[
        Literal["approved", "declined"],
        Query(description="Результат демонстрационной попытки оплаты"),
    ] = "approved",
) -> PaymentResponse:
    return BookingService(db).pay(owner, booking_id, decline=outcome == "declined")


@router.get("/bookings/{booking_id}/payment")
def payment_receipt(booking_id: int, owner: Owner, db: DB) -> PaymentResponse:
    return BookingService(db).receipt(owner, booking_id)
