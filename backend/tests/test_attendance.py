from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app

DAY = "2025-04-10"
CHECK_IN = "2025-04-10T09:00:00+05:30"
CHECK_OUT = "2025-04-10T17:00:00+05:30"
TEST_CEO_PRINCIPAL = AuthenticatedPrincipal(
    user=SimpleNamespace(user_id=1, employee_id=None),
    user_id=1,
    employee_id=None,
    role_names=frozenset({"CEO"}),
)

@compiles(JSONB, "sqlite")
def compile_jsonb_for_sqlite(_type, _compiler, **_kw):
    return "JSON"


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def attach_schema(connection, _record):
        connection.execute("ATTACH DATABASE ':memory:' AS employee360")
        connection.execute(
            """CREATE TABLE employee360.departments (
                department_id INTEGER PRIMARY KEY AUTOINCREMENT,
                department_name VARCHAR(100) NOT NULL UNIQUE,
                description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        connection.execute(
            """CREATE TABLE employee360.designations (
                designation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                designation_name VARCHAR(100) NOT NULL, department_id INTEGER,
                description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_designation_department UNIQUE (designation_name, department_id)
            )"""
        )
        connection.execute(
            """CREATE TABLE employee360.employees (
                employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_code VARCHAR(30) NOT NULL UNIQUE,
                first_name VARCHAR(100) NOT NULL, last_name VARCHAR(100),
                email VARCHAR(255) NOT NULL UNIQUE, phone VARCHAR(20),
                department_id INTEGER NOT NULL, designation_id INTEGER NOT NULL,
                manager_id INTEGER, date_of_joining DATE NOT NULL,
                employment_type VARCHAR(30) NOT NULL,
                employment_status VARCHAR(30) NOT NULL DEFAULT 'Active',
                location VARCHAR(100),
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT chk_employee_not_own_manager CHECK (manager_id IS NULL OR manager_id <> employee_id),
                CONSTRAINT chk_employment_status CHECK (employment_status IN ('Active', 'Inactive', 'Resigned', 'Terminated')),
                CONSTRAINT chk_employment_type CHECK (employment_type IN ('Full-time', 'Part-time', 'Contract', 'Intern'))
            )"""
        )
        connection.execute(
            """CREATE TABLE employee360.attendance (
                attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL, attendance_date DATE NOT NULL,
                check_in DATETIME, check_out DATETIME, status VARCHAR(30) NOT NULL,
                remarks TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_employee_attendance_date UNIQUE (employee_id, attendance_date),
                CONSTRAINT chk_attendance_check_times CHECK (check_in IS NULL OR check_out IS NULL OR check_out >= check_in),
                CONSTRAINT chk_attendance_status CHECK (status IN ('Present', 'Absent', 'Half-day', 'Work-from-home'))
            )"""
        )
        connection.execute(
            """CREATE TABLE employee360.audit_logs (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, action VARCHAR(100) NOT NULL,
                entity_type VARCHAR(100) NOT NULL, entity_id VARCHAR(100),
                details JSON, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        connection.execute("""CREATE TABLE employee360.users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER UNIQUE,
            username VARCHAR(100) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT 1, last_login_at DATETIME,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        connection.execute("""CREATE TABLE employee360.roles (
            role_id INTEGER PRIMARY KEY AUTOINCREMENT, role_name VARCHAR(50) NOT NULL UNIQUE,
            description TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        connection.execute("""CREATE TABLE employee360.user_roles (
            user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, role_id)
        )""")

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_principal] = lambda: TEST_CEO_PRINCIPAL
    with TestClient(app) as test_client:
        test_client.session_factory = TestSession
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def create_department(client: TestClient, name: str) -> int:
    response = client.post("/api/v1/departments/", json={"department_name": name})
    assert response.status_code == 201, response.text
    return response.json()["department_id"]


def create_employee(client: TestClient, *, department_name=None, code="E-1", manager_id=None):
    department_name = department_name or f"Engineering-{code}"
    department_id = create_department(client, department_name)
    designation = client.post(
        "/api/v1/designations/",
        json={"designation_name": "Engineer", "department_id": department_id},
    )
    assert designation.status_code == 201, designation.text
    employee = client.post(
        "/api/v1/employees/",
        json={
            "employee_code": code,
            "first_name": "Ari",
            "email": f"{code}@example.com",
            "department_id": department_id,
            "designation_id": designation.json()["designation_id"],
            "date_of_joining": "2024-01-01",
            "employment_type": "Full-time",
            "manager_id": manager_id,
        },
    )
    assert employee.status_code == 201, employee.text
    return employee.json()


def attendance_payload(employee_id: int, **values):
    payload = {
        "employee_id": employee_id,
        "attendance_date": DAY,
        "check_in": CHECK_IN,
        "check_out": CHECK_OUT,
        "status": "Present",
    }
    payload.update(values)
    return payload


def record(client: TestClient, employee_id: int, **values):
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee_id, **values))
    assert response.status_code == 201, response.text
    return response.json()


def set_principal(client, roles, employee_id=None, user_id=10):
    principal = AuthenticatedPrincipal(
        user=SimpleNamespace(user_id=user_id, employee_id=employee_id),
        user_id=user_id,
        employee_id=employee_id,
        role_names=frozenset(roles),
    )
    client.app.dependency_overrides[get_current_principal] = lambda: principal
    return principal


def test_create_present_attendance_includes_employee(client):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"]))
    assert response.status_code == 201
    assert response.json()["status"] == "Present"
    assert response.json()["employee"]["employee_code"] == "E-1"


def test_create_absent_without_times(client):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], status="Absent", check_in=None, check_out=None))
    assert response.status_code == 201


