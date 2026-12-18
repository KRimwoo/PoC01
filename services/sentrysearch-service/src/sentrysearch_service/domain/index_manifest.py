"""인덱스 식별 정보 (index-manifest.json, ADR-006).

인덱스를 만든 조건(backend, 모델 지문, 차원, 청크 설정, SentrySearch commit)을 기록한다.
검색 서비스는 기동 시 현재 설정으로 계산한 값과 비교하고, 다르면 기동을 거부한다(재인덱싱 필요).
우회 경로는 없다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from sentrysearch_service.domain.config import ChunkingConfig, SentrySearchEmbeddingConfig

INDEX_MANIFEST_VERSION = 1
INDEX_MANIFEST_FILE = "index-manifest.json"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, alias_generator=to_camel, populate_by_name=True)


class IndexIdentity(_Strict):
    """같아야 같은 인덱스로 본다. 하나라도 다르면 재인덱싱."""

    backend: str
    model_name: str
    model_fingerprint: str
    dimensions: int
    quantize: str
    chunking: ChunkingConfig
    chunking_by_source: dict[str, ChunkingConfig] = Field(default_factory=dict)
    sentrysearch_commit: str


class IndexedItem(_Strict):
    source_ref: str
    index_ref: str
    chunks: Annotated[int, Field(ge=0)]
    skipped_still: Annotated[int, Field(ge=0)]


class IndexManifest(_Strict):
    version: int
    identity: IndexIdentity
    collection: str
    media_config_sha256: str
    generated_at: str
    items: list[IndexedItem]


class IndexMismatchError(RuntimeError):
    """인덱스가 현재 설정과 다르다. 재인덱싱이 필요하다."""


def expected_identity(
    config: SentrySearchEmbeddingConfig, *, model_name: str, model_fingerprint: str, commit: str
) -> IndexIdentity:
    if config.dimensions is None:
        raise ValueError("dimensions가 설정되어야 인덱스를 식별할 수 있다.")
    return IndexIdentity(
        backend=config.backend,
        model_name=model_name,
        model_fingerprint=model_fingerprint,
        dimensions=config.dimensions,
        quantize=config.quantize,
        chunking=config.chunking,
        chunking_by_source=config.chunking_by_source,
        sentrysearch_commit=commit,
    )


def check_identity(stored: IndexManifest, expected: IndexIdentity) -> None:
    if stored.version != INDEX_MANIFEST_VERSION:
        raise IndexMismatchError(f"지원하지 않는 index-manifest 버전: {stored.version}")
    actual = stored.identity.model_dump(by_alias=True)
    wanted = expected.model_dump(by_alias=True)
    diff = sorted(k for k in wanted if actual.get(k) != wanted[k])
    if diff:
        raise IndexMismatchError(
            f"인덱스와 현재 설정이 다르다({', '.join(diff)}). scripts/index-media.sh로 재인덱싱해야 한다."
        )


def manifest_path(db_path: Path) -> Path:
    return db_path / INDEX_MANIFEST_FILE
