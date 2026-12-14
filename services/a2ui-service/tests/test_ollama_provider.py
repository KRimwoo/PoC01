"""Ollama Provider: 가짜 Ollama HTTP 서버로 요청 형식·오류 처리를 확인한다(실제 모델 없음)."""

import asyncio
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from poc_common.egress import EgressPolicy

from a2ui_service.adapters.llm.factory import StartupError, build_llm_provider
from a2ui_service.adapters.llm.ollama import OllamaProvider
from a2ui_service.domain.config import OllamaLlmConfig
from a2ui_service.domain.llm import LlmError, LlmRequest


class FakeOllama:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.models = [{"name": "qwen3:4b", "model": "qwen3:4b", "digest": "abc123"}]
        self.chat: tuple[int, dict[str, Any]] = (
            200,
            {
                "model": "qwen3:4b",
                "message": {"content": '{"ok": true}'},
                "done_reason": "stop",
                "prompt_eval_count": 10,
                "eval_count": 5,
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
                if self.path == "/api/version":
                    self._send(200, {"version": "0.0.0-test"})
                elif self.path == "/api/tags":
                    self._send(200, {"models": fake.models})
                else:
                    self._send(404, {})

            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                fake.requests.append(json.loads(self.rfile.read(length)))
                self._send(*fake.chat)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def fake() -> Iterator[FakeOllama]:
    server = FakeOllama()
    yield server
    server.server.shutdown()


def config(url: str, **overrides: Any) -> OllamaLlmConfig:
    raw: dict[str, Any] = {
        "provider": "ollama",
        "serverMode": "external",
        "baseUrl": url,
        "model": "qwen3:4b",
        "apiKeyEnv": None,
        "structuredOutput": {"mode": "ollama_format"},
        "think": False,
        "contextLength": 2048,
        "sampling": {"temperature": 0.2, "topP": 0.9, "maxTokens": 256, "seed": 7},
        "timeouts": {"connectMs": 2000, "requestMs": 5000},
        "managed": None,
    }
    raw.update(overrides)
    return OllamaLlmConfig.model_validate(raw)


LOCAL = EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"})


def test_request_sends_schema_and_all_sampling_parameters(fake: FakeOllama) -> None:
    provider = OllamaProvider(config(fake.url))
    schema: dict[str, object] = {"type": "object"}
    result = asyncio.run(
        provider.complete(LlmRequest(purpose="intent", system="s", user="u", json_schema=schema))
    )

    sent = fake.requests[-1]
    assert sent["format"] == schema
    assert sent["think"] is False
    assert sent["stream"] is False
    assert sent["options"] == {
        "temperature": 0.2,
        "top_p": 0.9,
        "num_predict": 256,
        "num_ctx": 2048,
        "seed": 7,
    }
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    assert result.text == '{"ok": true}'
    assert (result.input_tokens, result.output_tokens) == (10, 5)
    d = provider.describe()
    assert (d.provider, d.server_version, d.model_fingerprint) == ("ollama", "0.0.0-test", "ollama:abc123")


def test_compose_request_has_no_format(fake: FakeOllama) -> None:
    provider = OllamaProvider(config(fake.url))
    asyncio.run(provider.complete(LlmRequest(purpose="compose", system="s", user="u")))
    assert "format" not in fake.requests[-1]


def test_missing_model_fails_startup(fake: FakeOllama) -> None:
    fake.models = []
    with pytest.raises(StartupError, match="모델이 없다"):
        build_llm_provider(config(fake.url), LOCAL)


def test_unreachable_server_fails_startup() -> None:
    with pytest.raises(StartupError):
        build_llm_provider(config("http://127.0.0.1:9"), LOCAL)


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (500, {"error": "boom"}, "HTTP 500"),
        (200, {"message": {"content": "x"}, "done_reason": "length"}, "잘렸다"),
        (200, {"message": {}}, "content"),
        # 입력 1800 + maxTokens 256 > contextLength 2048: Ollama가 입력을 잘랐을 수 있다.
        (
            200,
            {"message": {"content": "x"}, "done_reason": "stop", "prompt_eval_count": 1800},
            "contextLength",
        ),
    ],
)
def test_bad_responses_raise_llm_error(
    fake: FakeOllama, status: int, body: dict[str, Any], message: str
) -> None:
    provider = OllamaProvider(config(fake.url))
    fake.chat = (status, body)
    with pytest.raises(LlmError, match=message):
        asyncio.run(provider.complete(LlmRequest(purpose="compose", system="s", user="u")))


def test_managed_mode_refuses_existing_server_and_host_mismatch(fake: FakeOllama) -> None:
    host = fake.url.removeprefix("http://")
    managed: dict[str, Any] = {
        "engine": "ollama",
        "modelPath": "qwen3:4b",
        "args": [],
        "env": {"OLLAMA_HOST": host},
    }
    with pytest.raises(StartupError, match=r"이미 서버가 있다|PATH"):
        build_llm_provider(config(fake.url, serverMode="managed", managed=managed), LOCAL)
    wrong: dict[str, Any] = {**managed, "env": {"OLLAMA_HOST": "127.0.0.1:1"}}
    with pytest.raises(StartupError, match=r"OLLAMA_HOST|PATH"):
        build_llm_provider(config(fake.url, serverMode="managed", managed=wrong), LOCAL)


def test_think_must_be_explicit(fake: FakeOllama) -> None:
    raw = config(fake.url).model_dump(by_alias=True)
    del raw["think"]
    with pytest.raises(ValueError, match="think"):
        OllamaLlmConfig.model_validate(raw)


def test_context_length_must_be_explicit_and_leave_room_for_output(fake: FakeOllama) -> None:
    raw = config(fake.url).model_dump(by_alias=True)
    del raw["contextLength"]
    with pytest.raises(ValueError, match="contextLength"):
        OllamaLlmConfig.model_validate(raw)
    with pytest.raises(ValueError, match="maxTokens"):
        config(
            fake.url,
            contextLength=1024,
            sampling={"temperature": 0.2, "topP": 0.9, "maxTokens": 1024, "seed": 7},
        )
