"""의도 추론, Progress, 결과 화면 생성, 검증 API (CONTRACTS §2)."""

from __future__ import annotations

import json
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from pydantic import ValidationError

from a2ui_service.adapters.a2ui_sdk import CapabilityError, SdkUiCompiler
from a2ui_service.api.errors import ProblemError, responses
from a2ui_service.api.models import (
    ComposeRequest,
    ComposeResponse,
    Diagnostics,
    IntentModel,
    IntentRequest,
    IntentResponse,
    MessagesResponse,
    ProgressRequest,
    ValidateRequest,
    ValidateResponse,
)
from a2ui_service.api.runtime import Runtime, get_runtime
from a2ui_service.domain import compose as compose_domain
from a2ui_service.domain.compose import ComposeTask, UiCompileError
from a2ui_service.domain.intent import Intent, intent_json_schema
from a2ui_service.domain.llm import LlmError, LlmInjectedError, LlmRequest, LlmTimeoutError
from a2ui_service.domain.prompts import INTENT_SYSTEM, intent_user_prompt
from a2ui_service.domain.tasks import adaptive, layout, video_search
from a2ui_service.domain.templates import progress_express

router = APIRouter(prefix="/v1", tags=["generation"])

RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
ScenarioHeader = Annotated[str | None, Header(alias="X-Mock-Scenario")]


def _to_api(d: compose_domain.Diagnostics) -> Diagnostics:
    return Diagnostics(
        strategy=d.strategy,
        attempts=d.attempts,
        inputTokens=d.input_tokens,
        outputTokens=d.output_tokens,
        llmLatencyMs=d.llm_latency_ms,
        validationErrors=d.validation_errors,
        repairActions=d.repair_actions,
        fallbackReason=d.fallback_reason,
    )


def _llm_problem(exc: LlmError) -> ProblemError:
    if isinstance(exc, LlmInjectedError):
        return ProblemError(exc.status, "LLM_ERROR", str(exc))
    if isinstance(exc, LlmTimeoutError):
        return ProblemError(504, "LLM_TIMEOUT", str(exc))
    return ProblemError(502, "LLM_ERROR", str(exc))


def _compiler(
    runtime: Runtime, capabilities: dict[str, object], prior: list[dict[str, object]]
) -> SdkUiCompiler:
    try:
        return runtime.toolkit.compiler(capabilities, prior)
    except CapabilityError as exc:
        raise ProblemError(400, "CAPABILITY_MISMATCH", str(exc)) from exc


@router.post(
    "/intent",
    response_model=IntentResponse,
    response_model_exclude_unset=True,
    responses=responses(400, 502, 503, 504),
)
async def intent(
    body: IntentRequest, runtime: RuntimeDep, x_mock_scenario: ScenarioHeader = None
) -> IntentResponse:
    scenario = runtime.scenario(x_mock_scenario)
    request = LlmRequest(
        purpose="intent",
        system=INTENT_SYSTEM,
        user=intent_user_prompt(body.text, body.allowedWorkflows),
        json_schema=intent_json_schema(body.allowedWorkflows),
        scenario=scenario,
    )
    diagnostics = compose_domain.Diagnostics(strategy="baseline", attempts=1)
    started = time.perf_counter()
    try:
        result = await runtime.llm.complete(request)
    except LlmError as exc:
        raise _llm_problem(exc) from exc
    diagnostics.llm_latency_ms.append(result.latency_ms or int((time.perf_counter() - started) * 1000))
    diagnostics.add_usage(result.input_tokens, result.output_tokens)
    try:
        parsed = Intent.model_validate(json.loads(result.text))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ProblemError(502, "LLM_OUTPUT_INVALID", f"의도 추론 결과가 스키마와 다르다: {exc}") from exc
    # workflow 허용 목록 검사는 Harness가 다시 한다(서비스 결과도 신뢰하지 않음, ARCHITECTURE §4 단계 6).
    return IntentResponse(
        intent=IntentModel.model_validate(parsed.model_dump(exclude_unset=True)),
        diagnostics=_to_api(diagnostics),
    )


