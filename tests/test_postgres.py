import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories.catalog import CatalogRepository
from app.services.catalog import CatalogService


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")
    schema = "test_" + uuid4().hex
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.exec_driver_sql(
            "CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public"
        )
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    test_url = make_url(url).update_query_dict(
        {"options": f"-csearch_path={schema},public"}
    )
    monkeypatch.setenv("DATABASE_URL", test_url.render_as_string(hide_password=False))
    monkeypatch.setenv("ALEMBIC_SCHEMA", schema)
    engine = create_engine(test_url)
    try:
        command.upgrade(Config("alembic.ini"), "head")
        yield engine
        command.downgrade(Config("alembic.ini"), "base")
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()


def test_booking_race_and_adjacent_intervals(database: Engine) -> None:
    with database.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO users(email,password_hash,full_name) VALUES ('a','x','A')"
        )
        conn.exec_driver_sql(
            "INSERT INTO coworkings(name,city,address,timezone) VALUES ('C','Москва','A','Europe/Moscow')"
        )
        conn.exec_driver_sql("INSERT INTO room_types(name) VALUES ('Office')")
        conn.exec_driver_sql(
            "INSERT INTO rooms(coworking_id,room_type_id,name,capacity,hourly_rate) VALUES (1,1,'Alpha',2,800)"
        )
    with Session(database) as session:
        assert (
            CatalogRepository(session).list_active("Москва", 20, 0)[0].name == "Alpha"
        )
    insert = text("""INSERT INTO bookings
        (room_id,user_id,starts_at,ends_at,hourly_rate_at_booking,total_amount)
        VALUES (1,1,:start,:end,800,800)""")
    barrier = Barrier(2)

    def book() -> str:
        try:
            with database.begin() as conn:
                barrier.wait(timeout=10)
                conn.execute(
                    insert, {"start": "2099-01-01 10:00Z", "end": "2099-01-01 11:00Z"}
                )
            return "created"
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) != "23P01":
                raise
            return "overlap"

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(book) for _ in range(2)]
        assert sorted(f.result() for f in futures) == ["created", "overlap"]
    with database.begin() as conn:
        conn.execute(insert, {"start": "2099-01-01 11:00Z", "end": "2099-01-01 12:00Z"})
        conn.exec_driver_sql(
            "UPDATE bookings SET status='cancelled', cancelled_at=now()"
        )
        conn.execute(insert, {"start": "2099-01-01 10:00Z", "end": "2099-01-01 11:00Z"})


def test_demo_availability(database: Engine) -> None:
    from datetime import datetime, timedelta

    from app.scripts.seed import seed

    with Session(database) as session, session.begin():
        session.execute(
            text(
                "INSERT INTO users(email, password_hash, full_name) "
                "VALUES ('example@booking.invalid', 'x', 'Existing')"
            )
        )
        assert seed(session)
        assert not seed(session)
        repository = CatalogRepository(session)
        result = CatalogService(repository).rooms_in_city(" Москва ", 20, 0)
        assert [(r.name, r.coworking, r.room_type) for r in result] == [
            ("Альфа", "Центр", "Переговорная"),
            ("Бета", "Север", "Переговорная"),
        ]
        t = datetime.fromisoformat("2030-06-12T10:00:00+03:00")
        hour = timedelta(hours=1)
        assert [
            r.name for r in repository.list_active("Москва", 20, 0, t, t + hour)
        ] == ["Бета"]
        assert len(repository.list_active("Москва", 20, 0, t + hour, t + 2 * hour)) == 2


