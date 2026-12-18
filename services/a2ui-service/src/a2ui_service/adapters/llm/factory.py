"""설정에 명시된 LLM Provider만 생성한다. 기본 Provider·자동 대체 없음 (ADR-006)."""

from __future__ import annotations

from poc_common.egress import EgressPolicy

from a2ui_service.adapters.llm.mock import MockLlmProvider
from a2ui_service.adapters.llm.ollama import OllamaProvider, OllamaSetupError
from a2ui_service.adapters.llm.openai_compatible import OpenAiCompatibleProvider, OpenAiSetupError
from a2ui_service.domain.config import LlmConfig, MockLlmConfig, OllamaLlmConfig
from a2ui_service.domain.llm import LlmError, LlmProvider


class StartupError(RuntimeError):
    """기동 검증 실패. 프로세스는 0이 아닌 코드로 종료해야 한다."""


def build_llm_provider(config: LlmConfig, policy: EgressPolicy) -> LlmProvider:
    if isinstance(config, MockLlmConfig):
        return MockLlmProvider(config.model)
    policy.check_url(config.base_url, purpose=f"llm provider={config.provider}")
    if isinstance(config, OllamaLlmConfig):
        try:
            return OllamaProvider(config)
        except (OllamaSetupError, LlmError) as exc:
            raise StartupError(f"Ollama 준비 실패: {exc}") from exc
    try:
        return OpenAiCompatibleProvider(config)
    except (OpenAiSetupError, LlmError) as exc:
        raise StartupError(f"OpenAI 호환 LLM 준비 실패: {exc}") from exc