@pytest.mark.parametrize("field", ["check_in", "check_out"])
def test_absent_rejects_any_time(client, field):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], status="Absent", **{field: CHECK_IN}))
    assert response.status_code == 422


@pytest.mark.parametrize("field", ["check_in", "check_out"])
def test_present_requires_both_times(client, field):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], **{field: None}))
    assert response.status_code == 422


@pytest.mark.parametrize("attendance_status", ["Half-day", "Work-from-home"])
def test_create_other_worked_statuses(client, attendance_status):
    employee = create_employee(client)
    assert record(client, employee["employee_id"], status=attendance_status)["status"] == attendance_status


def test_reject_check_out_before_check_in(client):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], check_out="2025-04-10T08:00:00+05:30"))
    assert response.status_code == 422


def test_reject_invalid_status(client):
    employee = create_employee(client)
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], status="Late"))
    assert response.status_code == 422


def test_reject_unknown_or_inactive_employee(client):
    assert client.post("/api/v1/attendance/", json=attendance_payload(987)).status_code == 404
    employee = create_employee(client)
    client.patch(f"/api/v1/employees/{employee['employee_id']}/deactivate")
    assert client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"])).status_code == 422


def test_reject_duplicate_employee_day(client):
    employee = create_employee(client)
    record(client, employee["employee_id"])
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"]))
    assert response.status_code == 409


def test_list_filters_and_paginates(client):
    eng = create_employee(client, code="E-1")
    ops = create_employee(client, department_name="Operations", code="E-2")
    record(client, eng["employee_id"])
    record(client, ops["employee_id"], attendance_date="2025-04-11", status="Absent", check_in=None, check_out=None)
    base = "/api/v1/attendance/"
    assert client.get(base).json()["total"] == 2
    assert client.get(base, params={"skip": 1, "limit": 1}).json()["items"][0]["attendance_date"] == "2025-04-10"
    assert client.get(base, params={"employee_id": eng["employee_id"]}).json()["total"] == 1
    assert client.get(base, params={"department_id": eng["department_id"]}).json()["total"] == 1
    assert client.get(base, params={"attendance_date": DAY}).json()["total"] == 1
    assert client.get(base, params={"start_date": DAY, "end_date": "2025-04-11"}).json()["total"] == 2
    assert client.get(base, params={"status": "Absent"}).json()["total"] == 1
    assert client.get(base, params={"start_date": "2025-04-12", "end_date": DAY}).status_code == 422


