"""LLM Provider 경계 (ARCHITECTURE §10.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Purpose = Literal["intent", "compose"]


@dataclass(frozen=True)
class LlmRequest:
    purpose: Purpose
    system: str
    user: str
    json_schema: dict[str, object] | None = None
    # Mock 전용 시나리오. API 계층이 provider=mock일 때만 채운다.
    scenario: str | None = None
    attempt: int = 1


@dataclass(frozen=True)
class LlmResult:
    text: str
    model: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class LlmDescription:
    provider: str
    server_mode: str | None
    base_url_host: str | None
    model: str
    server_version: str | None
    model_fingerprint: str | None
    structured_output_mode: str | None
    sampling: dict[str, float | int] | None = field(default=None)


class LlmError(RuntimeError):
    """LLM 호출 실패 (LLM_ERROR, 502)."""


class LlmTimeoutError(LlmError):
    """LLM 호출 시간 초과 (LLM_TIMEOUT, 504)."""


class LlmInjectedError(LlmError):
    """Mock 시나리오가 주입한 오류. status를 그대로 응답한다."""

    def __init__(self, status: int) -> None:
        super().__init__(f"mock 시나리오: LLM 오류 {status}")
        self.status = status


class LlmProvider(Protocol):
    async def complete(self, request: LlmRequest) -> LlmResult: ...

    def describe(self) -> LlmDescription: ...

    def close(self) -> None:
        """Provider가 띄운 프로세스·연결을 정리한다."""
        ...
