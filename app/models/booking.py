from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    email: Mapped[str] = mapped_column(Text())
    password_hash: Mapped[str] = mapped_column(Text())
    full_name: Mapped[str] = mapped_column(Text())
    role: Mapped[str] = mapped_column(Text(), server_default=text("'user'"))
    is_active: Mapped[bool] = mapped_column(Boolean(), server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    __table_args__ = (
        CheckConstraint("role IN ('user','admin')"),
        Index("users_email_ci", text("lower(email)"), unique=True),
    )


class Coworking(Base):
    __tablename__ = "coworkings"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    name: Mapped[str] = mapped_column(Text())
    city: Mapped[str] = mapped_column(Text())
    address: Mapped[str] = mapped_column(Text())
    timezone: Mapped[str] = mapped_column(Text())
    is_active: Mapped[bool] = mapped_column(Boolean(), server_default=text("true"))


class RoomType(Base):
    __tablename__ = "room_types"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    name: Mapped[str] = mapped_column(Text(), unique=True)
    description: Mapped[str | None] = mapped_column(Text())


class Equipment(Base):
    __tablename__ = "equipment"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    name: Mapped[str] = mapped_column(Text(), unique=True)


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    coworking_id: Mapped[int] = mapped_column(BigInteger(), ForeignKey("coworkings.id"))
    room_type_id: Mapped[int] = mapped_column(BigInteger(), ForeignKey("room_types.id"))
    coworking: Mapped[Coworking] = relationship()
    room_type: Mapped[RoomType] = relationship()
    inventory: Mapped[list["RoomEquipment"]] = relationship(
        order_by="RoomEquipment.equipment_id", passive_deletes="all"
    )
    name: Mapped[str] = mapped_column(Text())
    capacity: Mapped[int] = mapped_column(Integer())
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_active: Mapped[bool] = mapped_column(Boolean(), server_default=text("true"))
    __table_args__ = (
        CheckConstraint("capacity > 0"),
        CheckConstraint("hourly_rate > 0"),
        UniqueConstraint("coworking_id", "name"),
    )


class RoomEquipment(Base):
    __tablename__ = "room_equipment"
    room_id: Mapped[int] = mapped_column(
        BigInteger(), ForeignKey("rooms.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_id: Mapped[int] = mapped_column(
        BigInteger(), ForeignKey("equipment.id"), primary_key=True
    )
    equipment: Mapped[Equipment] = relationship(lazy="joined")
    quantity: Mapped[int] = mapped_column(Integer())
    __table_args__ = (CheckConstraint("quantity > 0"),)


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger(), ForeignKey("users.id"))
    room_id: Mapped[int] = mapped_column(BigInteger(), ForeignKey("rooms.id"))
    room: Mapped[Room] = relationship()
    user: Mapped[User] = relationship()
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text(), server_default=text("'pending'"))
    hourly_rate_at_booking: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("status IN ('pending','confirmed','cancelled')"),
        CheckConstraint("hourly_rate_at_booking > 0"),
        CheckConstraint("total_amount > 0"),
        CheckConstraint("ends_at > starts_at"),
        CheckConstraint("mod(extract(epoch FROM starts_at), 1800) = 0"),
        CheckConstraint("mod(extract(epoch FROM ends_at), 1800) = 0"),
        CheckConstraint("(status = 'cancelled') = (cancelled_at IS NOT NULL)"),
        ExcludeConstraint(
            ("room_id", "="),
            (text("tstzrange(starts_at, ends_at, '[)')"), "&&"),
            name="booking_overlap",
            using="gist",
            where=text("status IN ('pending','confirmed')"),
        ),
    )


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(
        BigInteger(), Identity(always=True), primary_key=True
    )
    booking_id: Mapped[int] = mapped_column(
        BigInteger(), ForeignKey("bookings.id"), unique=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(Text())
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("amount > 0"),
        CheckConstraint("status IN ('paid','refunded')"),
        CheckConstraint("(status = 'refunded') = (refunded_at IS NOT NULL)"),
    )
