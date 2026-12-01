from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models.booking import Booking, Payment
from app.repositories.bookings import BookingRepository
from app.schemas.bookings import (
    BookingResponse,
    CreateBooking,
    Interval,
    PaymentResponse,
)


def price(rate: Decimal, interval: Interval) -> Decimal:
    seconds = int((interval.ends_at - interval.starts_at).total_seconds())
    return (rate * seconds / 3600).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class BookingService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.bookings = BookingRepository(session)

    def save(self, booking: Booking) -> BookingResponse:
        try:
            self.session.flush()
            response = BookingResponse.model_validate(booking)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if (
                getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
                == "booking_overlap"
            ):
                raise HTTPException(409, "booking_overlap") from exc
            raise
        return response

    def create(self, user_id: int, data: CreateBooking) -> BookingResponse:
        room = self.bookings.active_room(data.room_id)
        if room is None:
            raise HTTPException(404, "room_not_found")
        booking = Booking(
            user_id=user_id,
            room_id=room.id,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            hourly_rate_at_booking=room.hourly_rate,
            total_amount=price(room.hourly_rate, data),
        )
        self.session.add(booking)
        return self.save(booking)

    def owned(self, user_id: int, booking_id: int, lock: bool = False) -> Booking:
        booking = self.bookings.owned(booking_id, user_id, lock)
        if booking is None:
            raise HTTPException(404, "booking_not_found")
        return booking

    def detail(self, user_id: int, booking_id: int) -> BookingResponse:
        return BookingResponse.model_validate(self.owned(user_id, booking_id))

    def list_owned(
        self, user_id: int, limit: int, offset: int
    ) -> list[BookingResponse]:
        return [
            BookingResponse.model_validate(b)
            for b in self.bookings.list_owned(user_id, limit, offset)
        ]

    def move(self, user_id: int, booking_id: int, data: Interval) -> BookingResponse:
        booking = self.owned(user_id, booking_id, lock=True)
        if booking.status != "pending" or booking.starts_at <= datetime.now(UTC):
            raise HTTPException(409, "booking_cannot_be_moved")
        if self.bookings.active_room(booking.room_id) is None:
            raise HTTPException(409, "room_unavailable")
        booking.starts_at, booking.ends_at = data.starts_at, data.ends_at
        booking.total_amount = price(booking.hourly_rate_at_booking, data)
        return self.save(booking)

    def cancel(self, user_id: int, booking_id: int) -> BookingResponse:
        booking = self.owned(user_id, booking_id, lock=True)
        try:
            self.bookings.cancel(booking.id)
            self.session.refresh(booking)
            return self.save(booking)
        except DBAPIError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "WB002":
                raise HTTPException(409, "booking_already_started") from exc
            raise

    def pay(
        self, user_id: int, booking_id: int, *, decline: bool = False
    ) -> PaymentResponse:
        booking = self.owned(user_id, booking_id, lock=True)
        if booking.status == "cancelled":
            raise HTTPException(409, "booking_not_payable")
        existing = self.bookings.payment(booking.id)
        if existing is not None:
            return PaymentResponse.model_validate(existing)
        if booking.status != "pending" or booking.starts_at <= datetime.now(UTC):
            raise HTTPException(409, "booking_not_payable")
        if decline:
            raise HTTPException(402, "payment_declined")
        payment = Payment(
            booking_id=booking.id, amount=booking.total_amount, status="paid"
        )
        self.session.add(payment)
        try:
            self.session.flush()
            result = PaymentResponse.model_validate(payment)
            self.session.commit()
            return result
        except DBAPIError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "WB001":
                raise HTTPException(409, "booking_not_payable") from exc
            raise

    def receipt(self, user_id: int, booking_id: int) -> PaymentResponse:
        booking = self.owned(user_id, booking_id)
        payment = self.bookings.payment(booking.id)
        if payment is None:
            raise HTTPException(404, "payment_not_found")
        return PaymentResponse.model_validate(payment)
