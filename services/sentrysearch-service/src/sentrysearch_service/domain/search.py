"""검색 도메인 모델과 Provider 경계 (ARCHITECTURE §10.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SearchHit:
    source_ref: str
    start_sec: float
    end_sec: float
    score: float


@dataclass(frozen=True)
class IndexInfo:
    backend: str
    model: str
    collection: str


@dataclass(frozen=True)
class ProviderInfo:
    provider: str
    backend: str
    model: str
    model_fingerprint: str | None
    device: str | None
    dimensions: int | None
    quantize: str | None
    collection: str | None
    index_manifest: dict[str, object] | None
    sentrysearch_commit: str | None


class SearchProvider(Protocol):
    """모든 검색 Provider가 따르는 경계. 메서드는 동기이며 직렬화 executor 안에서 호출된다."""

    def info(self) -> ProviderInfo: ...

    def index(self) -> IndexInfo: ...

    def search_text(
        self, query: str, top_k: int, *, highlights: bool = False, sources: frozenset[str] | None = None
    ) -> list[SearchHit]: ...


class SearchBackendError(RuntimeError):
    """backend 내부 오류 (BACKEND_ERROR, 502)."""
