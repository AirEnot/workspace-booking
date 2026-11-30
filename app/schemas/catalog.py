from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class RoomResponse:
    id: int
    name: str
    coworking: str
    room_type: str
    capacity: int
    hourly_rate: Decimal
