from datetime import datetime

from fastapi import HTTPException

from app.repositories.catalog import CatalogRepository
from app.schemas.catalog import BusyInterval, RoomResponse


class CatalogService:
    def __init__(self, repository: CatalogRepository) -> None:
        self.repository = repository

    def cities(self) -> list[str]:
        return self.repository.cities()

    def rooms_in_city(
        self,
        city: str,
        limit: int,
        offset: int,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
        equipment_ids: tuple[int, ...] = (),
    ) -> list[RoomResponse]:
        rooms = self.repository.list_active(
            city.strip(), limit, offset, starts_at, ends_at, equipment_ids
        )
        return [RoomResponse.model_validate(room) for room in rooms]

    def availability(
        self, room_id: int, starts_at: datetime, ends_at: datetime
    ) -> list[BusyInterval]:
        if not self.repository.active_room_exists(room_id):
            raise HTTPException(404, "room_not_found")
        return [
            BusyInterval(
                starts_at=max(starts_at, booking.starts_at),
                ends_at=min(ends_at, booking.ends_at),
            )
            for booking in self.repository.overlapping(room_id, starts_at, ends_at)
        ]
