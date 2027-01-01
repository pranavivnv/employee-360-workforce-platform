from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import AuthenticatedPrincipal, get_current_principal
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app
from app.services.dashboard import business_date


_JWT_SECRET = "dashboard-rbac-test-secret-long-enough-123"
_DAY = date(2025, 4, 10)


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def attach_schema(connection, _record):
        connection.execute("ATTACH DATABASE ':memory:' AS employee360")
        connection.executescript(
            """
            CREATE TABLE employee360.departments (
                department_id INTEGER PRIMARY KEY AUTOINCREMENT,
                department_name VARCHAR(100) NOT NULL UNIQUE,
                description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.designations (
                designation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                designation_name VARCHAR(100) NOT NULL, department_id INTEGER,
                description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_designation_department UNIQUE (designation_name, department_id)
            );
            CREATE TABLE employee360.employees (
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
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.attendance (
                attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL, attendance_date DATE NOT NULL,
                check_in DATETIME, check_out DATETIME, status VARCHAR(30) NOT NULL,
                remarks TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_employee_attendance_date UNIQUE (employee_id, attendance_date)
            );
            CREATE TABLE employee360.leave_requests (
                leave_request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL, leave_type_id INTEGER NOT NULL,
                start_date DATE NOT NULL, end_date DATE NOT NULL,
                requested_days NUMERIC(6,2) NOT NULL, reason TEXT NOT NULL,
                status VARCHAR(30) NOT NULL DEFAULT 'Pending', reviewed_by INTEGER,
                reviewed_at DATETIME, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.audit_logs (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
                action VARCHAR(100) NOT NULL, entity_type VARCHAR(100) NOT NULL,
                entity_id VARCHAR(100), details JSON,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER,
                username VARCHAR(100) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT 1, last_login_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.roles (
                role_id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_name VARCHAR(50) NOT NULL UNIQUE, description TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE employee360.user_roles (
                user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
                assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, role_id)
            );
            """
        )

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_principal] = lambda: _principal("CEO")
    with TestClient(app) as test_client:
        test_client.session_factory = TestSession
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def _principal(*roles: str, user_id: int = 1) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user=SimpleNamespace(user_id=user_id, employee_id=None),
        user_id=user_id,
        employee_id=None,
        role_names=frozenset(roles),
    )


def _set_roles(client: TestClient, *roles: str) -> None:
    client.app.dependency_overrides[get_current_principal] = lambda: _principal(*roles)


def _department(client: TestClient, name: str, *, active: bool = True) -> int:
    with client.session_factory.begin() as session:
        result = session.execute(
            text("INSERT INTO employee360.departments (department_name, is_active) VALUES (:name, :active)"),
            {"name": name, "active": active},
        )
        return result.lastrowid


def _designation(
    client: TestClient, name: str, department_id: int | None, *, active: bool = True
) -> int:
    with client.session_factory.begin() as session:
        result = session.execute(
            text("INSERT INTO employee360.designations (designation_name, department_id, is_active) VALUES (:name, :department_id, :active)"),
            {"name": name, "department_id": department_id, "active": active},
        )
        return result.lastrowid


def _employee(
    client: TestClient,
    department_id: int,
    designation_id: int,
    status: str,
    *,
    code: str | None = None,
) -> int:
    code = code or f"E-{status}-{department_id}-{designation_id}"
    with client.session_factory.begin() as session:
        result = session.execute(
            text("""INSERT INTO employee360.employees
                (employee_code, first_name, email, department_id, designation_id,
                 date_of_joining, employment_type, employment_status)
                VALUES (:code, 'Dashboard', :email, :department_id, :designation_id,
                        '2020-01-01', 'Full-time', :status)"""),
            {
                "code": code,
                "email": f"{code}@example.invalid",
                "department_id": department_id,
                "designation_id": designation_id,
                "status": status,
            },
        )
        return result.lastrowid