def test_personal_bookings_api(
    database: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.session import get_session
    from app.main import app
    from app.models.booking import Room
    from app.scripts.seed import seed

    with Session(database) as session, session.begin():
        seed(session)
        room_id = session.scalars(select(Room.id).order_by(Room.id)).first()

    def test_session() -> Iterator[Session]:
        with Session(database) as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    try:
        with TestClient(app) as client:
            path = "/api/v1/bookings"
            assert client.get(path).status_code == 401
            monkeypatch.setenv("JWT_SECRET", "test-signing-key-" * 3)
            tokens = []
            alice = ("alice@example.com", "demo-password")
            bob = ("bob@example.com", "demo-password")
            for email, password in (alice, bob):
                assert (
                    client.post(
                        "/api/v1/auth/register",
                        json={
                            "email": email,
                            "password": password,
                            "full_name": "Test",
                        },
                    ).status_code
                    == 201
                )
                res = client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                )
                assert res.status_code == 200
                assert res.json()["expires_in"] == 1800
                tokens.append({"Authorization": "Bearer " + res.json()["access_token"]})
            alice_headers, bob_headers = tokens
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"email": alice[0], "password": "incorrect-password"},
                ).status_code
                == 401
            )
            start = (datetime.now(UTC) + timedelta(days=7)).replace(
                hour=12, minute=0, second=0, microsecond=0
            )

            def interval(hours: int) -> dict[str, str]:
                return {
                    "starts_at": (start + timedelta(hours=hours)).isoformat(),
                    "ends_at": (start + timedelta(hours=hours + 1)).isoformat(),
                }

            payload = {"room_id": room_id, **interval(0)}
            created = client.post(path, json=payload, headers=alice_headers)
            assert created.status_code == 201
            assert created.json()["total_amount"] == "800.00"
            detail = f"{path}/{created.json()['id']}"
            assert (
                client.post(path, json=payload, headers=bob_headers).status_code == 409
            )
            assert client.get(detail, headers=bob_headers).status_code == 404
            assert (
                client.patch(detail, json=interval(1), headers=bob_headers).status_code
                == 404
            )
            assert (
                client.post(detail + "/cancel", headers=bob_headers).status_code == 404
            )
            assert client.get(path, headers=bob_headers).json() == []
            assert client.get(path, headers=alice_headers).json() == [created.json()]
            assert (
                client.post(
                    path, json={**payload, **interval(1)}, headers=bob_headers
                ).status_code
                == 201
            )
            assert (
                client.patch(
                    detail, json=interval(1), headers=alice_headers
                ).status_code
                == 409
            )
            assert client.get(detail, headers=alice_headers).json() == created.json()
            assert (
                client.patch(
                    detail, json=interval(2), headers=alice_headers
                ).status_code
                == 200
            )
            pay = detail + "/payments/mock"
            assert (
                client.get(detail + "/payment", headers=alice_headers).status_code
                == 404
            )
            assert client.post(pay, headers=bob_headers).status_code == 404
            decline = {"outcome": "declined"}
            assert (
                client.post(pay, headers=bob_headers, params=decline).status_code == 404
            )
            rejected = client.post(pay, headers=alice_headers, params=decline)
            assert rejected.status_code == 402
            assert rejected.json() == {"detail": "payment_declined"}
            assert (
                client.get(detail, headers=alice_headers).json()["status"] == "pending"
            )
            assert (
                client.get(detail + "/payment", headers=alice_headers).status_code
                == 404
            )
            paid = client.post(pay, headers=alice_headers)
            assert paid.status_code == 200
            assert paid.json()["status"] == "paid"
            assert (
                client.post(pay, headers=alice_headers, params=decline).json()
                == paid.json()
            )
            assert paid.json()["amount"] == "800.00"
            assert client.post(pay, headers=alice_headers).json() == paid.json()
            assert (
                client.get(detail, headers=alice_headers).json()["status"]
                == "confirmed"
            )
            availability_path = f"/api/v1/rooms/{room_id}/availability"
            busy = client.get(
                availability_path, headers=bob_headers, params=interval(2)
            )
            assert busy.status_code == 200
            assert busy.headers["cache-control"] == "no-store"
            assert len(busy.json()) == 1
            cancelled = client.post(detail + "/cancel", headers=alice_headers)
            assert cancelled.json()["status"] == "cancelled"
            released = client.get(
                availability_path, headers=bob_headers, params=interval(2)
            )
            assert released.status_code == 200
            assert released.json() == []
            refund = client.get(detail + "/payment", headers=alice_headers).json()
            assert refund["status"] == "refunded" and refund["refunded_at"]
            assert client.post(pay, headers=alice_headers).status_code == 409
            assert (
                client.post(detail + "/cancel", headers=alice_headers).json()
                == cancelled.json()
            )
            assert (
                client.post(
                    path, json={**payload, **interval(2)}, headers=bob_headers
                ).status_code
                == 201
            )
    finally:
        del app.dependency_overrides[get_session]


