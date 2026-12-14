"""기동 검증을 통과한 실행 상태. lifespan에서만 생성한다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fastapi import Request
from poc_common.egress import EgressPolicy

from a2ui_service.adapters.a2ui_sdk import A2uiToolkit
from a2ui_service.adapters.llm.mock import InvalidLlmScenarioError, LlmScenario
from a2ui_service.api.errors import ProblemError
from a2ui_service.domain.llm import LlmProvider


@dataclass
class Runtime:
    llm: LlmProvider
    toolkit: A2uiToolkit
    policy: EgressPolicy
    validated_at: datetime
    mock_mode: bool

    def scenario(self, raw: str | None) -> str | None:
        """X-Mock-Scenario는 provider=mock에서만 허용한다."""
        if raw is None:
            return None
        if not self.mock_mode:
            raise ProblemError(400, "INVALID_REQUEST", "X-Mock-Scenario는 provider=mock에서만 허용된다.")
        try:
            LlmScenario.parse(raw)
        except InvalidLlmScenarioError as exc:
            raise ProblemError(400, "INVALID_REQUEST", str(exc)) from exc
        return raw


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime | None = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise ProblemError(503, "NOT_READY", "기동 검증이 끝나지 않았다.")
    return runtime
