from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.booking import Coworking, Room, RoomType
from app.repositories.admin import AdminRepository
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


class AdminService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = AdminRepository(session)

    def room(self, room_id: int, *, lock: bool = False) -> Room:
        room = self.session.get(Room, room_id, with_for_update=lock)
        if room is None:
            raise HTTPException(404, "room_not_found")
        return room

    def rooms(self, active: bool | None, limit: int, offset: int) -> list[AdminRoom]:
        return [
            AdminRoom.model_validate(room)
            for room in self.repo.rooms(active, limit, offset)
        ]

    def branches(self) -> list[BranchChoice]:
        return [BranchChoice.model_validate(c) for c in self.repo.branches()]

    def types(self) -> list[RoomTypeChoice]:
        return [RoomTypeChoice.model_validate(t) for t in self.repo.types()]

    def create_branch(self, data: BranchCreate) -> BranchChoice:
        if not self.repo.timezone_exists(data.timezone):
            raise HTTPException(422, "invalid_branch_timezone")
        branch = Coworking(**data.model_dump())
        self.session.add(branch)
        self.session.flush()
        result = BranchChoice.model_validate(branch)
        self.session.commit()
        return result

    def create_type(self, data: RoomTypeCreate) -> RoomTypeChoice:
        room_type = RoomType(name=data.name, description=data.description or None)
        self.session.add(room_type)
        try:
            self.session.flush()
            result = RoomTypeChoice.model_validate(room_type)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(409, "room_type_name_in_use") from exc
            raise
        return result

    def bookings(self, limit: int, offset: int) -> list[AdminBooking]:
        return [
            AdminBooking.model_validate(b) for b in self.repo.bookings(limit, offset)
        ]

    def save(self, room: Room) -> AdminRoom:
        try:
            self.session.flush()
            result = AdminRoom.model_validate(room)
            self.session.commit()
            return result
        except IntegrityError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(409, "room_name_in_use") from exc
            raise

    def create(self, data: RoomCreate) -> AdminRoom:
        branch = self.session.get(
            Coworking, data.coworking_id, with_for_update={"read": True}
        )
        if branch is None or not branch.is_active:
            raise HTTPException(404, "coworking_not_found")
        if (
            self.session.get(
                RoomType, data.room_type_id, with_for_update={"read": True}
            )
            is None
        ):
            raise HTTPException(404, "room_type_not_found")
        room = Room(**data.model_dump())
        self.session.add(room)
        return self.save(room)

    def update(self, room_id: int, data: RoomUpdate) -> AdminRoom:
        room = self.room(room_id, lock=True)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(room, key, value)
        return self.save(room)

    def delete(self, room_id: int) -> None:
        self.session.delete(self.room(room_id, lock=True))
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            if getattr(exc.orig, "sqlstate", None) == "23503":
                raise HTTPException(409, "room_has_bookings") from exc
            raise

    def revenue(self, starts_at: datetime, ends_at: datetime) -> list[BranchRevenue]:
        if starts_at >= ends_at:
            raise HTTPException(422, "invalid_report_interval")
        return [
            BranchRevenue.model_validate(row)
            for row in self.repo.revenue(starts_at, ends_at)
        ]
