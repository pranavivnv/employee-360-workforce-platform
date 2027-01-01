from decimal import Decimal
from datetime import datetime, timedelta, timezone
import json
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
from app.models.user import User
from app.services.leave_request import (
    InsufficientLeaveBalance,
    LeaveRequestNotFound,
    LeaveRequestConflict,
    LeaveRequestPersistenceError,
    LeaveRequestService,
)
from app.services.leave_authorization import LeaveAccessDenied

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
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def attach_schema(connection, _record):
        connection.execute("ATTACH DATABASE ':memory:' AS employee360")
        connection.execute("""CREATE TABLE employee360.departments (
            department_id INTEGER PRIMARY KEY AUTOINCREMENT, department_name VARCHAR(100) NOT NULL UNIQUE,
            description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.designations (
            designation_id INTEGER PRIMARY KEY AUTOINCREMENT, designation_name VARCHAR(100) NOT NULL,
            department_id INTEGER, description TEXT, is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_designation_department UNIQUE (designation_name, department_id))""")
        connection.execute("""CREATE TABLE employee360.employees (
            employee_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_code VARCHAR(30) NOT NULL UNIQUE,
            first_name VARCHAR(100) NOT NULL, last_name VARCHAR(100), email VARCHAR(255) NOT NULL UNIQUE,
            phone VARCHAR(20), department_id INTEGER NOT NULL, designation_id INTEGER NOT NULL, manager_id INTEGER,
            date_of_joining DATE NOT NULL, employment_type VARCHAR(30) NOT NULL,
            employment_status VARCHAR(30) NOT NULL DEFAULT 'Active', location VARCHAR(100),
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT chk_employee_not_own_manager CHECK (manager_id IS NULL OR manager_id <> employee_id),
            CONSTRAINT chk_employment_status CHECK (employment_status IN ('Active', 'Inactive', 'Resigned', 'Terminated')),
            CONSTRAINT chk_employment_type CHECK (employment_type IN ('Full-time', 'Part-time', 'Contract', 'Intern')))""")
        connection.execute("""CREATE UNIQUE INDEX employee360.idx_employees_email_lower ON employees (lower(email))""")
        connection.execute("""CREATE TABLE employee360.leave_types (
            leave_type_id INTEGER PRIMARY KEY AUTOINCREMENT, leave_name VARCHAR(100) NOT NULL UNIQUE,
            description TEXT, is_paid BOOLEAN NOT NULL DEFAULT 1, is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.leave_balances (
            balance_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, leave_type_id INTEGER NOT NULL,
            calendar_year INTEGER NOT NULL, allocated_days NUMERIC(6,2) NOT NULL DEFAULT 0,
            carried_forward_days NUMERIC(6,2) NOT NULL DEFAULT 0, used_days NUMERIC(6,2) NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_employee_leave_year UNIQUE (employee_id, leave_type_id, calendar_year),
            CONSTRAINT chk_leave_allocated_days CHECK (allocated_days >= 0),
            CONSTRAINT chk_leave_calendar_year CHECK (calendar_year >= 2000 AND calendar_year <= 2100),
            CONSTRAINT chk_leave_carried_days CHECK (carried_forward_days >= 0),
            CONSTRAINT chk_leave_used_days CHECK (used_days >= 0 AND used_days <= allocated_days + carried_forward_days))""")
        connection.execute("""CREATE TABLE employee360.users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER, username VARCHAR(100) NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, is_active BOOLEAN NOT NULL DEFAULT 1,
            last_login_at DATETIME, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.roles (
            role_id INTEGER PRIMARY KEY AUTOINCREMENT, role_name VARCHAR(50) NOT NULL UNIQUE,
            description TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.user_roles (
            user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, role_id))""")
        connection.execute("""CREATE TABLE employee360.leave_requests (
            leave_request_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER NOT NULL, leave_type_id INTEGER NOT NULL,
            start_date DATE NOT NULL, end_date DATE NOT NULL, requested_days NUMERIC(6,2) NOT NULL,
            reason TEXT NOT NULL, status VARCHAR(30) NOT NULL DEFAULT 'Pending', reviewed_by INTEGER,
            reviewed_at DATETIME, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT chk_leave_approval_review CHECK (status NOT IN ('Approved', 'Rejected') OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
            CONSTRAINT chk_leave_request_dates CHECK (start_date <= end_date),
            CONSTRAINT chk_leave_request_status CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Cancelled')),
            CONSTRAINT chk_leave_review_details CHECK ((reviewed_by IS NULL AND reviewed_at IS NULL) OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
            CONSTRAINT chk_requested_days CHECK (requested_days > 0))""")
        connection.execute("""CREATE TABLE employee360.audit_logs (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
            action VARCHAR(100) NOT NULL, entity_type VARCHAR(100) NOT NULL,
            entity_id VARCHAR(100), details JSON,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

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


def employee(client, *, code="E-1", department="Engineering"):
    dep = client.post("/api/v1/departments/", json={"department_name": department})
    assert dep.status_code == 201, dep.text
    designation = client.post("/api/v1/designations/", json={"designation_name": "Staff", "department_id": dep.json()["department_id"]})
    assert designation.status_code == 201, designation.text
    response = client.post("/api/v1/employees/", json={
        "employee_code": code, "first_name": "Lee", "email": f"{code}@example.com",
        "department_id": dep.json()["department_id"], "designation_id": designation.json()["designation_id"],
        "date_of_joining": "2024-01-01", "employment_type": "Full-time",
    })
    assert response.status_code == 201, response.text
    return response.json()


def leave_type(client, name="Annual", *, is_paid=True):
    response = client.post("/api/v1/leave-types/", json={"leave_name": name, "is_paid": is_paid})
    assert response.status_code == 201, response.text
    return response.json()


def balance(client, employee_id, leave_type_id, **values):
    response = client.post("/api/v1/leave-balances/", json={
        "employee_id": employee_id, "leave_type_id": leave_type_id,
        "calendar_year": 2025, "allocated_days": 10, **values,
    })
    assert response.status_code == 201, response.text
    return response.json()


def request_payload(employee_id, leave_type_id, **values):
    return {
        "employee_id": employee_id, "leave_type_id": leave_type_id,
        "start_date": "2025-05-05", "end_date": "2025-05-06",
        "requested_days": 2, "reason": "Personal time", **values,
    }


def request(client, employee_id, leave_type_id, **values):
    response = client.post("/api/v1/leave-requests/", json=request_payload(employee_id, leave_type_id, **values))
    assert response.status_code == 201, response.text
    return response.json()


def test_leave_type_create_duplicate_list_update_and_lifecycle(client):
    created = client.post("/api/v1/leave-types/", json={"leave_name": "  Annual  ", "description": "Paid", "is_paid": True})
    assert created.status_code == 201
    item = created.json()
    assert item["leave_name"] == "Annual"
    assert client.post("/api/v1/leave-types/", json={"leave_name": "annual"}).status_code == 409
    assert client.get("/api/v1/leave-types/", params={"search": "nnu", "is_paid": True}).json()["total"] == 1
    updated = client.put(f"/api/v1/leave-types/{item['leave_type_id']}", json={"description": "Updated"})
    assert updated.status_code == 200 and updated.json()["description"] == "Updated"
    assert client.patch(f"/api/v1/leave-types/{item['leave_type_id']}/deactivate").json()["is_active"] is False
    assert client.patch(f"/api/v1/leave-types/{item['leave_type_id']}/activate").json()["is_active"] is True
    assert client.get(f"/api/v1/leave-types/{item['leave_type_id']}").status_code == 200
    assert client.get("/api/v1/leave-types/999").status_code == 404


def test_leave_type_paid_flag_cannot_change_after_history(client):
    emp = employee(client)
    kind = leave_type(client)
    balance(client, emp["employee_id"], kind["leave_type_id"])
    response = client.put(f"/api/v1/leave-types/{kind['leave_type_id']}", json={"is_paid": False})
    assert response.status_code == 409
    assert client.get(f"/api/v1/leave-types/{kind['leave_type_id']}").json()["is_paid"] is True


def test_leave_type_paid_flag_cannot_change_after_request_history(client):
    emp = employee(client, code="TYPE-REQUEST-HISTORY")
    kind = leave_type(client, "RequestHistoryType")
    request(client, emp["employee_id"], kind["leave_type_id"])

    response = client.put(f"/api/v1/leave-types/{kind['leave_type_id']}", json={"is_paid": False})

    assert response.status_code == 409
    assert client.get(f"/api/v1/leave-types/{kind['leave_type_id']}").json()["is_paid"] is True


def test_request_creation_rejects_missing_and_deactivated_leave_types(client):
    emp = employee(client, code="TYPE-INACTIVE-REQUEST")
    missing = client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], 999))
    assert missing.status_code == 404

    kind = leave_type(client, "DeactivatedBeforeRequest")
    assert client.patch(f"/api/v1/leave-types/{kind['leave_type_id']}/deactivate").status_code == 200
    response = client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"]))
    assert response.status_code == 422


def test_balance_create_validation_available_update_and_duplicate(client):
    emp = employee(client)
    kind = leave_type(client)
    created = balance(client, emp["employee_id"], kind["leave_type_id"], carried_forward_days=2)
    assert Decimal(created["available_days"]) == Decimal("12.00")
    assert client.post("/api/v1/leave-balances/", json={"employee_id": emp["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2025}).status_code == 409
    assert client.get("/api/v1/leave-balances/").json()["total"] == 1
    assert client.get(f"/api/v1/leave-balances/{created['balance_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-balances/employee/{emp['employee_id']}").json()["total"] == 1
    updated = client.put(f"/api/v1/leave-balances/{created['balance_id']}", json={"allocated_days": 8})
    assert Decimal(updated.json()["available_days"]) == Decimal("10.00")
    assert client.put(f"/api/v1/leave-balances/{created['balance_id']}", json={"used_days": 1}).status_code == 422
    assert client.post("/api/v1/leave-balances/", json={"employee_id": 999, "leave_type_id": kind["leave_type_id"], "calendar_year": 2025}).status_code == 404
    assert client.post("/api/v1/leave-balances/", json={"employee_id": emp["employee_id"], "leave_type_id": 999, "calendar_year": 2025}).status_code == 404
    assert client.post("/api/v1/leave-balances/", json={"employee_id": emp["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026, "allocated_days": -1}).status_code == 422


def test_balance_needs_active_employee_and_type_and_cannot_reduce_below_used(client):
    emp = employee(client)
    kind = leave_type(client)
    created = balance(client, emp["employee_id"], kind["leave_type_id"])
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        item = session.get(LeaveBalance, created["balance_id"])
        item.used_days = Decimal("8")
        session.commit()
    assert client.put(f"/api/v1/leave-balances/{created['balance_id']}", json={"allocated_days": 5}).status_code == 422
    emp2 = employee(client, code="E-2", department="Operations")
    client.patch(f"/api/v1/employees/{emp2['employee_id']}/deactivate")
    assert client.post("/api/v1/leave-balances/", json={"employee_id": emp2["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026}).status_code == 422
    client.patch(f"/api/v1/leave-types/{kind['leave_type_id']}/deactivate")
    assert client.post("/api/v1/leave-balances/", json={"employee_id": emp["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026}).status_code == 422


def test_leave_request_validations_and_overlap(client):
    emp = employee(client)
    kind = leave_type(client)
    created = request(client, emp["employee_id"], kind["leave_type_id"])
    assert created["status"] == "Pending"
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], start_date="2025-05-06", end_date="2025-05-08", requested_days=2)).status_code == 409
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], start_date="2025-05-08", end_date="2025-05-06")).status_code == 422
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], requested_days=0)).status_code == 422
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], requested_days=3)).status_code == 422
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], end_date="2026-01-01")).status_code == 422
    assert client.post("/api/v1/leave-requests/", json=request_payload(999, kind["leave_type_id"])).status_code == 404
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], 999)).status_code == 404
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], status="Approved", reviewed_by=7)).status_code == 422
    assert client.get(f"/api/v1/leave-requests/{created['leave_request_id']}").status_code == 200
    assert client.get("/api/v1/leave-requests/999").status_code == 404


def test_inactive_employee_and_leave_type_cannot_request(client):
    emp = employee(client)
    kind = leave_type(client)
    client.patch(f"/api/v1/employees/{emp['employee_id']}/deactivate")
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"])).status_code == 422
    client.patch(f"/api/v1/employees/{emp['employee_id']}/activate")
    client.patch(f"/api/v1/leave-types/{kind['leave_type_id']}/deactivate")
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"])).status_code == 422


def test_request_list_filter_pagination_and_employee_history(client):
    first = employee(client)
    second = employee(client, code="E-2", department="Operations")
    kind = leave_type(client)
    first_req = request(client, first["employee_id"], kind["leave_type_id"])
    second_req = request(client, second["employee_id"], kind["leave_type_id"], start_date="2025-08-01", end_date="2025-08-02")
    base = "/api/v1/leave-requests/"
    assert client.get(base).json()["total"] == 2
    assert client.get(base, params={"skip": 1, "limit": 1}).json()["total"] == 2
    assert client.get(base, params={"employee_id": first["employee_id"], "leave_type_id": kind["leave_type_id"], "status": "Pending", "calendar_year": 2025}).json()["total"] == 1
    assert client.get(base, params={"start_date": "2025-05-06", "end_date": "2025-05-06"}).json()["total"] == 1
    history = client.get(f"{base}employee/{second['employee_id']}")
    assert history.json()["items"][0]["leave_request_id"] == second_req["leave_request_id"]
    assert client.get(f"{base}employee/999").status_code == 404
    assert first_req["employee_id"] == first["employee_id"]


def test_pending_cancellation_and_repeat_cancel(client):
    emp = employee(client)
    kind = leave_type(client)
    req = request(client, emp["employee_id"], kind["leave_type_id"])
    path = f"/api/v1/leave-requests/{req['leave_request_id']}/cancel"
    assert client.patch(path).json()["status"] == "Cancelled"
    assert client.patch(path).status_code == 409


def _reviewer(client):
    with client.session_factory() as session:
        reviewer = User(username="reviewer", password_hash="test-hash", is_active=True)
        session.add(reviewer)
        session.commit()
        return reviewer.user_id


def _reviewer_principal(user_id, employee_id=None, roles=("CEO",)):
    user = SimpleNamespace(user_id=user_id, employee_id=employee_id)
    return AuthenticatedPrincipal(user=user, user_id=user_id, employee_id=employee_id, role_names=frozenset(roles))


def set_principal(client, roles, employee_id=None, user_id=100):
    client.app.dependency_overrides[get_current_principal] = lambda: _reviewer_principal(
        user_id, employee_id, tuple(roles)
    )


def audit_rows(client):
    with client.session_factory() as session:
        rows = session.execute(text(
            "SELECT user_id, action, entity_type, entity_id, details FROM employee360.audit_logs ORDER BY audit_id"
        )).all()
        return [(*row[:4], json.loads(row[4]) if isinstance(row[4], str) else row[4]) for row in rows]


def test_paid_approval_deducts_balance_and_cancellation_restores_once(client):
    emp = employee(client)
    kind = leave_type(client)
    bal = balance(client, emp["employee_id"], kind["leave_type_id"], allocated_days=5)
    req = request(client, emp["employee_id"], kind["leave_type_id"])
    reviewer = _reviewer(client)
    principal = _reviewer_principal(reviewer)
    with client.session_factory() as session:
        approved = LeaveRequestService(session).approve(req["leave_request_id"], principal=principal)
        assert approved["status"] == "Approved"
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("2.00")
    path = f"/api/v1/leave-requests/{req['leave_request_id']}/cancel"
    assert client.patch(path).json()["status"] == "Cancelled"
    assert client.patch(path).status_code == 409
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("0.00")


def test_approval_insufficient_balance_rolls_back_and_unpaid_does_not_deduct(client):
    emp = employee(client)
    paid = leave_type(client)
    bal = balance(client, emp["employee_id"], paid["leave_type_id"], allocated_days=1)
    req = request(client, emp["employee_id"], paid["leave_type_id"])
    reviewer = _reviewer(client)
    principal = _reviewer_principal(reviewer)
    with client.session_factory() as session:
        with pytest.raises(InsufficientLeaveBalance):
            LeaveRequestService(session).approve(req["leave_request_id"], principal=principal)
    assert client.get(f"/api/v1/leave-requests/{req['leave_request_id']}").json()["status"] == "Pending"
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("0.00")

    unpaid = leave_type(client, "Unpaid", is_paid=False)
    unpaid_req = request(client, emp["employee_id"], unpaid["leave_type_id"], start_date="2025-06-01", end_date="2025-06-02")
    with client.session_factory() as session:
        assert LeaveRequestService(session).approve(unpaid_req["leave_request_id"], principal=principal)["status"] == "Approved"
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("0.00")


def test_reject_and_state_validation_and_no_public_review_routes(client):
    emp = employee(client)
    kind = leave_type(client)
    req = request(client, emp["employee_id"], kind["leave_type_id"])
    reviewer = _reviewer(client)
    principal = _reviewer_principal(reviewer)
    with client.session_factory() as session:
        service = LeaveRequestService(session)
        assert service.reject(req["leave_request_id"], principal=principal)["status"] == "Rejected"
        with pytest.raises(LeaveRequestConflict):
            service.approve(req["leave_request_id"], principal=principal)
    assert client.patch(f"/api/v1/leave-requests/{req['leave_request_id']}/cancel").status_code == 409
    paths = client.get("/openapi.json").json()["paths"]
    assert not any("approve" in path or "reject" in path for path in paths)


def test_routes_are_registered(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/leave-types/" in paths
    assert "/api/v1/leave-balances/" in paths
    assert "/api/v1/leave-requests/" in paths


def test_leave_types_are_active_read_only_for_manager_and_employee(client):
    active = leave_type(client, "ActiveType")
    inactive = leave_type(client, "InactiveType")
    client.patch(f"/api/v1/leave-types/{inactive['leave_type_id']}/deactivate")
    for role in ("MANAGER", "EMPLOYEE"):
        set_principal(client, {role}, 1000)
        listing = client.get("/api/v1/leave-types/").json()
        assert all(item["is_active"] for item in listing["items"])
        assert client.get("/api/v1/leave-types/", params={"is_active": False}).json()["total"] == 0
        assert client.get(f"/api/v1/leave-types/{active['leave_type_id']}").status_code == 200
        assert client.get(f"/api/v1/leave-types/{inactive['leave_type_id']}").status_code == 404
        assert client.post("/api/v1/leave-types/", json={"leave_name": f"Denied-{role}"}).status_code == 403
        assert client.put(f"/api/v1/leave-types/{active['leave_type_id']}", json={"description": "denied"}).status_code == 403
        assert client.patch(f"/api/v1/leave-types/{active['leave_type_id']}/activate").status_code == 403
        assert client.patch(f"/api/v1/leave-types/{active['leave_type_id']}/deactivate").status_code == 403


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_missing_employee_link_denies_leave_type_list_and_detail(client, role):
    kind = leave_type(client, f"TypeNoLink-{role}")
    set_principal(client, {role}, None)

    assert client.get("/api/v1/leave-types/").status_code == 403
    assert client.get(f"/api/v1/leave-types/{kind['leave_type_id']}").status_code == 403


def test_hr_can_perform_ceo_leave_type_administration(client):
    set_principal(client, {"HR"}, user_id=902)
    created = client.post("/api/v1/leave-types/", json={"leave_name": "HR Admin Type", "is_paid": True})
    assert created.status_code == 201
    leave_type_id = created.json()["leave_type_id"]
    assert client.get("/api/v1/leave-types/").json()["total"] == 1
    assert client.get(f"/api/v1/leave-types/{leave_type_id}").status_code == 200

    updated = client.put(f"/api/v1/leave-types/{leave_type_id}", json={"description": "Updated by HR"})
    assert updated.status_code == 200
    assert updated.json()["description"] == "Updated by HR"
    deactivated = client.patch(f"/api/v1/leave-types/{leave_type_id}/deactivate")
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False
    activated = client.patch(f"/api/v1/leave-types/{leave_type_id}/activate")
    assert activated.status_code == 200 and activated.json()["is_active"] is True


def test_leave_balance_and_request_scope_and_precedence(client):
    manager = employee(client, code="SCOPE-MGR")
    direct = employee(client, code="SCOPE-DIR", department="Operations")
    indirect = employee(client, code="SCOPE-IND", department="Sales")
    outside = employee(client, code="SCOPE-OUT", department="Finance")
    with client.session_factory.begin() as session:
        from app.models.employee import Employee
        session.get(Employee, direct["employee_id"]).manager_id = manager["employee_id"]
        session.get(Employee, indirect["employee_id"]).manager_id = direct["employee_id"]
    kind = leave_type(client, "ScopedType")
    manager_balance = balance(client, manager["employee_id"], kind["leave_type_id"])
    direct_balance = balance(client, direct["employee_id"], kind["leave_type_id"])
    indirect_balance = balance(client, indirect["employee_id"], kind["leave_type_id"])
    outside_balance = balance(client, outside["employee_id"], kind["leave_type_id"])
    manager_req = request(client, manager["employee_id"], kind["leave_type_id"])
    direct_req = request(client, direct["employee_id"], kind["leave_type_id"])
    indirect_req = request(client, indirect["employee_id"], kind["leave_type_id"])
    outside_req = request(client, outside["employee_id"], kind["leave_type_id"])

    set_principal(client, {"MANAGER"}, manager["employee_id"])
    balances = client.get("/api/v1/leave-balances/").json()
    assert balances["total"] == 2
    assert {item["employee_id"] for item in balances["items"]} == {direct["employee_id"], indirect["employee_id"]}
    balance_page = client.get("/api/v1/leave-balances/", params={"skip": 1, "limit": 1}).json()
    assert balance_page["total"] == 2 and len(balance_page["items"]) == 1
    assert client.get("/api/v1/leave-balances/", params={"employee_id": outside["employee_id"]}).json()["total"] == 0
    assert client.get(f"/api/v1/leave-balances/{direct_balance['balance_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-balances/{manager_balance['balance_id']}").status_code == 404
    assert client.get(f"/api/v1/leave-balances/{outside_balance['balance_id']}").status_code == 404
    assert client.get(f"/api/v1/leave-balances/employee/{outside['employee_id']}").status_code == 404
    requests = client.get("/api/v1/leave-requests/").json()
    assert requests["total"] == 2
    assert {item["employee_id"] for item in requests["items"]} == {direct["employee_id"], indirect["employee_id"]}
    request_page = client.get("/api/v1/leave-requests/", params={"skip": 1, "limit": 1}).json()
    assert request_page["total"] == 2 and len(request_page["items"]) == 1
    assert client.get("/api/v1/leave-requests/", params={"employee_id": outside["employee_id"]}).json()["total"] == 0
    assert client.get(f"/api/v1/leave-requests/{direct_req['leave_request_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-requests/{manager_req['leave_request_id']}").status_code == 404
    assert client.get(f"/api/v1/leave-requests/{outside_req['leave_request_id']}").status_code == 404
    assert client.get(f"/api/v1/leave-requests/employee/{outside['employee_id']}").status_code == 404
    own_manager = client.post("/api/v1/leave-requests/", json=request_payload(manager["employee_id"], kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-01", requested_days=1))
    assert own_manager.status_code == 201
    assert client.post("/api/v1/leave-requests/", json=request_payload(outside["employee_id"], kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-01", requested_days=1)).status_code == 403
    assert client.patch(f"/api/v1/leave-requests/{direct_req['leave_request_id']}/cancel").status_code == 403
    assert client.post("/api/v1/leave-balances/", json={"employee_id": manager["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026}).status_code == 403
    assert client.put(f"/api/v1/leave-balances/{direct_balance['balance_id']}", json={"allocated_days": 20}).status_code == 403

    set_principal(client, {"EMPLOYEE"}, direct["employee_id"])
    assert client.get("/api/v1/leave-balances/").json()["total"] == 1
    assert client.get(f"/api/v1/leave-balances/employee/{direct['employee_id']}").json()["total"] == 1
    assert client.get(f"/api/v1/leave-balances/{direct_balance['balance_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-balances/{indirect_balance['balance_id']}").status_code == 404
    assert client.get("/api/v1/leave-requests/").json()["total"] == 1
    assert client.get(f"/api/v1/leave-requests/{direct_req['leave_request_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-requests/{indirect_req['leave_request_id']}").status_code == 404
    assert client.get(f"/api/v1/leave-requests/employee/{direct['employee_id']}").json()["total"] == 1
    assert client.get(f"/api/v1/leave-requests/employee/{outside['employee_id']}").status_code == 404
    own_req = client.post("/api/v1/leave-requests/", json=request_payload(direct["employee_id"], kind["leave_type_id"], start_date="2025-06-02", end_date="2025-06-02", requested_days=1))
    assert own_req.status_code == 201
    assert client.post("/api/v1/leave-requests/", json=request_payload(outside["employee_id"], kind["leave_type_id"], start_date="2025-06-02", end_date="2025-06-02", requested_days=1)).status_code == 403
    assert client.patch(f"/api/v1/leave-requests/{outside_req['leave_request_id']}/cancel").status_code == 404
    assert client.post("/api/v1/leave-balances/", json={"employee_id": direct["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026}).status_code == 403
    assert client.put(f"/api/v1/leave-balances/{direct_balance['balance_id']}", json={"allocated_days": 20}).status_code == 403

    set_principal(client, {"EMPLOYEE", "MANAGER"}, direct["employee_id"])
    assert client.get("/api/v1/leave-balances/").json()["total"] == 1
    assert client.get("/api/v1/leave-requests/").json()["total"] == 2
    set_principal(client, {"HR", "EMPLOYEE", "MANAGER"}, manager["employee_id"])
    assert client.get("/api/v1/leave-balances/").json()["total"] == 4
    assert client.get("/api/v1/leave-requests/").json()["total"] == 6


@pytest.mark.parametrize("role", ["MANAGER", "EMPLOYEE"])
def test_leave_missing_employee_link_denies_scoped_reads_and_writes(client, role):
    emp = employee(client, code=f"NO-LINK-{role}")
    kind = leave_type(client, f"NoLink-{role}")
    bal = balance(client, emp["employee_id"], kind["leave_type_id"])
    req = request(client, emp["employee_id"], kind["leave_type_id"])
    set_principal(client, {role}, None)
    assert client.get("/api/v1/leave-balances/").status_code == 403
    assert client.get(f"/api/v1/leave-balances/employee/{emp['employee_id']}").status_code == 403
    assert client.get(f"/api/v1/leave-balances/{bal['balance_id']}").status_code == 403
    assert client.get("/api/v1/leave-requests/").status_code == 403
    assert client.get(f"/api/v1/leave-requests/employee/{emp['employee_id']}").status_code == 403
    assert client.get(f"/api/v1/leave-requests/{req['leave_request_id']}").status_code == 403
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"], kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-01", requested_days=1)).status_code == 403


def test_internal_review_uses_principal_scope_actor_and_blocks_self_review(client):
    manager = employee(client, code="REVIEW-MGR")
    direct = employee(client, code="REVIEW-DIR", department="Review Ops")
    outside = employee(client, code="REVIEW-OUT", department="Review Finance")
    with client.session_factory.begin() as session:
        from app.models.employee import Employee
        session.get(Employee, direct["employee_id"]).manager_id = manager["employee_id"]
    kind = leave_type(client, "ReviewType")
    balance(client, direct["employee_id"], kind["leave_type_id"], allocated_days=5)
    direct_req = request(client, direct["employee_id"], kind["leave_type_id"])
    reject_req = request(client, direct["employee_id"], kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-01", requested_days=1)
    self_req = request(client, manager["employee_id"], kind["leave_type_id"])
    unrelated_req = request(client, outside["employee_id"], kind["leave_type_id"])
    manager_principal = _reviewer_principal(501, manager["employee_id"], ("MANAGER",))

    with client.session_factory() as session:
        approved = LeaveRequestService(session).approve(direct_req["leave_request_id"], principal=manager_principal)
        assert approved["status"] == "Approved"
        assert approved["reviewed_by"] == 501
    with client.session_factory() as session:
        rejected = LeaveRequestService(session).reject(reject_req["leave_request_id"], principal=manager_principal)
        assert rejected["status"] == "Rejected" and rejected["reviewed_by"] == 501
    with client.session_factory() as session:
        with pytest.raises(LeaveRequestNotFound):
            LeaveRequestService(session).approve(unrelated_req["leave_request_id"], principal=manager_principal)
        with pytest.raises(LeaveAccessDenied):
            LeaveRequestService(session).approve(self_req["leave_request_id"], principal=manager_principal)
        with pytest.raises(LeaveAccessDenied):
            LeaveRequestService(session).reject(unrelated_req["leave_request_id"], principal=_reviewer_principal(502, direct["employee_id"], ("EMPLOYEE",)))
        with pytest.raises(LeaveAccessDenied):
            LeaveRequestService(session).reject(unrelated_req["leave_request_id"], principal=_reviewer_principal(504, manager["employee_id"], ("MANAGER", "EMPLOYEE")))
        with pytest.raises(TypeError):
            LeaveRequestService(session).reject(unrelated_req["leave_request_id"], reviewer_user_id=999)

    ceo_self = _reviewer_principal(503, manager["employee_id"], ("CEO", "MANAGER"))
    with client.session_factory() as session:
        with pytest.raises(LeaveAccessDenied):
            LeaveRequestService(session).approve(self_req["leave_request_id"], principal=ceo_self)


def test_employee_can_cancel_own_pending_and_approved_but_manager_cannot_cancel(client):
    emp = employee(client, code="CANCEL-EMP")
    manager = employee(client, code="CANCEL-MGR", department="Manager Dept")
    kind = leave_type(client, "CancelPolicyType")
    bal = balance(client, emp["employee_id"], kind["leave_type_id"], allocated_days=5)
    pending = request(client, emp["employee_id"], kind["leave_type_id"])
    approved_req = request(client, emp["employee_id"], kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-02")
    reviewer = _reviewer(client)
    with client.session_factory() as session:
        LeaveRequestService(session).approve(approved_req["leave_request_id"], principal=_reviewer_principal(reviewer))
    set_principal(client, {"MANAGER"}, manager["employee_id"])
    assert client.patch(f"/api/v1/leave-requests/{pending['leave_request_id']}/cancel").status_code == 403
    set_principal(client, {"EMPLOYEE"}, emp["employee_id"])
    assert client.patch(f"/api/v1/leave-requests/{pending['leave_request_id']}/cancel").json()["status"] == "Cancelled"
    assert client.patch(f"/api/v1/leave-requests/{approved_req['leave_request_id']}/cancel").json()["status"] == "Cancelled"
    assert client.patch(f"/api/v1/leave-requests/{pending['leave_request_id']}/cancel").status_code == 409
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("0.00")


def test_persisted_leave_role_controls_scope_and_forged_jwt_roles_are_ignored(client, monkeypatch):
    secret = "leave-persisted-role-integration-key-long-enough"
    monkeypatch.setenv("AUTH_JWT_SECRET", secret)
    get_settings.cache_clear()
    own = employee(client, code="AUTH-OWN")
    other = employee(client, code="AUTH-OTHER", department="Auth Other")
    kind = leave_type(client, "AuthLeave")
    own_req = request(client, own["employee_id"], kind["leave_type_id"])
    other_req = request(client, other["employee_id"], kind["leave_type_id"])
    with client.session_factory.begin() as session:
        session.execute(text("INSERT INTO employee360.roles (role_name) VALUES ('EMPLOYEE')"))
        role_id = session.execute(text("SELECT role_id FROM employee360.roles WHERE role_name='EMPLOYEE'")).scalar_one()
        user_id = session.execute(text(
            "INSERT INTO employee360.users (employee_id, username, password_hash) VALUES (:eid, 'persisted-leave-user', 'unused')"
        ), {"eid": own["employee_id"]}).lastrowid
        session.execute(text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:uid, :rid)"), {"uid": user_id, "rid": role_id})
    client.app.dependency_overrides.pop(get_current_principal, None)
    client.headers["Authorization"] = f"Bearer {create_access_token(user_id)}"
    assert client.get(f"/api/v1/leave-requests/{own_req['leave_request_id']}").status_code == 200
    assert client.get(f"/api/v1/leave-requests/{other_req['leave_request_id']}").status_code == 404
    forged = jwt.encode({
        "sub": str(user_id), "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5), "roles": ["CEO", "HR"],
    }, secret, algorithm="HS256")
    client.headers["Authorization"] = f"Bearer {forged}"
    assert client.get(f"/api/v1/leave-requests/{other_req['leave_request_id']}").status_code == 404
    assert client.post("/api/v1/leave-balances/", json={"employee_id": own["employee_id"], "leave_type_id": kind["leave_type_id"], "calendar_year": 2026}).status_code == 403
    get_settings.cache_clear()


def test_leave_mutation_audits_use_actor_and_exclude_reason(client):
    set_principal(client, {"HR"}, user_id=777)
    created_type = client.post("/api/v1/leave-types/", json={"leave_name": "Audited", "description": "Master data"}).json()
    client.put(f"/api/v1/leave-types/{created_type['leave_type_id']}", json={"leave_name": "Audited Updated"})
    client.patch(f"/api/v1/leave-types/{created_type['leave_type_id']}/deactivate")
    client.patch(f"/api/v1/leave-types/{created_type['leave_type_id']}/activate")
    emp = employee(client, code="AUDIT-EMP")
    bal = balance(client, emp["employee_id"], created_type["leave_type_id"], allocated_days=5)
    client.put(f"/api/v1/leave-balances/{bal['balance_id']}", json={"allocated_days": 6})
    rejected = request(client, emp["employee_id"], created_type["leave_type_id"])
    with client.session_factory() as session:
        LeaveRequestService(session).reject(rejected["leave_request_id"], principal=_reviewer_principal(777))
    approved = request(client, emp["employee_id"], created_type["leave_type_id"], start_date="2025-06-01", end_date="2025-06-02")
    with client.session_factory() as session:
        LeaveRequestService(session).approve(approved["leave_request_id"], principal=_reviewer_principal(777))
    client.patch(f"/api/v1/leave-requests/{approved['leave_request_id']}/cancel")
    rows = audit_rows(client)
    actions = [row[1] for row in rows]
    assert actions == [
        "LEAVE_TYPE_CREATED", "LEAVE_TYPE_UPDATED", "LEAVE_TYPE_DEACTIVATED", "LEAVE_TYPE_ACTIVATED",
        "LEAVE_BALANCE_CREATED", "LEAVE_BALANCE_UPDATED", "LEAVE_REQUEST_CREATED", "LEAVE_REQUEST_REJECTED",
        "LEAVE_REQUEST_CREATED", "LEAVE_REQUEST_APPROVED", "LEAVE_REQUEST_CANCELLED",
    ]
    assert all(row[0] == 777 for row in rows)
    assert rows[0][2:4] == ("leave_type", str(created_type["leave_type_id"]))
    assert rows[4][2:4] == ("leave_balance", str(bal["balance_id"]))
    assert rows[9][2:4] == ("leave_request", str(approved["leave_request_id"]))
    assert "Personal time" not in str([row[4] for row in rows])
    assert rows[9][4]["balance"]["used_days"] == {"before": 0.0, "after": 2.0}
    assert rows[10][4]["balance"]["used_days"] == {"before": 2.0, "after": 0.0}


def test_audit_insert_failures_roll_back_leave_mutations(client, monkeypatch):
    emp = employee(client, code="AUDIT-ROLLBACK")
    kind = leave_type(client, "AuditRollback")
    bal = balance(client, emp["employee_id"], kind["leave_type_id"], allocated_days=5)
    pending = request(client, emp["employee_id"], kind["leave_type_id"])
    reviewer = _reviewer(client)
    set_principal(client, {"CEO"}, user_id=1)

    from app.repositories.leave_type import LeaveTypeRepository
    from app.repositories.leave_balance import LeaveBalanceRepository
    from app.repositories.leave_request import LeaveRequestRepository

    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveTypeRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        assert client.put(f"/api/v1/leave-types/{kind['leave_type_id']}", json={"leave_name": "Should Roll Back"}).status_code == 500
    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveTypeRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        assert client.patch(f"/api/v1/leave-types/{kind['leave_type_id']}/deactivate").status_code == 500
    with client.session_factory() as session:
        from app.models.leave_type import LeaveType
        leave_type_row = session.get(LeaveType, kind["leave_type_id"])
        assert leave_type_row.leave_name == "AuditRollback"
        assert leave_type_row.is_active is True

    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveRequestRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        response = client.post("/api/v1/leave-requests/", json=request_payload(
            emp["employee_id"], kind["leave_type_id"], start_date="2025-07-01", end_date="2025-07-01", requested_days=1,
        ))
        assert response.status_code == 500
    with client.session_factory() as session:
        assert session.execute(text("SELECT count(*) FROM employee360.leave_requests WHERE employee_id=:eid AND start_date='2025-07-01'"), {"eid": emp["employee_id"]}).scalar_one() == 0

    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveBalanceRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        assert client.put(f"/api/v1/leave-balances/{bal['balance_id']}", json={"allocated_days": 8}).status_code == 500
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        assert session.get(LeaveBalance, bal["balance_id"]).allocated_days == Decimal("5.00")

    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveRequestRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        with client.session_factory() as session:
            with pytest.raises(LeaveRequestPersistenceError):
                LeaveRequestService(session).approve(pending["leave_request_id"], principal=_reviewer_principal(1))
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        from app.models.leave_request import LeaveRequest
        assert session.get(LeaveRequest, pending["leave_request_id"]).status == "Pending"
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("0.00")

    with client.session_factory() as session:
        LeaveRequestService(session).approve(pending["leave_request_id"], principal=_reviewer_principal(reviewer))
    with monkeypatch.context() as patcher:
        patcher.setattr(LeaveRequestRepository, "add_audit", lambda self, _audit: (_ for _ in ()).throw(SQLAlchemyError("audit insert failed")))
        with client.session_factory() as session:
            with pytest.raises(LeaveRequestPersistenceError):
                LeaveRequestService(session).cancel(pending["leave_request_id"], principal=_reviewer_principal(1))
    with client.session_factory() as session:
        from app.models.leave_balance import LeaveBalance
        from app.models.leave_request import LeaveRequest
        assert session.get(LeaveRequest, pending["leave_request_id"]).status == "Approved"
        assert session.get(LeaveBalance, bal["balance_id"]).used_days == Decimal("2.00")


def test_unauthorized_and_validation_failures_do_not_create_leave_audits(client):
    emp = employee(client, code="NO-AUDIT-LEAVE")
    kind = leave_type(client, "NoAuditLeave")
    bal = balance(client, emp["employee_id"], kind["leave_type_id"], allocated_days=2)
    req = request(client, emp["employee_id"], kind["leave_type_id"])
    before = len(audit_rows(client))
    set_principal(client, {"EMPLOYEE"}, emp["employee_id"])
    assert client.put(f"/api/v1/leave-balances/{bal['balance_id']}", json={"allocated_days": -1}).status_code == 422
    assert client.put(f"/api/v1/leave-types/{kind['leave_type_id']}", json={"leave_name": "Nope"}).status_code == 403
    assert client.post("/api/v1/leave-requests/", json=request_payload(emp["employee_id"] + 999, kind["leave_type_id"], start_date="2025-06-01", end_date="2025-06-01", requested_days=1)).status_code == 403
    assert client.patch(f"/api/v1/leave-requests/{req['leave_request_id']}/cancel").status_code == 200
    assert len(audit_rows(client)) == before + 1


def test_leave_authentication_missing_invalid_and_unsupported_role(client):
    client.app.dependency_overrides.pop(get_current_principal, None)
    client.headers.pop("Authorization", None)
    assert client.get("/api/v1/leave-requests/").status_code == 401
    client.headers["Authorization"] = "Bearer invalid.token"
    assert client.get("/api/v1/leave-balances/").status_code == 401
    client.headers.pop("Authorization", None)
    set_principal(client, {"UNSUPPORTED"})
    assert client.get("/api/v1/leave-types/").status_code == 403
