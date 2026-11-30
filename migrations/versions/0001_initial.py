"""Initial workspace booking schema."""

from alembic import op
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.create_table(
        "users",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column("email", Text(), nullable=False),
        Column("password_hash", Text(), nullable=False),
        Column("full_name", Text(), nullable=False),
        Column("role", Text(), server_default=text("'user'"), nullable=False),
        Column("is_active", Boolean(), server_default=text("true"), nullable=False),
        Column(
            "created_at",
            DateTime(timezone=True),
            server_default=text("now()"),
            nullable=False,
        ),
        CheckConstraint("role IN ('user','admin')"),
    )
    op.create_index("users_email_ci", "users", [text("lower(email)")], unique=True)
    op.create_table(
        "coworkings",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column("name", Text(), nullable=False),
        Column("city", Text(), nullable=False),
        Column("address", Text(), nullable=False),
        Column("timezone", Text(), nullable=False),
        Column("is_active", Boolean(), server_default=text("true"), nullable=False),
    )
    op.create_table(
        "room_types",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column("name", Text(), unique=True, nullable=False),
        Column("description", Text(), nullable=True),
    )
    op.create_table(
        "equipment",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column("name", Text(), unique=True, nullable=False),
    )
    op.create_table(
        "rooms",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column(
            "coworking_id", BigInteger(), ForeignKey("coworkings.id"), nullable=False
        ),
        Column(
            "room_type_id", BigInteger(), ForeignKey("room_types.id"), nullable=False
        ),
        Column("name", Text(), nullable=False),
        Column("capacity", Integer(), nullable=False),
        Column("hourly_rate", Numeric(12, 2), nullable=False),
        Column("is_active", Boolean(), server_default=text("true"), nullable=False),
        CheckConstraint("capacity > 0"),
        CheckConstraint("hourly_rate > 0"),
        UniqueConstraint("coworking_id", "name"),
    )
    op.create_table(
        "room_equipment",
        Column(
            "room_id",
            BigInteger(),
            ForeignKey("rooms.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        Column(
            "equipment_id",
            BigInteger(),
            ForeignKey("equipment.id"),
            primary_key=True,
            nullable=False,
        ),
        Column("quantity", Integer(), nullable=False),
        CheckConstraint("quantity > 0"),
    )
    op.create_table(
        "bookings",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column("user_id", BigInteger(), ForeignKey("users.id"), nullable=False),
        Column("room_id", BigInteger(), ForeignKey("rooms.id"), nullable=False),
        Column("starts_at", DateTime(timezone=True), nullable=False),
        Column("ends_at", DateTime(timezone=True), nullable=False),
        Column("status", Text(), server_default=text("'pending'"), nullable=False),
        Column("hourly_rate_at_booking", Numeric(12, 2), nullable=False),
        Column("total_amount", Numeric(14, 2), nullable=False),
        Column(
            "created_at",
            DateTime(timezone=True),
            server_default=text("now()"),
            nullable=False,
        ),
        Column("cancelled_at", DateTime(timezone=True), nullable=True),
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
    op.create_table(
        "payments",
        Column(
            "id", BigInteger(), Identity(always=True), primary_key=True, nullable=False
        ),
        Column(
            "booking_id",
            BigInteger(),
            ForeignKey("bookings.id"),
            unique=True,
            nullable=False,
        ),
        Column("amount", Numeric(14, 2), nullable=False),
        Column("status", Text(), nullable=False),
        Column(
            "paid_at",
            DateTime(timezone=True),
            server_default=text("now()"),
            nullable=False,
        ),
        Column("refunded_at", DateTime(timezone=True), nullable=True),
        CheckConstraint("amount > 0"),
        CheckConstraint("status IN ('paid','refunded')"),
        CheckConstraint("(status = 'refunded') = (refunded_at IS NOT NULL)"),
    )


def downgrade() -> None:
    op.drop_table("payments")
    op.drop_table("bookings")
    op.drop_table("room_equipment")
    op.drop_table("rooms")
    op.drop_table("equipment")
    op.drop_table("room_types")
    op.drop_table("coworkings")
    op.drop_table("users")
