from datetime import datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.deps import get_catalog_service
from app.main import app
from app.schemas.catalog import RoomResponse as Room


def test_catalog_route() -> None:
    class Catalog:
        def rooms_in_city(
            self,
            city: str,
            limit: int,
            offset: int,
            starts_at: datetime | None,
            ends_at: datetime | None,
            equipment_ids: tuple[int, ...],
        ) -> list[Room]:
            assert (city, limit, offset) == (" Москва ", 20, 0)
            return [
                Room(
                    id=1,
                    name="Альфа",
                    coworking="Центр",
                    room_type="Кабинет",
                    capacity=2,
                    hourly_rate=Decimal("800.00"),
                )
            ]

    app.dependency_overrides[get_catalog_service] = Catalog
    try:
        result = TestClient(app).get("/api/v1/rooms", params={"city": " Москва "})
        assert result.status_code == 200
        assert result.json()[0]["hourly_rate"] == "800.00"
    finally:
        del app.dependency_overrides[get_catalog_service]
