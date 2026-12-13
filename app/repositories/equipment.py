from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import Equipment, Room, RoomEquipment


class EquipmentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def choices(self) -> list[Equipment]:
        return list(
            self.session.scalars(
                select(Equipment).order_by(Equipment.name, Equipment.id)
            )
        )

    def lock_choices(self, ids: set[int]) -> set[int]:
        query = (
            select(Equipment.id)
            .where(Equipment.id.in_(ids))
            .order_by(Equipment.id)
            .with_for_update(read=True)
        )
        return set(self.session.scalars(query))

    def room(self, room_id: int, *, lock: bool = False) -> Room | None:
        return self.session.get(Room, room_id, with_for_update=lock)

    def replace_inventory(self, room: Room, desired: dict[int, int]) -> None:
        current = {item.equipment_id: item for item in room.inventory}
        for equipment_id, item in current.items():
            if equipment_id in desired:
                item.quantity = desired[equipment_id]
            else:
                self.session.delete(item)
        self.session.add_all(
            RoomEquipment(room_id=room.id, equipment_id=equipment_id, quantity=quantity)
            for equipment_id, quantity in desired.items()
            if equipment_id not in current
        )
        self.session.flush()
        self.session.expire(room, ["inventory"])
