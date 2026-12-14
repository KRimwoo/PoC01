"""애플리케이션 조립 지점과 기동 검증 (ARCHITECTURE §10.4)."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI
from poc_common.egress import EgressPolicy

from sentrysearch_service.adapters.config_loader import config_path_from_env, load_embedding_config
from sentrysearch_service.adapters.inference_gate import InferenceGate
from sentrysearch_service.adapters.provider_factory import build_provider
from sentrysearch_service.api import errors, health, info, search
from sentrysearch_service.api.runtime import Runtime
from sentrysearch_service.domain.config import EmbeddingConfig, MockEmbeddingConfig

logger = logging.getLogger("sentrysearch_service")


def load_from_env() -> tuple[EmbeddingConfig, EgressPolicy]:
    policy = EgressPolicy.from_env()
    config = load_embedding_config(config_path_from_env())
    return config, policy


def build_runtime(config: EmbeddingConfig, policy: EgressPolicy) -> Runtime:
    """하나라도 실패하면 예외를 던진다. Mock이나 다른 Provider로 대체하지 않는다."""
    provider = build_provider(config, policy)
    gate = InferenceGate(limit=config.queue.limit, timeout_ms=config.queue.timeout_ms)
    return Runtime(
        provider=provider,
        gate=gate,
        policy=policy,
        validated_at=datetime.now(UTC),
        mock_mode=isinstance(config, MockEmbeddingConfig),
    )


def create_app(
    load: Callable[[], tuple[EmbeddingConfig, EgressPolicy]] | None = None,
) -> FastAPI:
    loader = load_from_env if load is None else load

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        config, policy = loader()
        runtime = build_runtime(config, policy)
        app.state.runtime = runtime
        i = runtime.provider.info()
        logger.info("ready: provider=%s backend=%s model=%s", i.provider, i.backend, i.model)
        try:
            yield
        finally:
            app.state.runtime = None
            runtime.gate.shutdown()

    app = FastAPI(title="sentrysearch-service", version="0.1.0", lifespan=lifespan)
    app.state.runtime = None
    errors.install(app)
    app.include_router(health.router)
    app.include_router(info.router)
    app.include_router(search.router)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            app.openapi_schema = errors.strip_default_validation_responses(get_openapi_schema(app))
        return app.openapi_schema

    app.openapi = openapi
    return app


def get_openapi_schema(app: FastAPI) -> dict[str, Any]:
    from fastapi.openapi.utils import get_openapi

    return get_openapi(title=app.title, version=app.version, routes=app.routes)
