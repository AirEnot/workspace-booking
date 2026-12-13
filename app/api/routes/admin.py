from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import AwareDatetime

from app.api.deps import DB, require_admin
from app.schemas.admin import (
    AdminBooking,
    AdminRoom,
    BranchChoice,
    BranchCreate,
    BranchRevenue,
    RoomCreate,
    RoomTypeChoice,
    RoomTypeCreate,
    RoomUpdate,
)
from app.schemas.catalog import EquipmentChoice, EquipmentItem
from app.schemas.equipment import EquipmentName, InventoryUpdate
from app.services.admin import AdminService
from app.services.equipment import EquipmentService

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)]
)
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
RecordId = Annotated[int, Path(gt=0, le=2**63 - 1)]


@router.get("/coworkings")
def branches(db: DB) -> list[BranchChoice]:
    return AdminService(db).branches()


@router.get("/room-types")
def room_types(db: DB) -> list[RoomTypeChoice]:
    return AdminService(db).types()


@router.post("/coworkings", status_code=201)
def create_branch(data: BranchCreate, db: DB) -> BranchChoice:
    return AdminService(db).create_branch(data)


@router.post("/room-types", status_code=201)
def create_room_type(data: RoomTypeCreate, db: DB) -> RoomTypeChoice:
    return AdminService(db).create_type(data)


@router.get("/rooms")
def rooms(
    db: DB, is_active: bool | None = None, limit: Limit = 20, offset: Offset = 0
) -> list[AdminRoom]:
    return AdminService(db).rooms(is_active, limit, offset)


@router.get("/rooms/{room_id}")
def room(room_id: int, db: DB) -> AdminRoom:
    return AdminRoom.model_validate(AdminService(db).room(room_id))


@router.post("/rooms", status_code=201)
def create_room(data: RoomCreate, db: DB) -> AdminRoom:
    return AdminService(db).create(data)


@router.patch("/rooms/{room_id}")
def update_room(room_id: int, data: RoomUpdate, db: DB) -> AdminRoom:
    return AdminService(db).update(room_id, data)


@router.delete("/rooms/{room_id}", status_code=204)
def delete_room(room_id: int, db: DB) -> None:
    AdminService(db).delete(room_id)


@router.get("/bookings")
def bookings(db: DB, limit: Limit = 20, offset: Offset = 0) -> list[AdminBooking]:
    return AdminService(db).bookings(limit, offset)


@router.get("/reports/revenue")
def revenue(
    db: DB, starts_at: AwareDatetime, ends_at: AwareDatetime
) -> list[BranchRevenue]:
    return AdminService(db).revenue(starts_at, ends_at)


@router.post("/equipment", status_code=201)
def create_equipment(data: EquipmentName, db: DB) -> EquipmentChoice:
    return EquipmentService(db).create(data)


@router.patch("/equipment/{equipment_id}")
def rename_equipment(
    equipment_id: RecordId, data: EquipmentName, db: DB
) -> EquipmentChoice:
    return EquipmentService(db).rename(equipment_id, data)


@router.delete("/equipment/{equipment_id}", status_code=204)
def delete_equipment(equipment_id: RecordId, db: DB) -> None:
    EquipmentService(db).delete(equipment_id)


@router.get("/rooms/{room_id}/equipment")
def room_equipment(room_id: RecordId, db: DB) -> list[EquipmentItem]:
    return EquipmentService(db).inventory(room_id)


@router.put("/rooms/{room_id}/equipment")
def update_room_equipment(
    room_id: RecordId, data: InventoryUpdate, db: DB
) -> list[EquipmentItem]:
    return EquipmentService(db).update_inventory(room_id, data)
