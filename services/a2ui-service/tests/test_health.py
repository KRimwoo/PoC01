from fastapi.testclient import TestClient

from a2ui_service.main import create_app


def test_live_returns_ok() -> None:
    response = TestClient(create_app()).get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_ready_is_unavailable_until_startup_validation_passes() -> None:
    response = TestClient(create_app()).get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}


def test_ready_after_startup(client: TestClient) -> None:
    assert client.get("/health/ready").status_code == 200


def test_endpoints_are_not_ready_before_startup() -> None:
    response = TestClient(create_app()).get("/v1/info")
    assert response.status_code == 503
    assert response.json()["code"] == "NOT_READY"
