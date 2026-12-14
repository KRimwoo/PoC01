from fastapi.testclient import TestClient

from sentrysearch_service.main import create_app


def test_live_returns_ok() -> None:
    client = TestClient(create_app())
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "live"}


def test_ready_is_unavailable_until_startup_validation_passes() -> None:
    # 컨텍스트 매니저 없이 만들면 lifespan(기동 검증)이 실행되지 않는다.
    client = TestClient(create_app())
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}


def test_ready_after_startup_validation(client: TestClient) -> None:
    assert client.get("/health/ready").status_code == 200


def test_endpoints_return_model_not_ready_before_startup() -> None:
    client = TestClient(create_app())
    response = client.post("/v1/search/text", json={"query": "착륙", "topK": 3})
    assert response.status_code == 503
    assert response.json()["code"] == "MODEL_NOT_READY"
