"""생성형 LLM 설정 스키마 (DEPLOYMENT §2.2, ADR-006).

기본값이 없는 필드는 설정 파일에 반드시 있어야 한다. 알 수 없는 키는 오류다.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, alias_generator=to_camel, populate_by_name=True)


class SamplingConfig(_Strict):
    """요청마다 전부 명시해 전송한다 (vLLM generation_config 기본값 혼입 방지)."""

    temperature: Annotated[float, Field(ge=0, le=2)]
    top_p: Annotated[float, Field(gt=0, le=1)]
    max_tokens: Annotated[int, Field(ge=1, le=131_072)]
    seed: int


class TimeoutsConfig(_Strict):
    connect_ms: Annotated[int, Field(ge=1)]
    request_ms: Annotated[int, Field(ge=1)]


class ManagedServerConfig(_Strict):
    engine: Literal["vllm", "ollama"]
    model_path: Annotated[str, Field(min_length=1)]
    args: list[str]
    env: dict[str, str]


class MockLlmConfig(_Strict):
    provider: Literal["mock"]
    model: Annotated[str, Field(min_length=1)]


class _ServerLlmConfig(_Strict):
    server_mode: Literal["external", "managed"]
    base_url: Annotated[str, Field(min_length=1)]
    model: Annotated[str, Field(min_length=1)]
    api_key_env: str | None
    sampling: SamplingConfig
    timeouts: TimeoutsConfig
    managed: ManagedServerConfig | None

    @model_validator(mode="after")
    def _managed_matches_mode(self) -> Self:
        if (self.server_mode == "managed") != (self.managed is not None):
            raise ValueError("managed 설정은 serverMode=managed일 때만, 그리고 반드시 있어야 한다.")
        return self


class OpenAiStructuredOutput(_Strict):
    mode: Literal["json_schema", "vllm_structured_outputs", "none"]


class OllamaStructuredOutput(_Strict):
    mode: Literal["ollama_format", "none"]


class OpenAiCompatibleLlmConfig(_ServerLlmConfig):
    provider: Literal["openai_compatible"]
    structured_output: OpenAiStructuredOutput
    # vLLM chat template 인자(예: Qwen3 {"enable_thinking": false}).
    # 서버 기본값에 맡기지 않도록 명시한다(null 허용).
    chat_template_kwargs: dict[str, bool | int | str] | None
    # managed 모드에서 서버 준비(모델 로딩)를 기다리는 최대 시간.
    startup_timeout_sec: Annotated[int, Field(ge=1, le=3600)] | None

    @model_validator(mode="after")
    def _managed_engine(self) -> Self:
        if self.managed is not None and self.managed.engine != "vllm":
            raise ValueError("provider=openai_compatible의 managed.engine은 vllm이어야 한다.")
        if (self.managed is not None) != (self.startup_timeout_sec is not None):
            raise ValueError("startupTimeoutSec는 serverMode=managed일 때만, 그리고 반드시 있어야 한다.")
        return self


class OllamaLlmConfig(_ServerLlmConfig):
    provider: Literal["ollama"]
    structured_output: OllamaStructuredOutput
    # 추론(thinking) 모델의 사고 출력 여부. Ollama 기본값에 맡기지 않고 명시한다.
    think: bool
    # 컨텍스트 길이(num_ctx). Ollama 기본값(4096)은 입력을 말없이 잘라내므로 명시한다.
    context_length: Annotated[int, Field(ge=1024, le=262144)]

    @model_validator(mode="after")
    def _output_fits_context(self) -> Self:
        if self.sampling.max_tokens >= self.context_length:
            raise ValueError("sampling.maxTokens는 contextLength보다 작아야 한다")
        return self


LlmConfig = Annotated[
    MockLlmConfig | OpenAiCompatibleLlmConfig | OllamaLlmConfig, Field(discriminator="provider")
]
