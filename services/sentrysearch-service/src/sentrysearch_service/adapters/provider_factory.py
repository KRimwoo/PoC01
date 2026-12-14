"""설정에 명시된 Provider만 생성한다. 기본 Provider·자동 대체 없음 (ADR-006)."""

from __future__ import annotations

from poc_common.egress import EgressMode, EgressPolicy

from sentrysearch_service.adapters.mock_provider import MockSearchProvider
from sentrysearch_service.adapters.sentrysearch_adapter import EngineSetupError, SentrySearchProvider
from sentrysearch_service.domain.config import (
    EmbeddingConfig,
    MockEmbeddingConfig,
    SentrySearchEmbeddingConfig,
)
from sentrysearch_service.domain.search import SearchProvider

# 외부 SDK(google-genai, dashscope)가 접속 호스트를 정하는 backend. 호스트가 SDK 내부값이고
# 환경변수(DASHSCOPE_HTTP_BASE_URL 등)로 바뀔 수 있어 호스트 판정 대신 public 정책에서만 허용한다.
_SDK_HOSTED_BACKENDS = frozenset({"gemini", "qwen-cloud"})


class StartupError(RuntimeError):
    """기동 검증 실패. 프로세스는 0이 아닌 코드로 종료해야 한다."""


def check_egress(config: SentrySearchEmbeddingConfig, policy: EgressPolicy) -> None:
    if config.backend in _SDK_HOSTED_BACKENDS and policy.mode is not EgressMode.PUBLIC:
        raise StartupError(
            f"embedding backend={config.backend}는 외부 API다. AI_EGRESS_POLICY=public에서만 허용된다."
        )
    if config.backend == "litellm":
        if config.litellm is None:
            raise StartupError("backend=litellm에는 litellm.apiBase 설정이 필요하다.")
        policy.check_url(config.litellm.api_base, purpose="embedding backend=litellm")


def build_provider(config: EmbeddingConfig, policy: EgressPolicy) -> SearchProvider:
    if isinstance(config, MockEmbeddingConfig):
        return MockSearchProvider.from_fixture_file(config.mock.fixtures_path)
    check_egress(config, policy)
    try:
        return SentrySearchProvider(config)
    except EngineSetupError as exc:
        raise StartupError(str(exc)) from exc
