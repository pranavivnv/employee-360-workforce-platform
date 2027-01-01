from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import jwt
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
    monkeypatch.setenv("AUTH_JWT_SECRET", "employee-rbac-test-key-with-more-than-32-characters")
    monkeypatch.setenv("AUTH_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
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
        dbapi_connection.execute(
            """CREATE TABLE employee360.employees (
                employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code VARCHAR(30) NOT NULL UNIQUE,
                first_name VARCHAR(100) NOT NULL,
                last_name VARCHAR(100),
                email VARCHAR(255) NOT NULL UNIQUE,
                phone VARCHAR(20),
                department_id INTEGER NOT NULL,
                designation_id INTEGER NOT NULL,
                manager_id INTEGER,
                date_of_joining DATE NOT NULL,
                employment_type VARCHAR(30) NOT NULL,
                employment_status VARCHAR(30) NOT NULL DEFAULT 'Active',
                location VARCHAR(100),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT chk_employee_not_own_manager
                    CHECK (manager_id IS NULL OR manager_id <> employee_id),
                CONSTRAINT chk_employment_status
                    CHECK (employment_status IN ('Active', 'Inactive', 'Resigned', 'Terminated')),
                CONSTRAINT chk_employment_type
                    CHECK (employment_type IN ('Full-time', 'Part-time', 'Contract', 'Intern'))
            )"""
        )
        dbapi_connection.execute(
            "CREATE UNIQUE INDEX employee360.idx_employees_email_lower "
            "ON employees (lower(email))"
        )
        dbapi_connection.execute("""CREATE TABLE employee360.users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER UNIQUE,
            username VARCHAR(100) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT 1, last_login_at DATETIME,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        dbapi_connection.execute("""CREATE TABLE employee360.roles (
            role_id INTEGER PRIMARY KEY AUTOINCREMENT, role_name VARCHAR(50) NOT NULL UNIQUE,
            description TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        dbapi_connection.execute("""CREATE TABLE employee360.user_roles (
            user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, role_id))""")

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with TestSession.begin() as session:
        for role_name in ("CEO", "HR", "MANAGER", "EMPLOYEE"):
            session.execute(
                text("INSERT INTO employee360.roles (role_name) VALUES (:name)"),
                {"name": role_name},
            )
        user_id = session.execute(text("""INSERT INTO employee360.users
            (username, password_hash, is_active) VALUES ('test-ceo', 'unused-test-hash', 1)"""
        )).lastrowid
        role_id = session.execute(
            text("SELECT role_id FROM employee360.roles WHERE role_name = 'CEO'")
        ).scalar_one()
        session.execute(
            text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:uid, :rid)"),
            {"uid": user_id, "rid": role_id},
        )

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.session_factory = TestSession
        test_client.auth_user_id = user_id
        test_client.headers.update(
            {"Authorization": f"Bearer {create_access_token(user_id)}"}
        )
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


def assign_roles(client: TestClient, user_id: int, *role_names: str) -> None:
    with client.session_factory.begin() as session:
        session.execute(
            text("DELETE FROM employee360.user_roles WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        for role_name in role_names:
            role_id = session.execute(
                text("SELECT role_id FROM employee360.roles WHERE role_name = :name"),
                {"name": role_name},
            ).scalar_one_or_none()
            if role_id is None:
                role_id = session.execute(
                    text("INSERT INTO employee360.roles (role_name) VALUES (:name)"),
                    {"name": role_name},
                ).lastrowid
            session.execute(
                text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:uid, :rid)"),
                {"uid": user_id, "rid": role_id},
            )


def authenticate_as(client: TestClient, employee_id: int | None, *role_names: str) -> int:
    with client.session_factory.begin() as session:
        user_id = session.execute(
            text("""INSERT INTO employee360.users
                (employee_id, username, password_hash, is_active)
                VALUES (:employee_id, :username, 'unused-test-hash', 1)"""),
            {"employee_id": employee_id, "username": f"test-user-{uuid4().hex}"},
        ).lastrowid
        role_ids = {
            role_name: session.execute(
                text("SELECT role_id FROM employee360.roles WHERE role_name = :name"),
                {"name": role_name},
            ).scalar_one_or_none()
            for role_name in role_names
        }
        for role_name, role_id in role_ids.items():
            if role_id is None:
                role_id = session.execute(
                    text("INSERT INTO employee360.roles (role_name) VALUES (:name)"),
                    {"name": role_name},
                ).lastrowid
            session.execute(
                text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:uid, :rid)"),
                {"uid": user_id, "rid": role_id},
            )
    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    return user_id


def employee_id(response) -> int:
    assert response.status_code == 201, response.text
    return response.json()["employee_id"]


def employee_payload(**overrides):
    payload = {
        "employee_code": "AUTH-NEW",
        "first_name": "Auth",
        "last_name": "Test",
        "email": "auth-new@example.com",
        "department_id": 1,
        "designation_id": 1,
        "manager_id": None,
        "date_of_joining": "2024-01-15",
        "employment_type": "Full-time",
    }
    payload.update(overrides)
    return payload


def create_department(client: TestClient, name: str = "Engineering") -> int:
    existing = client.get("/api/v1/departments/", params={"search": name}).json()
    for department in existing["items"]:
        if department["department_name"] == name:
            return department["department_id"]
    response = client.post("/api/v1/departments/", json={"department_name": name})
    assert response.status_code == 201
    return response.json()["department_id"]


def create_designation(
    client: TestClient, department_id: int, name: str = "Engineer"
) -> int:
    existing = client.get(
        "/api/v1/designations/",
        params={"search": name, "department_id": department_id},
    ).json()
    for designation in existing["items"]:
        if designation["designation_name"] == name:
            return designation["designation_id"]
    response = client.post(
        "/api/v1/designations/",
        json={"designation_name": name, "department_id": department_id},
    )
    assert response.status_code == 201
    return response.json()["designation_id"]


def create_employee(
    client: TestClient,
    *,
    employee_code: str = "E-001",
    email: str = "person@example.com",
    department_id: int | None = None,
    designation_id: int | None = None,
    **overrides,
):
    if department_id is None:
        department_id = create_department(client)
    if designation_id is None:
        designation_id = create_designation(client, department_id)
    payload = {
        "employee_code": employee_code,
        "first_name": "  Alex ",
        "last_name": "Employee",
        "email": email,
        "phone": " 555-0100 ",
        "department_id": department_id,
        "designation_id": designation_id,
        "manager_id": None,
        "date_of_joining": date(2024, 1, 15).isoformat(),
        "employment_type": "Full-time",
        "location": "  New York ",
    }
    payload.update(overrides)
    return client.post("/api/v1/employees/", json=payload)


def test_create_employee(client):
    response = create_employee(client)
    assert response.status_code == 201
    data = response.json()
    assert data["employee_code"] == "E-001"
    assert data["first_name"] == "Alex"
    assert data["phone"] == "555-0100"
    assert data["location"] == "New York"
    assert data["employment_status"] == "Active"
    assert data["department_name"] == "Engineering"
    assert data["designation_name"] == "Engineer"


def test_duplicate_employee_code(client):
    assert create_employee(client).status_code == 201
    response = create_employee(client, employee_code="E-001", email="second@example.com")
    assert response.status_code == 409


def test_duplicate_email_is_case_insensitive(client):
    assert create_employee(client, email="person@example.com").status_code == 201
    response = create_employee(
        client, employee_code="E-002", email="PERSON@EXAMPLE.COM"
    )
    assert response.status_code == 409


def test_missing_department(client):
    response = create_employee(client, department_id=900, designation_id=900)
    assert response.status_code == 400


def test_inactive_department(client):
    department_id = create_department(client)
    designation_id = create_designation(client, department_id)
    client.patch(f"/api/v1/departments/{department_id}/deactivate")
    response = create_employee(
        client, department_id=department_id, designation_id=designation_id
    )
    assert response.status_code == 400
    assert "Department" in response.json()["detail"]


def test_missing_designation(client):
    department_id = create_department(client)
    response = create_employee(client, department_id=department_id, designation_id=900)
    assert response.status_code == 400


def test_inactive_designation(client):
    department_id = create_department(client)
    designation_id = create_designation(client, department_id)
    client.patch(f"/api/v1/designations/{designation_id}/deactivate")
    response = create_employee(
        client, department_id=department_id, designation_id=designation_id
    )
    assert response.status_code == 400
    assert "Designation" in response.json()["detail"]


def test_designation_must_belong_to_selected_department(client):
    first_department = create_department(client, "Engineering")
    second_department = create_department(client, "Operations")
    designation_id = create_designation(client, first_department)
    response = create_employee(
        client, department_id=second_department, designation_id=designation_id
    )
    assert response.status_code == 400
    assert "does not belong" in response.json()["detail"]


def test_missing_manager(client):
    response = create_employee(client, manager_id=900)
    assert response.status_code == 400


def test_inactive_manager(client):
    manager = create_employee(client, employee_code="E-M", email="manager@example.com").json()
    client.patch(f"/api/v1/employees/{manager['employee_id']}/deactivate")
    response = create_employee(
        client,
        employee_code="E-002",
        email="report@example.com",
        department_id=manager["department_id"],
        designation_id=manager["designation_id"],
        manager_id=manager["employee_id"],
    )
    assert response.status_code == 400


def test_employee_cannot_assign_self_as_manager(client):
    created = create_employee(client).json()
    response = client.put(
        f"/api/v1/employees/{created['employee_id']}",
        json={"manager_id": created["employee_id"]},
    )
    assert response.status_code == 400
    assert "own manager" in response.json()["detail"]


def test_circular_manager_assignment_is_rejected(client):
    first = create_employee(client, employee_code="E-001", email="first@example.com").json()
    second = create_employee(
        client,
        employee_code="E-002",
        email="second@example.com",
        department_id=first["department_id"],
        designation_id=first["designation_id"],
        manager_id=first["employee_id"],
    ).json()
    response = client.put(
        f"/api/v1/employees/{first['employee_id']}",
        json={"manager_id": second["employee_id"]},
    )
    assert response.status_code == 400
    assert "cycle" in response.json()["detail"]


def test_list_pagination_search_and_all_filters(client):
    dept_one = create_department(client, "Engineering")
    dept_two = create_department(client, "Operations")
    designation_one = create_designation(client, dept_one, "Engineer")
    designation_two = create_designation(client, dept_two, "Operator")
    manager = create_employee(
        client,
        employee_code="M-001",
        email="manager@example.com",
        department_id=dept_one,
        designation_id=designation_one,
    ).json()
    create_employee(
        client,
        employee_code="A-001",
        email="alice@example.com",
        department_id=dept_one,
        designation_id=designation_one,
        manager_id=manager["employee_id"],
        employment_type="Contract",
    )
    create_employee(
        client,
        employee_code="B-001",
        email="bob@example.com",
        department_id=dept_two,
        designation_id=designation_two,
        employment_type="Intern",
    )
    filtered = client.get(
        "/api/v1/employees/?skip=0&limit=10&search=alice&"
        f"department_id={dept_one}&designation_id={designation_one}&"
        f"manager_id={manager['employee_id']}&employment_type=Contract&"
        "employment_status=Active"
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["employee_code"] == "A-001"

    page = client.get("/api/v1/employees/?skip=1&limit=1")
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert page.json()["skip"] == 1
    assert len(page.json()["items"]) == 1

    code_search = client.get("/api/v1/employees/?search=B-001")
    assert code_search.json()["total"] == 1
    assert code_search.json()["items"][0]["email"] == "bob@example.com"


def test_get_employee_includes_related_names_and_manager(client):
    manager = create_employee(client).json()
    report = create_employee(
        client,
        employee_code="E-002",
        email="report@example.com",
        department_id=manager["department_id"],
        designation_id=manager["designation_id"],
        manager_id=manager["employee_id"],
    ).json()
    response = client.get(f"/api/v1/employees/{report['employee_id']}")
    assert response.status_code == 200
    assert response.json()["department_name"] == "Engineering"
    assert response.json()["designation_name"] == "Engineer"
    assert response.json()["manager"]["employee_id"] == manager["employee_id"]


def test_unknown_employee_returns_404(client):
    assert client.get("/api/v1/employees/900").status_code == 404


def test_update_preserves_unsupplied_fields_and_updates_supplied_fields(client):
    created = create_employee(client).json()
    response = client.put(
        f"/api/v1/employees/{created['employee_id']}",
        json={"first_name": "Updated"},
    )
    assert response.status_code == 200
    assert response.json()["first_name"] == "Updated"
    assert response.json()["employee_code"] == created["employee_code"]
    assert response.json()["email"] == created["email"]


def test_duplicate_email_during_update_is_case_insensitive(client):
    create_employee(client, employee_code="E-001", email="first@example.com")
    other = create_employee(client, employee_code="E-002", email="second@example.com").json()
    response = client.put(
        f"/api/v1/employees/{other['employee_id']}",
        json={"email": "FIRST@EXAMPLE.COM"},
    )
    assert response.status_code == 409


def test_duplicate_employee_code_during_update(client):
    create_employee(client, employee_code="E-001", email="first@example.com")
    other = create_employee(client, employee_code="E-002", email="second@example.com").json()
    response = client.put(
        f"/api/v1/employees/{other['employee_id']}",
        json={"employee_code": "E-001"},
    )
    assert response.status_code == 409


def test_invalid_manager_during_update(client):
    created = create_employee(client).json()
    response = client.put(
        f"/api/v1/employees/{created['employee_id']}", json={"manager_id": 900}
    )
    assert response.status_code == 400


def test_deactivate_employee_and_repeat_safely(client):
    created = create_employee(client).json()
    path = f"/api/v1/employees/{created['employee_id']}/deactivate"
    first = client.patch(path)
    second = client.patch(path)
    assert first.status_code == second.status_code == 200
    assert first.json()["employment_status"] == "Inactive"
    assert second.json()["employment_status"] == "Inactive"
    assert second.json()["employee_code"] == created["employee_code"]


def test_cannot_deactivate_employee_with_active_reports(client):
    manager = create_employee(client).json()
    create_employee(
        client,
        employee_code="E-002",
        email="report@example.com",
        department_id=manager["department_id"],
        designation_id=manager["designation_id"],
        manager_id=manager["employee_id"],
    )
    response = client.patch(f"/api/v1/employees/{manager['employee_id']}/deactivate")
    assert response.status_code == 409


def test_reactivate_employee(client):
    created = create_employee(client).json()
    path = f"/api/v1/employees/{created['employee_id']}"
    client.patch(f"{path}/deactivate")
    response = client.patch(f"{path}/activate")
    assert response.status_code == 200
    assert response.json()["employment_status"] == "Active"
    assert response.json()["employee_code"] == created["employee_code"]
    assert response.json()["department_id"] == created["department_id"]


def test_reactivation_requires_active_department(client):
    created = create_employee(client).json()
    employee_path = f"/api/v1/employees/{created['employee_id']}"
    client.patch(f"{employee_path}/deactivate")
    client.patch(f"/api/v1/departments/{created['department_id']}/deactivate")
    response = client.patch(f"{employee_path}/activate")
    assert response.status_code == 409
    assert client.get(employee_path).json()["employment_status"] == "Inactive"


def test_reactivation_requires_active_designation(client):
    created = create_employee(client).json()
    employee_path = f"/api/v1/employees/{created['employee_id']}"
    client.patch(f"{employee_path}/deactivate")
    client.patch(f"/api/v1/designations/{created['designation_id']}/deactivate")
    response = client.patch(f"{employee_path}/activate")
    assert response.status_code == 409


def test_reactivation_requires_active_manager(client):
    manager = create_employee(client).json()
    report = create_employee(
        client,
        employee_code="E-002",
        email="report@example.com",
        department_id=manager["department_id"],
        designation_id=manager["designation_id"],
        manager_id=manager["employee_id"],
    ).json()
    client.patch(f"/api/v1/employees/{report['employee_id']}/deactivate")
    client.patch(f"/api/v1/employees/{manager['employee_id']}/deactivate")
    response = client.patch(f"/api/v1/employees/{report['employee_id']}/activate")
    assert response.status_code == 409


def test_reactivate_already_active_employee_is_idempotent(client):
    created = create_employee(client).json()
    response = client.patch(f"/api/v1/employees/{created['employee_id']}/activate")
    assert response.status_code == 200
    assert response.json() == created


def test_manager_scope_includes_direct_and_indirect_reports_and_scopes_filters(client):
    department_id = create_department(client)
    designation_id = create_designation(client, department_id)
    manager_id = employee_id(create_employee(client, employee_code="M-1", email="m1@example.com"))
    direct_id = employee_id(create_employee(
        client, employee_code="D-1", email="d1@example.com",
        department_id=department_id, designation_id=designation_id, manager_id=manager_id,
    ))
    indirect_id = employee_id(create_employee(
        client, employee_code="I-1", email="i1@example.com",
        department_id=department_id, designation_id=designation_id, manager_id=direct_id,
    ))
    second_direct_id = employee_id(create_employee(
        client, employee_code="D-2", email="d2@example.com",
        department_id=department_id, designation_id=designation_id, manager_id=manager_id,
    ))
    other_manager_id = employee_id(create_employee(client, employee_code="M-2", email="m2@example.com"))
    outside_id = employee_id(create_employee(
        client, employee_code="OUT-1", email="outside@example.com",
        department_id=department_id, designation_id=designation_id, manager_id=other_manager_id,
    ))
    authenticate_as(client, manager_id, "MANAGER")

    response = client.get("/api/v1/employees/?skip=0&limit=20")
    ids = {item["employee_id"] for item in response.json()["items"]}
    assert response.status_code == 200
    assert ids == {direct_id, indirect_id, second_direct_id}
    assert response.json()["total"] == 3

    page = client.get("/api/v1/employees/?skip=1&limit=1")
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 1

    assert client.get("/api/v1/employees/?search=OUT-1").json()["total"] == 0
    assert client.get(f"/api/v1/employees/?manager_id={other_manager_id}").json()["total"] == 0
    assert client.get(f"/api/v1/employees/?manager_id={manager_id}").json()["total"] == 2
    assert client.get(f"/api/v1/employees/?department_id={department_id}").json()["total"] == 3
    assert client.get("/api/v1/employees/?department_id=9999").json()["total"] == 0
    assert client.get(f"/api/v1/employees/?designation_id={designation_id}").json()["total"] == 3
    assert client.get("/api/v1/employees/?employment_type=Full-time").json()["total"] == 3
    assert client.get("/api/v1/employees/?employment_status=Inactive").json()["total"] == 0
    assert client.get(f"/api/v1/employees/?employee_id={outside_id}").json()["total"] == 3

    direct = client.get(f"/api/v1/employees/{direct_id}")
    indirect = client.get(f"/api/v1/employees/{indirect_id}")
    assert direct.status_code == indirect.status_code == 200
    assert direct.json()["manager"] is None
    assert direct.json()["manager_id"] == manager_id
    assert indirect.json()["manager"] is None
    assert indirect.json()["manager_id"] == direct_id
    assert all(item["manager"] is None for item in response.json()["items"])
    assert client.get(f"/api/v1/employees/{manager_id}").status_code == 404
    assert client.get(f"/api/v1/employees/{outside_id}").status_code == 404
    assert client.get("/api/v1/employees/999999").status_code == 404


def test_manager_can_update_only_phone_for_in_scope_reports(client):
    manager_id = employee_id(create_employee(client, employee_code="M-1", email="m1@example.com"))
    report_id = employee_id(create_employee(
        client, employee_code="R-1", email="r1@example.com", manager_id=manager_id,
    ))
    other_manager_id = employee_id(
        create_employee(client, employee_code="M-2", email="m2@example.com")
    )
    outside_id = employee_id(create_employee(
        client, employee_code="R-2", email="r2@example.com", manager_id=other_manager_id,
    ))
    authenticate_as(client, manager_id, "MANAGER")

    response = client.put(f"/api/v1/employees/{report_id}", json={"phone": "555-2222"})
    assert response.status_code == 200
    assert response.json()["phone"] == "555-2222"
    assert response.json()["manager"] is None
    assert response.json()["manager_id"] == manager_id
    for field, value in {
        "first_name": "Changed",
        "last_name": "Changed",
        "email": "changed@example.com",
        "employee_code": "CHANGED",
        "department_id": 1,
        "designation_id": 1,
        "date_of_joining": "2025-01-01",
        "employment_type": "Contract",
        "manager_id": None,
        "location": "Restricted",
        "employment_status": "Inactive",
    }.items():
        denied = client.put(f"/api/v1/employees/{report_id}", json={field: value})
        expected_status = 422 if field == "employment_status" else 403
        assert denied.status_code == expected_status, (field, denied.text)
    for field in ("department_id", "designation_id", "date_of_joining", "employment_type"):
        denied = client.put(f"/api/v1/employees/{report_id}", json={field: None})
        assert denied.status_code == 403, (field, denied.text)

    assert client.put(f"/api/v1/employees/999999", json={"phone": "555-3333"}).status_code == 404
    assert client.put(f"/api/v1/employees/{outside_id}", json={"first_name": "IDOR"}).status_code == 404
    assert client.post("/api/v1/employees/", json=employee_payload()).status_code == 403
    assert client.patch(f"/api/v1/employees/{report_id}/activate").status_code == 403
    assert client.patch(f"/api/v1/employees/{report_id}/deactivate").status_code == 403


def test_employee_self_scope_and_field_allowlist(client):
    supervisor_id = employee_id(
        create_employee(client, employee_code="SUP-1", email="supervisor@example.com")
    )
    own_id = employee_id(create_employee(
        client, employee_code="SELF-1", email="self@example.com", manager_id=supervisor_id,
    ))
    other_id = employee_id(create_employee(client, employee_code="OTHER-1", email="other@example.com"))
    user_id = authenticate_as(client, own_id, "EMPLOYEE")

    listing = client.get("/api/v1/employees/?employee_id=9999")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert [item["employee_id"] for item in listing.json()["items"]] == [own_id]
    assert listing.json()["items"][0]["manager"] is None
    assert listing.json()["items"][0]["manager_id"] == supervisor_id
    assert client.get("/api/v1/employees/?manager_id=9999").json()["total"] == 0
    own_profile = client.get(f"/api/v1/employees/{own_id}")
    assert own_profile.status_code == 200
    assert own_profile.json()["manager"] is None
    assert own_profile.json()["manager_id"] == supervisor_id
    assert client.get(f"/api/v1/employees/{other_id}").status_code == 404

    response = client.put(
        f"/api/v1/employees/{own_id}",
        json={
            "first_name": "Updated",
            "last_name": "Name",
            "email": "updated-self@example.com",
            "phone": "555-4444",
        },
    )
    assert response.status_code == 200
    assert response.json()["first_name"] == "Updated"
    assert response.json()["last_name"] == "Name"
    assert response.json()["email"] == "updated-self@example.com"
    assert response.json()["phone"] == "555-4444"
    assert response.json()["manager"] is None
    assert response.json()["manager_id"] == supervisor_id
    assert client.put(f"/api/v1/employees/{other_id}", json={"first_name": "IDOR"}).status_code == 404

    for field, value in {
        "employee_code": "SELF-NEW",
        "department_id": 1,
        "designation_id": 1,
        "date_of_joining": "2025-01-01",
        "employment_type": "Contract",
        "manager_id": None,
        "location": "Restricted",
        "employment_status": "Inactive",
    }.items():
        denied = client.put(f"/api/v1/employees/{own_id}", json={field: value})
        expected_status = 422 if field == "employment_status" else 403
        assert denied.status_code == expected_status, (field, denied.text)
    for field in ("employee_code", "department_id", "designation_id", "date_of_joining", "employment_type"):
        denied = client.put(f"/api/v1/employees/{own_id}", json={field: None})
        assert denied.status_code == 403, (field, denied.text)
    assert client.put(
        f"/api/v1/employees/{own_id}", json={"employment_status": None}
    ).status_code == 422
    assert client.post("/api/v1/employees/", json=employee_payload()).status_code == 403
    assert client.patch(f"/api/v1/employees/{own_id}/activate").status_code == 403
    assert client.patch(f"/api/v1/employees/{own_id}/deactivate").status_code == 403
    assign_roles(client, user_id, "EMPLOYEE", "MANAGER")
    assert client.get("/api/v1/employees/").json()["total"] == 1
    assert client.get(f"/api/v1/employees/{other_id}").status_code == 404


def test_missing_link_auth_failures_and_inactive_user_are_handled(client):
    client.headers.pop("Authorization")
    assert client.get("/api/v1/employees/").status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token.value"
    assert client.get("/api/v1/employees/").status_code == 401

    no_link_user_id = authenticate_as(client, None, "EMPLOYEE")
    assert client.get("/api/v1/employees/").status_code == 403
    assert client.get("/api/v1/employees/1").status_code == 403

    with client.session_factory.begin() as session:
        session.execute(
            text("UPDATE employee360.users SET is_active = 0 WHERE user_id = :id"),
            {"id": no_link_user_id},
        )
    assert client.get("/api/v1/employees/").status_code == 401


@pytest.mark.parametrize("role_name", ["MANAGER", "EMPLOYEE"])
def test_user_without_employee_link_cannot_get_employee_scope(client, role_name):
    authenticate_as(client, None, role_name)
    assert client.get("/api/v1/employees/").status_code == 403
    assert client.get("/api/v1/employees/1").status_code == 403


@pytest.mark.parametrize("role_name", ["CEO", "HR"])
def test_ceo_and_hr_retain_full_employee_permissions(client, role_name):
    if role_name == "HR":
        assign_roles(client, client.auth_user_id, "HR")
    department_id = create_department(client)
    designation_id = create_designation(client, department_id)
    manager_id = employee_id(
        create_employee(
            client,
            employee_code=f"{role_name}-MGR",
            email=f"{role_name.lower()}-manager@example.com",
            department_id=department_id,
            designation_id=designation_id,
        )
    )
    created = client.post(
        "/api/v1/employees/",
        json=employee_payload(
            employee_code=f"{role_name}-NEW",
            email=f"{role_name.lower()}-new@example.com",
            department_id=department_id,
            designation_id=designation_id,
            manager_id=manager_id,
        ),
    )
    assert created.status_code == 201
    created_id = created.json()["employee_id"]
    assert created.json()["manager"]["employee_id"] == manager_id
    assert created.json()["manager"]["email"] == f"{role_name.lower()}-manager@example.com"
    profile = client.get(f"/api/v1/employees/{created_id}")
    assert profile.status_code == 200
    assert profile.json()["manager"]["employee_id"] == manager_id
    assert profile.json()["manager_id"] == manager_id
    listed = client.get(f"/api/v1/employees/?search={role_name}-NEW").json()
    assert listed["total"] == 1
    assert listed["items"][0]["manager"]["employee_id"] == manager_id

    updated = client.put(
        f"/api/v1/employees/{created_id}",
        json={
            "employee_code": f"{role_name}-UPDATED",
            "first_name": "Updated",
            "last_name": "Profile",
            "email": f"{role_name.lower()}-updated@example.com",
            "phone": "555-9898",
            "department_id": department_id,
            "designation_id": designation_id,
            "manager_id": manager_id,
            "date_of_joining": "2025-02-01",
            "employment_type": "Contract",
            "location": "Remote",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["manager"]["employee_id"] == manager_id
    assert updated.json()["manager_id"] == manager_id
    assert updated.json()["employment_type"] == "Contract"
    assert updated.json()["location"] == "Remote"
    assert client.patch(f"/api/v1/employees/{created_id}/deactivate").status_code == 200
    assert client.patch(f"/api/v1/employees/{created_id}/activate").status_code == 200


def test_missing_and_invalid_tokens_are_rejected_on_every_employee_operation(client):
    operations = [
        ("post", "/api/v1/employees/", employee_payload()),
        ("get", "/api/v1/employees/", None),
        ("get", "/api/v1/employees/1", None),
        ("put", "/api/v1/employees/1", {"phone": "555-1111"}),
        ("patch", "/api/v1/employees/1/activate", None),
        ("patch", "/api/v1/employees/1/deactivate", None),
    ]
    client.headers.pop("Authorization")
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token.value"
    for method, path, payload in operations:
        assert client.request(method, path, json=payload).status_code == 401


def test_manager_with_no_reports_gets_empty_scoped_list(client):
    manager_id = employee_id(create_employee(client, employee_code="M-EMPTY", email="empty@example.com"))
    authenticate_as(client, manager_id, "MANAGER")
    response = client.get("/api/v1/employees/")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_persisted_roles_ignore_forged_claims_and_admin_roles_take_precedence(client):
    other_id = employee_id(create_employee(client, employee_code="OTHER-1", email="other@example.com"))
    own_id = employee_id(create_employee(
        client, employee_code="SELF-1", email="self@example.com", manager_id=other_id,
    ))
    user_id = authenticate_as(client, own_id, "EMPLOYEE")
    forged = jwt.encode(
        {
            "sub": str(user_id),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "roles": ["CEO"],
        },
        "employee-rbac-test-key-with-more-than-32-characters",
        algorithm="HS256",
    )
    client.headers["Authorization"] = f"Bearer {forged}"
    assert client.get(f"/api/v1/employees/{other_id}").status_code == 404

    assign_roles(client, user_id, "EMPLOYEE", "MANAGER", "HR")
    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    assert client.get("/api/v1/employees/").json()["total"] == 2
    admin_view = client.get(f"/api/v1/employees/{own_id}")
    assert admin_view.status_code == 200
    assert admin_view.json()["manager"]["employee_id"] == other_id


def test_manager_scope_excludes_self_and_terminates_on_legacy_cycle(client):
    manager_id = employee_id(create_employee(client, employee_code="M-1", email="m1@example.com"))
    report_id = employee_id(create_employee(
        client, employee_code="R-1", email="r1@example.com", manager_id=manager_id,
    ))
    authenticate_as(client, manager_id, "MANAGER")
    with client.session_factory.begin() as session:
        session.execute(
            text("UPDATE employee360.employees SET manager_id = :manager WHERE employee_id = :report"),
            {"manager": report_id, "report": manager_id},
        )
    response = client.get("/api/v1/employees/")
    assert response.status_code == 200
    assert [item["employee_id"] for item in response.json()["items"]] == [report_id]
    assert response.json()["total"] == 1


def test_unknown_role_cannot_access_employee_api(client):
    user_id = authenticate_as(client, None, "UNRECOGNIZED")
    assert client.get("/api/v1/employees/").status_code == 403
    assert user_id > 0


def test_swagger_lists_employee_routes(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/employees/" in paths
    assert "/api/v1/employees/{employee_id}/activate" in paths
    assert "/api/v1/employees/{employee_id}/deactivate" in paths