def _attendance(client: TestClient, employee_id: int, on: date, status: str) -> None:
    with client.session_factory.begin() as session:
        session.execute(
            text("INSERT INTO employee360.attendance (employee_id, attendance_date, status) VALUES (:employee_id, :day, :status)"),
            {"employee_id": employee_id, "day": on.isoformat(), "status": status},
        )


def _leave(client: TestClient, status: str) -> None:
    with client.session_factory.begin() as session:
        session.execute(
            text("""INSERT INTO employee360.leave_requests
                (employee_id, leave_type_id, start_date, end_date, requested_days, reason, status)
                VALUES (1, 1, '2025-04-10', '2025-04-10', 1, 'private', :status)"""),
            {"status": status},
        )


def _audit(client: TestClient, action: str, created_at: str, *, entity_type="leave_request") -> None:
    with client.session_factory.begin() as session:
        session.execute(
            text("INSERT INTO employee360.audit_logs (action, entity_type, details, created_at) VALUES (:action, :entity_type, '{\"employee_email\":\"private@example.invalid\"}', :created_at)"),
            {"action": action, "entity_type": entity_type, "created_at": created_at},
        )


def test_dashboard_summary_counts_statuses_and_uses_business_date(client, monkeypatch):
    department_id = _department(client, "Engineering", active=False)
    designation_id = _designation(client, "Engineer", department_id, active=False)
    employees = [
        _employee(client, department_id, designation_id, status)
        for status in ("Active", "Inactive", "Resigned", "Terminated")
    ]
    monkeypatch.setattr("app.services.dashboard.business_date", lambda: _DAY)
    for employee_id, status in zip(
        employees, ("Present", "Absent", "Half-day", "Work-from-home")
    ):
        _attendance(client, employee_id, _DAY, status)
    for status in ("Pending", "Approved", "Rejected", "Cancelled"):
        _leave(client, status)

    response = client.get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "attendance_date": "2025-04-10",
        "employees": {
            "total": 4,
            "active": 1,
            "inactive": 1,
            "resigned": 1,
            "terminated": 1,
        },
        "organization": {"departments_total": 1, "designations_total": 1},
        "attendance": {
            "present": 1,
            "absent": 1,
            "half_day": 1,
            "work_from_home": 1,
            "recorded_total": 4,
        },
        "leave_requests": {"pending": 1, "approved": 1, "rejected": 1},
    }


def test_dashboard_empty_summary_returns_zeros(client, monkeypatch):
    monkeypatch.setattr("app.services.dashboard.business_date", lambda: _DAY)
    response = client.get("/api/v1/dashboard/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["employees"] == {
        "total": 0, "active": 0, "inactive": 0, "resigned": 0, "terminated": 0
    }
    assert body["organization"] == {"departments_total": 0, "designations_total": 0}
    assert body["attendance"]["recorded_total"] == 0
    assert body["leave_requests"] == {"pending": 0, "approved": 0, "rejected": 0}


def test_dashboard_does_not_infer_absence_from_missing_attendance(client, monkeypatch):
    department_id = _department(client, "No Attendance Department")
    designation_id = _designation(client, "No Attendance Title", department_id)
    _employee(client, department_id, designation_id, "Active", code="NO-ATTENDANCE")
    monkeypatch.setattr("app.services.dashboard.business_date", lambda: _DAY)

    response = client.get("/api/v1/dashboard/summary")

    assert response.status_code == 200
    assert response.json()["employees"]["total"] == 1
    assert response.json()["attendance"] == {
        "present": 0,
        "absent": 0,
        "half_day": 0,
        "work_from_home": 0,
        "recorded_total": 0,
    }


def test_business_date_uses_aware_utc_clock_and_kolkata_calendar():
    assert business_date(datetime(2025, 4, 10, 18, 29, tzinfo=timezone.utc)) == date(2025, 4, 10)
    assert business_date(datetime(2025, 4, 10, 18, 30, tzinfo=timezone.utc)) == date(2025, 4, 11)
    with pytest.raises(ValueError, match="timezone-aware"):
        business_date(datetime(2025, 4, 10, 18, 30))


