"""설정에 명시된 LLM Provider만 생성한다. 기본 Provider·자동 대체 없음 (ADR-006)."""

from __future__ import annotations

from poc_common.egress import EgressPolicy

from a2ui_service.adapters.llm.mock import MockLlmProvider
from a2ui_service.adapters.llm.ollama import OllamaProvider, OllamaSetupError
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
    # OpenAI 호환(vLLM) 어댑터는 단계 4에서 추가한다(PLAN). 그 전에는 명시적으로 기동을 거부한다.
    raise StartupError(f"provider={config.provider} 어댑터는 아직 구현되지 않았다 (단계 4).")
