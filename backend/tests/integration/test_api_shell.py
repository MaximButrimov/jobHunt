"""HTTP-level tests of the application shell. No database or network access."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import __version__
from app.main import create_app
from tests.support import make_settings

FRONTEND_ORIGIN = "http://127.0.0.1:5173"


@pytest.fixture
def app() -> FastAPI:
    return create_app(make_settings())


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Not entered as a context manager, so the lifespan (database startup) does
    # not run: these tests cover the HTTP shell only. The lifespan is covered by
    # test_database_session.py against the disposable test database.
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    yield client
    client.close()


def test_health_reports_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_openapi_contract_is_versioned(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_unknown_route_uses_stable_error_shape(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_validation_errors_do_not_echo_input(app: FastAPI, client: TestClient) -> None:
    @app.get("/api/v1/test-validation")
    async def _endpoint(limit: int) -> dict[str, int]:
        return {"limit": limit}

    response = client.get("/api/v1/test-validation", params={"limit": "synthetic-secret"})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["fields"][0]["location"] == ["query", "limit"]
    assert "synthetic-secret" not in response.text


def test_unexpected_errors_are_not_leaked(app: FastAPI, client: TestClient) -> None:
    @app.get("/api/v1/test-failure")
    async def _endpoint() -> None:
        raise RuntimeError("synthetic internal detail")

    response = client.get("/api/v1/test-failure")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "An unexpected error occurred."}
    }
    assert "synthetic internal detail" not in response.text


def test_rejects_unexpected_host_header(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Host": "attacker.example"})

    assert response.status_code == 400


def test_cors_allows_configured_frontend_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={"Origin": FRONTEND_ORIGIN, "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_cors_rejects_other_origins(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "https://attacker.example"})

    assert "access-control-allow-origin" not in response.headers


def test_sets_security_headers(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
