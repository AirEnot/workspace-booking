from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.booking import Booking, Coworking, Payment, Room


class BookingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def active_room(self, room_id: int) -> Room | None:
        return self.session.scalar(
            select(Room)
            .join(Room.coworking)
            .where(Room.id == room_id, Room.is_active, Coworking.is_active)
            .with_for_update(read=True)
        )

    def owned(
        self, booking_id: int, user_id: int, lock: bool = False
    ) -> Booking | None:
        query = select(Booking).where(
            Booking.id == booking_id, Booking.user_id == user_id
        )
        if lock:
            query = query.with_for_update()
        return self.session.scalar(query)

    def list_owned(self, user_id: int, limit: int, offset: int) -> list[Booking]:
        return list(
            self.session.scalars(
                select(Booking)
                .where(Booking.user_id == user_id)
                .order_by(Booking.id.desc())
                .limit(limit)
                .offset(offset)
            )
        )

    def payment(self, booking_id: int) -> Payment | None:
        return self.session.scalar(
            select(Payment).where(Payment.booking_id == booking_id).with_for_update()
        )

    def cancel(self, booking_id: int) -> None:
        self.session.execute(text("CALL cancel_booking(:id)"), {"id": booking_id})
