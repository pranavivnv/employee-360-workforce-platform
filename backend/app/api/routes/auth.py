from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.security import AuthConfigurationError
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import CurrentUserResponse, LoginRequest, TokenResponse
from app.services.auth import AuthPersistenceError, AuthService, InvalidCredentials

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    try:
        token = AuthService(db).login(payload)
    except InvalidCredentials as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Authentication is not configured") from exc
    except AuthPersistenceError as exc:
        raise HTTPException(status_code=500, detail="Unable to authenticate request") from exc
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", response_model=CurrentUserResponse)
def current_user(user: User = Depends(get_current_user)):
    employee = user.employee
    return {
        "user_id": user.user_id,
        "email": employee.email if employee else None,
        "employee_id": user.employee_id,
        "is_active": user.is_active,
        "role_names": sorted(role.role_name for role in user.roles),
    }