def test_dashboard_distributions_keep_zero_rows_duplicate_names_and_statuses(client):
    first_department = _department(client, "Engineering", active=True)
    second_department = _department(client, "Operations", active=False)
    empty_department = _department(client, "Empty", active=True)
    first_designation = _designation(client, "Specialist", first_department, active=True)
    second_designation = _designation(client, "Specialist", second_department, active=False)
    empty_designation = _designation(client, "Unused", empty_department, active=False)
    for status in ("Active", "Inactive", "Resigned", "Terminated"):
        _employee(client, first_department, first_designation, status)
    _employee(client, second_department, second_designation, "Active")

    response = client.get("/api/v1/dashboard/distributions")

    assert response.status_code == 200
    body = response.json()
    assert body["by_department"] == [
        {
            "department_id": first_department,
            "department_name": "Engineering",
            "employee_count": 4,
            "status_breakdown": {"active": 1, "inactive": 1, "resigned": 1, "terminated": 1},
        },
        {
            "department_id": second_department,
            "department_name": "Operations",
            "employee_count": 1,
            "status_breakdown": {"active": 1, "inactive": 0, "resigned": 0, "terminated": 0},
        },
        {
            "department_id": empty_department,
            "department_name": "Empty",
            "employee_count": 0,
            "status_breakdown": {"active": 0, "inactive": 0, "resigned": 0, "terminated": 0},
        },
    ]
    by_id = {item["designation_id"]: item for item in body["by_designation"]}
    assert by_id[first_designation]["designation_name"] == "Specialist"
    assert by_id[first_designation]["department_id"] == first_department
    assert by_id[first_designation]["employee_count"] == 4
    assert by_id[first_designation]["status_breakdown"] == {
        "active": 1, "inactive": 1, "resigned": 1, "terminated": 1
    }
    assert by_id[second_designation]["department_id"] == second_department
    assert by_id[second_designation]["employee_count"] == 1
    assert by_id[empty_designation]["employee_count"] == 0


def test_dashboard_empty_distributions_return_empty_arrays(client):
    response = client.get("/api/v1/dashboard/distributions")

    assert response.status_code == 200
    assert response.json() == {"by_department": [], "by_designation": []}


