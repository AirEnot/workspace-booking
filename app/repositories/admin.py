from datetime import datetime
from decimal import Decimal

from sqlalchemy import RowMapping, func, select, text
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.booking import Booking, Coworking, Payment, Room, RoomType


class AdminRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def rooms(self, active: bool | None, limit: int, offset: int) -> list[Room]:
        query = select(Room).options(
            joinedload(Room.coworking),
            joinedload(Room.room_type),
            selectinload(Room.inventory),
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

    def timezone_exists(self, name: str) -> bool:
        return bool(
            self.session.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_timezone_names WHERE name = :name)"
                ),
                {"name": name},
            )
        )

    def types(self) -> list[RoomType]:
        return list(self.session.scalars(select(RoomType).order_by(RoomType.id)))

    def revenue(self, starts_at: datetime, ends_at: datetime) -> list[RowMapping]:
        paid_in_period = (Payment.paid_at >= starts_at) & (Payment.paid_at < ends_at)
        refunded_in_period = (Payment.refunded_at >= starts_at) & (
            Payment.refunded_at < ends_at
        )
        zero = Decimal("0.00")
        receipts = func.coalesce(func.sum(Payment.amount).filter(paid_in_period), zero)
        refunds = func.coalesce(
            func.sum(Payment.amount).filter(refunded_in_period), zero
        )
        query = (
            select(
                Coworking.id.label("coworking_id"),
                Coworking.name.label("coworking_name"),
                func.count(Payment.id).filter(paid_in_period).label("payment_count"),
                receipts.label("receipts"),
                refunds.label("refunds"),
                (receipts - refunds).label("net"),
            )
            .select_from(Coworking)
            .outerjoin(Room, Room.coworking_id == Coworking.id)
            .outerjoin(Booking, Booking.room_id == Room.id)
            .outerjoin(Payment, Payment.booking_id == Booking.id)
            .group_by(Coworking.id, Coworking.name)
            .order_by(Coworking.id)
        )
        return list(self.session.execute(query).mappings())
