import pytest
from fastapi.testclient import TestClient


def test_text_search_returns_fixture_hits_by_score(client: TestClient) -> None:
    response = client.post("/v1/search/text", json={"query": "발사대 살수 시험", "topK": 3})
    assert response.status_code == 200
    body = response.json()
    assert [r["score"] for r in body["results"]] == [0.83, 0.78, 0.71]
    assert body["results"][0] == {
        "sourceRef": "kennedy/2019-08-10/pad39b-water-flow-drone.mp4",
        "startSec": 100.0,
        "endSec": 130.0,
        "score": 0.83,
    }
    assert body["index"] == {"backend": "mock", "model": "mock", "collection": "mock"}
    assert body["elapsedMs"] >= 0


def test_min_score_filters_results(client: TestClient) -> None:
    response = client.post("/v1/search/text", json={"query": "q", "topK": 10, "minScore": 0.7})
    assert [r["score"] for r in response.json()["results"]] == [0.83, 0.78, 0.71]


@pytest.mark.parametrize(
    "body",
    [{"query": "", "topK": 3}, {"query": "q", "topK": 0}, {"query": "q", "topK": 51}, {"query": "q"}],
)
def test_invalid_request_is_problem_details_400(client: TestClient, body: dict[str, object]) -> None:
    response = client.post("/v1/search/text", json=body)
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "INVALID_REQUEST"


def test_empty_scenario(client: TestClient) -> None:
    response = client.post(
        "/v1/search/text", json={"query": "q", "topK": 3}, headers={"X-Mock-Scenario": "empty"}
    )
    assert response.status_code == 200
    assert response.json()["results"] == []


@pytest.mark.parametrize(
    ("scenario", "status", "code"),
    [
        ("error:500", 500, "BACKEND_ERROR"),
        ("error:429", 429, "QUEUE_FULL"),
        ("error:503", 503, "MODEL_NOT_READY"),
    ],
)
def test_error_scenarios(client: TestClient, scenario: str, status: int, code: str) -> None:
    response = client.post(
        "/v1/search/text", json={"query": "q", "topK": 3}, headers={"X-Mock-Scenario": scenario}
    )
    assert response.status_code == status
    assert response.json()["code"] == code


def test_slow_scenario_still_returns_results(client: TestClient) -> None:
    response = client.post(
        "/v1/search/text", json={"query": "q", "topK": 1}, headers={"X-Mock-Scenario": "slow:50"}
    )
    assert response.status_code == 200
    assert response.json()["elapsedMs"] >= 50


def test_malformed_scenario_violates_contract(client: TestClient) -> None:
    response = client.post(
        "/v1/search/text", json={"query": "q", "topK": 1}, headers={"X-Mock-Scenario": "malformed"}
    )
    assert response.status_code == 200
    body = response.json()
    assert "index" not in body
    assert body["results"][0]["startSec"] > body["results"][0]["endSec"]


def test_unknown_scenario_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/v1/search/text", json={"query": "q", "topK": 1}, headers={"X-Mock-Scenario": "explode"}
    )
    assert response.status_code == 400


def test_info_reports_mock_provider_and_policy(client: TestClient) -> None:
    body = client.get("/v1/info").json()
    assert body["provider"] == "mock"
    assert body["egressPolicy"] == "local-only"
    assert body["validatedAt"]


def test_mock_does_not_claim_full_index_coverage(client: TestClient) -> None:
    response = client.post("/v1/search/text", json={"query": "공원", "topK": 1, "scoreAllChunks": True})
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_REQUEST"


def test_highlights_requires_a_real_index(client: TestClient) -> None:
    response = client.post("/v1/search/text", json={"query": "드문 장면", "topK": 3, "highlights": True})
    assert response.status_code == 400


def test_scope_precedes_top_k(client: TestClient) -> None:
    path = "/v1/search/text"
    hits = client.post(path, json={"query": "q", "topK": 10}).json()["results"]
    other = next(h for h in hits if h["sourceRef"] != hits[0]["sourceRef"])
    body = {"query": "q", "topK": 1, "sources": [other["sourceRef"]]}
    assert client.post(path, json=body).json()["results"] == [other]
    assert client.post(path, json={**body, "sources": []}).status_code == 400
