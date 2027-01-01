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
    monkeypatch.setenv("AUTH_JWT_SECRET", "designation-test-key-with-more-than-32-characters")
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
        dbapi_connection.execute(
            """CREATE TABLE employee360.designations (
                designation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                designation_name VARCHAR(100) NOT NULL,
                department_id INTEGER,
                description TEXT,
                is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_designation_department
                    UNIQUE (designation_name, department_id)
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


def create_department(client: TestClient, name: str) -> int:
    response = client.post("/api/v1/departments/", json={"department_name": name})
    assert response.status_code == 201
    return response.json()["department_id"]


def create_designation(client: TestClient, name: str, department_id: int | None = None):
    return client.post(
        "/api/v1/designations/",
        json={"designation_name": name, "department_id": department_id},
    )


def test_create_designation(client):
    department_id = create_department(client, "Engineering")
    response = create_designation(client, "  Architect  ", department_id)
    assert response.status_code == 201
    assert response.json()["designation_name"] == "Architect"
    assert response.json()["department_id"] == department_id
    assert response.json()["is_active"] is True


def test_create_rejects_empty_designation_name(client):
    response = create_designation(client, "   ")
    assert response.status_code == 422


def test_duplicate_name_in_same_department_is_rejected(client):
    department_id = create_department(client, "Engineering")
    assert create_designation(client, "Engineer", department_id).status_code == 201
    assert create_designation(client, "Engineer", department_id).status_code == 409


def test_same_name_in_different_departments_is_allowed(client):
    first_department = create_department(client, "Engineering")
    second_department = create_department(client, "Operations")
    assert create_designation(client, "Manager", first_department).status_code == 201
    assert create_designation(client, "Manager", second_department).status_code == 201


def test_missing_department_is_rejected(client):
    response = create_designation(client, "Engineer", 9876)
    assert response.status_code == 404
    assert response.json()["detail"] == "Department not found"


def test_null_department_is_allowed_and_duplicate_names_follow_database_rules(client):
    first = create_designation(client, "Consultant")
    second = create_designation(client, "Consultant")
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["department_id"] is None


def test_list_pagination_search_and_filters(client):
    engineering = create_department(client, "Engineering")
    operations = create_department(client, "Operations")
    create_designation(client, "Senior Engineer", engineering)
    create_designation(client, "Junior Engineer", engineering)
    inactive = create_designation(client, "Engineer Manager", operations).json()
    client.patch(f"/api/v1/designations/{inactive['designation_id']}/deactivate")

    response = client.get(
        "/api/v1/designations/?skip=1&limit=1&search=engineer&department_id="
        f"{engineering}&is_active=true"
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1
    assert response.json()["skip"] == 1
    assert response.json()["limit"] == 1


def test_get_existing_designation(client):
    created = create_designation(client, "Analyst").json()
    response = client.get(f"/api/v1/designations/{created['designation_id']}")
    assert response.status_code == 200
    assert response.json()["designation_name"] == "Analyst"


def test_get_nonexistent_designation(client):
    assert client.get("/api/v1/designations/9876").status_code == 404


def test_update_designation(client):
    department_id = create_department(client, "Engineering")
    created = create_designation(client, "Engineer", department_id).json()
    response = client.put(
        f"/api/v1/designations/{created['designation_id']}",
        json={
            "designation_name": "Systems Engineer",
            "department_id": department_id,
            "description": "Builds systems",
        },
    )
    assert response.status_code == 200
    assert response.json()["designation_name"] == "Systems Engineer"
    assert response.json()["description"] == "Builds systems"


def test_update_rejects_duplicate_name_in_same_department(client):
    department_id = create_department(client, "Engineering")
    create_designation(client, "Engineer", department_id)
    other = create_designation(client, "Architect", department_id).json()
    response = client.put(
        f"/api/v1/designations/{other['designation_id']}",
        json={"designation_name": "Engineer", "department_id": department_id},
    )
    assert response.status_code == 409


def test_update_can_change_department_and_set_it_to_null(client):
    first_department = create_department(client, "Engineering")
    second_department = create_department(client, "Operations")
    created = create_designation(client, "Lead", first_department).json()
    path = f"/api/v1/designations/{created['designation_id']}"
    moved = client.put(
        path,
        json={"designation_name": "Lead", "department_id": second_department},
    )
    assert moved.status_code == 200
    assert moved.json()["department_id"] == second_department
    unassigned = client.put(path, json={"designation_name": "Lead", "department_id": None})
    assert unassigned.status_code == 200
    assert unassigned.json()["department_id"] is None


def test_update_rejects_missing_department(client):
    created = create_designation(client, "Analyst").json()
    response = client.put(
        f"/api/v1/designations/{created['designation_id']}",
        json={"designation_name": "Analyst", "department_id": 9876},
    )
    assert response.status_code == 404


def test_deactivate_and_repeated_deactivation(client):
    created = create_designation(client, "Analyst").json()
    path = f"/api/v1/designations/{created['designation_id']}/deactivate"
    response = client.patch(path)
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    repeated = client.patch(path)
    assert repeated.status_code == 200
    assert repeated.json()["is_active"] is False


def test_activate_designation_preserves_fields(client):
    department_id = create_department(client, "Engineering")
    created = client.post(
        "/api/v1/designations/",
        json={
            "designation_name": "Architect",
            "department_id": department_id,
            "description": "Designs systems",
        },
    ).json()
    path = f"/api/v1/designations/{created['designation_id']}"
    client.patch(f"{path}/deactivate")
    inactive = client.get(path).json()

    response = client.patch(f"{path}/activate")

    assert response.status_code == 200
    activated = response.json()
    assert activated["is_active"] is True
    assert activated["designation_id"] == inactive["designation_id"]
    assert activated["designation_name"] == inactive["designation_name"]
    assert activated["department_id"] == inactive["department_id"]
    assert activated["description"] == inactive["description"]
    assert activated["description"] == "Designs systems"
    assert activated["created_at"] == inactive["created_at"]


def test_activate_already_active_designation_is_idempotent(client):
    created = create_designation(client, "Architect").json()
    response = client.patch(
        f"/api/v1/designations/{created['designation_id']}/activate"
    )
    assert response.status_code == 200
    assert response.json() == created


def test_activate_nonexistent_designation_returns_404(client):
    assert client.patch("/api/v1/designations/9876/activate").status_code == 404


def test_activate_designation_with_inactive_department_returns_conflict(client):
    department_id = create_department(client, "Engineering")
    created = create_designation(client, "Architect", department_id).json()
    path = f"/api/v1/designations/{created['designation_id']}"
    client.patch(f"{path}/deactivate")
    client.patch(f"/api/v1/departments/{department_id}/deactivate")

    response = client.patch(f"{path}/activate")

    assert response.status_code == 409
    assert "reactivate the department first" in response.json()["detail"]
    persisted = client.get(path).json()
    assert persisted["is_active"] is False
    assert persisted["designation_name"] == created["designation_name"]
    assert persisted["department_id"] == department_id


def test_activate_designation_with_null_department(client):
    created = create_designation(client, "Consultant").json()
    path = f"/api/v1/designations/{created['designation_id']}"
    client.patch(f"{path}/deactivate")
    response = client.patch(f"{path}/activate")

    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert response.json()["designation_name"] == created["designation_name"]
    assert response.json()["department_id"] is None


def test_swagger_lists_designation_routes(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/designations/" in schema["paths"]
    assert "patch" in schema["paths"]["/api/v1/designations/{designation_id}/activate"]


@pytest.mark.parametrize("role_name", ["CEO", "HR"])
def test_ceo_and_hr_can_reach_all_designation_operations(client, role_name):
    assign_role(client, role_name)
    operations = [
        ("post", "/api/v1/designations/", {"designation_name": "Authorized Designation"}),
        ("get", "/api/v1/designations/", None),
        ("get", "/api/v1/designations/1", None),
        ("put", "/api/v1/designations/1", {"designation_name": "Renamed Designation"}),
        ("patch", "/api/v1/designations/1/deactivate", None),
        ("patch", "/api/v1/designations/1/activate", None),
    ]
    for method, path, payload in operations:
        response = client.request(method, path, json=payload)
        assert response.status_code not in (401, 403), (method, path, response.text)


@pytest.mark.parametrize("role_name", ["MANAGER", "EMPLOYEE"])
def test_manager_and_employee_cannot_access_designation_operations(client, role_name):
    assign_role(client, role_name)
    operations = [
        ("post", "/api/v1/designations/", {"designation_name": "Denied Designation"}),
        ("get", "/api/v1/designations/", None),
        ("get", "/api/v1/designations/1", None),
        ("put", "/api/v1/designations/1", {"designation_name": "Denied Designation"}),
        ("patch", "/api/v1/designations/1/deactivate", None),
        ("patch", "/api/v1/designations/1/activate", None),
    ]
    for method, path, payload in operations:
        response = client.request(method, path, json=payload)
        assert response.status_code == 403, (method, path, response.text)


def test_designation_operations_reject_missing_and_invalid_authentication(client):
    client.headers.pop("Authorization")
    operations = [
        ("post", "/api/v1/designations/", {"designation_name": "Auth Designation"}),
        ("get", "/api/v1/designations/", None),
        ("get", "/api/v1/designations/1", None),
        ("put", "/api/v1/designations/1", {"designation_name": "Auth Designation"}),
        ("patch", "/api/v1/designations/1/deactivate", None),
        ("patch", "/api/v1/designations/1/activate", None),
    ]
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token.value"
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401
