"""OpenAI 호환(vLLM) Provider: 가짜 서버로 요청 형식·기동 검증·오류 처리를 확인한다(실제 모델 없음)."""

import asyncio
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from poc_common.egress import EgressPolicy

from a2ui_service.adapters.llm.factory import StartupError, build_llm_provider
from a2ui_service.adapters.llm.openai_compatible import OpenAiCompatibleProvider
from a2ui_service.domain.config import OpenAiCompatibleLlmConfig
from a2ui_service.domain.llm import LlmError, LlmRequest


class FakeVllm:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.headers: list[str | None] = []
        self.models: list[dict[str, Any]] = [{"id": "qwen3-4b", "root": "/models/Qwen3-4B"}]
        self.chat: tuple[int, dict[str, Any]] = (
            200,
            {
                "model": "qwen3-4b",
                "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4},
            },
        )
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return None

            def _send(self, status: int, body: dict[str, Any]) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                fake.headers.append(self.headers.get("Authorization"))
                if self.path == "/v1/models":
                    self._send(200, {"object": "list", "data": fake.models})
                else:
                    self._send(404, {})

            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                fake.requests.append(json.loads(self.rfile.read(length)))
                self._send(*fake.chat)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def fake() -> Iterator[FakeVllm]:
    server = FakeVllm()
    yield server
    server.server.shutdown()


def config(url: str, **overrides: Any) -> OpenAiCompatibleLlmConfig:
    raw: dict[str, Any] = {
        "provider": "openai_compatible",
        "serverMode": "external",
        "baseUrl": url,
        "model": "qwen3-4b",
        "apiKeyEnv": None,
        "structuredOutput": {"mode": "json_schema"},
        "chatTemplateKwargs": {"enable_thinking": False},
        "startupTimeoutSec": None,
        "sampling": {"temperature": 0.2, "topP": 0.9, "maxTokens": 256, "seed": 7},
        "timeouts": {"connectMs": 2000, "requestMs": 5000},
        "managed": None,
    }
    raw.update(overrides)
    return OpenAiCompatibleLlmConfig.model_validate(raw)


LOCAL = EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"})


def test_request_sends_schema_sampling_and_template_kwargs(fake: FakeVllm) -> None:
    provider = build_llm_provider(config(fake.url), LOCAL)
    schema: dict[str, object] = {"type": "object"}
    result = asyncio.run(
        provider.complete(LlmRequest(purpose="intent", system="s", user="u", json_schema=schema))
    )

    sent = fake.requests[-1]
    assert sent["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "intent", "schema": schema},
    }
    assert (sent["temperature"], sent["top_p"], sent["max_tokens"], sent["seed"]) == (0.2, 0.9, 256, 7)
    assert sent["chat_template_kwargs"] == {"enable_thinking": False}
    assert sent["stream"] is False
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    assert result.text == '{"ok": true}'
    assert (result.input_tokens, result.output_tokens) == (12, 4)
    d = provider.describe()
    assert (d.provider, d.model_fingerprint, d.base_url_host) == (
        "openai_compatible",
        "openai:/models/Qwen3-4B",
        fake.url.removeprefix("http://").removesuffix("/v1"),
    )


def test_vllm_structured_outputs_mode(fake: FakeVllm) -> None:
    provider = OpenAiCompatibleProvider(
        config(fake.url, structuredOutput={"mode": "vllm_structured_outputs"})
    )
    asyncio.run(
        provider.complete(LlmRequest(purpose="intent", system="s", user="u", json_schema={"type": "object"}))
    )
    sent = fake.requests[-1]
    assert sent["structured_outputs"] == {"json": {"type": "object"}}
    assert "response_format" not in sent


def test_compose_request_without_schema_and_null_template_kwargs(fake: FakeVllm) -> None:
    provider = OpenAiCompatibleProvider(config(fake.url, chatTemplateKwargs=None))
    asyncio.run(provider.complete(LlmRequest(purpose="compose", system="s", user="u")))
    sent = fake.requests[-1]
    assert "response_format" not in sent
    assert "chat_template_kwargs" not in sent


def test_api_key_from_named_env(fake: FakeVllm, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_LLM_KEY", "secret")
    OpenAiCompatibleProvider(config(fake.url, apiKeyEnv="TEST_LLM_KEY"))
    assert fake.headers[-1] == "Bearer secret"
    monkeypatch.delenv("TEST_LLM_KEY")
    with pytest.raises(StartupError, match="TEST_LLM_KEY"):
        build_llm_provider(config(fake.url, apiKeyEnv="TEST_LLM_KEY"), LOCAL)


def test_missing_model_fails_startup_and_lists_served_models(fake: FakeVllm) -> None:
    fake.models = [{"id": "other"}]
    with pytest.raises(StartupError, match=r"모델이 없다.*other"):
        build_llm_provider(config(fake.url), LOCAL)


def test_unreachable_server_fails_startup() -> None:
    with pytest.raises(StartupError):
        build_llm_provider(config("http://127.0.0.1:9/v1"), LOCAL)


def test_external_host_is_rejected_by_local_only_policy() -> None:
    with pytest.raises(Exception, match=r"(?i)egress|허용|local"):
        build_llm_provider(config("https://api.example.com/v1"), LOCAL)


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (500, {"error": "boom"}, "HTTP 500"),
        (200, {"choices": [{"message": {"content": "x"}, "finish_reason": "length"}]}, "잘렸다"),
        (200, {"choices": []}, "content"),
        (200, {"choices": [{"message": {"content": None}}]}, "content"),
    ],
)
def test_bad_responses_raise_llm_error(
    fake: FakeVllm, status: int, body: dict[str, Any], message: str
) -> None:
    provider = OpenAiCompatibleProvider(config(fake.url))
    fake.chat = (status, body)
    with pytest.raises(LlmError, match=message):
        asyncio.run(provider.complete(LlmRequest(purpose="compose", system="s", user="u")))


def test_managed_mode_refuses_existing_server(fake: FakeVllm, tmp_path: Any) -> None:
    managed: dict[str, Any] = {"engine": "vllm", "modelPath": str(tmp_path), "args": [], "env": {}}
    with pytest.raises(StartupError, match=r"이미 서버가 있다|PATH"):
        build_llm_provider(
            config(fake.url, serverMode="managed", managed=managed, startupTimeoutSec=5), LOCAL
        )


def test_managed_settings_must_be_consistent(fake: FakeVllm, tmp_path: Any) -> None:
    ollama: dict[str, Any] = {"engine": "ollama", "modelPath": "x", "args": [], "env": {}}
    with pytest.raises(ValueError, match="vllm"):
        config(fake.url, serverMode="managed", managed=ollama, startupTimeoutSec=5)
    vllm: dict[str, Any] = {**ollama, "engine": "vllm"}
    with pytest.raises(ValueError, match="startupTimeoutSec"):
        config(fake.url, serverMode="managed", managed=vllm, startupTimeoutSec=None)
    raw = config(fake.url).model_dump(by_alias=True)
    del raw["chatTemplateKwargs"]
    with pytest.raises(ValueError, match="chatTemplateKwargs"):
        OpenAiCompatibleLlmConfig.model_validate(raw)
