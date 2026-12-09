"""Focused core edge-case tests for auth, config, DB, exceptions, schemas, SLA, seed, and routes.

These tests complement the existing integration suite by covering named uncovered
branches while keeping the database isolated under ``tmp_path``.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.database as database_module
import app.seed as seed_module
from app.auth import create_access_token, hash_password, verify_access_token
from app.config import Settings
from app.database import Base, get_db
from app.exceptions import UserNotFoundError
from app.main import app
from app.models import Ticket, User
from app.schemas import TicketPatch, UserRegister
from tests.helpers import auth_headers

TEST_PASSWORD = "test-password-2026"
ADMIN_PASSWORD = "agent-bootstrap-2026"


@pytest.fixture()
def test_engine(tmp_path: Path) -> Engine:
    engine = create_engine(
        f"sqlite+pysqlite:///{(tmp_path / 'core_edge.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session_factory(test_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def client(session_factory: sessionmaker[Session]) -> TestClient:
    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def agent_headers(client: TestClient, session_factory: sessionmaker[Session]) -> dict[str, str]:
    with session_factory() as db:
        agent = User(
            name="Grace Agent",
            email="grace.agent@example.com",
            password_hash=hash_password(ADMIN_PASSWORD),
            role="agent",
        )
        db.add(agent)
        db.commit()

    response = client.post(
        "/auth/token",
        data={"username": "grace.agent@example.com", "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return auth_headers(response.json()["access_token"])


def _register_employee(client: TestClient, *, email: str, name: str = "Employee") -> dict[str, str]:
    reg = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": TEST_PASSWORD},
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/auth/token",
        data={"username": email, "password": TEST_PASSWORD},
    )
    assert login.status_code == 200, login.text
    return auth_headers(login.json()["access_token"])


# ---------------------------------------------------------------------------
# T011 - auth/config/db/exception/schema/sla/seed edge cases
# ---------------------------------------------------------------------------


def test_create_access_token_accepts_data_mapping_and_user_id_alias() -> None:
    token = create_access_token(data={"sub": "42", "role": "employee"}, user_id=99)
    payload = verify_access_token(token)
    assert payload["sub"] == "99"
    assert payload["role"] == "employee"


def test_create_access_token_accepts_subject_mapping_and_claim_role() -> None:
    token = create_access_token(subject={"sub": "7", "role": "agent"})
    payload = verify_access_token(token)
    assert payload["sub"] == "7"
    assert payload["role"] == "agent"


def test_create_access_token_rejects_missing_subject() -> None:
    with pytest.raises(ValueError, match="subject is required"):
        create_access_token(data={"role": "employee"})


def test_create_access_token_rejects_missing_role() -> None:
    with pytest.raises(ValueError, match="role is required"):
        create_access_token(subject="1")


def test_get_current_user_rejects_invalid_role_claim(client: TestClient) -> None:
    token = create_access_token(subject="1", role="superuser")
    response = client.get("/auth/me", headers=auth_headers(token))
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_get_current_user_rejects_missing_db_user(client: TestClient) -> None:
    token = create_access_token(subject="99999", role="employee")
    response = client.get("/auth/me", headers=auth_headers(token))
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_settings_reject_wildcard_cors_origins() -> None:
    with pytest.raises(ValidationError):
        Settings(secret_key="x" * 32, cors_origins=["*"])


def test_user_not_found_error_handler_returns_problem_details(client: TestClient) -> None:
    async def _boom() -> None:
        raise UserNotFoundError(123)

    route_path = "/__user_missing"
    app.add_api_route(route_path, _boom, methods=["GET"])
    try:
        response = client.get(route_path)
    finally:
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != route_path
        ]

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"].endswith("/user-not-found")
    assert body["title"] == "User Not Found"
    assert body["detail"] == "User with id 123 does not exist."
    assert body["instance"] == route_path


def test_unhandled_exception_handler_returns_generic_problem(
    session_factory: sessionmaker[Session],
) -> None:
    async def _boom() -> None:
        raise RuntimeError("boom-secret")

    route_path = "/__boom"
    app.add_api_route(route_path, _boom, methods=["GET"])

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as local_client:
            response = local_client.get(route_path)
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.router.routes = [
            route for route in app.router.routes if getattr(route, "path", None) != route_path
        ]

    assert response.status_code == 500
    body = response.json()
    assert body["type"].endswith("/internal-error")
    assert body["title"] == "Internal Server Error"
    assert body["detail"] == "An unexpected error occurred."
    assert body["instance"] == route_path
    assert "boom-secret" not in response.text


def test_register_rejects_invalid_email_schema() -> None:
    with pytest.raises(ValidationError):
        UserRegister(name="Ada", email="not-an-email", password="password123")


def test_ticket_patch_rejects_explicit_null() -> None:
    with pytest.raises(ValidationError):
        TicketPatch(title=None)


def test_sqlite_foreign_key_listener_executes_pragma(tmp_path: Path) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{(tmp_path / 'fk.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", database_module._enable_sqlite_foreign_keys)
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        engine.dispose()


def test_get_db_yields_session_and_closes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeSession:
        closed = False

        def close(self) -> None:
            self.closed = True

    fake = FakeSession()
    monkeypatch.setattr(database_module, "SessionLocal", lambda: fake)

    generator = database_module.get_db()
    assert next(generator) is fake
    generator.close()
    assert fake.closed is True


def test_calculate_sla_due_at_returns_current_for_weekend_boundary_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app import sla

    monkeypatch.setitem(sla.BUSINESS_HOURS_BY_PRIORITY, "zero", 0)
    due = sla.calculate_sla_due_at(datetime(2026, 12, 14, 0, 0, tzinfo=UTC), "zero")
    assert due == datetime(2026, 12, 14, 0, 0, tzinfo=UTC)


def test_seed_main_prints_counts(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(seed_module, "seed", lambda: {"users": 1, "tickets": 2, "comments": 3})
    seed_module.main()
    output = capsys.readouterr().out
    assert "Seed complete: 1 users, 2 tickets, and 3 comments created." in output


# ---------------------------------------------------------------------------
# T012 - core route integration tests
# ---------------------------------------------------------------------------


def test_register_duplicate_email_precheck_returns_409(client: TestClient) -> None:
    payload = {"name": "Ada", "email": "ada.precheck@example.com", "password": TEST_PASSWORD}
    first = client.post("/auth/register", json=payload)
    assert first.status_code == 201
    second = client.post("/auth/register", json=payload)
    assert second.status_code == 409
    body = second.json()
    assert body["type"].endswith("/email-conflict")


def test_register_integrity_error_race_returns_409(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with session_factory() as db:
        db.add(
            User(
                name="Existing",
                email="race-register@example.com",
                password_hash=hash_password(TEST_PASSWORD),
                role="employee",
            )
        )
        db.commit()

    original_scalar = Session.scalar

    def fake_scalar(self: Session, statement, *args, **kwargs):
        if "users" in str(statement).lower():
            return None
        return original_scalar(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "scalar", fake_scalar)
    response = client.post(
        "/auth/register",
        json={"name": "Race", "email": "race-register@example.com", "password": TEST_PASSWORD},
    )
    assert response.status_code == 409
    assert response.json()["type"].endswith("/email-conflict")


def test_agent_create_user_duplicate_precheck_returns_409(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    payload = {
        "name": "Dup Agent Create",
        "email": "dup-agent@example.com",
        "password": TEST_PASSWORD,
        "role": "employee",
    }
    first = client.post("/users", headers=agent_headers, json=payload)
    assert first.status_code == 201
    second = client.post("/users", headers=agent_headers, json=payload)
    assert second.status_code == 409


def test_agent_create_user_integrity_error_race_returns_409(
    client: TestClient,
    session_factory: sessionmaker[Session],
    agent_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with session_factory() as db:
        db.add(
            User(
                name="Existing",
                email="race-agent@example.com",
                password_hash=hash_password(TEST_PASSWORD),
                role="employee",
            )
        )
        db.commit()

    original_scalar = Session.scalar

    def fake_scalar(self: Session, statement, *args, **kwargs):
        if "users" in str(statement).lower():
            return None
        return original_scalar(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "scalar", fake_scalar)
    response = client.post(
        "/users",
        headers=agent_headers,
        json={
            "name": "Race",
            "email": "race-agent@example.com",
            "password": TEST_PASSWORD,
            "role": "employee",
        },
    )
    assert response.status_code == 409
    assert response.json()["type"].endswith("/email-conflict")


def test_create_ticket_defaults_triage_source_to_ai_when_omitted(
    client: TestClient,
    session_factory: sessionmaker[Session],
) -> None:
    headers = _register_employee(client, email="ai-default@example.com")
    response = client.post(
        "/tickets",
        headers=headers,
        json={
            "title": "VPN access",
            "description": "Need VPN",
            "priority": "medium",
            "category": "general",
            "ai_category": "general",
            "ai_priority": "medium",
        },
    )
    assert response.status_code == 201, response.text
    ticket_id = response.json()["id"]

    with session_factory() as db:
        ticket = db.get(Ticket, ticket_id)
        assert ticket is not None
        assert ticket.triage_source == "ai"
        assert ticket.ai_category == "general"
        assert ticket.final_category == "general"
        assert ticket.overridden is False
