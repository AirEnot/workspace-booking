from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.booking import Booking, Coworking, Room, RoomType


class AdminRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def rooms(self, active: bool | None, limit: int, offset: int) -> list[Room]:
        query = select(Room).options(
            joinedload(Room.coworking), joinedload(Room.room_type)
        )
        if active is not None:
            query = query.where(Room.is_active == active)
        return list(
            self.session.scalars(query.order_by(Room.id).limit(limit).offset(offset))
        )

    def bookings(self, limit: int, offset: int) -> list[Booking]:
        query = (
            select(Booking)
            .options(
                joinedload(Booking.room).joinedload(Room.coworking),
                joinedload(Booking.user),
            )
            .order_by(Booking.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(query))

    def branches(self) -> list[Coworking]:
        return list(
            self.session.scalars(
                select(Coworking).where(Coworking.is_active).order_by(Coworking.id)
            )
        )

    def types(self) -> list[RoomType]:
        return list(self.session.scalars(select(RoomType).order_by(RoomType.id)))
