"""OpenAI 호환 LLM Provider: vLLM 등 (ADR-006, ADR-021).

`/v1/chat/completions`, `/v1/models`만 쓴다. openai SDK 없이 표준 라이브러리 HTTP로 호출한다.
- serverMode=external: 이미 떠 있는 서버(사내 vLLM)를 쓴다. 기동 시 모델이 등록되어 있는지 확인한다.
- serverMode=managed: `vllm serve <modelPath>`를 이 서비스가 띄우고 종료 시 정리한다.
  실행 파일은 PATH의 `vllm`.
  이미 그 주소에 서버가 있으면 기동 실패(어떤 설정으로 떠 있는지 알 수 없는 서버에 붙지 않는다).
- 샘플링 파라미터는 요청마다 전부 명시한다(vLLM generation_config 기본값 혼입 방지).
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

from a2ui_service.domain.config import OpenAiCompatibleLlmConfig
from a2ui_service.domain.llm import LlmDescription, LlmError, LlmRequest, LlmResult, LlmTimeoutError


class OpenAiSetupError(RuntimeError):
    pass


class OpenAiCompatibleProvider:
    def __init__(self, config: OpenAiCompatibleLlmConfig) -> None:
        self._config = config
        self._base = config.base_url.rstrip("/")
        parts = urlsplit(self._base)
        if parts.scheme not in ("http", "https"):
            raise OpenAiSetupError(f"baseUrl은 http(s)여야 한다: {config.base_url}")
        self._headers = {"Content-Type": "application/json"}
        if config.api_key_env is not None:
            key = os.environ.get(config.api_key_env)
            if not key:
                raise OpenAiSetupError(f"환경변수 {config.api_key_env}에 API 키가 없다.")
            self._headers["Authorization"] = f"Bearer {key}"
        self._process: subprocess.Popen[bytes] | None = None
        if config.server_mode == "managed":
            self._process = self._start_managed()
        try:
            self._fingerprint = self._model_fingerprint()
        except Exception:
            self.close()
            raise

    # --- 서버 생명주기 -----------------------------------------------------

    def _start_managed(self) -> subprocess.Popen[bytes]:
        managed = self._config.managed
        # 설정 검증(OpenAiCompatibleLlmConfig)에서 보장한다.
        assert managed is not None
        assert self._config.startup_timeout_sec is not None
        binary = shutil.which("vllm")
        if binary is None:
            raise OpenAiSetupError("vllm 실행 파일이 PATH에 없다 (실행기 설정 llm.vllm_executable).")
        parts = urlsplit(self._base)
        if parts.hostname is None or parts.port is None or parts.path.rstrip("/") != "/v1":
            raise OpenAiSetupError("managed 모드의 baseUrl은 http://<host>:<port>/v1 형식이어야 한다.")
        if self._reachable():
            raise OpenAiSetupError(
                f"{parts.netloc}에 이미 서버가 있다 (managed 모드는 직접 띄운 서버만 쓴다)."
            )
        model_path = os.path.expanduser(managed.model_path)
        if not Path(model_path).is_dir():
            raise OpenAiSetupError(f"managed.modelPath 디렉터리가 없다: {model_path}")
        command = [
            binary, "serve", model_path,
            "--host", parts.hostname, "--port", str(parts.port),
            "--served-model-name", self._config.model,
            *managed.args,
        ]  # fmt: skip
        env = {**os.environ, **{k: os.path.expanduser(v) for k, v in managed.env.items()}}
        # vLLM 출력은 이 서비스의 로그(stdout/stderr)로 그대로 보낸다: 모델 로딩 실패 원인을 남긴다.
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL)  # noqa: S603 (설정으로 받은 인자만)
        deadline = time.monotonic() + self._config.startup_timeout_sec
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise OpenAiSetupError(f"vllm serve가 종료되었다 (exit {process.returncode}).")
            if self._reachable():
                return process
            time.sleep(1)
        process.terminate()
        raise OpenAiSetupError(f"vllm serve가 {self._config.startup_timeout_sec}초 안에 준비되지 않았다.")

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None

    def _reachable(self) -> bool:
        try:
            self._get("/models")
        except (OSError, LlmError):
            return False
        return True

    def _model_fingerprint(self) -> str:
        data = self._get("/models")
        models = cast(list[dict[str, Any]], data.get("data") or [])
        for model in models:
            if model.get("id") == self._config.model:
                root = model.get("root")
                return f"openai:{root}" if isinstance(root, str) else f"openai:{self._config.model}"
        names = ", ".join(str(m.get("id")) for m in models) or "없음"
        raise OpenAiSetupError(f"서버에 모델이 없다: {self._config.model} (등록된 모델: {names})")

    # --- HTTP --------------------------------------------------------------

    def _get(self, path: str) -> dict[str, Any]:
        request = urllib.request.Request(self._base + path, headers=self._headers)  # noqa: S310 (http(s) 검사 완료)
        return self._call(request, self._config.timeouts.connect_ms / 1000)

    @staticmethod
    def _call(request: urllib.request.Request, timeout: float) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (http(s)만, egress 검사 완료)
                data: object = json.loads(response.read())
        except TimeoutError as exc:
            raise LlmTimeoutError("LLM 응답 시간 초과") from exc
        except urllib.error.HTTPError as exc:
            raise LlmError(f"LLM HTTP {exc.code}") from exc
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            raise LlmError(f"LLM 호출 실패: {exc}") from exc
        if not isinstance(data, dict):
            raise LlmError("LLM 응답 형식 오류")
        return cast(dict[str, Any], data)

    # --- LlmProvider -------------------------------------------------------

    def describe(self) -> LlmDescription:
        s = self._config.sampling
        return LlmDescription(
            provider="openai_compatible",
            server_mode=self._config.server_mode,
            base_url_host=urlsplit(self._base).netloc,
            model=self._config.model,
            server_version=None,
            model_fingerprint=self._fingerprint,
            structured_output_mode=self._config.structured_output.mode,
            sampling={
                "temperature": s.temperature,
                "topP": s.top_p,
                "maxTokens": s.max_tokens,
                "seed": s.seed,
            },
        )

    def _body(self, request: LlmRequest) -> dict[str, Any]:
        s = self._config.sampling
        body: dict[str, Any] = {
            "model": self._config.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "temperature": s.temperature,
            "top_p": s.top_p,
            "max_tokens": s.max_tokens,
            "seed": s.seed,
        }
        if self._config.chat_template_kwargs is not None:
            body["chat_template_kwargs"] = dict(self._config.chat_template_kwargs)
        mode = self._config.structured_output.mode
        if request.json_schema is not None and mode == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": request.purpose, "schema": request.json_schema},
            }
        elif request.json_schema is not None and mode == "vllm_structured_outputs":
            body["structured_outputs"] = {"json": request.json_schema}
        return body

    async def complete(self, request: LlmRequest) -> LlmResult:
        http = urllib.request.Request(  # noqa: S310 (scheme은 생성 시 http(s)로 검사)
            self._base + "/chat/completions",
            data=json.dumps(self._body(request)).encode(),
            headers=self._headers,
            method="POST",
        )
        timeout = self._config.timeouts.request_ms / 1000
        started = time.perf_counter()
        try:
            data = await asyncio.wait_for(asyncio.to_thread(self._call, http, timeout), timeout=timeout)
        except TimeoutError as exc:
            raise LlmTimeoutError("LLM 응답 시간 초과") from exc
        choices = data.get("choices")
        first = cast(list[Any], choices)[0] if isinstance(choices, list) and choices else None
        message = cast(dict[str, Any], first).get("message") if isinstance(first, dict) else None
        content = cast(dict[str, Any], message).get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise LlmError("LLM 응답에 choices[0].message.content가 없다")
        if cast(dict[str, Any], first).get("finish_reason") == "length":
            raise LlmError(f"출력이 maxTokens({self._config.sampling.max_tokens})에서 잘렸다")
        usage = data.get("usage")
        usage_map = cast(dict[str, Any], usage) if isinstance(usage, dict) else {}
        prompt_tokens = usage_map.get("prompt_tokens")
        output_tokens = usage_map.get("completion_tokens")
        return LlmResult(
            text=content,
            model=str(data.get("model") or self._config.model),
            latency_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            output_tokens=output_tokens if isinstance(output_tokens, int) else None,
        )
