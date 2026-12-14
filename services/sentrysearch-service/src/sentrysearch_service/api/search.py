"""텍스트 검색 API (CONTRACTS §3)."""

from __future__ import annotations

import asyncio
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from sentrysearch_service.adapters.inference_gate import QueueFullError, QueueTimeoutError
from sentrysearch_service.api.errors import ERROR_RESPONSES, ProblemError
from sentrysearch_service.api.runtime import Runtime, get_runtime
from sentrysearch_service.domain.mock_scenario import InvalidScenarioError, MockScenario
from sentrysearch_service.domain.search import SearchBackendError, SearchHit

router = APIRouter(prefix="/v1", tags=["search"])

# timeout 시나리오는 응답하지 않는다. 호출 측 timeout을 검증하기 위한 것이므로 충분히 길게 둔다.
_TIMEOUT_SCENARIO_SLEEP_S = 3600


class _Api(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextSearchRequest(_Api):
    query: Annotated[str, Field(min_length=1, max_length=500)]
    topK: Annotated[int, Field(ge=1, le=50)]
    dedupeThreshold: Annotated[float, Field(ge=0, le=1)] | None = None
    minScore: float | None = None


class SearchResult(_Api):
    sourceRef: str
    startSec: Annotated[float, Field(ge=0)]
    endSec: Annotated[float, Field(ge=0)]
    score: float


class IndexInfoModel(_Api):
    backend: str
    model: str
    collection: str


class SearchResponse(_Api):
    results: list[SearchResult]
    index: IndexInfoModel
    elapsedMs: Annotated[int, Field(ge=0)]


def _to_result(hit: SearchHit) -> SearchResult:
    return SearchResult(sourceRef=hit.source_ref, startSec=hit.start_sec, endSec=hit.end_sec, score=hit.score)


def _scenario(runtime: Runtime, raw: str | None) -> MockScenario | None:
    if raw is None:
        return None
    if not runtime.mock_mode:
        raise ProblemError(400, "INVALID_REQUEST", "X-Mock-Scenario는 provider=mock에서만 허용된다.")
    try:
        return MockScenario.parse(raw)
    except InvalidScenarioError as exc:
        raise ProblemError(400, "INVALID_REQUEST", str(exc)) from exc


def _injected_error(status: int) -> ProblemError:
    if status == 429:
        return ProblemError(429, "QUEUE_FULL", "mock 시나리오: 대기열 초과")
    if status == 503:
        return ProblemError(503, "MODEL_NOT_READY", "mock 시나리오: 모델 준비 안 됨")
    if status < 500:
        return ProblemError(status, "INVALID_REQUEST", "mock 시나리오: 요청 오류")
    return ProblemError(status, "BACKEND_ERROR", "mock 시나리오: backend 오류")


@router.post("/search/text", response_model=SearchResponse, responses=ERROR_RESPONSES)
async def search_text(
    body: TextSearchRequest,
    runtime: Annotated[Runtime, Depends(get_runtime)],
    x_mock_scenario: Annotated[str | None, Header()] = None,
) -> SearchResponse | JSONResponse:
    scenario = _scenario(runtime, x_mock_scenario)
    started = time.perf_counter()
    if scenario is not None:
        if scenario.kind == "error":
            raise _injected_error(scenario.status)
        if scenario.kind == "timeout":
            await asyncio.sleep(_TIMEOUT_SCENARIO_SLEEP_S)
        if scenario.kind == "slow":
            await asyncio.sleep(scenario.delay_ms / 1000)
        if scenario.kind == "malformed":
            # 계약 위반 응답: 필드 누락, 잘못된 타입, start > end
            return JSONResponse({"results": [{"sourceRef": 1, "startSec": 9, "endSec": 3}], "elapsedMs": -1})
    try:
        hits = (
            []
            if scenario is not None and scenario.kind == "empty"
            else await runtime.gate.run(lambda: runtime.provider.search_text(body.query, body.topK))
        )
    except QueueFullError as exc:
        raise ProblemError(429, "QUEUE_FULL", str(exc)) from exc
    except QueueTimeoutError as exc:
        raise ProblemError(503, "MODEL_NOT_READY", str(exc)) from exc
    except SearchBackendError as exc:
        raise ProblemError(502, "BACKEND_ERROR", str(exc)) from exc
    if body.minScore is not None:
        hits = [h for h in hits if h.score >= body.minScore]
    index = runtime.provider.index()
    return SearchResponse(
        results=[_to_result(h) for h in hits],
        index=IndexInfoModel(backend=index.backend, model=index.model, collection=index.collection),
        elapsedMs=int((time.perf_counter() - started) * 1000),
    )
