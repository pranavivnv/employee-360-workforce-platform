import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", "department-test-key-with-more-than-32-characters")
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def attach_schema(dbapi_connection, _connection_record):
        dbapi_connection.execute("ATTACH DATABASE ':memory:' AS employee360")
        dbapi_connection.execute(
            """CREATE TABLE employee360.departments (
                department_id INTEGER PRIMARY KEY AUTOINCREMENT,
                department_name VARCHAR(100) NOT NULL UNIQUE,
                description TEXT,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with TestSession.begin() as session:
        session.execute(text("""CREATE TABLE employee360.employees (
            employee_id INTEGER PRIMARY KEY, employee_code VARCHAR(30) NOT NULL,
            first_name VARCHAR(100) NOT NULL, last_name VARCHAR(100), email VARCHAR(255) NOT NULL,
            phone VARCHAR(20), department_id INTEGER NOT NULL, designation_id INTEGER NOT NULL,
            manager_id INTEGER, date_of_joining DATE NOT NULL, employment_type VARCHAR(30) NOT NULL,
            employment_status VARCHAR(30) NOT NULL DEFAULT 'Active', location VARCHAR(100),
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
        session.execute(text("""CREATE TABLE employee360.users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER,
            username VARCHAR(100) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT 1, last_login_at DATETIME,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
        session.execute(text("""CREATE TABLE employee360.roles (
            role_id INTEGER PRIMARY KEY AUTOINCREMENT, role_name VARCHAR(50) NOT NULL UNIQUE,
            description TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)"""))
        session.execute(text("""CREATE TABLE employee360.user_roles (
            user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, role_id))"""))
        for role_name in ("CEO", "HR", "MANAGER", "EMPLOYEE"):
            session.execute(text("INSERT INTO employee360.roles (role_name) VALUES (:name)"), {"name": role_name})
        user_id = session.execute(text("""INSERT INTO employee360.users
            (username, password_hash, is_active) VALUES ('test-user', 'not-used', 1)""")).lastrowid
        role_id = session.execute(text("SELECT role_id FROM employee360.roles WHERE role_name = 'CEO'")).scalar_one()
        session.execute(text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
                        {"user_id": user_id, "role_id": role_id})

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.session_factory = TestSession
        test_client.auth_user_id = user_id
        test_client.headers.update({"Authorization": f"Bearer {create_access_token(user_id)}"})
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


def assign_role(client: TestClient, role_name: str):
    with client.session_factory.begin() as session:
        role_id = session.execute(
            text("SELECT role_id FROM employee360.roles WHERE role_name = :name"),
            {"name": role_name},
        ).scalar_one()
        session.execute(
            text("DELETE FROM employee360.user_roles WHERE user_id = :user_id"),
            {"user_id": client.auth_user_id},
        )
        session.execute(
            text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
            {"user_id": client.auth_user_id, "role_id": role_id},
        )


def test_create_department(client):
    response = client.post("/api/v1/departments/", json={"department_name": "  People  "})
    assert response.status_code == 201
    assert response.json()["department_name"] == "People"
    assert response.json()["is_active"] is True


def test_create_rejects_empty_department_name(client):
    response = client.post("/api/v1/departments/", json={"department_name": "   "})
    assert response.status_code == 422


def test_create_rejects_duplicate_department_name(client):
    payload = {"department_name": "People"}
    assert client.post("/api/v1/departments/", json=payload).status_code == 201
    assert client.post("/api/v1/departments/", json=payload).status_code == 409


def test_list_and_paginate_departments(client):
    for name in ("Alpha", "Bravo", "Charlie"):
        assert client.post("/api/v1/departments/", json={"department_name": name}).status_code == 201
    response = client.get("/api/v1/departments/?skip=1&limit=1")
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert response.json()["items"][0]["department_name"] == "Bravo"


def test_search_and_active_status_filter(client):
    first = client.post("/api/v1/departments/", json={"department_name": "People Ops"}).json()
    client.post("/api/v1/departments/", json={"department_name": "Finance"})
    client.patch(f"/api/v1/departments/{first['department_id']}/deactivate")
    response = client.get("/api/v1/departments/?search=people&is_active=false")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["department_name"] == "People Ops"


def test_get_existing_department(client):
    created = client.post("/api/v1/departments/", json={"department_name": "People"}).json()
    response = client.get(f"/api/v1/departments/{created['department_id']}")
    assert response.status_code == 200
    assert response.json()["department_name"] == "People"


def test_get_nonexistent_department(client):
    assert client.get("/api/v1/departments/999").status_code == 404


def test_update_department(client):
    created = client.post("/api/v1/departments/", json={"department_name": "People"}).json()
    response = client.put(
        f"/api/v1/departments/{created['department_id']}",
        json={"department_name": "Human Resources", "description": "Company people"},
    )
    assert response.status_code == 200
    assert response.json()["department_name"] == "Human Resources"
    assert response.json()["description"] == "Company people"


def test_update_rejects_duplicate_name(client):
    first = client.post("/api/v1/departments/", json={"department_name": "People"}).json()
    second = client.post("/api/v1/departments/", json={"department_name": "Finance"}).json()
    response = client.put(
        f"/api/v1/departments/{second['department_id']}",
        json={"department_name": "People"},
    )
    assert response.status_code == 409


def test_deactivate_and_repeat_deactivation(client):
    created = client.post("/api/v1/departments/", json={"department_name": "People"}).json()
    path = f"/api/v1/departments/{created['department_id']}/deactivate"
    response = client.patch(path)
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    repeated = client.patch(path)
    assert repeated.status_code == 200
    assert repeated.json()["is_active"] is False


def test_activate_department_preserves_fields_and_updates_timestamp(client):
    created = client.post(
        "/api/v1/departments/",
        json={"department_name": "People", "description": "People operations"},
    ).json()
    path = f"/api/v1/departments/{created['department_id']}"
    client.patch(f"{path}/deactivate")
    inactive = client.get(path).json()

    response = client.patch(f"{path}/activate")

    assert response.status_code == 200
    activated = response.json()
    assert activated["is_active"] is True
    assert activated["department_id"] == inactive["department_id"]
    assert activated["department_name"] == inactive["department_name"]
    assert activated["description"] == inactive["description"]
    assert activated["created_at"] == inactive["created_at"]
    assert activated["updated_at"] != inactive["updated_at"]


def test_activate_already_active_department_is_idempotent(client):
    created = client.post(
        "/api/v1/departments/", json={"department_name": "People"}
    ).json()
    response = client.patch(f"/api/v1/departments/{created['department_id']}/activate")
    assert response.status_code == 200
    assert response.json() == created


def test_activate_nonexistent_department_returns_404(client):
    assert client.patch("/api/v1/departments/9876/activate").status_code == 404


def test_swagger_lists_department_routes(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/departments/" in schema["paths"]
    assert "patch" in schema["paths"]["/api/v1/departments/{department_id}/activate"]


@pytest.mark.parametrize("role_name", ["CEO", "HR"])
def test_ceo_and_hr_can_reach_all_department_operations(client, role_name):
    assign_role(client, role_name)
    operations = [
        ("post", "/api/v1/departments/", {"department_name": "Authorized Department"}),
        ("get", "/api/v1/departments/", None),
        ("get", "/api/v1/departments/1", None),
        ("put", "/api/v1/departments/1", {"department_name": "Renamed Department"}),
        ("patch", "/api/v1/departments/1/deactivate", None),
        ("patch", "/api/v1/departments/1/activate", None),
    ]
    for method, path, payload in operations:
        response = client.request(method, path, json=payload)
        assert response.status_code not in (401, 403), (method, path, response.text)


@pytest.mark.parametrize("role_name", ["MANAGER", "EMPLOYEE"])
def test_manager_and_employee_cannot_access_department_operations(client, role_name):
    assign_role(client, role_name)
    operations = [
        ("post", "/api/v1/departments/", {"department_name": "Denied Department"}),
        ("get", "/api/v1/departments/", None),
        ("get", "/api/v1/departments/1", None),
        ("put", "/api/v1/departments/1", {"department_name": "Denied Department"}),
        ("patch", "/api/v1/departments/1/deactivate", None),
        ("patch", "/api/v1/departments/1/activate", None),
    ]
    for method, path, payload in operations:
        response = client.request(method, path, json=payload)
        assert response.status_code == 403, (method, path, response.text)


def test_department_operations_reject_missing_and_invalid_authentication(client):
    client.headers.pop("Authorization")
    operations = [
        ("post", "/api/v1/departments/", {"department_name": "Auth Department"}),
        ("get", "/api/v1/departments/", None),
        ("get", "/api/v1/departments/1", None),
        ("put", "/api/v1/departments/1", {"department_name": "Auth Department"}),
        ("patch", "/api/v1/departments/1/deactivate", None),
        ("patch", "/api/v1/departments/1/activate", None),
    ]
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token.value"
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401
