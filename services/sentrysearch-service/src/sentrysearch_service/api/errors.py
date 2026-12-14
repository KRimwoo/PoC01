"""RFC 9457 Problem Details 오류 응답 (CONTRACTS 공통 규칙)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

ErrorCode = Literal[
    "MODEL_NOT_READY", "QUEUE_FULL", "INDEX_BACKEND_MISMATCH", "INVALID_REQUEST", "BACKEND_ERROR"
]


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    code: ErrorCode
    traceId: str


class ProblemError(Exception):
    def __init__(self, status: int, code: ErrorCode, detail: str) -> None:
        super().__init__(detail)
        self.status: int = status
        self.code: ErrorCode = code
        self.detail: str = detail


def _trace_id(request: Request) -> str:
    return request.headers.get("x-request-id") or uuid.uuid4().hex


def problem_response(request: Request, status: int, code: ErrorCode, detail: str) -> JSONResponse:
    body = Problem(
        type=f"urn:sentrysearch-service:error:{code.lower()}",
        title=code,
        status=status,
        detail=detail,
        code=code,
        traceId=_trace_id(request),
    )
    return JSONResponse(body.model_dump(), status_code=status, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    async def on_problem(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ProblemError)
        return problem_response(request, exc.status, exc.code, exc.detail)

    async def on_validation(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, RequestValidationError)
        return problem_response(request, 400, "INVALID_REQUEST", str(exc.errors()))

    app.add_exception_handler(ProblemError, on_problem)
    app.add_exception_handler(RequestValidationError, on_validation)


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    400: {"model": Problem, "description": "INVALID_REQUEST"},
    429: {"model": Problem, "description": "QUEUE_FULL"},
    500: {"model": Problem, "description": "INDEX_BACKEND_MISMATCH"},
    502: {"model": Problem, "description": "BACKEND_ERROR"},
    503: {"model": Problem, "description": "MODEL_NOT_READY"},
}


def strip_default_validation_responses(schema: dict[str, Any]) -> dict[str, Any]:
    """FastAPI가 자동으로 넣는 422 응답을 계약에서 제거한다. 실제 검증 오류는 400 Problem이다."""
    for path_item in schema.get("paths", {}).values():
        for operation in path_item.values():
            operation.get("responses", {}).pop("422", None)
    schemas = schema.get("components", {}).get("schemas", {})
    for name in ("HTTPValidationError", "ValidationError"):
        schemas.pop(name, None)
    return schema
