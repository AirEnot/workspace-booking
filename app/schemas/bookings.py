from datetime import UTC, datetime
from decimal import Decimal
from typing import Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class Interval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        self.starts_at = self.starts_at.astimezone(UTC)
        self.ends_at = self.ends_at.astimezone(UTC)
        if self.starts_at <= datetime.now(UTC) or self.starts_at >= self.ends_at:
            raise ValueError("Укажите будущий интервал положительной длительности")
        if any(
            t.minute % 30 or t.second or t.microsecond
            for t in (self.starts_at, self.ends_at)
        ):
            raise ValueError("Границы интервала должны быть кратны 30 минутам")
        return self


class CreateBooking(Interval):
    room_id: int = Field(gt=0)


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_id: int
    starts_at: datetime
    ends_at: datetime
    status: str
    hourly_rate_at_booking: Decimal
    total_amount: Decimal
    cancelled_at: datetime | None

    @field_validator("starts_at", "ends_at", "cancelled_at")
    @classmethod
    def as_utc(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    booking_id: int
    amount: Decimal
    status: str
    paid_at: datetime
    refunded_at: datetime | None