def test_dashboard_trends_zero_fill_and_group_leave_events_by_kolkata_date(client):
    department_id = _department(client, "Trend Department")
    designation_id = _designation(client, "Trend Title", department_id)
    first_employee = _employee(client, department_id, designation_id, "Inactive", code="TREND-1")
    second_employee = _employee(client, department_id, designation_id, "Active", code="TREND-2")
    _attendance(client, first_employee, date(2025, 4, 10), "Present")
    _attendance(client, second_employee, date(2025, 4, 12), "Work-from-home")
    _audit(client, "LEAVE_REQUEST_CREATED", "2025-04-09 18:30:00")
    _audit(client, "LEAVE_REQUEST_APPROVED", "2025-04-10 18:45:00")
    _audit(client, "LEAVE_REQUEST_REJECTED", "2025-04-12 18:29:59")
    _audit(client, "LEAVE_REQUEST_CANCELLED", "2025-04-09 18:29:59")
    _audit(client, "LEAVE_REQUEST_CANCELLED", "2025-04-11 18:30:00")
    _audit(client, "LEAVE_REQUEST_CREATED", "2025-04-10 12:00:00", entity_type="attendance")
    _audit(client, "UNRELATED_ACTION", "2025-04-10 12:00:00")

    response = client.get(
        "/api/v1/dashboard/trends",
        params={"start_date": "2025-04-10", "end_date": "2025-04-12"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["date"] for item in body["attendance"]] == [
        "2025-04-10", "2025-04-11", "2025-04-12"
    ]
    assert body["attendance"] == [
        {"date": "2025-04-10", "present": 1, "absent": 0, "half_day": 0, "work_from_home": 0, "recorded_total": 1},
        {"date": "2025-04-11", "present": 0, "absent": 0, "half_day": 0, "work_from_home": 0, "recorded_total": 0},
        {"date": "2025-04-12", "present": 0, "absent": 0, "half_day": 0, "work_from_home": 1, "recorded_total": 1},
    ]
    assert body["leave_request_events"] == [
        {"date": "2025-04-10", "submitted": 1, "approved": 0, "rejected": 0, "cancelled": 0},
        {"date": "2025-04-11", "submitted": 0, "approved": 1, "rejected": 0, "cancelled": 0},
        {"date": "2025-04-12", "submitted": 0, "approved": 0, "rejected": 1, "cancelled": 1},
    ]


def test_dashboard_empty_trends_zero_fill_both_inclusive_boundaries(client):
    response = client.get(
        "/api/v1/dashboard/trends",
        params={"start_date": "2025-04-10", "end_date": "2025-04-12"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "start_date": "2025-04-10",
        "end_date": "2025-04-12",
        "attendance": [
            {"date": "2025-04-10", "present": 0, "absent": 0, "half_day": 0, "work_from_home": 0, "recorded_total": 0},
            {"date": "2025-04-11", "present": 0, "absent": 0, "half_day": 0, "work_from_home": 0, "recorded_total": 0},
            {"date": "2025-04-12", "present": 0, "absent": 0, "half_day": 0, "work_from_home": 0, "recorded_total": 0},
        ],
        "leave_request_events": [
            {"date": "2025-04-10", "submitted": 0, "approved": 0, "rejected": 0, "cancelled": 0},
            {"date": "2025-04-11", "submitted": 0, "approved": 0, "rejected": 0, "cancelled": 0},
            {"date": "2025-04-12", "submitted": 0, "approved": 0, "rejected": 0, "cancelled": 0},
        ],
    }


@pytest.mark.parametrize(
    "start_date,end_date,expected_status,expected_days",
    [
        ("2025-04-10", "2025-04-10", 200, 1),
        ("2025-01-01", "2025-12-31", 200, 365),
        ("2025-04-11", "2025-04-10", 422, 0),
        ("2025-01-01", "2026-01-01", 422, 0),
    ],
)
def test_dashboard_trend_range_validation(client, start_date, end_date, expected_status, expected_days):
    response = client.get(
        "/api/v1/dashboard/trends",
        params={"start_date": start_date, "end_date": end_date},
    )
    assert response.status_code == expected_status
    if expected_status == 200:
        assert len(response.json()["attendance"]) == expected_days
        assert len(response.json()["leave_request_events"]) == expected_days


@pytest.mark.parametrize("role", ["CEO", "HR"])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/distributions",
        "/api/v1/dashboard/trends?start_date=2025-04-10&end_date=2025-04-10",
    ],
)
def test_dashboard_ceo_and_hr_can_access_all_endpoints(client, role, path):
    _set_roles(client, role)
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE", "SUPERUSER"])
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/distributions",
        "/api/v1/dashboard/trends?start_date=2025-04-10&end_date=2025-04-10",
    ],
)
def test_dashboard_denies_other_roles(client, role, path):
    _set_roles(client, role)
    assert client.get(path).status_code == 403


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/distributions",
        "/api/v1/dashboard/trends?start_date=2025-04-10&end_date=2025-04-10",
    ],
)
def test_dashboard_requires_authentication(client, path):
    client.app.dependency_overrides.pop(get_current_principal, None)
    response = client.get(path)
    assert response.status_code == 401


