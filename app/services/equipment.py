from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.booking import Equipment, Room
from app.repositories.equipment import EquipmentRepository
from app.schemas.catalog import EquipmentChoice, EquipmentItem
from app.schemas.equipment import EquipmentName, InventoryUpdate


class EquipmentService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = EquipmentRepository(session)

    def list_choices(self) -> list[EquipmentChoice]:
        return [
            EquipmentChoice.model_validate(equipment)
            for equipment in self.repository.choices()
        ]

    def _get(self, equipment_id: int) -> Equipment:
        item = self.session.get(Equipment, equipment_id, with_for_update=True)
        if item is None:
            raise HTTPException(404, "equipment_not_found")
        return item

    def _commit_choice(self, item: Equipment) -> EquipmentChoice:
        try:
            self.session.flush()
            result = EquipmentChoice.model_validate(item)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(409, "equipment_name_in_use") from exc
            raise
        return result

    def create(self, data: EquipmentName) -> EquipmentChoice:
        item = Equipment(name=data.name)
        self.session.add(item)
        return self._commit_choice(item)

    def rename(self, equipment_id: int, data: EquipmentName) -> EquipmentChoice:
        item = self._get(equipment_id)
        item.name = data.name
        return self._commit_choice(item)

    def delete(self, equipment_id: int) -> None:
        self.session.delete(self._get(equipment_id))
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23503":
                raise HTTPException(409, "equipment_in_use") from exc
            raise

    def _room(self, room_id: int, *, lock: bool = False) -> Room:
        room = self.repository.room(room_id, lock=lock)
        if room is None:
            raise HTTPException(404, "room_not_found")
        return room

    def inventory(self, room_id: int) -> list[EquipmentItem]:
        return [
            EquipmentItem.model_validate(item) for item in self._room(room_id).inventory
        ]

    def update_inventory(
        self, room_id: int, data: InventoryUpdate
    ) -> list[EquipmentItem]:
        room = self._room(room_id, lock=True)
        desired = {item.equipment_id: item.quantity for item in data.items}
        if desired.keys() != self.repository.lock_choices(set(desired)):
            raise HTTPException(404, "equipment_not_found")
        self.repository.replace_inventory(room, desired)
        result = [EquipmentItem.model_validate(item) for item in room.inventory]
        self.session.commit()
        return result
