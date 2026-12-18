"""a2ui-service HTTP 계약 모델 (CONTRACTS §2). 필드명은 계약(camelCase)을 따른다."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SurfaceId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")]
A2uiMessage = dict[str, Any]
MessageList = Annotated[list[A2uiMessage], Field(max_length=500)]


class _Api(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Diagnostics(_Api):
    strategy: str
    attempts: int
    inputTokens: int | None
    outputTokens: int | None
    llmLatencyMs: list[int]
    validationErrors: list[str]
    repairActions: list[str]
    fallbackReason: str | None


class IntentRequest(_Api):
    text: Annotated[str, Field(min_length=1, max_length=2000)]
    allowedWorkflows: Annotated[list[str], Field(min_length=1, max_length=20)]
    locale: Annotated[str, Field(min_length=2, max_length=20)]


class IntentModel(_Api):
    route: Literal["visual", "telemetry", "combined", "previous"] = "visual"
    scene: str = ""
    workflow: str
    query: str
    topK: int


class IntentResponse(_Api):
    intent: IntentModel
    diagnostics: Diagnostics


class ProgressRequest(_Api):
    surfaceId: SurfaceId
    stage: Literal["planning", "searching", "composing", "done", "failed"]
    message: Annotated[str, Field(min_length=1, max_length=500)]
    rendererCapabilities: dict[str, Any]
    priorMessages: MessageList


class MessagesResponse(_Api):
    messages: list[A2uiMessage]


class VideoResult(_Api):
    peakAltitudeM: float | None = Field(default=None, allow_inf_nan=False)
    deltaAltitudeM: float | None = Field(default=None, allow_inf_nan=False)
    rotationDps: float | None = Field(default=None, allow_inf_nan=False, ge=0)
    jitterDps: float | None = Field(default=None, allow_inf_nan=False, ge=0)
    matchRef: Annotated[str, Field(min_length=1, max_length=100)]
    title: Annotated[str, Field(max_length=300)]
    startSec: Annotated[float, Field(ge=0)]
    endSec: Annotated[float, Field(ge=0)]
    score: float | None = None
    evidence: Annotated[str, Field(min_length=1, max_length=150)] | None = None
    rank: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def validate_basis(self) -> VideoResult:
        if (self.score is None) == (self.evidence is None):
            raise ValueError("exactly one of score or evidence required")
        return self


class ComposeOptions(_Api):
    format: Literal["express"]
    maxAttempts: Annotated[int, Field(ge=1, le=5)]
    strategy: Literal["baseline", "fallback_only", "dynamic", "adaptive"]
    requestText: Annotated[str, Field(max_length=2000)] | None = None


class ComposeRequest(_Api):
    surfaceId: SurfaceId
    task: Literal["video.search.v1"]
    query: Annotated[str, Field(min_length=1, max_length=500)]
    results: Annotated[list[VideoResult], Field(max_length=50)]
    priorMessages: MessageList
    rendererCapabilities: dict[str, Any]
    options: ComposeOptions


class ComposeResponse(_Api):
    messages: list[A2uiMessage]
    diagnostics: Diagnostics
    fallbackUsed: bool


class ValidateRequest(_Api):
    messages: MessageList
    priorMessages: MessageList
    rendererCapabilities: dict[str, Any]


class ValidateResponse(_Api):
    valid: bool
    errors: list[str]


class CatalogSummary(_Api):
    catalogId: str
    protocolVersion: str


class CatalogsResponse(_Api):
    catalogs: list[CatalogSummary]


class LlmInfo(_Api):
    provider: str
    serverMode: str | None
    baseUrlHost: str | None
    model: str
    serverVersion: str | None
    modelFingerprint: str | None
    structuredOutputMode: str | None
    sampling: dict[str, float | int] | None


class InfoResponse(_Api):
    llm: LlmInfo
    egressPolicy: Literal["local-only", "allowlist", "public"]
    sdkVersions: dict[str, str]
    catalogs: list[CatalogSummary]
    validatedAt: str
