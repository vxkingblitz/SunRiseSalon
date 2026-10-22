import importlib
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from urllib.error import URLError
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "test-password-marker")
    return importlib.import_module("app.main")


def test_appointment_contract_exists(runtime):
    with TestClient(runtime.app) as client:
        assert client.get("/appointments").status_code == 401


@pytest.fixture
def appointments(runtime):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from app.database import get_db
    from app.identity import current_user
    from app.models import Appointment, Base, MasterRef

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    master_id, other_id = uuid4(), uuid4()
    with Session(engine) as db:
        first, second = MasterRef(identity_id=master_id), MasterRef(identity_id=other_id)
        db.add_all([first, second])
        db.flush()
        starts = datetime(2026, 10, 21, 21, 30, tzinfo=UTC)
        own = Appointment(
            master_ref=first.id,
            client_name="Synthetic Client A",
            service_name="Synthetic Service",
            starts_at=starts,
            ends_at=starts + timedelta(hours=1),
        )
        other = Appointment(
            master_ref=second.id,
            client_name="Synthetic Private Client",
            service_name="Synthetic Service",
            starts_at=starts,
            ends_at=starts + timedelta(hours=1),
        )
        db.add_all([own, other])
        db.commit()
        own_id, other_appointment_id = own.id, other.id

    def override_db():
        with Session(engine) as db:
            yield db

    profile = {"id": master_id, "role": "master", "login": "test.master", "display_name": "Test"}
    runtime.app.dependency_overrides[get_db] = override_db
    runtime.app.dependency_overrides[current_user] = lambda: profile
    with TestClient(runtime.app) as client:
        yield client, profile, own_id, other_appointment_id
    runtime.app.dependency_overrides.clear()
    engine.dispose()


def test_isolation_date_pagination_and_direct_id(appointments):
    client, _, own_id, other_id = appointments
    response = client.get("/appointments?date=2026-10-22&master_id=forged&limit=1")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == str(own_id)
    assert "Synthetic Private Client" not in response.text
    assert client.get(f"/appointments/{own_id}").status_code == 200
    assert client.get(f"/appointments/{other_id}").status_code == 404
    assert client.get(f"/appointments/{uuid4()}").status_code == 404
    assert client.get("/appointments?date=2026-10-23").json() == {"items": [], "total": 0}
    assert client.get("/appointments?date=2026-10-22&offset=1").json() == {"items": [], "total": 1}
    assert client.get("/appointments?limit=0").status_code == 422
    assert client.post("/appointments", json={}).status_code == 405


@pytest.mark.parametrize("role", ["admin", "owner"])
def test_admin_and_owner_can_read_all(appointments, role):
    client, profile, _, other_id = appointments
    profile["role"] = role
    assert client.get("/appointments?date=2026-10-22").json()["total"] == 2
    assert client.get(f"/appointments/{other_id}").status_code == 200


def test_identity_outage_fails_closed(runtime, monkeypatch):
    from app import identity

    monkeypatch.setenv("IDENTITY_SERVICE_TOKEN", "synthetic-service-key-at-least-32-chars")
    monkeypatch.setattr(identity.opener, "open", Mock(side_effect=URLError("private-marker")))
    with TestClient(runtime.app) as client:
        response = client.get(
            "/appointments", headers={"Cookie": "sunrise_session=synthetic-token"}
        )
    assert response.status_code == 503
    assert "private-marker" not in response.text