def test_get_and_update_attendance(client):
    employee = create_employee(client)
    created = record(client, employee["employee_id"])
    assert client.get(f"/api/v1/attendance/{created['attendance_id']}").status_code == 200
    updated = client.put(f"/api/v1/attendance/{created['attendance_id']}", json={"remarks": "Reviewed", "attendance_date": "2025-04-11"})
    assert updated.status_code == 200
    assert updated.json()["remarks"] == "Reviewed"
    assert updated.json()["attendance_date"] == "2025-04-11"
    assert updated.json()["employee_id"] == employee["employee_id"]
    assert client.get("/api/v1/attendance/987").status_code == 404


def test_update_revalidates_times_and_daily_uniqueness(client):
    employee = create_employee(client)
    first = record(client, employee["employee_id"])
    record(client, employee["employee_id"], attendance_date="2025-04-11")
    path = f"/api/v1/attendance/{first['attendance_id']}"
    assert client.put(path, json={"check_out": "2025-04-10T08:00:00+05:30"}).status_code == 422
    assert client.put(path, json={"attendance_date": "2025-04-11"}).status_code == 409
    assert client.put(path, json={"employee_id": 999}).status_code == 422


def test_employee_history_filters_and_unknown_employee(client):
    employee = create_employee(client)
    record(client, employee["employee_id"])
    record(client, employee["employee_id"], attendance_date="2025-04-11", status="Absent", check_in=None, check_out=None)
    client.patch(f"/api/v1/employees/{employee['employee_id']}/deactivate")
    history = client.get(f"/api/v1/attendance/employee/{employee['employee_id']}")
    assert history.status_code == 200
    assert [item["attendance_date"] for item in history.json()["items"]] == ["2025-04-11", DAY]
    filtered = client.get(f"/api/v1/attendance/employee/{employee['employee_id']}", params={"start_date": DAY, "status": "Present"})
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["employee"]["employment_status"] == "Inactive"
    assert client.get("/api/v1/attendance/employee/987").status_code == 404


def test_attendance_by_date_filters_and_summary_zero_categories(client):
    engineering = create_employee(client, code="E-1")
    operations = create_employee(client, department_name="Operations", code="E-2")
    record(client, engineering["employee_id"])
    record(client, operations["employee_id"], status="Absent", check_in=None, check_out=None)
    dated = client.get(f"/api/v1/attendance/date/{DAY}", params={"department_id": engineering["department_id"], "status": "Present"})
    assert dated.status_code == 200
    assert dated.json()["total"] == 1
    summary = client.get("/api/v1/attendance/summary", params={"attendance_date": DAY}).json()
    assert summary["counts"] == {"Present": 1, "Absent": 1, "Half-day": 0, "Work-from-home": 0}
    assert summary["total"] == 2
    filtered = client.get("/api/v1/attendance/summary", params={"attendance_date": DAY, "department_id": engineering["department_id"], "status": "Present"}).json()
    assert filtered["total"] == 1
    assert filtered["counts"]["Absent"] == 0
    assert client.get("/api/v1/attendance/summary").status_code == 422


