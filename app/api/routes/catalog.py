from datetime import UTC, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from pydantic import AwareDatetime, Field

from app.api.deps import DB, get_catalog_service
from app.schemas.catalog import BusyInterval, EquipmentChoice, RoomResponse
from app.services.catalog import CatalogService
from app.services.equipment import EquipmentService

router = APIRouter()


@router.get("/cities")
def cities(
    response: Response,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> list[str]:
    response.headers["Cache-Control"] = "no-store"
    return service.cities()


@router.get("/rooms")
def list_rooms(
    city: Annotated[str, Query(min_length=1)],
    service: Annotated[CatalogService, Depends(get_catalog_service)],
    starts_at: AwareDatetime | None = None,
    ends_at: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    equipment_id: Annotated[
        list[Annotated[int, Field(gt=0, le=2**63 - 1)]] | None, Query(max_length=100)
    ] = None,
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
    return service.rooms_in_city(
        city,
        limit,
        offset,
        starts_at,
        ends_at,
        tuple(dict.fromkeys(equipment_id or [])),
    )


@router.get("/rooms/{room_id}/availability")
def availability(
    room_id: Annotated[int, Path(gt=0, le=2**63 - 1)],
    response: Response,
    starts_at: AwareDatetime,
    ends_at: AwareDatetime,
    service: Annotated[CatalogService, Depends(get_catalog_service)],
) -> list[BusyInterval]:
    starts_at = starts_at.astimezone(UTC)
    ends_at = ends_at.astimezone(UTC)
    if not timedelta(0) < ends_at - starts_at <= timedelta(days=8):
        raise HTTPException(422, "Укажите интервал длительностью до 8 дней")
    response.headers["Cache-Control"] = "no-store"
    return service.availability(room_id, starts_at, ends_at)


@router.get("/equipment")
def equipment(db: DB, response: Response) -> list[EquipmentChoice]:
    response.headers["Cache-Control"] = "no-store"
    return EquipmentService(db).list_choices()
