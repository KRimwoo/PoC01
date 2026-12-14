"""실제 적용된 설정과 모델 식별 정보 (CONTRACTS §3, ADR-006). 비밀값·절대경로는 노출하지 않는다."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from sentrysearch_service.api.errors import ERROR_RESPONSES
from sentrysearch_service.api.runtime import Runtime, get_runtime

router = APIRouter(prefix="/v1", tags=["info"])


class InfoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["mock", "sentrysearch"]
    backend: str
    model: str
    modelFingerprint: str | None
    device: str | None
    dimensions: int | None
    quantize: str | None
    collection: str | None
    indexManifest: dict[str, object] | None
    sentrysearchCommit: str | None
    egressPolicy: Literal["local-only", "allowlist", "public"]
    validatedAt: str


@router.get("/info", response_model=InfoResponse, responses={503: ERROR_RESPONSES[503]})
def info(runtime: Annotated[Runtime, Depends(get_runtime)]) -> InfoResponse:
    i = runtime.provider.info()
    provider: Literal["mock", "sentrysearch"] = "mock" if i.provider == "mock" else "sentrysearch"
    return InfoResponse(
        provider=provider,
        backend=i.backend,
        model=i.model,
        modelFingerprint=i.model_fingerprint,
        device=i.device,
        dimensions=i.dimensions,
        quantize=i.quantize,
        collection=i.collection,
        indexManifest=i.index_manifest,
        sentrysearchCommit=i.sentrysearch_commit,
        egressPolicy=runtime.policy.mode.value,
        validatedAt=runtime.validated_at.isoformat(),
    )