@router.post("/surfaces/progress", response_model=MessagesResponse, responses=responses(400, 503))
def progress(body: ProgressRequest, runtime: RuntimeDep) -> MessagesResponse:
    compiler = _compiler(runtime, body.rendererCapabilities, body.priorMessages)
    express = progress_express(body.surfaceId, body.stage, body.message, update=bool(body.priorMessages))
    try:
        messages = compiler.compile(express, wrapped=False)
    except UiCompileError as exc:
        # 고정 템플릿 또는 priorMessages 오류. 템플릿 결함은 테스트로 막는다.
        raise ProblemError(400, "INVALID_REQUEST", str(exc)) from exc
    return MessagesResponse(messages=messages)


@router.post("/surfaces/compose", response_model=ComposeResponse, responses=responses(400, 503))
async def compose(
    body: ComposeRequest, runtime: RuntimeDep, x_mock_scenario: ScenarioHeader = None
) -> ComposeResponse:
    scenario = runtime.scenario(x_mock_scenario)
    compiler = _compiler(runtime, body.rendererCapabilities, body.priorMessages)
    results = [
        video_search.ResultItem(
            match_ref=r.matchRef,
            title=r.title,
            start_sec=r.startSec,
            end_sec=r.endSec,
            score=r.score,
            evidence=r.evidence,
            metrics={k: v for k, v in r.model_dump(exclude_none=True).items() if k in video_search.METRICS},
            rank=r.rank,
        )
        for r in body.results
    ]
    strategy = body.options.strategy
    if strategy in ("dynamic", "adaptive") and not results:
        strategy = "fallback_only"
    dynamic = strategy == "dynamic"
    task = ComposeTask(
        surface_id=body.surfaceId,
        instructions=layout.INSTRUCTIONS if dynamic else video_search.COMPOSE_INSTRUCTIONS,
        user_prompt=(body.options.requestText or body.query)
        if dynamic
        else video_search.compose_user_prompt(body.surfaceId, body.query, results),
        schema=layout.Layout.model_json_schema() if dynamic else None,
        to_express=(lambda text: layout.to_express(text, body.surfaceId, body.query, results))
        if dynamic
        else None,
        fallback_express=video_search.result_express(body.surfaceId, body.query, results),
    )
    if strategy == "adaptive":
        task = ComposeTask(
            surface_id=body.surfaceId,
            instructions=adaptive.INSTRUCTIONS,
            user_prompt=adaptive.prompt(body.options.requestText or body.query, body.query, results),
            schema=adaptive.Plan.model_json_schema(),
            to_express=lambda text: adaptive.to_express(
                text, body.surfaceId, body.query, results, body.options.requestText or body.query
            ),
            fallback_express=task.fallback_express,
        )
    try:
        outcome = await compose_domain.compose(
            llm=runtime.llm,
            compiler=compiler,
            task=task,
            max_attempts=body.options.maxAttempts,
            strategy=strategy,
            scenario=scenario,
        )
    except UiCompileError as exc:
        raise ProblemError(400, "INVALID_REQUEST", f"Fallback 화면을 만들 수 없다: {exc}") from exc
    return ComposeResponse(
        messages=outcome.messages,
        diagnostics=_to_api(outcome.diagnostics),
        fallbackUsed=outcome.fallback_used,
    )


@router.post("/validate", response_model=ValidateResponse, responses=responses(400, 503))
def validate(body: ValidateRequest, runtime: RuntimeDep) -> ValidateResponse:
    try:
        errors = runtime.toolkit.validate(body.rendererCapabilities, body.messages, body.priorMessages)
    except CapabilityError as exc:
        raise ProblemError(400, "CAPABILITY_MISMATCH", str(exc)) from exc
    return ValidateResponse(valid=not errors, errors=errors)
