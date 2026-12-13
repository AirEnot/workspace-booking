"""Демонстрационный каталог для пустой учебной базы."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.booking import (
    Booking,
    Coworking,
    Equipment,
    Room,
    RoomEquipment,
    RoomType,
    User,
)


def seed(session: Session) -> bool:
    if any(
        session.scalar(select(model.id).limit(1)) is not None
        for model in (Coworking, RoomType)
    ):
        return False
    office = RoomType(name="Переговорная")
    user = User(
        email=f"demo-{uuid4().hex}@booking.invalid",
        full_name="Демо",
        password_hash="!",
        is_active=False,
    )
    session.add_all([office, user])
    equipment = {}
    for name in ("Монитор", "Проектор"):
        item = session.scalar(select(Equipment).where(Equipment.name == name))
        if item is None:
            item = Equipment(name=name)
            session.add(item)
        equipment[name] = item
    session.flush()
    start = datetime.fromisoformat("2030-06-12T10:00:00+03:00")
    for name, branch, address in [
        ("Альфа", "Центр", "Ленинский, 10"),
        ("Бета", "Север", "Мира, 12"),
    ]:
        location = Coworking(
            name=branch, address=address, city="Москва", timezone="Europe/Moscow"
        )
        session.add(location)
        session.flush()
        room = Room(
            name=name,
            coworking_id=location.id,
            room_type_id=office.id,
            capacity=6,
            hourly_rate=Decimal("800"),
        )
        session.add(room)
        session.flush()
        session.add(
            RoomEquipment(
                room_id=room.id, equipment_id=equipment["Монитор"].id, quantity=2
            )
        )
        if name == "Альфа":
            session.add(
                RoomEquipment(
                    room_id=room.id, equipment_id=equipment["Проектор"].id, quantity=1
                )
            )
            session.add(
                Booking(
                    user_id=user.id,
                    room_id=room.id,
                    starts_at=start,
                    ends_at=start + timedelta(hours=1),
                    hourly_rate_at_booking=room.hourly_rate,
                    total_amount=room.hourly_rate,
                )
            )
    return True


if __name__ == "__main__":
    with Session(engine()) as session, session.begin():
        added = seed(session)
    print(
        "Добавлены две комнаты и бронь."
        if added
        else "В базе уже есть данные. Заполнение пропущено."
    )