def test_admin_rooms(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta

    from fastapi.testclient import TestClient

    from app.db.session import get_session
    from app.main import app
    from app.schemas.users import Registration
    from app.scripts.seed import seed
    from app.services.users import UserService

    monkeypatch.setenv("JWT_SECRET", "admin-test-signing-key-" * 2)
    credentials = {
        "email": "admin@example.com",
        "password": "admin-demo-password",
        "full_name": "Admin",
    }
    with Session(database) as session:
        seed(session)
        UserService(session).register(
            Registration.model_validate(credentials), role="admin"
        )

    def sessions() -> Iterator[Session]:
        with Session(database) as session:
            yield session

    app.dependency_overrides[get_session] = sessions
    try:
        with TestClient(app, base_url="http://testserver/api/v1/") as client:
            customer = {**credentials, "email": "guest@example.com"}
            assert (
                client.post(
                    "auth/register", json={**customer, "role": "admin"}
                ).status_code
                == 422
            )
            assert client.post("auth/register", json=customer).json()["role"] == "user"

            def login(email: str) -> dict[str, str]:
                token = client.post(
                    "auth/login",
                    json={"email": email, "password": credentials["password"]},
                ).json()["access_token"]
                return {"Authorization": "Bearer " + token}

            admin, guest = login(credentials["email"]), login(customer["email"])
            assert client.get("users/me", headers=admin).json()["role"] == "admin"
            assert client.get("admin/rooms").status_code == 401
            assert client.get("admin/bookings", headers=guest).status_code == 403
            branch_payload = {
                "name": "Новый филиал",
                "city": "Москва",
                "address": "Лесная, 1",
                "timezone": "Europe/Moscow",
            }
            assert (
                client.post(
                    "admin/coworkings", headers=guest, json=branch_payload
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "admin/coworkings",
                    headers=admin,
                    json={**branch_payload, "timezone": "Invalid/Zone"},
                ).status_code
                == 422
            )
            branch_response = client.post(
                "admin/coworkings", headers=admin, json=branch_payload
            )
            assert branch_response.status_code == 201
            branch = branch_response.json()
            assert branch in client.get("admin/coworkings", headers=admin).json()
            assert client.get("cities").json() == ["Москва"]
            assert (
                client.post(
                    "admin/coworkings",
                    headers=admin,
                    json={**branch_payload, "city": "Казань"},
                ).status_code
                == 201
            )
            assert client.get("cities").json() == ["Казань", "Москва"]
            kind_payload = {
                "name": "Кабинет",
                "description": "Для индивидуальной работы",
            }
            assert (
                client.post(
                    "admin/room-types", headers=guest, json=kind_payload
                ).status_code
                == 403
            )
            kind_response = client.post(
                "admin/room-types", headers=admin, json=kind_payload
            )
            assert kind_response.status_code == 201
            kind = kind_response.json()
            assert kind in client.get("admin/room-types", headers=admin).json()
            duplicate = client.post(
                "admin/room-types", headers=admin, json=kind_payload
            )
            assert duplicate.status_code == 409
            assert duplicate.json()["detail"] == "room_type_name_in_use"
            data = {
                "coworking_id": branch["id"],
                "room_type_id": kind["id"],
                "name": "Гамма",
                "capacity": 4,
                "hourly_rate": "600.00",
            }
            assert (
                client.post("admin/rooms", headers=guest, json=data).status_code == 403
            )
            created = client.post("admin/rooms", headers=admin, json=data)
            assert created.status_code == 201
            assert (
                client.post("admin/rooms", headers=admin, json=data).status_code == 409
            )
            room_id = created.json()["id"]
            path = f"admin/rooms/{room_id}"
            assert client.get(path, headers=admin).json()["room_type"] == kind["name"]
            start = (datetime.now(UTC) + timedelta(days=3)).replace(
                hour=12, minute=0, second=0, microsecond=0
            )
            booking = client.post(
                "bookings",
                headers=guest,
                json={
                    "room_id": room_id,
                    "starts_at": start.isoformat(),
                    "ends_at": (start + timedelta(hours=1)).isoformat(),
                },
            )
            assert booking.status_code == 201
            assert (
                client.patch(
                    path, headers=admin, json={"hourly_rate": "950", "is_active": False}
                ).status_code
                == 200
            )
            assert (
                client.delete(path, headers=admin).json()["detail"]
                == "room_has_bookings"
            )
            assert (
                client.get("bookings", headers=guest).json()[0]["total_amount"]
                == "600.00"
            )
            assert (
                client.get("admin/bookings", headers=admin).json()[0]["room_name"]
                == "Гамма"
            )
            assert room_id not in [
                r["id"] for r in client.get("rooms", params={"city": "Москва"}).json()
            ]
            assert (
                client.get("admin/rooms?is_active=false", headers=admin).json()[0]["id"]
                == room_id
            )
            unused = client.post(
                "admin/rooms", headers=admin, json={**data, "name": "Свободная"}
            ).json()["id"]
            create_equipment = {"name": "Доска"}
            assert (
                client.post(
                    "admin/equipment", headers=guest, json=create_equipment
                ).status_code
                == 403
            )
            created_equipment = client.post(
                "admin/equipment", headers=admin, json=create_equipment
            )
            assert created_equipment.status_code == 201
            equipment_id = created_equipment.json()["id"]
            projector = next(
                item
                for item in client.get("equipment").json()
                if item["name"] == "Проектор"
            )
            inventory_path = f"admin/rooms/{unused}/equipment"
            items = [{"equipment_id": equipment_id, "quantity": 3}]
            assert (
                client.put(
                    inventory_path, headers=guest, json={"items": items}
                ).status_code
                == 403
            )
            assigned = client.put(inventory_path, headers=admin, json={"items": items})
            assert assigned.status_code == 200
            assert assigned.json() == [{**items[0], "name": "Доска"}]
            assert (
                client.put(
                    inventory_path, headers=admin, json={"items": items * 2}
                ).status_code
                == 422
            )
            params = [("city", "Москва"), ("equipment_id", str(equipment_id))]
            assert [r["id"] for r in client.get("rooms", params=params).json()] == [
                unused
            ]
            assert (
                client.get(
                    "rooms", params=[*params, ("equipment_id", str(projector["id"]))]
                ).json()
                == []
            )
            equipment_path = f"admin/equipment/{equipment_id}"
            assert (
                client.delete(equipment_path, headers=admin).json()["detail"]
                == "equipment_in_use"
            )
            assert (
                client.patch(
                    equipment_path, headers=admin, json={"name": "Маркерная доска"}
                ).status_code
                == 200
            )
            assert (
                client.get("rooms", params=params).json()[0]["equipment"][0]["name"]
                == "Маркерная доска"
            )
            assert (
                client.put(inventory_path, headers=admin, json={"items": []}).json()
                == []
            )
            assert client.get("rooms", params=params).json() == []
            assert (
                client.put(
                    inventory_path, headers=admin, json={"items": items}
                ).status_code
                == 200
            )
            assert (
                client.delete(f"admin/rooms/{unused}", headers=admin).status_code == 204
            )
            assert client.get(f"admin/rooms/{unused}", headers=admin).status_code == 404
            assert client.delete(equipment_path, headers=admin).status_code == 204
    finally:
        del app.dependency_overrides[get_session]


def test_payment_cancel_race(database: Engine) -> None:
    from fastapi import HTTPException
    from sqlalchemy import select

    from app.models.booking import Booking, Payment
    from app.scripts.seed import seed
    from app.services.bookings import BookingService

    with Session(database) as session, session.begin():
        seed(session)
        booking = session.scalars(select(Booking)).one()
        booking_id, user_id = booking.id, booking.user_id
    barrier = Barrier(2)

    def pay() -> bool:
        with Session(database) as session:
            barrier.wait(timeout=10)
            try:
                BookingService(session).pay(user_id, booking_id)
            except HTTPException as exc:
                assert exc.status_code == 409
                return False
            return True

    def cancel() -> None:
        with Session(database) as session:
            barrier.wait(timeout=10)
            BookingService(session).cancel(user_id, booking_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        paid = executor.submit(pay)
        cancelled = executor.submit(cancel)
        cancelled.result(timeout=15)
        payment_created = paid.result(timeout=15)
    with Session(database) as session:
        assert (
            session.scalar(select(Booking.status).where(Booking.id == booking_id))
            == "cancelled"
        )
        statuses = list(
            session.scalars(
                select(Payment.status).where(Payment.booking_id == booking_id)
            )
        )
        assert statuses == (["refunded"] if payment_created else [])


def test_revenue_report(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    from decimal import Decimal

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from app.db.session import get_session
    from app.main import app
    from app.models.booking import Booking, User
    from app.scripts.seed import seed
    from app.services.bookings import BookingService
    from app.services.tokens import issue_access_token

    monkeypatch.setenv("JWT_SECRET", "report-test-key-" * 3)
    with Session(database) as session:
        seed(session)
        b = session.scalars(select(Booking)).one()
        owner, booking_id = b.user_id, b.id
        user = session.get_one(User, owner)
        user.is_active = True
        session.commit()
        service = BookingService(session)
        service.pay(owner, booking_id)
        service.cancel(owner, booking_id)
        session.execute(
            text(
                "UPDATE payments SET paid_at='2028-11-01 00:00+03', refunded_at='2028-12-01 00:00+03'"
            )
        )
        session.commit()

    def sessions() -> Iterator[Session]:
        with Session(database) as session:
            yield session

    app.dependency_overrides[get_session] = sessions
    try:
        with TestClient(app) as client:
            path = "/api/v1/admin/reports/revenue"
            headers = {"Authorization": "Bearer " + issue_access_token(owner)}
            nov, dec, jan = (
                "2028-11-01T00:00:00+03:00",
                "2028-12-01T00:00:00+03:00",
                "2029-01-01T00:00:00+03:00",
            )
            params = {"starts_at": nov, "ends_at": dec}
            assert client.get(path, params=params).status_code == 401
            assert client.get(path, params=params, headers=headers).status_code == 403
            with Session(database) as session, session.begin():
                session.get_one(User, owner).role = "admin"
            for start, end, count, received, returned in [
                (nov, dec, 1, 800, 0),
                (dec, jan, 0, 0, 800),
                (nov, jan, 1, 800, 800),
            ]:
                response = client.get(
                    path, params={"starts_at": start, "ends_at": end}, headers=headers
                )
                assert response.status_code == 200
                rows = {r["coworking_name"]: r for r in response.json()}
                row = rows["Центр"]
                assert row["payment_count"] == count
                assert Decimal(row["receipts"]) == received
                assert Decimal(row["refunds"]) == returned
                assert Decimal(row["net"]) == received - returned
                assert (
                    rows["Север"]["payment_count"] == 0
                    and Decimal(rows["Север"]["net"]) == 0
                )
            assert (
                client.get(
                    path, params={"starts_at": dec, "ends_at": nov}, headers=headers
                ).status_code
                == 422
            )
    finally:
        del app.dependency_overrides[get_session]
