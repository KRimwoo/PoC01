"""Mock LLM Provider (ADR-005). 프롬프트의 태그를 읽어 결정적 응답을 만든다.

시나리오 (X-Mock-Scenario, provider=mock 전용):
- normal          정상 응답
- malformed       compose 응답이 항상 잘못된 Express (재시도 후 Fallback)
- malformed_once  첫 compose 시도만 잘못된 Express (재시도 성공)
- unknown_ref     발급되지 않은 matchRef를 참조하는 UI (Harness 재검증이 거부해야 함, UC01-R4)
- invalid_intent  허용 목록 밖 workflow를 반환 (Harness 재검증이 거부해야 함)
- slow:{ms}       지연 후 정상 응답
- error:{status}  LLM 호출 오류
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass

from a2ui_service.domain.llm import LlmDescription, LlmInjectedError, LlmRequest, LlmResult
from a2ui_service.domain.prompts import ALLOWED_WORKFLOWS_PREFIX, USER_REQUEST_TAG, extract_tagged
from a2ui_service.domain.tasks import video_search
from a2ui_service.domain.tasks.video_search import ResultItem

UNKNOWN_MATCH_REF = "mr_" + "0" * 32
_SCENARIO = re.compile(
    r"^(normal|malformed|malformed_once|unknown_ref|invalid_intent|slow:(\d{1,6})|error:([45]\d\d))$"
)
_BROKEN_EXPRESS = '<a2ui>\nsurface("broken")\nroot = Column([Text("unterminated"\n</a2ui>'


class InvalidLlmScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class LlmScenario:
    name: str
    delay_ms: int = 0
    status: int = 0

    @classmethod
    def parse(cls, raw: str | None) -> LlmScenario:
        if raw is None:
            return cls("normal")
        match = _SCENARIO.fullmatch(raw.strip())
        if match is None:
            raise InvalidLlmScenarioError(f"알 수 없는 LLM 시나리오: {raw!r}")
        if match.group(2) is not None:
            return cls("slow", delay_ms=int(match.group(2)))
        if match.group(3) is not None:
            return cls("error", status=int(match.group(3)))
        return cls(match.group(1))


class MockLlmProvider:
    def __init__(self, model: str) -> None:
        self._model = model

    def describe(self) -> LlmDescription:
        return LlmDescription(
            provider="mock",
            server_mode=None,
            base_url_host=None,
            model=self._model,
            server_version=None,
            model_fingerprint=None,
            structured_output_mode=None,
            sampling=None,
        )

    def close(self) -> None:
        return None

    async def complete(self, request: LlmRequest) -> LlmResult:
        started = time.perf_counter()
        scenario = LlmScenario.parse(request.scenario)
        if scenario.name == "slow":
            await asyncio.sleep(scenario.delay_ms / 1000)
        if scenario.name == "error":
            raise LlmInjectedError(scenario.status)
        text = (
            self._intent(request, scenario)
            if request.purpose == "intent"
            else self._compose(request, scenario)
        )
        return LlmResult(text=text, model=self._model, latency_ms=int((time.perf_counter() - started) * 1000))

    @staticmethod
    def _intent(request: LlmRequest, scenario: LlmScenario) -> str:
        user_text = extract_tagged(request.user, USER_REQUEST_TAG) or ""
        allowed_line = next(
            (line for line in request.user.splitlines() if line.startswith(ALLOWED_WORKFLOWS_PREFIX)), ""
        )
        allowed = [
            w.strip() for w in allowed_line.removeprefix(ALLOWED_WORKFLOWS_PREFIX).split(",") if w.strip()
        ]
        workflow = "mock.unlisted.v1" if scenario.name == "invalid_intent" or not allowed else allowed[0]
        return json.dumps({"workflow": workflow, "query": user_text.strip(), "topK": 8}, ensure_ascii=False)

    @staticmethod
    def _compose(request: LlmRequest, scenario: LlmScenario) -> str:
        if scenario.name == "malformed" or (scenario.name == "malformed_once" and request.attempt == 1):
            return _BROKEN_EXPRESS
        if request.json_schema is not None and request.json_schema.get("title") == "Plan":
            return '{"purpose":"review"}'
        if request.json_schema is not None:
            return '{"rows":[["chart"],["player","list"]]}'
        surface_id = extract_tagged(request.user, video_search.SURFACE_ID_TAG) or ""
        query = extract_tagged(request.user, video_search.QUERY_TAG) or ""
        raw = json.loads(extract_tagged(request.user, video_search.SEARCH_RESULTS_TAG) or "[]")
        results = [
            ResultItem(
                match_ref=UNKNOWN_MATCH_REF
                if scenario.name == "unknown_ref" and i == 0
                else str(r["matchRef"]),
                title=str(r["title"]),
                start_sec=float(r["startSec"]),
                end_sec=float(r["endSec"]),
                score=float(r["score"]) if "score" in r else None,
                evidence=r.get("evidence"),
                rank=int(r["rank"]),
            )
            for i, r in enumerate(raw)
        ]
        body = video_search.result_express(surface_id, query, results)
        return f"검색 결과 화면입니다.\n<a2ui>\n{body}\n</a2ui>"
