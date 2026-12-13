from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.bookings import BookingResponse
from app.schemas.catalog import RoomResponse

Name = Annotated[str, Field(min_length=1, max_length=200)]
Capacity = Annotated[int, Field(gt=0, le=2147483647)]
Rate = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class RoomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Name
    coworking_id: int = Field(gt=0, le=2**63 - 1)
    room_type_id: int = Field(gt=0, le=2**63 - 1)
    capacity: Capacity
    hourly_rate: Rate


class RoomUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Name | None = None
    capacity: Capacity | None = None
    hourly_rate: Rate | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def changed_values(self) -> Self:
        if not self.model_fields_set or any(
            getattr(self, key) is None for key in self.model_fields_set
        ):
            raise ValueError("Передайте хотя бы одно поле с непустым значением")
        return self


class AdminRoom(RoomResponse):
    coworking_id: int
    room_type_id: int
    is_active: bool


class Choice(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class BranchChoice(Choice):
    city: str
    address: str
    timezone: str


class BranchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Name
    city: Name
    address: str = Field(min_length=1, max_length=300)
    timezone: str = Field(min_length=1, max_length=100)


class RoomTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Name
    description: str | None = Field(default=None, max_length=1000)


class RoomTypeChoice(Choice):
    description: str | None


class AdminBooking(BookingResponse):
    user_id: int
    full_name: str = Field(validation_alias=AliasPath("user", "full_name"))
    room_name: str = Field(validation_alias=AliasPath("room", "name"))
    coworking: str = Field(validation_alias=AliasPath("room", "coworking", "name"))


class BranchRevenue(BaseModel):
    coworking_id: int
    coworking_name: str
    payment_count: int
    receipts: Decimal
    refunds: Decimal
    net: Decimal
