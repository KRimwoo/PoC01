from fastapi.testclient import TestClient

from sentrysearch_service.main import create_app


def test_live_returns_ok() -> None:
    client = TestClient(create_app())
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_ready_is_unavailable_until_startup_validation_passes() -> None:
    client = TestClient(create_app())
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}
