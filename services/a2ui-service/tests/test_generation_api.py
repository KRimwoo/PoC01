import json
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from a2ui_service.domain.tasks.video_components import CATALOG
from conftest import CAPABILITIES, VIDEO_CATALOG, VIDEO_CATALOG_ID, compose_body


def components_by_name(messages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    create = messages[0]["createSurface"]
    return {c["component"]: c for c in create["components"]}


def test_intent_returns_schema_valid_intent(client: TestClient) -> None:
    response = client.post(
        "/v1/intent",
        json={"text": "착륙 직전 측풍 장면", "allowedWorkflows": ["video.search.v1"], "locale": "ko-KR"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == {"workflow": "video.search.v1", "query": "착륙 직전 측풍 장면", "topK": 8}
    assert body["diagnostics"]["attempts"] == 1


def test_intent_service_does_not_enforce_allowlist_itself(client: TestClient) -> None:
    # 허용 목록 재검증은 Harness 책임이다. 서비스는 LLM 출력을 스키마 검증만 하고 그대로 돌려준다.
    response = client.post(
        "/v1/intent",
        json={"text": "q", "allowedWorkflows": ["video.search.v1"], "locale": "ko-KR"},
        headers={"X-Mock-Scenario": "invalid_intent"},
    )
    assert response.status_code == 200
    assert response.json()["intent"]["workflow"] == "mock.unlisted.v1"


def test_intent_llm_error_is_problem(client: TestClient) -> None:
    response = client.post(
        "/v1/intent",
        json={"text": "q", "allowedWorkflows": ["video.search.v1"], "locale": "ko-KR"},
        headers={"X-Mock-Scenario": "error:502"},
    )
    assert response.status_code == 502
    assert response.json()["code"] == "LLM_ERROR"


def test_progress_create_then_update(client: TestClient) -> None:
    created = client.post(
        "/v1/surfaces/progress",
        json={
            "surfaceId": "progress-g1",
            "stage": "searching",
            "message": "영상 검색 중입니다",
            "rendererCapabilities": CAPABILITIES,
            "priorMessages": [],
        },
    )
    assert created.status_code == 200
    first = created.json()["messages"]
    assert first[0]["createSurface"]["dataModel"]["progress"]["message"] == "영상 검색 중입니다"
    updated = client.post(
        "/v1/surfaces/progress",
        json={
            "surfaceId": "progress-g1",
            "stage": "done",
            "message": "3건",
            "rendererCapabilities": CAPABILITIES,
            "priorMessages": first,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["messages"] == [
        {
            "version": "1.0",
            "updateDataModel": {
                "surfaceId": "progress-g1",
                "path": "/progress",
                "value": {"stage": "완료", "message": "3건"},
            },
        }
    ]


def test_compose_normal_builds_video_surface(client: TestClient) -> None:
    response = client.post("/v1/surfaces/compose", json=compose_body())
    assert response.status_code == 200
    body = response.json()
    assert body["fallbackUsed"] is False
    assert body["diagnostics"]["attempts"] == 1
    create = body["messages"][0]["createSurface"]
    assert create["surfaceId"] == "result-g1"
    assert [r["matchRef"] for r in create["dataModel"]["results"]] == [f"mr_{i:032x}" for i in range(2)]
    comps = components_by_name(body["messages"])
    assert comps["VideoResultList"]["@catalogId"] == VIDEO_CATALOG_ID
    assert comps["VideoPlayer"]["source"] == {"@path": "/selection"}
    assert comps["Button"]["action"]["event"]["name"] == "video.search.refine"


def test_compose_empty_results_shows_message_without_player(client: TestClient) -> None:
    body = client.post("/v1/surfaces/compose", json=compose_body(0)).json()
    comps = components_by_name(body["messages"])
    assert "VideoPlayer" not in comps
    assert "TextField" in comps


def test_compose_retries_once_then_succeeds(client: TestClient) -> None:
    body = client.post(
        "/v1/surfaces/compose", json=compose_body(), headers={"X-Mock-Scenario": "malformed_once"}
    ).json()
    assert body["fallbackUsed"] is False
    assert body["diagnostics"]["attempts"] == 2
    assert len(body["diagnostics"]["validationErrors"]) == 1


def test_compose_falls_back_after_max_attempts(client: TestClient) -> None:
    body = client.post(
        "/v1/surfaces/compose", json=compose_body(max_attempts=3), headers={"X-Mock-Scenario": "malformed"}
    ).json()
    assert body["fallbackUsed"] is True
    assert body["diagnostics"]["attempts"] == 3
    assert body["diagnostics"]["fallbackReason"] == "validation_failed"
    assert body["messages"][0]["createSurface"]["surfaceId"] == "result-g1"


def test_compose_falls_back_on_llm_error(client: TestClient) -> None:
    body = client.post(
        "/v1/surfaces/compose", json=compose_body(), headers={"X-Mock-Scenario": "error:500"}
    ).json()
    assert body["fallbackUsed"] is True
    assert body["diagnostics"]["fallbackReason"].startswith("llm_error")


def test_compose_fallback_only_skips_llm(client: TestClient) -> None:
    body = client.post(
        "/v1/surfaces/compose",
        json=compose_body(strategy="fallback_only"),
        headers={"X-Mock-Scenario": "malformed"},
    ).json()
    assert body["fallbackUsed"] is True
    assert body["diagnostics"]["attempts"] == 0
    assert body["diagnostics"]["llmLatencyMs"] == []


def test_unknown_ref_scenario_passes_sdk_validation_and_is_left_to_harness(client: TestClient) -> None:
    body = client.post(
        "/v1/surfaces/compose", json=compose_body(), headers={"X-Mock-Scenario": "unknown_ref"}
    ).json()
    assert body["fallbackUsed"] is False
    assert body["messages"][0]["createSurface"]["dataModel"]["results"][0]["matchRef"] == "mr_" + "0" * 32


def test_capability_mismatch_is_400(client: TestClient) -> None:
    payload = compose_body()
    payload["rendererCapabilities"] = {"1.0": {"supportedCatalogIds": ["https://unknown.invalid/c.json"]}}
    response = client.post("/v1/surfaces/compose", json=payload)
    assert response.status_code == 400
    assert response.json()["code"] == "CAPABILITY_MISMATCH"


def test_validate_reports_errors_and_success(client: TestClient) -> None:
    good = client.post("/v1/surfaces/compose", json=compose_body()).json()["messages"]
    ok = client.post(
        "/v1/validate", json={"messages": good, "priorMessages": [], "rendererCapabilities": CAPABILITIES}
    )
    assert ok.json() == {"valid": True, "errors": []}
    bad = [
        {
            "version": "1.0",
            "createSurface": {
                "surfaceId": "x",
                "components": [{"id": "root", "component": "VideoPlayer", "@catalogId": VIDEO_CATALOG_ID}],
            },
        }
    ]
    result = client.post(
        "/v1/validate", json={"messages": bad, "priorMessages": [], "rendererCapabilities": CAPABILITIES}
    ).json()
    assert result["valid"] is False
    assert "source" in result["errors"][0]


@pytest.mark.parametrize("scenario", ["explode", "slow:abc"])
def test_unknown_mock_scenario_is_400(client: TestClient, scenario: str) -> None:
    response = client.post("/v1/surfaces/compose", json=compose_body(), headers={"X-Mock-Scenario": scenario})
    assert response.status_code == 400


def test_info_reports_llm_and_sdk_versions(client: TestClient) -> None:
    body = client.get("/v1/info").json()
    assert body["llm"]["provider"] == "mock"
    assert body["llm"]["model"] == "mock-llm-v1"
    assert body["sdkVersions"]["a2ui-agent-sdk"] == "0.14.1"
    assert VIDEO_CATALOG_ID in [c["catalogId"] for c in body["catalogs"]]


def test_dynamic_compiles_chart_and_linked_player(client: TestClient) -> None:
    request = compose_body(strategy="dynamic")
    response = client.post("/v1/surfaces/compose", json=request).json()
    assert not response["fallbackUsed"]
    assert response["diagnostics"]["strategy"] == "dynamic"
    surface = response["messages"][0]["createSurface"]
    nodes = {node["id"]: node for node in surface["components"]}
    assert nodes["root"]["children"] == ["title", "score_chart", "row_1", "refine_row"]
    assert nodes["row_1"]["children"] == ["player", "result_list"]
    assert nodes["score_chart"]["selection"] == nodes["player"]["source"]
    assert nodes["score_chart"]["items"] == nodes["result_list"]["items"]
    assert surface["dataModel"]["results"] == request["results"]


def test_dynamic_bad_plan_uses_validated_template(client: TestClient) -> None:
    response = client.post(
        "/v1/surfaces/compose",
        json=compose_body(strategy="dynamic"),
        headers={"X-Mock-Scenario": "malformed"},
    ).json()
    assert response["fallbackUsed"]
    assert response["diagnostics"]["attempts"] == 2
    assert response["diagnostics"]["validationErrors"]
    assert "VideoPlayer" in components_by_name(response["messages"])


def test_dynamic_empty_skips_model(client: TestClient) -> None:
    response = client.post("/v1/surfaces/compose", json=compose_body(0, strategy="dynamic")).json()
    assert response["fallbackUsed"]
    assert response["diagnostics"]["attempts"] == 0
    assert "VideoPlayer" not in components_by_name(response["messages"])


@pytest.mark.parametrize(("count", "view"), [(0, "Text"), (1, "VideoPlayer"), (3, "VideoGrid")])
def test_adaptive_review_respects_available_results(client: TestClient, count: int, view: str) -> None:
    request = compose_body(count, strategy="adaptive")
    response = client.post("/v1/surfaces/compose", json=request).json()
    nodes = components_by_name(response["messages"])
    assert view in nodes
    assert ("VideoGrid" in nodes) == (count > 1)
    if count > 1:
        assert nodes["VideoGrid"]["items"] == {"@path": "/results"}
        assert nodes["VideoGrid"]["selection"] == {"@path": "/selection"}
        assert response["messages"][0]["createSurface"]["dataModel"]["results"] == request["results"]
    assert response["diagnostics"]["attempts"] == int(count > 0)


def test_adaptive_overview_and_comparison_share_selection(client: TestClient) -> None:
    request = compose_body(3, strategy="adaptive")
    request["query"] = "주차장 장면을 모두 보고 유사도 차이도 알려줘"
    response = client.post("/v1/surfaces/compose", json=request).json()
    assert not response["fallbackUsed"]
    nodes = components_by_name(response["messages"])
    grid, chart = nodes["VideoGrid"], nodes["VideoScoreChart"]
    assert chart["items"] == grid["items"] == {"@path": "/results"}
    assert chart["selection"] == grid["selection"] == {"@path": "/selection"}
    assert not {"VideoPlayer", "VideoResultList"}.intersection(nodes)
    assert response["messages"][0]["createSurface"]["dataModel"]["results"] == request["results"]


def test_component_semantics_follow_sdk_catalog() -> None:
    definitions = json.loads(VIDEO_CATALOG.read_text(encoding="utf-8"))["components"]
    assert {spec.name for spec in CATALOG.values()} == set(definitions)
    paths = {"source": "$/selection", "selection": "$/selection", "items": "$/results"}
    for spec in CATALOG.values():
        props = definitions[spec.name]["properties"]
        assert spec.bindings == tuple(paths[key] for key in props if key != "component")


@pytest.mark.parametrize("covered", [0, 1, 2])
def test_comparison_requires_shared_observations(client: TestClient, covered: int) -> None:
    request = compose_body(3, strategy="adaptive")
    rows = cast(list[dict[str, object]], request["results"])
    for rank, row in enumerate(rows[:covered]):
        row.update(peakAltitudeM=120.5 + rank, deltaAltitudeM=-1.25 * rank)
    rows[2].update(jitterDps=4.7, rotationDps=39.0)
    response = client.post("/v1/surfaces/compose", json=request).json()
    assert not response["fallbackUsed"], response["diagnostics"]
    nodes = components_by_name(response["messages"])
    assert ("VideoMetrics" in nodes) == (covered == 2)
    assert response["messages"][0]["createSurface"]["dataModel"]["results"] == request["results"]
