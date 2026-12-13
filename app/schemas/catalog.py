from datetime import datetime
from decimal import Decimal

from pydantic import AliasPath, BaseModel, ConfigDict, Field


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    name: str
    coworking: str = Field(validation_alias=AliasPath("coworking", "name"))
    room_type: str = Field(validation_alias=AliasPath("room_type", "name"))
    capacity: int
    hourly_rate: Decimal


class BusyInterval(BaseModel):
    starts_at: datetime
    ends_at: datetime
