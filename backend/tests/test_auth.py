from datetime import datetime, timedelta, timezone

import pytest
import jwt
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.api.dependencies import (
    AuthenticatedPrincipal,
    get_current_principal,
    require_roles,
)
from app.db.database import get_db
from app.main import app
from app.models.user import User

PASSWORD = "Correct-Horse-Battery-47!"
JWT_SECRET = "test-only-key-with-more-than-32-characters"

rbac_test_router = APIRouter()


@rbac_test_router.get("/rbac/ceo")
def _require_ceo(user: User = Depends(require_roles("CEO"))):
    return {"user_id": user.user_id}


@rbac_test_router.get("/rbac/admin")
def _require_ceo_or_hr(user: User = Depends(require_roles("CEO", "HR"))):
    return {"user_id": user.user_id}


@rbac_test_router.get("/rbac/employee")
def _require_employee(user: User = Depends(require_roles("EMPLOYEE"))):
    return {"user_id": user.user_id}


@rbac_test_router.get("/rbac/unsupported")
def _require_unsupported_role(user: User = Depends(require_roles("SUPERUSER"))):
    return {"user_id": user.user_id}


@rbac_test_router.get("/rbac/principal")
def _principal(principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    return {
        "user_id": principal.user_id,
        "employee_id": principal.employee_id,
        "role_names": sorted(principal.role_names),
    }


@pytest.fixture
def auth_client(monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", JWT_SECRET)
    monkeypatch.setenv("AUTH_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    get_settings.cache_clear()


    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def attach_schema(connection, _record):
        connection.execute("ATTACH DATABASE ':memory:' AS employee360")
        connection.execute("""CREATE TABLE employee360.employees (
            employee_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_code VARCHAR(30) NOT NULL UNIQUE,
            first_name VARCHAR(100) NOT NULL, last_name VARCHAR(100), email VARCHAR(255) NOT NULL UNIQUE,
            phone VARCHAR(20), department_id INTEGER NOT NULL, designation_id INTEGER NOT NULL,
            manager_id INTEGER, date_of_joining DATE NOT NULL, employment_type VARCHAR(30) NOT NULL,
            employment_status VARCHAR(30) NOT NULL DEFAULT 'Active', location VARCHAR(100),
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("CREATE UNIQUE INDEX employee360.idx_employees_email_lower ON employees (lower(email))")
        connection.execute("""CREATE TABLE employee360.users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id INTEGER UNIQUE,
            username VARCHAR(100) NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            is_active BOOLEAN NOT NULL DEFAULT 1, last_login_at DATETIME,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.roles (
            role_id INTEGER PRIMARY KEY AUTOINCREMENT, role_name VARCHAR(50) NOT NULL UNIQUE,
            description TEXT, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        connection.execute("""CREATE TABLE employee360.user_roles (
            user_id INTEGER NOT NULL, role_id INTEGER NOT NULL,
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(user_id, role_id))""")

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with TestSession.begin() as session:
        employee_result = session.execute(text("""INSERT INTO employee360.employees
            (employee_code, first_name, email, department_id, designation_id, date_of_joining, employment_type)
            VALUES ('AUTH-1', 'Avery', 'avery@example.com', 1, 1, '2020-01-01', 'Full-time')"""))
        employee_id = employee_result.lastrowid
        role_result = session.execute(text("INSERT INTO employee360.roles (role_name) VALUES ('CEO')"))
        role_id = role_result.lastrowid
        user_result = session.execute(text("""INSERT INTO employee360.users
            (employee_id, username, password_hash, is_active)
            VALUES (:employee_id, 'avery@example.com', :password_hash, 1)"""),
            {"employee_id": employee_id, "password_hash": hash_password(PASSWORD)})
        user_id = user_result.lastrowid
        session.execute(text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
                        {"user_id": user_id, "role_id": role_id})

    def override_get_db():
        with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.session_factory = TestSession
        test_client.auth_user_id = user_id
        test_client.auth_employee_id = employee_id
        test_client.auth_role_id = role_id
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture
def rbac_client(auth_client):
    authorization_app = FastAPI()
    authorization_app.include_router(rbac_test_router)

    def override_get_db():
        with auth_client.session_factory() as session:
            yield session

    authorization_app.dependency_overrides[get_db] = override_get_db
    with TestClient(authorization_app) as test_client:
        test_client.session_factory = auth_client.session_factory
        test_client.auth_user_id = auth_client.auth_user_id
        test_client.auth_employee_id = auth_client.auth_employee_id
        yield test_client


def assign_roles(client, *role_names: str) -> None:
    with client.session_factory.begin() as session:
        session.execute(
            text("DELETE FROM employee360.user_roles WHERE user_id = :user_id"),
            {"user_id": client.auth_user_id},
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
                text("INSERT INTO employee360.user_roles (user_id, role_id) VALUES (:user_id, :role_id)"),
                {"user_id": client.auth_user_id, "role_id": role_id},
            )


def auth_header(client):
    return {"Authorization": f"Bearer {create_access_token(client.auth_user_id)}"}


def test_ceo_is_authorized_for_ceo_only_dependency(rbac_client):
    response = rbac_client.get("/rbac/ceo", headers=auth_header(rbac_client))
    assert response.status_code == 200
    assert response.json()["user_id"] == rbac_client.auth_user_id


def test_hr_is_authorized_for_ceo_or_hr_dependency(rbac_client):
    assign_roles(rbac_client, "HR")
    response = rbac_client.get("/rbac/admin", headers=auth_header(rbac_client))
    assert response.status_code == 200


@pytest.mark.parametrize("role_name", ["MANAGER", "EMPLOYEE"])
def test_manager_and_employee_are_denied_ceo_or_hr_dependency(rbac_client, role_name):
    assign_roles(rbac_client, role_name)
    response = rbac_client.get("/rbac/admin", headers=auth_header(rbac_client))
    assert response.status_code == 403


def test_any_of_multiple_required_roles_and_multiple_assignments(rbac_client):
    assign_roles(rbac_client, "MANAGER", "HR")
    response = rbac_client.get("/rbac/admin", headers=auth_header(rbac_client))
    assert response.status_code == 200
    principal = rbac_client.get("/rbac/principal", headers=auth_header(rbac_client))
    assert principal.json()["role_names"] == ["HR", "MANAGER"]


def test_role_dependency_returns_401_for_missing_and_invalid_authentication(rbac_client):
    assert rbac_client.get("/rbac/ceo").status_code == 401
    invalid = rbac_client.get("/rbac/ceo", headers={"Authorization": "Bearer invalid.token.value"})
    assert invalid.status_code == 401


def test_role_dependency_rejects_valid_token_for_missing_user(rbac_client):
    token = create_access_token(999999)
    response = rbac_client.get(
        "/rbac/ceo", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


@pytest.mark.parametrize("required_roles", [(), ("",), ("CEO", " "), ("CEO", None)])
def test_require_roles_rejects_invalid_configuration(required_roles):
    with pytest.raises(ValueError, match="required_roles must contain only non-empty role names"):
        require_roles(*required_roles)


def test_role_dependency_rejects_inactive_user(rbac_client):
    with rbac_client.session_factory.begin() as session:
        session.execute(
            text("UPDATE employee360.users SET is_active = 0 WHERE user_id = :id"),
            {"id": rbac_client.auth_user_id},
        )
    assert rbac_client.get("/rbac/ceo", headers=auth_header(rbac_client)).status_code == 401


def test_user_without_roles_is_forbidden(rbac_client):
    assign_roles(rbac_client)
    assert rbac_client.get("/rbac/ceo", headers=auth_header(rbac_client)).status_code == 403


def test_missing_employee_link_is_none_in_principal(rbac_client):
    with rbac_client.session_factory.begin() as session:
        session.execute(
            text("UPDATE employee360.users SET employee_id = NULL WHERE user_id = :id"),
            {"id": rbac_client.auth_user_id},
        )
    response = rbac_client.get("/rbac/principal", headers=auth_header(rbac_client))
    assert response.status_code == 200
    assert response.json()["employee_id"] is None


def test_client_role_values_and_unrecognized_persisted_roles_never_grant_access(rbac_client):
    assign_roles(rbac_client, "EMPLOYEE")
    forged_claims = {
        "sub": str(rbac_client.auth_user_id),
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        "roles": ["CEO"],
    }
    forged_token = jwt.encode(forged_claims, JWT_SECRET, algorithm="HS256")
    forged_headers = {"Authorization": f"Bearer {forged_token}", "X-Role": "CEO"}
    response = rbac_client.get("/rbac/admin?role=CEO", headers=forged_headers)
    assert response.status_code == 403

    assign_roles(rbac_client, "SUPERUSER")
    assert rbac_client.get("/rbac/unsupported", headers=auth_header(rbac_client)).status_code == 403
    assert rbac_client.get("/rbac/ceo", headers=auth_header(rbac_client)).status_code == 403


def test_argon2_password_hash_and_wrong_password():
    password_hash = hash_password(PASSWORD)
    assert password_hash.startswith("$argon2id$")
    assert password_hash != PASSWORD
    assert verify_password(PASSWORD, password_hash)
    assert not verify_password("wrong password", password_hash)
    assert not verify_password(PASSWORD, "not-a-hash")


def test_login_returns_bearer_token_and_current_user_roles(auth_client):
    response = auth_client.post("/api/v1/auth/login", json={"email": "AVERY@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert "password_hash" not in body
    current = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert current.status_code == 200
    assert current.json() == {
        "user_id": auth_client.auth_user_id,
        "email": "avery@example.com",
        "employee_id": auth_client.auth_employee_id,
        "is_active": True,
        "role_names": ["CEO"],
    }
    assert "password_hash" not in current.text


@pytest.mark.parametrize("credentials", [
    {"email": "missing@example.com", "password": PASSWORD},
    {"email": "avery@example.com", "password": "wrong-password"},
])
def test_login_uses_same_error_for_unknown_email_and_bad_password(auth_client, credentials):
    response = auth_client.post("/api/v1/auth/login", json=credentials)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_inactive_user_and_inactive_employee_are_rejected(auth_client):
    with auth_client.session_factory.begin() as session:
        session.execute(text("UPDATE employee360.users SET is_active = 0 WHERE user_id = :id"), {"id": auth_client.auth_user_id})
    response = auth_client.post("/api/v1/auth/login", json={"email": "avery@example.com", "password": PASSWORD})
    assert response.status_code == 401
    with auth_client.session_factory.begin() as session:
        session.execute(text("UPDATE employee360.users SET is_active = 1 WHERE user_id = :id"), {"id": auth_client.auth_user_id})
        session.execute(text("UPDATE employee360.employees SET employment_status = 'Inactive' WHERE employee_id = :id"), {"id": auth_client.auth_employee_id})
    assert auth_client.post("/api/v1/auth/login", json={"email": "avery@example.com", "password": PASSWORD}).status_code == 401


def test_existing_token_is_rejected_after_account_deactivation(auth_client):
    token = create_access_token(auth_client.auth_user_id)
    with auth_client.session_factory.begin() as session:
        session.execute(text("UPDATE employee360.users SET is_active = 0 WHERE user_id = :id"), {"id": auth_client.auth_user_id})
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_unlinked_user_cannot_login_by_email(auth_client):
    with auth_client.session_factory.begin() as session:
        session.execute(text("INSERT INTO employee360.users (employee_id, username, password_hash) VALUES (NULL, 'unlinked', :hash)"), {"hash": hash_password(PASSWORD)})
    response = auth_client.post("/api/v1/auth/login", json={"email": "unlinked@example.com", "password": PASSWORD})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_jwt_validation_rejects_invalid_and_expired_tokens(auth_client):
    valid = create_access_token(auth_client.auth_user_id)
    assert auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {valid}"}).status_code == 200
    invalid = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.valid.token"})
    assert invalid.status_code == 401
    expired = create_access_token(auth_client.auth_user_id, expires_delta=timedelta(seconds=-1))
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_me_requires_bearer_token(auth_client):
    response = auth_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_missing_or_weak_signing_secret_fails_closed(auth_client, monkeypatch):
    monkeypatch.setenv("AUTH_JWT_SECRET", "placeholder")
    get_settings.cache_clear()
    response = auth_client.post("/api/v1/auth/login", json={"email": "avery@example.com", "password": PASSWORD})
    assert response.status_code == 503
    monkeypatch.setenv("AUTH_JWT_SECRET", JWT_SECRET)
    get_settings.cache_clear()


def test_ceo_provisioning_prompts_and_links_employee_with_existing_role(auth_client, monkeypatch, capsys):
    import builtins
    import provision_ceo

    with auth_client.session_factory.begin() as session:
        session.execute(text("""INSERT INTO employee360.employees
            (employee_code, first_name, email, department_id, designation_id, date_of_joining, employment_type)
            VALUES ('AUTH-2', 'Casey', 'casey@example.com', 1, 1, '2020-01-01', 'Full-time')"""))
    answers = iter(["casey@example.com"])
    secrets = iter(["New-Ceo-Strong-Password-2026!", "New-Ceo-Strong-Password-2026!"])
    monkeypatch.setattr(builtins, "input", lambda _prompt: next(answers))
    monkeypatch.setattr(provision_ceo.getpass, "getpass", lambda _prompt: next(secrets))
    monkeypatch.setattr(provision_ceo, "SessionLocal", auth_client.session_factory)
    monkeypatch.setattr(provision_ceo, "engine", object())
    assert provision_ceo.main() == 0
    assert "provisioned" in capsys.readouterr().out
    with auth_client.session_factory() as session:
        result = session.execute(text("""SELECT u.password_hash, u.employee_id, ur.role_id
            FROM employee360.users AS u JOIN employee360.user_roles AS ur ON ur.user_id = u.user_id
            WHERE u.employee_id = (SELECT employee_id FROM employee360.employees WHERE email = 'casey@example.com')""")).one()
    assert result.employee_id == 2
    assert result.role_id == auth_client.auth_role_id
    assert result.password_hash.startswith("$argon2id$")
    assert verify_password("New-Ceo-Strong-Password-2026!", result.password_hash)
