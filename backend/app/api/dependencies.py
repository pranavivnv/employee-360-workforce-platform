from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import AuthConfigurationError, InvalidAccessToken, decode_access_token
from app.db.database import get_db
from app.models.user import User
from app.services.auth import AuthPersistenceError, AuthService, InvalidCredentials

bearer_scheme = HTTPBearer(auto_error=False)
SUPPORTED_ROLE_NAMES = frozenset({"CEO", "HR", "MANAGER", "EMPLOYEE"})


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """Authenticated identity and persisted role assignments for authorization."""

    user: User
    user_id: int
    employee_id: int | None
    role_names: frozenset[str]


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        user_id = decode_access_token(credentials.credentials)
        return AuthService(db).current_user(user_id)
    except (InvalidAccessToken, InvalidCredentials) as exc:
        raise unauthorized from exc
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Authentication is not configured") from exc
    except AuthPersistenceError as exc:
        raise HTTPException(status_code=500, detail="Unable to authenticate request") from exc


def get_current_principal(
    user: User = Depends(get_current_user),
) -> AuthenticatedPrincipal:
    role_names = frozenset(
        role.role_name.strip().upper()
        for role in user.roles
        if isinstance(role.role_name, str) and role.role_name.strip()
    )
    return AuthenticatedPrincipal(
        user=user,
        user_id=user.user_id,
        employee_id=user.employee_id,
        role_names=role_names,
    )


def require_roles(*required_roles: str) -> Callable[..., User]:
    """Create a dependency allowing any listed, supported persisted role."""
    if not required_roles or any(
        not isinstance(role, str) or not role.strip() for role in required_roles
    ):
        raise ValueError("required_roles must contain only non-empty role names")

    normalized_roles = frozenset(
        role.strip().upper()
        for role in required_roles
    )
    dependency_is_valid = bool(normalized_roles) and normalized_roles.issubset(
        SUPPORTED_ROLE_NAMES
    )

    def authorize(
        principal: AuthenticatedPrincipal = Depends(get_current_principal),
    ) -> User:
        if not dependency_is_valid or not (
            principal.role_names & normalized_roles & SUPPORTED_ROLE_NAMES
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return principal.user

    return authorize