def test_dashboard_ignores_forged_jwt_role_claims(client, monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", _JWT_SECRET)
    get_settings.cache_clear()
    department_id = _department(client, "Auth Department")
    designation_id = _designation(client, "Auth Title", department_id)
    employee_id = _employee(client, department_id, designation_id, "Active", code="AUTH-DASH")
    with client.session_factory.begin() as session:
        role_result = session.execute(
            text("INSERT INTO employee360.roles (role_name) VALUES ('EMPLOYEE')")
        )
        role_id = role_result.lastrowid
        user_result = session.execute(
            text("INSERT INTO employee360.users (employee_id, username, password_hash) VALUES (:employee_id, 'dash-employee', 'unused')"),
            {"employee_id": employee_id},
        )
        user_id = user_result.lastrowid
        session.execute(
            text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
            {"user_id": user_id, "role_id": role_id},
        )
    client.app.dependency_overrides.pop(get_current_principal, None)
    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    forged = jwt.encode(
        {
            "sub": str(user_id),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "roles": ["CEO", "HR"],
        },
        _JWT_SECRET,
        algorithm="HS256",
    )
    client.headers["Authorization"] = f"Bearer {forged}"
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    get_settings.cache_clear()


def test_dashboard_uses_mixed_persisted_roles_and_ignores_forged_claims(client, monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", _JWT_SECRET)
    get_settings.cache_clear()

    department_id = _department(client, "Mixed Role Department")
    designation_id = _designation(client, "Mixed Role Title", department_id)
    employee_id = _employee(client, department_id, designation_id, "Active", code="MIXED-ROLE")
    with client.session_factory.begin() as session:
        employee_role_id = session.execute(
            text("INSERT INTO employee360.roles (role_name) VALUES ('EMPLOYEE')")
        ).lastrowid
        hr_role_id = session.execute(
            text("INSERT INTO employee360.roles (role_name) VALUES ('HR')")
        ).lastrowid
        mixed_user_id = session.execute(
            text("INSERT INTO employee360.users (employee_id, username, password_hash) VALUES (:employee_id, 'mixed-role-user', 'unused')"),
            {"employee_id": employee_id},
        ).lastrowid
        forged_user_id = session.execute(
            text("INSERT INTO employee360.users (username, password_hash) VALUES ('forged-role-user', 'unused')")
        ).lastrowid
        session.execute(
            text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
            [
                {"user_id": mixed_user_id, "role_id": employee_role_id},
                {"user_id": mixed_user_id, "role_id": hr_role_id},
                {"user_id": forged_user_id, "role_id": employee_role_id},
            ],
        )

    client.app.dependency_overrides.pop(get_current_principal, None)
    mixed_token = create_access_token(mixed_user_id)
    client.headers["Authorization"] = f"Bearer {mixed_token}"
    assert client.get("/api/v1/dashboard/summary").status_code == 200
    assert client.get("/api/v1/dashboard/distributions").status_code == 200
    assert client.get(
        "/api/v1/dashboard/trends",
        params={"start_date": "2025-04-10", "end_date": "2025-04-10"},
    ).status_code == 200

    forged = jwt.encode(
        {
            "sub": str(forged_user_id),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "roles": ["CEO", "HR"],
        },
        _JWT_SECRET,
        algorithm="HS256",
    )
    client.headers["Authorization"] = f"Bearer {forged}"
    assert client.get("/api/v1/dashboard/summary").status_code == 403
    assert client.get("/api/v1/dashboard/distributions").status_code == 403
    assert client.get(
        "/api/v1/dashboard/trends",
        params={"start_date": "2025-04-10", "end_date": "2025-04-10"},
    ).status_code == 403
    get_settings.cache_clear()


def test_dashboard_responses_contain_no_employee_or_audit_details(client, monkeypatch):
    monkeypatch.setattr("app.services.dashboard.business_date", lambda: _DAY)
    _audit(client, "LEAVE_REQUEST_CREATED", "2025-04-09 18:30:00")
    responses = [
        client.get("/api/v1/dashboard/summary"),
        client.get("/api/v1/dashboard/distributions"),
        client.get(
            "/api/v1/dashboard/trends",
            params={"start_date": "2025-04-10", "end_date": "2025-04-10"},
        ),
    ]
    for response in responses:
        assert response.status_code == 200
        body = response.text.lower()
        for forbidden in ("employee_code", "employee_name", "email", "reason", "details", "user_id"):
            assert forbidden not in body

