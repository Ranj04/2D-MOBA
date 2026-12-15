from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from services.api.app.main import create_app
from services.api.app.routers import usage


REAL_ASYNC_CLIENT = httpx.AsyncClient
ENVIRONMENT_KEYS = (
    "ADMIN_TOKEN",
    "CORS_ORIGINS",
    "NEON_API_BASE",
    "NEON_API_KEY",
    "NEON_ORG_ID",
    "NEON_PROJECT_ID",
    "NEON_LIMIT_CU_HOURS",
    "NEON_LIMIT_STORAGE_GB",
    "USAGE_CACHE_SECONDS",
)


@pytest.fixture(autouse=True)
def clean_runtime_state(monkeypatch: pytest.MonkeyPatch):
    for key in ENVIRONMENT_KEYS:
        monkeypatch.delenv(key, raising=False)
    usage.clear_cache()
    yield
    usage.clear_cache()


@pytest.fixture
def configured_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    monkeypatch.setenv("NEON_API_KEY", "neon-key")
    monkeypatch.setenv("NEON_ORG_ID", "org-id")
    monkeypatch.setenv("USAGE_CACHE_SECONDS", "0")


@pytest.fixture
def install_neon_transport(monkeypatch: pytest.MonkeyPatch):
    def install(handler: Callable[[httpx.Request], httpx.Response]):
        transport = httpx.MockTransport(handler)

        def client_factory(*args, **kwargs):
            kwargs["transport"] = transport
            return REAL_ASYNC_CLIENT(*args, **kwargs)

        monkeypatch.setattr(usage.httpx, "AsyncClient", client_factory)

    return install


def auth_headers(token: str = "admin-secret") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def account_payload(
    compute_seconds: float = 3600,
    storage_bytes: float = 1024**3,
) -> dict:
    return {
        "periods": [
            {
                "consumption": [
                    {
                        "compute_time_seconds": compute_seconds,
                        "synthetic_storage_size_bytes": storage_bytes,
                    }
                ]
            }
        ]
    }


def test_root_is_healthy() -> None:
    response = TestClient(create_app()).get("/")

    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_usage_is_disabled_without_admin_token_and_never_calls_neon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_client(*args, **kwargs):
        raise AssertionError("Neon must not be called when ADMIN_TOKEN is unset")

    monkeypatch.setattr(usage.httpx, "AsyncClient", forbidden_client)

    response = TestClient(create_app()).get("/billing/usage")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "billing usage endpoint is disabled: ADMIN_TOKEN is not set"
    }


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_usage_rejects_missing_or_wrong_token(
    monkeypatch: pytest.MonkeyPatch,
    token: str | None,
) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    headers = {} if token is None else auth_headers(token)

    response = TestClient(create_app()).get("/billing/usage", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_usage_rejects_non_ascii_token_with_401(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    headers = {"Authorization": "Bearer \u00e9".encode("latin-1")}

    response = TestClient(create_app()).get("/billing/usage", headers=headers)

    assert response.status_code == 401


def test_usage_returns_500_when_neon_settings_are_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 500
    assert response.json() == {
        "detail": "NEON_API_KEY and NEON_ORG_ID must be set"
    }


def test_account_usage_success_math_and_valid_admin_token(
    configured_env: None,
    monkeypatch: pytest.MonkeyPatch,
    install_neon_transport,
) -> None:
    monkeypatch.setenv("NEON_LIMIT_CU_HOURS", "50")
    monkeypatch.setenv("NEON_LIMIT_STORAGE_GB", "0.5")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/consumption_history/account")
        assert request.headers["authorization"] == "Bearer neon-key"
        return httpx.Response(
            200,
            json=account_payload(compute_seconds=40 * 3600, storage_bytes=0.4 * 1024**3),
        )

    install_neon_transport(handler)

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "account"
    assert body["cu_hours"] == 40.0
    assert body["storage_gb"] == 0.4
    assert body["limits"] == {"cu_hours": 50.0, "storage_gb": 0.5}
    assert body["percent"] == {"cu_hours": 80.0, "storage_gb": 80.0}
    assert body["near_limit"] == {"cu_hours": True, "storage_gb": True}
    assert body["note"] is None


def test_account_error_falls_back_to_projects(
    configured_env: None,
    monkeypatch: pytest.MonkeyPatch,
    install_neon_transport,
) -> None:
    monkeypatch.setenv("NEON_PROJECT_ID", "project-id")
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path.endswith("/consumption_history/account"):
            assert "project_ids" not in request.url.params
            return httpx.Response(403, text="not available")
        assert request.url.path.endswith("/consumption_history/projects")
        assert request.url.params["project_ids"] == "project-id"
        return httpx.Response(
            200,
            json={
                "projects": [
                    account_payload(3600, 2 * 1024**3),
                    account_payload(7200, 1024**3),
                ]
            },
        )

    install_neon_transport(handler)

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "projects"
    assert body["cu_hours"] == 3.0
    assert body["storage_gb"] == 2.0
    assert body["note"] == (
        "Using project-level aggregation; account-level metrics not available "
        "for this plan."
    )
    assert len(paths) == 2


def test_both_neon_endpoints_failing_returns_502(
    configured_env: None,
    install_neon_transport,
) -> None:
    install_neon_transport(lambda request: httpx.Response(503, text="unavailable"))

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 502
    assert response.json() == {
        "detail": "Neon consumption metrics unavailable: account=503 project=503"
    }


def test_neon_rate_limit_is_passed_through(
    configured_env: None,
    install_neon_transport,
) -> None:
    install_neon_transport(lambda request: httpx.Response(429, text="slow down"))

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 429
    assert response.json() == {"detail": "Neon API rate limited"}


def test_neon_connect_error_returns_502(
    configured_env: None,
    install_neon_transport,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    install_neon_transport(handler)

    response = TestClient(create_app()).get(
        "/billing/usage", headers=auth_headers()
    )

    assert response.status_code == 502
    assert response.json() == {"detail": "Neon API request failed"}


def test_successful_usage_is_cached(
    configured_env: None,
    monkeypatch: pytest.MonkeyPatch,
    install_neon_transport,
) -> None:
    monkeypatch.setenv("USAGE_CACHE_SECONDS", "60")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=account_payload())

    install_neon_transport(handler)
    client = TestClient(create_app())

    first = client.get("/billing/usage", headers=auth_headers())
    second = client.get("/billing/usage", headers=auth_headers())

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert calls == 1


def test_cors_allows_configured_origin_without_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS", " https://allowed.example, ,https://other.example "
    )

    response = TestClient(create_app()).get(
        "/", headers={"Origin": "https://allowed.example"}
    )

    assert response.headers["access-control-allow-origin"] == "https://allowed.example"
    assert response.headers.get("access-control-allow-credentials") != "true"


def test_cors_rejects_unconfigured_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://allowed.example")

    response = TestClient(create_app()).get(
        "/", headers={"Origin": "https://disallowed.example"}
    )

    assert "access-control-allow-origin" not in response.headers


def test_cors_wildcard_entry_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "*")

    response = TestClient(create_app()).get(
        "/", headers={"Origin": "https://any.example"}
    )

    assert "access-control-allow-origin" not in response.headers
    assert response.headers.get("access-control-allow-origin") != "*"
