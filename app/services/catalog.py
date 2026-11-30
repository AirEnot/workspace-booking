from datetime import datetime

from app.repositories.catalog import CatalogRepository
from app.schemas.catalog import RoomResponse


class CatalogService:
    def __init__(self, repository: CatalogRepository) -> None:
        self.repository = repository

    def rooms_in_city(
        self,
        city: str,
        limit: int,
        offset: int,
        starts_at: datetime | None = None,
        ends_at: datetime | None = None,
    ) -> list[RoomResponse]:
        rooms = self.repository.list_active(
            city.strip(), limit, offset, starts_at, ends_at
        )
        return [RoomResponse.model_validate(room) for room in rooms]
