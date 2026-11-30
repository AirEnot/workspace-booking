from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import Booking, Coworking, Room, RoomType
from app.schemas.catalog import RoomResponse


class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_active(
        self,
        city: str,
        limit: int,
        offset: int,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
    ) -> list[RoomResponse]:
        query = (
            select(
                Room.id,
                Room.name,
                Coworking.name,
                RoomType.name,
                Room.capacity,
                Room.hourly_rate,
            )
            .join_from(Room, Coworking)
            .join_from(Room, RoomType)
            .where(Coworking.city == city, Coworking.is_active, Room.is_active)
            .order_by(Room.id)
            .limit(limit)
            .offset(offset)
        )
        if starts_at is not None and ends_at is not None:
            overlapping = select(Booking.id).where(
                Booking.room_id == Room.id,
                Booking.status.in_(("pending", "confirmed")),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
            query = query.where(~overlapping.exists())
        return [RoomResponse(*row) for row in self.session.execute(query)]
