"""기동 검증을 통과한 실행 상태. lifespan에서만 생성한다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fastapi import Request
from poc_common.egress import EgressPolicy

from sentrysearch_service.adapters.inference_gate import InferenceGate
from sentrysearch_service.api.errors import ProblemError
from sentrysearch_service.domain.search import SearchProvider


@dataclass
class Runtime:
    provider: SearchProvider
    gate: InferenceGate
    policy: EgressPolicy
    validated_at: datetime
    mock_mode: bool


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime | None = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise ProblemError(503, "MODEL_NOT_READY", "기동 검증이 끝나지 않았다.")
    return runtime
