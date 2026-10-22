"""Real PostgreSQL assertions; guarded by backend/tests/conftest.py before connections."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest


def connect(url):
    return psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False),
        connect_timeout=3,
    )


def reserve(connection, master, starts, ends):
    connection.execute(
        "INSERT INTO appointments (id, master_ref, client_name, service_name, starts_at, ends_at) "
        "VALUES (%s, %s, 'Synthetic Client', 'Synthetic Service', %s, %s)",
        (uuid4(), master, starts, ends),
    )


def test_postgres_interval_constraints(database):
    service, url = database
    if service != "salon":
        pytest.skip("Salon owns appointment data")
    starts = datetime(2026, 10, 21, 21, 30, tzinfo=UTC)
    with connect(url) as connection:
        master = connection.execute(
            "INSERT INTO master_refs (identity_id) VALUES (%s) RETURNING id", (uuid4(),)
        ).fetchone()[0]
        reserve(connection, master, starts, starts + timedelta(hours=1))
        reserve(
            connection, master, starts + timedelta(hours=1), starts + timedelta(hours=2)
        )
        with pytest.raises(psycopg.errors.ExclusionViolation), connection.transaction():
            reserve(
                connection,
                master,
                starts + timedelta(minutes=30),
                starts + timedelta(hours=2),
            )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            reserve(connection, master, starts, starts)
        connection.rollback()


def test_competing_transactions_cannot_double_book(database):
    service, url = database
    if service != "salon":
        pytest.skip("Salon owns appointment data")
    # A committed synthetic reference is retained: no automatic cleanup of data.
    with connect(url) as connection:
        master = connection.execute(
            "INSERT INTO master_refs (identity_id) VALUES (%s) RETURNING id", (uuid4(),)
        ).fetchone()[0]
    starts = datetime(2026, 10, 22, 9, tzinfo=UTC)
    with connect(url) as first:
        reserve(first, master, starts, starts + timedelta(hours=1))

        def competing():
            with connect(url) as second:
                second.execute("SET lock_timeout='5s'")
                try:
                    reserve(second, master, starts, starts + timedelta(hours=1))
                    second.commit()
                    return "accepted"
                except psycopg.errors.ExclusionViolation:
                    return "rejected"

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(competing)
            first.commit()
            assert future.result(timeout=10) == "rejected"
