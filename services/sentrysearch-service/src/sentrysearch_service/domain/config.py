"""임베딩 설정 스키마 (DEPLOYMENT §2.3, ADR-006).

기본값이 없는 필드는 설정 파일에 반드시 있어야 한다. 알 수 없는 키는 오류다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, alias_generator=to_camel, populate_by_name=True)


class QueueConfig(_Strict):
    limit: Annotated[int, Field(ge=1, le=1000)]
    timeout_ms: Annotated[int, Field(ge=1, le=600_000)]


class MockConfig(_Strict):
    fixtures_path: Path


class MockEmbeddingConfig(_Strict):
    provider: Literal["mock"]
    mock: MockConfig
    queue: QueueConfig


class LitellmConfig(_Strict):
    api_base: str
    api_key_env: str | None


class SentrySearchEmbeddingConfig(_Strict):
    provider: Literal["sentrysearch"]
    backend: Literal["local", "mlx", "litellm", "gemini", "qwen-cloud"]
    model: Annotated[str, Field(min_length=1)]
    dimensions: Annotated[int, Field(ge=1)] | None
    quantize: Literal["auto", "true", "false"]
    expected_device: Literal["cuda", "mps", "cpu", "any"]
    cuda_visible_devices: str | None
    offline: bool
    db_path: Path
    video_root: Path
    litellm: LitellmConfig | None
    queue: QueueConfig


EmbeddingConfig = Annotated[
    MockEmbeddingConfig | SentrySearchEmbeddingConfig, Field(discriminator="provider")
]
