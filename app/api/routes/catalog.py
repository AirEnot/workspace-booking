from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime

from app.api.deps import get_catalog_service
from app.schemas.catalog import RoomResponse
from app.services.catalog import CatalogService

router = APIRouter()


@router.get("/rooms")
def list_rooms(
    city: Annotated[str, Query(min_length=1)],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    starts_at: AwareDatetime | None = None,
    ends_at: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RoomResponse]:
    if (starts_at is None) != (ends_at is None):
        raise HTTPException(422, "Укажите обе границы интервала")
    if starts_at is not None and ends_at is not None:
        if ends_at <= starts_at or any(
            t.timestamp() % 1800 for t in (starts_at, ends_at)
        ):
            raise HTTPException(
                422, "Нужен положительный интервал с шагом 30 минут и более"
            )
    return service.rooms_in_city(city, limit, offset, starts_at, ends_at)
