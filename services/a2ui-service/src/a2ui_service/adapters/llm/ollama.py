"""Ollama LLM Provider (ADR-006).

Ollama 고유 API(/api/chat)를 쓴다: JSON Schema 구조화 출력(`format`)과 `think` 제어.
- serverMode=managed: 이 서비스가 `ollama serve`를 띄우고 종료 시 정리한다.
  이미 그 주소에 서버가 있으면 기동 실패(어떤 설정으로 떠 있는지 알 수 없는 서버에 붙지 않는다).
- serverMode=external: 이미 떠 있는 서버를 쓴다.
- 모델은 미리 받아 둬야 한다. 없으면 기동 실패(자동 다운로드 없음).
- 샘플링 파라미터는 요청마다 전부 명시한다.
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
from typing import Any, cast
from urllib.parse import urlsplit

from a2ui_service.domain.config import OllamaLlmConfig
from a2ui_service.domain.llm import LlmDescription, LlmError, LlmRequest, LlmResult, LlmTimeoutError


class OllamaSetupError(RuntimeError):
    pass


class OllamaProvider:
    def __init__(self, config: OllamaLlmConfig) -> None:
        self._config = config
        self._base = config.base_url.rstrip("/")
        if urlsplit(self._base).scheme not in ("http", "https"):
            raise OllamaSetupError(f"baseUrl은 http(s)여야 한다: {config.base_url}")
        self._process: subprocess.Popen[bytes] | None = None
        if config.server_mode == "managed":
            self._process = self._start_managed()
        try:
            self._version = str(self._get("/api/version")["version"])
            self._digest = self._model_digest()
        except Exception:
            self.close()
            raise

    # --- 서버 생명주기 -----------------------------------------------------

    def _start_managed(self) -> subprocess.Popen[bytes]:
        managed = self._config.managed
        if managed is None or managed.engine != "ollama":
            raise OllamaSetupError("provider=ollama의 managed.engine은 ollama여야 한다.")
        if managed.model_path != self._config.model:
            raise OllamaSetupError("managed.modelPath와 model이 같아야 한다 (Ollama 모델 이름).")
        binary = shutil.which("ollama")
        if binary is None:
            raise OllamaSetupError("ollama 실행 파일이 PATH에 없다 (DEPLOYMENT §8).")
        host = urlsplit(self._base).netloc
        env_host = managed.env.get("OLLAMA_HOST")
        if env_host != host:
            raise OllamaSetupError(
                f"managed.env.OLLAMA_HOST({env_host})가 baseUrl 주소({host})와 같아야 한다."
            )
        if self._reachable():
            raise OllamaSetupError(f"{host}에 이미 서버가 있다. managed 모드는 직접 띄운 서버만 쓴다.")
        env = {**os.environ, **{k: os.path.expanduser(v) for k, v in managed.env.items()}}
        process = subprocess.Popen(  # noqa: S603 (설정으로 받은 인자만 전달)
            [binary, "serve", *managed.args],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + self._config.timeouts.connect_ms / 1000 + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise OllamaSetupError(f"ollama serve가 종료되었다 (exit {process.returncode}).")
            if self._reachable():
                return process
            time.sleep(0.2)
        process.terminate()
        raise OllamaSetupError("ollama serve가 준비되지 않았다.")

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._process = None

    def _reachable(self) -> bool:
        try:
            self._get("/api/version")
        except (OSError, LlmError):
            return False
        return True

    def _model_digest(self) -> str:
        tags = self._get("/api/tags")
        models = cast(list[dict[str, Any]], tags.get("models") or [])
        for model in models:
            if model.get("name") == self._config.model or model.get("model") == self._config.model:
                return f"ollama:{model.get('digest')}"
        raise OllamaSetupError(
            f"Ollama에 모델이 없다: {self._config.model} (scripts/fetch-models.sh로 받는다)"
        )

    # --- HTTP --------------------------------------------------------------

    def _get(self, path: str) -> dict[str, Any]:
        request = urllib.request.Request(self._base + path)  # noqa: S310 (scheme은 생성 시 http(s)로 검사)
        return self._call(request, self._config.timeouts.connect_ms / 1000)

    @staticmethod
    def _call(request: urllib.request.Request, timeout: float) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (http(s)만, egress 검사 완료)
                data: object = json.loads(response.read())
        except TimeoutError as exc:
            raise LlmTimeoutError("Ollama 응답 시간 초과") from exc
        except urllib.error.HTTPError as exc:
            raise LlmError(f"Ollama HTTP {exc.code}") from exc
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            raise LlmError(f"Ollama 호출 실패: {exc}") from exc
        if not isinstance(data, dict):
            raise LlmError("Ollama 응답 형식 오류")
        return cast(dict[str, Any], data)

    # --- LlmProvider -------------------------------------------------------

    def describe(self) -> LlmDescription:
        s = self._config.sampling
        return LlmDescription(
            provider="ollama",
            server_mode=self._config.server_mode,
            base_url_host=urlsplit(self._base).netloc,
            model=self._config.model,
            server_version=self._version,
            model_fingerprint=self._digest,
            structured_output_mode=self._config.structured_output.mode,
            sampling={
                "temperature": s.temperature,
                "topP": s.top_p,
                "maxTokens": s.max_tokens,
                "seed": s.seed,
            },
        )

    async def complete(self, request: LlmRequest) -> LlmResult:
        s = self._config.sampling
        body: dict[str, Any] = {
            "model": self._config.model,
            "stream": False,
            "think": self._config.think,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},
            ],
            "options": {
                "temperature": s.temperature,
                "top_p": s.top_p,
                "num_predict": s.max_tokens,
                "num_ctx": self._config.context_length,
                "seed": s.seed,
            },
        }
        if request.json_schema is not None and self._config.structured_output.mode == "ollama_format":
            body["format"] = request.json_schema
        http = urllib.request.Request(  # noqa: S310 (scheme은 생성 시 http(s)로 검사)
            self._base + "/api/chat",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        timeout = self._config.timeouts.request_ms / 1000
        started = time.perf_counter()
        try:
            data = await asyncio.wait_for(asyncio.to_thread(self._call, http, timeout), timeout=timeout)
        except TimeoutError as exc:
            raise LlmTimeoutError("Ollama 응답 시간 초과") from exc
        message = data.get("message")
        content = cast(dict[str, Any], message).get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise LlmError("Ollama 응답에 message.content가 없다")
        if data.get("done_reason") == "length":
            raise LlmError(f"출력이 maxTokens({s.max_tokens})에서 잘렸다")
        prompt_tokens = data.get("prompt_eval_count")
        output_tokens = data.get("eval_count")
        # Ollama는 입력+출력이 num_ctx를 넘으면 오류 없이 입력을 잘라낸다. 잘렸을 수 있으면 실패로 본다.
        # prompt_eval_count는 캐시된 토큰을 빼고 셀 수 있어 과소 추정만 가능하다(하한 검사).
        if isinstance(prompt_tokens, int) and prompt_tokens + s.max_tokens > self._config.context_length:
            raise LlmError(
                f"입력 {prompt_tokens} + maxTokens {s.max_tokens} 토큰이 contextLength "
                f"{self._config.context_length}를 넘는다(입력이 잘렸을 수 있음)"
            )
        return LlmResult(
            text=content,
            model=str(data.get("model") or self._config.model),
            latency_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            output_tokens=output_tokens if isinstance(output_tokens, int) else None,
        )
