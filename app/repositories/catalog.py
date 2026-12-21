from datetime import datetime

from sqlalchemy import func, not_, select
from sqlalchemy.orm import Session, contains_eager, selectinload

from app.models.booking import Booking, Coworking, Room, RoomEquipment


class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def cities(self) -> list[str]:
        query = (
            select(Coworking.city)
            .where(Coworking.is_active)
            .distinct()
            .order_by(Coworking.city)
        )
        return list(self.session.scalars(query))

    def list_active(
        self,
        city: str,
        limit: int,
        offset: int,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
        equipment_ids: tuple[int, ...] = (),
    ) -> list[Room]:
        query = (
            select(Room)
            .join(Room.coworking)
            .join(Room.room_type)
            .options(
                contains_eager(Room.coworking),
                contains_eager(Room.room_type),
                selectinload(Room.inventory),
            )
            .where(Coworking.city == city, Coworking.is_active, Room.is_active)
            .order_by(Room.id)
            .limit(limit)
            .offset(offset)
        )
        if starts_at is not None and ends_at is not None:
            overlapping_bookings = select(Booking.id).where(
                Booking.room_id == Room.id,
                Booking.status.in_(("pending", "confirmed")),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
            has_overlapping_booking = overlapping_bookings.exists()
            query = query.where(not_(has_overlapping_booking))
        if equipment_ids:
            matches = (
                select(func.count())
                .select_from(RoomEquipment)
                .where(
                    RoomEquipment.room_id == Room.id,
                    RoomEquipment.equipment_id.in_(equipment_ids),
                )
                .scalar_subquery()
            )
            query = query.where(matches == len(equipment_ids))
        return list(self.session.scalars(query))

    def active_room_exists(self, room_id: int) -> bool:
        query = (
            select(Room.id)
            .join(Room.coworking)
            .where(Room.id == room_id, Room.is_active, Coworking.is_active)
        )
        return bool(self.session.scalar(select(query.exists())))

    def overlapping(
        self, room_id: int, starts_at: datetime, ends_at: datetime
    ) -> list[Booking]:
        query = (
            select(Booking)
            .where(
                Booking.room_id == room_id,
                Booking.status.in_(("pending", "confirmed")),
                Booking.starts_at < ends_at,
                Booking.ends_at > starts_at,
            )
            .order_by(Booking.starts_at)
        )
        return list(self.session.scalars(query))