def test_swagger_lists_attendance_routes(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/attendance/" in paths
    assert "/api/v1/attendance/summary" in paths


def test_attendance_rbac_scope_and_precedence(client):
    ceo = create_employee(client, code="CEO-E")
    direct = create_employee(client, code="R1", manager_id=ceo["employee_id"])
    indirect = create_employee(client, code="R2", manager_id=direct["employee_id"])
    outside = create_employee(client, code="OUT")
    record(client, ceo["employee_id"])
    record(client, direct["employee_id"])
    record(client, indirect["employee_id"])
    record(client, outside["employee_id"])

    set_principal(client, {"MANAGER"}, ceo["employee_id"])
    listing = client.get("/api/v1/attendance/").json()
    assert listing["total"] == 2
    assert {row["employee_id"] for row in listing["items"]} == {direct["employee_id"], indirect["employee_id"]}
    assert client.get(f"/api/v1/attendance/employee/{outside['employee_id']}").status_code == 404
    assert client.get("/api/v1/attendance/summary", params={"attendance_date": DAY}).json()["total"] == 2
    assert client.get("/api/v1/attendance/", params={"skip": 1, "limit": 1}).json()["items"][0]["employee_id"] == direct["employee_id"]
    assert client.post("/api/v1/attendance/", json=attendance_payload(outside["employee_id"], attendance_date="2025-04-12")).status_code == 403

    set_principal(client, {"EMPLOYEE", "MANAGER"}, direct["employee_id"])
    assert client.get("/api/v1/attendance/").json()["total"] == 1
    assert client.get(f"/api/v1/attendance/employee/{direct['employee_id']}").status_code == 200
    assert client.get(f"/api/v1/attendance/employee/{indirect['employee_id']}").status_code == 404

    set_principal(client, {"HR", "MANAGER"}, ceo["employee_id"])
    assert client.get("/api/v1/attendance/").json()["total"] == 4


@pytest.mark.parametrize("roles", [{"MANAGER"}, {"EMPLOYEE"}])
def test_attendance_requires_link_for_scoped_roles(client, roles):
    set_principal(client, roles, None)
    assert client.get("/api/v1/attendance/").status_code == 403
    assert client.get("/api/v1/attendance/date/2025-04-10").status_code == 403
    assert client.get("/api/v1/attendance/summary", params={"attendance_date": DAY}).status_code == 403


def test_attendance_audit_creation_update_and_rollback(client):
    employee = create_employee(client)
    set_principal(client, {"CEO"}, user_id=77)
    created = record(client, employee["employee_id"])
    with client.session_factory() as session:
        rows = session.execute(__import__("sqlalchemy").text("SELECT user_id, action, entity_type, entity_id FROM employee360.audit_logs")).all()
    assert rows == [(77, "ATTENDANCE_CREATED", "attendance", str(created["attendance_id"]))]
    updated = client.put(f"/api/v1/attendance/{created['attendance_id']}", json={"attendance_date": "2025-04-11"})
    assert updated.status_code == 200
    with client.session_factory() as session:
        rows = session.execute(__import__("sqlalchemy").text("SELECT action, details FROM employee360.audit_logs ORDER BY audit_id")).all()
    assert len(rows) == 2
    assert rows[1][0] == "ATTENDANCE_UPDATED"
    assert '"before": "2025-04-10"' in rows[1][1] and '"after": "2025-04-11"' in rows[1][1]


def test_attendance_authentication_and_write_roles(client):
    employee = create_employee(client)
    path = "/api/v1/attendance/"
    client.app.dependency_overrides.pop(get_current_principal, None)
    client.headers.pop("Authorization", None)
    assert client.get(path).status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token"
    assert client.get(path).status_code == 401
    client.headers.pop("Authorization", None)
    set_principal(client, {"UNKNOWN"})
    assert client.get(path).status_code == 403
    set_principal(client, {"EMPLOYEE"}, employee["employee_id"])
    assert client.post(path, json=attendance_payload(employee["employee_id"])).status_code == 403


def test_audit_failure_rolls_back_attendance_creation(client, monkeypatch):
    employee = create_employee(client)
    set_principal(client, {"CEO"})

    from app.repositories.attendance import AttendanceRepository
    monkeypatch.setattr(AttendanceRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
    response = client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"]))
    assert response.status_code == 500
    with client.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM employee360.attendance")).scalar_one() == 0
        assert session.execute(text("SELECT count(*) FROM employee360.audit_logs")).scalar_one() == 0


def test_manager_and_employee_read_scope_for_detail_history_date_summary_and_writes(client):
    manager = create_employee(client, code="MGR")
    direct = create_employee(client, code="DIR", manager_id=manager["employee_id"])
    indirect = create_employee(client, code="IND", manager_id=direct["employee_id"])
    unrelated = create_employee(client, code="OUT")
    manager_record = record(client, manager["employee_id"])
    direct_record = record(client, direct["employee_id"])
    indirect_record = record(client, indirect["employee_id"], attendance_date="2025-04-11")
    unrelated_record = record(client, unrelated["employee_id"], attendance_date="2025-04-11")

    set_principal(client, {"MANAGER"}, manager["employee_id"])
    assert client.get(f"/api/v1/attendance/{direct_record['attendance_id']}").status_code == 200
    assert client.get(f"/api/v1/attendance/{unrelated_record['attendance_id']}").status_code == 404
    assert client.get(f"/api/v1/attendance/employee/{unrelated['employee_id']}").status_code == 404
    dated = client.get(f"/api/v1/attendance/date/{DAY}").json()
    assert {item["employee_id"] for item in dated["items"]} == {direct["employee_id"]}
    dated = client.get("/api/v1/attendance/date/2025-04-11").json()
    assert {item["employee_id"] for item in dated["items"]} == {indirect["employee_id"]}
    assert client.get(
        "/api/v1/attendance/date/2025-04-11",
        params={"department_id": unrelated["department_id"]},
    ).json()["total"] == 0
    assert client.put(f"/api/v1/attendance/{direct_record['attendance_id']}", json={"remarks": "manager edit"}).status_code == 403
    assert client.put(f"/api/v1/attendance/{unrelated_record['attendance_id']}", json={"remarks": "IDOR"}).status_code == 403

    set_principal(client, {"EMPLOYEE"}, direct["employee_id"])
    assert client.get(f"/api/v1/attendance/{direct_record['attendance_id']}").status_code == 200
    assert client.get(f"/api/v1/attendance/{indirect_record['attendance_id']}").status_code == 404
    assert client.get(f"/api/v1/attendance/employee/{direct['employee_id']}").status_code == 200
    assert client.get(f"/api/v1/attendance/employee/{indirect['employee_id']}").status_code == 404
    own_date = client.get(f"/api/v1/attendance/date/{DAY}").json()
    assert [item["employee_id"] for item in own_date["items"]] == [direct["employee_id"]]
    assert client.get("/api/v1/attendance/date/2025-04-11").json()["total"] == 0
    summary = client.get("/api/v1/attendance/summary", params={"attendance_date": DAY}).json()
    assert summary["total"] == 1 and summary["counts"]["Present"] == 1
    assert client.get("/api/v1/attendance/summary", params={"attendance_date": "2025-04-11"}).json()["total"] == 0
    assert client.put(f"/api/v1/attendance/{direct_record['attendance_id']}", json={"remarks": "employee edit"}).status_code == 403
    assert manager_record["attendance_id"] != direct_record["attendance_id"]


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_missing_employee_link_is_forbidden_on_all_scoped_read_endpoints(client, role):
    employee = create_employee(client, code=f"NO-LINK-{role}")
    attendance = record(client, employee["employee_id"])
    set_principal(client, {role}, None)
    assert client.get("/api/v1/attendance/").status_code == 403
    assert client.get(f"/api/v1/attendance/employee/{employee['employee_id']}").status_code == 403
    assert client.get(f"/api/v1/attendance/{attendance['attendance_id']}").status_code == 403
    assert client.get(f"/api/v1/attendance/date/{DAY}").status_code == 403
    assert client.get("/api/v1/attendance/summary", params={"attendance_date": DAY}).status_code == 403


def test_attendance_uses_persisted_role_and_ignores_forged_jwt_roles(client, monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", "attendance-persisted-rbac-test-key-long-enough")
    get_settings.cache_clear()
    employee = create_employee(client, code="PERSISTED-EMP")
    other = create_employee(client, code="PERSISTED-OTHER")
    own_attendance = record(client, employee["employee_id"])
    other_attendance = record(client, other["employee_id"])
    with client.session_factory.begin() as session:
        session.execute(text("INSERT INTO employee360.roles (role_name) VALUES ('EMPLOYEE')"))
        role_id = session.execute(text("SELECT role_id FROM employee360.roles WHERE role_name = 'EMPLOYEE'")).scalar_one()
        user_id = session.execute(
            text("INSERT INTO employee360.users (employee_id, username, password_hash) VALUES (:eid, :name, 'unused')"),
            {"eid": employee["employee_id"], "name": "persisted-role-user"},
        ).lastrowid
        session.execute(text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:uid, :rid)"), {"uid": user_id, "rid": role_id})

    client.app.dependency_overrides.pop(get_current_principal, None)
    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    assert client.get(f"/api/v1/attendance/{own_attendance['attendance_id']}").status_code == 200
    assert client.get(f"/api/v1/attendance/{other_attendance['attendance_id']}").status_code == 404

    forged = jwt.encode(
        {
            "sub": str(user_id),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "roles": ["CEO", "HR"],
        },
        "attendance-persisted-rbac-test-key-long-enough",
        algorithm="HS256",
    )
    client.headers["Authorization"] = f"Bearer {forged}"
    assert client.get(f"/api/v1/attendance/{other_attendance['attendance_id']}").status_code == 404
    assert client.post("/api/v1/attendance/", json=attendance_payload(other["employee_id"], attendance_date="2025-04-12")).status_code == 403
    get_settings.cache_clear()


def test_update_audit_failure_rolls_back_attendance_update(client, monkeypatch):
    employee = create_employee(client, code="AUDIT-UPDATE-FAIL")
    attendance = record(client, employee["employee_id"])
    set_principal(client, {"CEO"})

    from app.repositories.attendance import AttendanceRepository
    monkeypatch.setattr(AttendanceRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
    response = client.put(f"/api/v1/attendance/{attendance['attendance_id']}", json={"remarks": "must roll back"})
    assert response.status_code == 500
    with client.session_factory() as session:
        saved = session.execute(text("SELECT remarks FROM employee360.attendance WHERE attendance_id = :id"), {"id": attendance["attendance_id"]}).scalar_one()
        audit_count = session.execute(text("SELECT count(*) FROM employee360.audit_logs")).scalar_one()
    assert saved is None
    assert audit_count == 1


def test_failed_validation_and_unauthorized_writes_create_no_audit_rows(client):
    employee = create_employee(client, code="NO-AUDIT-FAIL")
    attendance = record(client, employee["employee_id"])
    with client.session_factory() as session:
        before = session.execute(text("SELECT count(*) FROM employee360.audit_logs")).scalar_one()
    assert client.put(
        f"/api/v1/attendance/{attendance['attendance_id']}",
        json={"check_out": "2025-04-10T08:00:00+05:30"},
    ).status_code == 422
    set_principal(client, {"EMPLOYEE"}, employee["employee_id"])
    assert client.put(f"/api/v1/attendance/{attendance['attendance_id']}", json={"remarks": "denied"}).status_code == 403
    assert client.post("/api/v1/attendance/", json=attendance_payload(employee["employee_id"], attendance_date="2025-04-11")).status_code == 403
    with client.session_factory() as session:
        after = session.execute(text("SELECT count(*) FROM employee360.audit_logs")).scalar_one()
    assert after == before


@pytest.mark.parametrize(
    ("db_error", "expected_status"),
    [
        ('duplicate key violates unique constraint "uq_employee_attendance_date"', 409),
        ("foreign key constraint failed", 500),
    ],
)
def test_update_integrity_errors_map_only_attendance_date_constraint(client, monkeypatch, db_error, expected_status):
    employee = create_employee(client, code=f"INTEGRITY-{expected_status}")
    attendance = record(client, employee["employee_id"])
    set_principal(client, {"CEO"})

    from sqlalchemy.orm import Session
    monkeypatch.setattr(Session, "flush", lambda self, *args, **kwargs: (_ for _ in ()).throw(
        __import__("sqlalchemy").exc.IntegrityError("UPDATE", {}, Exception(db_error))
    ))
    response = client.put(f"/api/v1/attendance/{attendance['attendance_id']}", json={"attendance_date": "2025-04-11"})
    assert response.status_code == expected_status
