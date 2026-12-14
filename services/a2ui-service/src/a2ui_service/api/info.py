"""실제 적용된 LLM 설정·SDK 버전·catalog (CONTRACTS §2, ADR-006). 비밀값은 노출하지 않는다."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from a2ui_service.api.errors import responses
from a2ui_service.api.models import CatalogsResponse, CatalogSummary, InfoResponse, LlmInfo
from a2ui_service.api.runtime import Runtime, get_runtime

router = APIRouter(prefix="/v1", tags=["info"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]


def _catalogs(runtime: Runtime) -> list[CatalogSummary]:
    return [CatalogSummary(**c) for c in runtime.toolkit.catalog_summaries()]


@router.get("/info", response_model=InfoResponse, responses=responses(503))
def info(runtime: RuntimeDep) -> InfoResponse:
    d = runtime.llm.describe()
    return InfoResponse(
        llm=LlmInfo(
            provider=d.provider,
            serverMode=d.server_mode,
            baseUrlHost=d.base_url_host,
            model=d.model,
            serverVersion=d.server_version,
            modelFingerprint=d.model_fingerprint,
            structuredOutputMode=d.structured_output_mode,
            sampling=d.sampling,
        ),
        egressPolicy=runtime.policy.mode.value,
        sdkVersions=runtime.toolkit.sdk_versions(),
        catalogs=_catalogs(runtime),
        validatedAt=runtime.validated_at.isoformat(),
    )


@router.get("/catalogs", response_model=CatalogsResponse, responses=responses(503))
def catalogs(runtime: RuntimeDep) -> CatalogsResponse:
    return CatalogsResponse(catalogs=_catalogs(runtime))
