"""업무 중립 UI 생성 루프 (ARCHITECTURE §4 단계 12-13, BENCHMARK Baseline).

Baseline 전략: LLM 생성 → SDK 파싱·검증 → 실패하면 같은 프롬프트로 단순 재시도(maxAttempts).
모두 실패하거나 LLM 호출이 실패하면 업무가 제공한 고정 템플릿(Fallback)을 같은 SDK 검증을 거쳐 반환한다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol, cast

from a2ui_service.domain.llm import LlmError, LlmProvider, LlmRequest

Message = dict[str, object]
Strategy = Literal["baseline", "fallback_only", "dynamic", "adaptive"]


class UiCompileError(ValueError):
    """LLM 출력이 SDK 파싱·검증을 통과하지 못했다."""


class UiCompiler(Protocol):
    @property
    def prompt_snippet(self) -> str: ...

    def compile(self, text: str, *, wrapped: bool) -> list[Message]:
        """텍스트를 검증된 A2UI 메시지로 바꾼다. 실패하면 UiCompileError."""
        ...


@dataclass
class Diagnostics:
    strategy: Strategy
    attempts: int = 0
    input_tokens: int | None = 0
    output_tokens: int | None = 0
    llm_latency_ms: list[int] = field(default_factory=lambda: [])
    validation_errors: list[str] = field(default_factory=lambda: [])
    repair_actions: list[str] = field(default_factory=lambda: [])
    fallback_reason: str | None = None

    def add_usage(self, input_tokens: int | None, output_tokens: int | None) -> None:
        # 측정할 수 없는 값이 하나라도 있으면 합계도 null이다 (추정 금지).
        self.input_tokens = (
            None if self.input_tokens is None or input_tokens is None else self.input_tokens + input_tokens
        )
        self.output_tokens = (
            None
            if self.output_tokens is None or output_tokens is None
            else self.output_tokens + output_tokens
        )


@dataclass(frozen=True)
class ComposeOutcome:
    messages: list[Message]
    diagnostics: Diagnostics
    fallback_used: bool


@dataclass(frozen=True)
class ComposeTask:
    surface_id: str
    instructions: str
    user_prompt: str
    fallback_express: str
    schema: dict[str, object] | None = None
    to_express: Callable[[str], str] | None = None


def check_targets_surface(messages: list[Message], surface_id: str) -> None:
    """생성 결과는 지정된 Surface 하나만 새로 만들어야 한다."""
    if not messages:
        raise UiCompileError("A2UI 메시지가 없다.")
    first = messages[0].get("createSurface")
    if not isinstance(first, dict) or cast(dict[str, object], first).get("surfaceId") != surface_id:
        raise UiCompileError(f"첫 메시지가 surface {surface_id!r}의 createSurface가 아니다.")
    for message in messages:
        for key, body in message.items():
            if key == "version" or not isinstance(body, dict):
                continue
            target = cast(dict[str, object], body).get("surfaceId")
            if target != surface_id:
                raise UiCompileError(f"다른 surface({target!r})를 대상으로 하는 메시지가 있다.")


async def compose(
    *,
    llm: LlmProvider,
    compiler: UiCompiler,
    task: ComposeTask,
    max_attempts: int,
    strategy: Strategy,
    scenario: str | None,
    clock: Callable[[], float] = time.perf_counter,
) -> ComposeOutcome:
    """strategy=fallback_only는 LLM을 호출하지 않는다(Harness가 생성 결과를 거부했을 때)."""
    diagnostics = Diagnostics(strategy=strategy)
    system = task.instructions if task.to_express else f"{task.instructions}\n\n{compiler.prompt_snippet}"
    attempts = 0 if strategy == "fallback_only" else max_attempts
    for attempt in range(1, attempts + 1):
        diagnostics.attempts = attempt
        request = LlmRequest(
            purpose="compose",
            system=system,
            user=task.user_prompt,
            json_schema=task.schema,
            scenario=scenario,
            attempt=attempt,
        )
        started = clock()
        try:
            result = await llm.complete(request)
        except LlmError as exc:
            diagnostics.llm_latency_ms.append(int((clock() - started) * 1000))
            diagnostics.fallback_reason = f"llm_error: {exc}"
            break
        diagnostics.llm_latency_ms.append(result.latency_ms)
        diagnostics.add_usage(result.input_tokens, result.output_tokens)
        try:
            text = task.to_express(result.text) if task.to_express else result.text
            messages = compiler.compile(text, wrapped=task.to_express is None)
            check_targets_surface(messages, task.surface_id)
        except UiCompileError as exc:
            diagnostics.validation_errors.append(f"attempt {attempt}: {exc}")
            continue
        return ComposeOutcome(messages=messages, diagnostics=diagnostics, fallback_used=False)
    if diagnostics.fallback_reason is None:
        diagnostics.fallback_reason = "requested" if strategy == "fallback_only" else "validation_failed"
    # Fallback도 같은 SDK 검증을 거친다. 여기서 실패하면 템플릿 결함이므로 예외를 그대로 올린다.
    messages = compiler.compile(task.fallback_express, wrapped=False)
    check_targets_surface(messages, task.surface_id)
    return ComposeOutcome(messages=messages, diagnostics=diagnostics, fallback_used=True)
