from datetime import datetime, timedelta, timezone
import secrets

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings, get_settings

_password_hasher = PasswordHasher()
_DUMMY_PASSWORD_HASH = _password_hasher.hash(secrets.token_urlsafe(32))
_INSECURE_SECRET_MARKERS = ("change-me", "changeme", "replace", "placeholder", "your-secret")


class AuthConfigurationError(Exception):
    """Raised when secure authentication configuration is missing or unsafe."""


class InvalidAccessToken(Exception):
    """Raised for malformed, expired, or otherwise invalid access tokens."""


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, TypeError):
        return False


def _jwt_secret(settings: Settings | None = None) -> str:
    secret = (settings or get_settings()).auth_jwt_secret
    if (
        not secret
        or len(secret) < 32
        or len(set(secret)) < 12
        or secret.strip() != secret
        or any(marker in secret.lower() for marker in _INSECURE_SECRET_MARKERS)
        or secret.startswith("<")
    ):
        raise AuthConfigurationError(
            "Set AUTH_JWT_SECRET to a randomly generated secret of at least 32 characters"
        )
    return secret


def create_access_token(
    user_id: int,
    *,
    expires_delta: timedelta | None = None,
    settings: Settings | None = None,
) -> str:
    configured = settings or get_settings()
    now = datetime.now(timezone.utc)
    expiry = now + (expires_delta or timedelta(minutes=configured.auth_access_token_expire_minutes))
    claims = {"sub": str(user_id), "iat": now, "exp": expiry}
    return jwt.encode(claims, _jwt_secret(configured), algorithm="HS256")


def decode_access_token(token: str, *, settings: Settings | None = None) -> int:
    secret = _jwt_secret(settings)
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.isdecimal() or int(subject) < 1:
            raise InvalidAccessToken
        return int(subject)
    except InvalidAccessToken:
        raise
    except jwt.PyJWTError as exc:
        raise InvalidAccessToken from exc
