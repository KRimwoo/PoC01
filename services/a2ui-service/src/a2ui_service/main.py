"""애플리케이션 조립 지점과 기동 검증 (ARCHITECTURE §10.4)."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from poc_common.egress import EgressPolicy

from a2ui_service.adapters.a2ui_sdk import A2uiToolkit
from a2ui_service.adapters.config_loader import (
    catalog_files_from_env,
    llm_config_path_from_env,
    load_llm_config,
)
from a2ui_service.adapters.llm.factory import build_llm_provider
from a2ui_service.api import errors, generation, health, info
from a2ui_service.api.runtime import Runtime
from a2ui_service.domain.config import LlmConfig, MockLlmConfig

logger = logging.getLogger("a2ui_service")


@dataclass(frozen=True)
class Settings:
    llm: LlmConfig
    policy: EgressPolicy
    catalog_files: list[Path]


def load_from_env() -> Settings:
    policy = EgressPolicy.from_env()
    return Settings(
        llm=load_llm_config(llm_config_path_from_env()), policy=policy, catalog_files=catalog_files_from_env()
    )


def build_runtime(settings: Settings) -> Runtime:
    """하나라도 실패하면 예외를 던진다. Mock이나 다른 Provider로 대체하지 않는다."""
    llm = build_llm_provider(settings.llm, settings.policy)
    toolkit = A2uiToolkit(settings.catalog_files)
    return Runtime(
        llm=llm,
        toolkit=toolkit,
        policy=settings.policy,
        validated_at=datetime.now(UTC),
        mock_mode=isinstance(settings.llm, MockLlmConfig),
    )


def create_app(load: Callable[[], Settings] | None = None) -> FastAPI:
    loader = load_from_env if load is None else load

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        runtime = build_runtime(loader())
        app.state.runtime = runtime
        d = runtime.llm.describe()
        logger.info("ready: llm provider=%s model=%s", d.provider, d.model)
        try:
            yield
        finally:
            app.state.runtime = None
            runtime.llm.close()

    app = FastAPI(title="a2ui-service", version="0.1.0", lifespan=lifespan)
    app.state.runtime = None
    errors.install(app)
    app.include_router(health.router)
    app.include_router(info.router)
    app.include_router(generation.router)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            app.openapi_schema = errors.strip_default_validation_responses(
                get_openapi(title=app.title, version=app.version, routes=app.routes)
            )
        return app.openapi_schema

    app.openapi = openapi
    return app
