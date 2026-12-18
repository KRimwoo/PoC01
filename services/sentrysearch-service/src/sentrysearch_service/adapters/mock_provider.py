"""Mock 검색 Provider. Real과 같은 HTTP 계약을 따른다 (ADR-005).

결과는 고정 fixture 파일에서 점수순으로 반환한다. 질의 내용은 순위에 영향을 주지 않는다.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from sentrysearch_service.domain.search import IndexInfo, ProviderInfo, SearchHit

_INDEX = IndexInfo(backend="mock", model="mock", collection="mock")


class _FixtureHit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sourceRef: str  # noqa: N815 (fixture 파일 키)
    startSec: float = Field(ge=0)  # noqa: N815
    endSec: float  # noqa: N815
    score: float


class _Fixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hits: list[_FixtureHit] = Field(min_length=1)


class MockSearchProvider:
    def __init__(self, hits: list[SearchHit]) -> None:
        self._hits = sorted(hits, key=lambda h: h.score, reverse=True)

    @classmethod
    def from_fixture_file(cls, path: Path) -> MockSearchProvider:
        if not path.is_file():
            raise FileNotFoundError(f"mock fixture 파일이 없다: {path}")
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
        fixture = _Fixture.model_validate(data)
        hits = [
            SearchHit(source_ref=h.sourceRef, start_sec=h.startSec, end_sec=h.endSec, score=h.score)
            for h in fixture.hits
        ]
        for hit in hits:
            if not 0 <= hit.start_sec < hit.end_sec:
                raise ValueError(f"mock fixture 시간 범위 오류: {hit}")
        return cls(hits)

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            provider="mock",
            backend="mock",
            model="mock",
            model_fingerprint=None,
            device=None,
            dimensions=None,
            quantize=None,
            collection="mock",
            index_manifest=None,
            sentrysearch_commit=None,
        )

    def index(self) -> IndexInfo:
        return _INDEX

    def search_text(
        self, query: str, top_k: int, *, highlights: bool = False, sources: frozenset[str] | None = None
    ) -> list[SearchHit]:
        if highlights:
            raise ValueError("Highlights requires a real index")
        del query  # Mock은 질의와 무관하게 고정 결과를 반환한다.
        return [h for h in self._hits if sources is None or h.source_ref in sources][:top_k]
