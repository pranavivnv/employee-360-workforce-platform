import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
ALLOWED_METHODS = {"OPTIONS", "POST", "GET", "PUT", "PATCH", "DELETE"}


@pytest.mark.parametrize("origin", ALLOWED_ORIGINS)
@pytest.mark.parametrize("method", sorted(ALLOWED_METHODS))
def test_cors_preflight_allows_development_origins_methods_and_headers(
    origin: str, method: str
) -> None:
    response = client.options(
        "/api/v1/auth/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert method in {
        allowed_method.strip()
        for allowed_method in response.headers["access-control-allow-methods"].split(",")
    }
    allowed_headers = {
        allowed_header.strip().lower()
        for allowed_header in response.headers["access-control-allow-headers"].split(",")
    }
    assert {"authorization", "content-type"}.issubset(allowed_headers)


def test_cors_preflight_rejects_unlisted_origin() -> None:
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5174",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
