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
        assert seed(session)
        assert not seed(session)
        repository = CatalogRepository(session)
        t = datetime.fromisoformat("2030-06-12T10:00:00+03:00")
        hour = timedelta(hours=1)
        assert [
            r.name for r in repository.list_active("Москва", 20, 0, t, t + hour)
        ] == ["Бета"]
        assert len(repository.list_active("Москва", 20, 0, t + hour, t + 2 * hour)) == 2
