"""SentrySearch PoC 배포 묶음 실행기 (ADR-021).

  ./poc setup     설정 화면(브라우저)을 띄운다. 저장하면 설치 → 수집 → 인덱싱 → 기동까지 진행한다.
  ./poc start     poc.toml이 없거나 잘못되었으면 설정 화면부터, 아니면 바로 설치 확인 → 수집 → 인덱싱 → 기동.
  ./poc check     설정만 검사한다.
  ./poc index     수집·인덱싱만 한다 (--rebuild: 조건이 바뀐 인덱스를 지우고 다시 만든다).

표준 라이브러리만 쓴다(설치 전에도 실행되어야 한다). `poc` 셸 스크립트가 묶음 안에 설치한 uv의 Python 3.12로 실행한다.
설정 값은 모두 poc.toml에 있어야 한다. 코드에 기본값을 두지 않는다(ADR-006): 처음 값은 poc.example.toml에서 온다.
"""

from __future__ import annotations

import argparse
import contextlib
import ipaddress
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
# 설정·내려받은 도구를 두는 곳. 묶음을 풀어 실행하면 묶음 폴더, 저장소의 ./poc로 실행하면 저장소 루트다.
HOME = Path(os.environ["POC_HOME"]).resolve() if os.environ.get("POC_HOME") else ROOT
CONFIG_FILE = HOME / "poc.toml"
EXAMPLE_FILE = ROOT / "poc.example.toml"
SERVICES = ("sentrysearch-service", "a2ui-service")

# --- 묶음 정보 -----------------------------------------------------------------


@dataclass(frozen=True)
class Bundle:
    root: Path
    target: str  # linux-x86_64 | darwin-arm64
    version: str
    embedding_backend: str  # local | mlx
    python_extra: str  # cuda | mlx
    harness_profile: str  # gpu | local-ai

    @classmethod
    def load(cls, root: Path = ROOT) -> Bundle:
        data = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
        return cls(
            root=root,
            target=data["target"],
            version=data["version"],
            embedding_backend=data["embeddingBackend"],
            python_extra=data["pythonExtra"],
            harness_profile=data["harnessProfile"],
        )

    @property
    def tools(self) -> Path:
        return HOME / ".tools"

    def venv(self, service: str) -> Path:
        return self.tools / "venvs" / service

    def python(self, service: str) -> Path:
        return self.venv(service) / "bin" / "python"

    @property
    def harness_executable(self) -> Path:
        return self.root / "harness" / "Harness.Api"

    @property
    def media_config(self) -> Path:
        return self.root / "config" / "media.json"


# --- 설정 ---------------------------------------------------------------------

# 설정 화면과 poc.toml이 같은 스키마를 쓴다. (섹션, 키) → 타입
SCHEMA: dict[str, dict[str, type | tuple[type, ...]]] = {
    "server": {"host": str, "port": int, "search_service_port": int, "ui_service_port": int},
    "paths": {"video_root": str, "data_dir": str},
    "embedding": {
        "model_dir": str,
        "device": str,
        "cuda_visible_devices": str,
        "quantize": str,
        "dimensions": int,
        "chunk_duration_sec": int,
        "overlap_sec": int,
        "target_height": int,
        "target_fps": int,
        "skip_still": bool,
    },
    "llm": {
        "mode": str,
        "base_url": str,
        "model": str,
        "api_key_env": str,
        "structured_output": str,
        "disable_thinking": bool,
        "model_dir": str,
        "vllm_executable": str,
        "vllm_args": list,
        "startup_timeout_sec": int,
        "temperature": (int, float),
        "top_p": (int, float),
        "max_tokens": int,
        "seed": int,
        "request_timeout_sec": int,
    },
    "ui": {"compose_strategy": str},
}
CHOICES = {
    ("embedding", "device"): ("cuda", "cpu", "any"),
    ("embedding", "quantize"): ("auto", "true", "false"),
    ("llm", "mode"): ("external", "managed"),
    ("llm", "structured_output"): ("json_schema", "vllm_structured_outputs", "none"),
    ("ui", "compose_strategy"): ("adaptive", "dynamic", "baseline", "fallback_only"),
}

Config = dict[str, dict[str, Any]]


class ConfigError(Exception):
    pass


def parse_config(text: str) -> Config:
    """poc.toml을 읽고 스키마를 엄격히 검사한다(누락·알 수 없는 키·타입 오류는 모두 오류)."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"poc.toml 형식 오류: {exc}") from exc
    problems: list[str] = []
    for section in raw.keys() - SCHEMA.keys():
        problems.append(f"알 수 없는 섹션 [{section}]")
    for section, keys in SCHEMA.items():
        values = raw.get(section)
        if not isinstance(values, dict):
            problems.append(f"[{section}] 섹션이 없다")
            continue
        for key in values.keys() - keys.keys():
            problems.append(f"알 수 없는 키 {section}.{key}")
        for key, kind in keys.items():
            if key not in values:
                problems.append(f"{section}.{key} 값이 없다")
            elif (isinstance(values[key], bool) and kind is not bool) or not isinstance(values[key], kind):
                problems.append(f"{section}.{key} 타입 오류")
            elif (section, key) in CHOICES and values[key] not in CHOICES[(section, key)]:
                problems.append(f"{section}.{key}는 {' | '.join(CHOICES[(section, key)])} 중 하나여야 한다")
    if problems:
        raise ConfigError("; ".join(problems))
    if not all(isinstance(a, str) for a in raw["llm"]["vllm_args"]):
        raise ConfigError("llm.vllm_args는 문자열 목록이어야 한다")
    return raw


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise ConfigError(f"TOML로 쓸 수 없는 값: {value!r}")


def render_config(config: Config, template: str) -> str:
    """주석을 살리기 위해 템플릿의 각 `key = value` 줄에서 값만 바꾼다."""
    out: list[str] = []
    section = ""
    for line in template.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
        elif "=" in stripped and not stripped.startswith("#") and section in config:
            key = stripped.split("=", 1)[0].strip()
            if key in config[section]:
                # 템플릿 값 뒤 주석은 두 칸 공백 + # 으로 구분한다(템플릿 값에는 "  #"이 없다).
                comment = "  #" + line.split("  #", 1)[1] if "  #" in line else ""
                line = f"{key} = {_toml_value(config[section][key])}{comment}"
        out.append(line)
    text = "\n".join(out) + "\n"
    parse_config(text)  # 쓴 결과가 다시 읽히는지 확인한다.
    return text


# --- 검사 ---------------------------------------------------------------------


@dataclass
class Report:
    errors: dict[str, str] = field(default_factory=dict)  # "section.key" → 메시지
    info: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def video_extensions(bundle: Bundle) -> set[str]:
    media = json.loads(bundle.media_config.read_text(encoding="utf-8"))
    return {e.lower() for e in media["sourceExtensions"]}


def count_videos(root: Path, extensions: set[str], limit: int = 100_000) -> int:
    count = 0
    for _dir, _subdirs, files in os.walk(root):
        count += sum(1 for f in files if Path(f).suffix.lower() in extensions)
        if count >= limit:
            break
    return count


def read_model_info(model_dir: Path) -> dict[str, Any]:
    data = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
    return {"modelType": data.get("model_type"), "architectures": data.get("architectures")}


def list_llm_models(base_url: str, api_key_env: str, timeout: float = 5) -> list[str]:
    headers = {}
    if api_key_env:
        key = os.environ.get(api_key_env)
        if not key:
            raise ConfigError(f"환경변수 {api_key_env}에 API 키가 없다")
        headers["Authorization"] = f"Bearer {key}"
    if urlsplit(base_url).scheme not in ("http", "https"):
        raise ConfigError("base_url은 http(s) 주소여야 한다")
    request = urllib.request.Request(base_url.rstrip("/") + "/models", headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (http(s)만)
            data = json.loads(response.read())
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"LLM 서버에 연결할 수 없다 ({base_url}/models): {exc}") from exc
    return [str(m.get("id")) for m in data.get("data", []) if isinstance(m, dict)]


def port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except OSError:
            return False
    return True


def _is_ip_or_loopback(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def validate(config: Config, bundle: Bundle, *, check_ports: bool = True, own_port: int | None = None) -> Report:
    report = Report()
    err = report.errors
    paths, emb, llm, server = config["paths"], config["embedding"], config["llm"], config["server"]

    video_root = Path(paths["video_root"])
    data_dir = Path(paths["data_dir"])
    if not video_root.is_absolute() or not video_root.is_dir():
        err["paths.video_root"] = "존재하는 폴더의 절대 경로를 입력하세요."
    elif not os.access(video_root, os.R_OK | os.X_OK):
        err["paths.video_root"] = "폴더를 읽을 권한이 없습니다."
    else:
        n = count_videos(video_root, video_extensions(bundle))
        report.info["videoCount"] = n
        if n == 0:
            err["paths.video_root"] = "지원하는 영상 파일이 없습니다 (하위 폴더 포함)."
    if not data_dir.is_absolute():
        err["paths.data_dir"] = "절대 경로를 입력하세요."
    elif "paths.video_root" not in err and (
        data_dir.resolve().is_relative_to(video_root.resolve())
        or video_root.resolve().is_relative_to(data_dir.resolve())
    ):
        err["paths.data_dir"] = "데이터 폴더와 영상 폴더는 서로 포함하면 안 됩니다."
    else:
        existing = next((p for p in [data_dir, *data_dir.parents] if p.exists()), None)
        if existing is None or not os.access(existing, os.W_OK):
            err["paths.data_dir"] = f"쓸 수 없는 위치입니다 ({existing})."
        else:
            free_gb = shutil.disk_usage(existing).free / 1e9
            report.info["dataFreeGb"] = round(free_gb, 1)
            if free_gb < 10:
                report.warnings.append(
                    f"데이터 폴더 여유 공간이 {free_gb:.1f} GB입니다. 재생본·인덱스에 부족할 수 있습니다."
                )

    model_dir = Path(emb["model_dir"])
    if not model_dir.is_absolute() or not (model_dir / "config.json").is_file():
        err["embedding.model_dir"] = "config.json이 있는 모델 폴더의 절대 경로를 입력하세요."
    else:
        try:
            info = read_model_info(model_dir)
            report.info["embeddingModel"] = info
            if "qwen3_vl" not in str(info.get("modelType")):
                report.warnings.append(f"임베딩 모델 종류가 Qwen3-VL이 아닙니다 ({info.get('modelType')}).")
        except (OSError, json.JSONDecodeError) as exc:
            err["embedding.model_dir"] = f"config.json을 읽을 수 없습니다: {exc}"
    if bundle.embedding_backend == "mlx" and emb["device"] != "any":
        err["embedding.device"] = "macOS(MLX) 묶음에서는 any만 쓸 수 있습니다."
    if emb["overlap_sec"] >= emb["chunk_duration_sec"]:
        err["embedding.overlap_sec"] = "겹침은 구간 길이보다 짧아야 합니다."

    if not llm["model"]:
        err["llm.model"] = "모델 이름을 입력하세요."
    if llm["mode"] == "external":
        try:
            models = list_llm_models(llm["base_url"], llm["api_key_env"])
            report.info["llmModels"] = models
            if llm["model"] and llm["model"] not in models:
                err["llm.model"] = f"서버에 없는 모델입니다. 등록된 모델: {', '.join(models) or '없음'}"
        except ConfigError as exc:
            err["llm.base_url"] = str(exc)
    else:
        llm_dir = Path(llm["model_dir"])
        if not llm_dir.is_absolute() or not (llm_dir / "config.json").is_file():
            err["llm.model_dir"] = "config.json이 있는 LLM 모델 폴더의 절대 경로를 입력하세요."
        exe = Path(llm["vllm_executable"])
        if not exe.is_absolute() or not exe.is_file() or not os.access(exe, os.X_OK):
            err["llm.vllm_executable"] = "실행할 수 있는 vllm 파일의 절대 경로를 입력하세요."
        parts = urlsplit(llm["base_url"])
        if parts.hostname not in ("127.0.0.1", "localhost") or parts.port is None or parts.path.rstrip("/") != "/v1":
            err["llm.base_url"] = "직접 실행(managed)은 http://127.0.0.1:<포트>/v1 형식이어야 합니다."
        elif check_ports and not port_free("127.0.0.1", parts.port):
            err["llm.base_url"] = f"포트 {parts.port}가 이미 사용 중입니다."

    if check_ports:
        for key in ("port", "search_service_port", "ui_service_port"):
            host = server["host"] if key == "port" else "127.0.0.1"
            if server[key] == own_port:
                continue
            if not port_free(host, server[key]):
                err[f"server.{key}"] = f"포트 {server[key]}가 이미 사용 중입니다."
    ports = [server["port"], server["search_service_port"], server["ui_service_port"]]
    if len(set(ports)) != len(ports):
        err["server.port"] = "포트가 서로 달라야 합니다."
    if not bundle.python("sentrysearch-service").exists() and shutil.which("git") is None:
        report.warnings.append("git이 없습니다. 첫 설치 때 SentrySearch를 GitHub에서 받으려면 git이 필요합니다.")
    return report


# --- 생성 설정 ----------------------------------------------------------------


@dataclass(frozen=True)
class Layout:
    data_dir: Path

    @property
    def generated(self) -> Path:
        return self.data_dir / "generated"

    @property
    def logs(self) -> Path:
        return self.data_dir / "logs"

    @property
    def work(self) -> Path:
        return self.data_dir / "media-work"

    @property
    def manifest(self) -> Path:
        return self.work / "media-manifest.json"

    @property
    def index(self) -> Path:
        return self.data_dir / "index"

    @property
    def titles(self) -> Path:
        return self.generated / "titles.json"


def embedding_config(config: Config, bundle: Bundle, layout: Layout) -> dict[str, Any]:
    emb = config["embedding"]
    return {
        "provider": "sentrysearch",
        "backend": bundle.embedding_backend,
        "model": emb["model_dir"],
        "dimensions": emb["dimensions"],
        "quantize": emb["quantize"],
        "expectedDevice": emb["device"],
        "cudaVisibleDevices": emb["cuda_visible_devices"] or None,
        "offline": True,
        "dbPath": str(layout.index),
        "media": {
            "manifest": str(layout.manifest),
            "sourceRoot": config["paths"]["video_root"],
            "workRoot": str(layout.work),
        },
        "chunking": {
            "chunkDurationSec": emb["chunk_duration_sec"],
            "overlapSec": emb["overlap_sec"],
            "preprocess": True,
            "targetHeight": emb["target_height"],
            "targetFps": emb["target_fps"],
            "skipStill": emb["skip_still"],
        },
        "litellm": None,
        "queue": {"limit": 8, "timeoutMs": 30000},
    }


def llm_config(config: Config) -> dict[str, Any]:
    llm = config["llm"]
    managed = llm["mode"] == "managed"
    return {
        "provider": "openai_compatible",
        "serverMode": llm["mode"],
        "baseUrl": llm["base_url"],
        "model": llm["model"],
        "apiKeyEnv": llm["api_key_env"] or None,
        "structuredOutput": {"mode": llm["structured_output"]},
        "chatTemplateKwargs": {"enable_thinking": False} if llm["disable_thinking"] else None,
        "startupTimeoutSec": llm["startup_timeout_sec"] if managed else None,
        "sampling": {
            "temperature": llm["temperature"],
            "topP": llm["top_p"],
            "maxTokens": llm["max_tokens"],
            "seed": llm["seed"],
        },
        "timeouts": {"connectMs": 3000, "requestMs": llm["request_timeout_sec"] * 1000},
        "managed": {
            "engine": "vllm",
            "modelPath": llm["model_dir"],
            "args": list(llm["vllm_args"]),
            "env": {"VLLM_NO_USAGE_STATS": "1", "HF_HUB_OFFLINE": "1", "DO_NOT_TRACK": "1"},
        }
        if managed
        else None,
    }


def egress_env(config: Config) -> dict[str, str]:
    """외부 AI 접속 금지(local-only). 사내 LLM 호스트 이름은 허용 목록에 명시한다."""
    host = urlsplit(config["llm"]["base_url"]).hostname or ""
    allowed = "" if _is_ip_or_loopback(host) else host
    return {"AI_EGRESS_POLICY": "local-only", "AI_ALLOWED_HOSTS": allowed}


def write_generated(config: Config, bundle: Bundle) -> tuple[Layout, dict[str, str]]:
    """서비스 설정 파일(JSON은 YAML이기도 하다)을 데이터 폴더에 만들고, 서비스 공통 환경변수를 돌려준다."""
    layout = Layout(Path(config["paths"]["data_dir"]))
    for d in (layout.generated, layout.logs, layout.work):
        d.mkdir(parents=True, exist_ok=True)
    emb_file = layout.generated / "embedding.yaml"
    llm_file = layout.generated / "llm.yaml"
    emb_file.write_text(json.dumps(embedding_config(config, bundle, layout), indent=2, ensure_ascii=False))
    llm_file.write_text(json.dumps(llm_config(config), indent=2, ensure_ascii=False))
    env = {
        **egress_env(config),
        "EMBEDDING_CONFIG": str(emb_file),
        "LLM_CONFIG": str(llm_file),
        "A2UI_CATALOGS": str(bundle.root / "catalogs" / "video" / "v1" / "catalog.json"),
    }
    return layout, env


def write_titles(layout: Layout) -> None:
    """사내 영상에는 제목 메타데이터가 없으므로 파일 이름을 표시 제목으로 쓴다."""
    manifest = json.loads(layout.manifest.read_text(encoding="utf-8"))
    titles = {item["sourceRef"]: Path(item["sourceRef"]).stem for item in manifest["items"]}
    layout.titles.write_text(json.dumps(titles, ensure_ascii=False, indent=2), encoding="utf-8")


# --- 실행 ---------------------------------------------------------------------


class StepError(Exception):
    def __init__(self, step: str, message: str, log: Path | None = None) -> None:
        super().__init__(message)
        self.step = step
        self.log = log


@dataclass
class Progress:
    """설정 화면과 터미널이 같이 보는 진행 상태."""

    steps: list[dict[str, str]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    phase: str = "idle"  # idle | running | handoff | failed
    lock: threading.Lock = field(default_factory=threading.Lock)

    def begin(self, names: list[str]) -> None:
        with self.lock:
            self.steps = [{"name": n, "status": "pending"} for n in names]
            self.lines, self.warnings, self.error, self.phase = [], [], None, "running"

    def set(self, name: str, status: str) -> None:
        with self.lock:
            for s in self.steps:
                if s["name"] == name:
                    s["status"] = status
        print(f"[poc] {name}: {status}", flush=True)

    def warn(self, text: str) -> None:
        with self.lock:
            self.warnings.append(text)
        print(f"[poc] 경고: {text}", flush=True)

    def line(self, text: str) -> None:
        with self.lock:
            self.lines = [*self.lines[-199:], text]

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {"phase": self.phase, "steps": list(self.steps), "lines": list(self.lines),
                    "warnings": list(self.warnings), "error": self.error}  # fmt: skip


def run_logged(step: str, command: list[str], *, env: dict[str, str], log: Path, progress: Progress,
               cwd: Path | None = None) -> list[str]:
    """명령을 실행하고 출력을 로그 파일과 진행 화면에 남긴다. 출력 줄을 돌려준다. 실패하면 StepError."""
    lines: list[str] = []
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        out.write(f"\n$ {' '.join(command)}\n")
        process = subprocess.Popen(  # noqa: S603 (묶음 안의 고정 명령만 실행)
            command, env=env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
        )
        assert process.stdout is not None
        for text in process.stdout:
            out.write(text)
            lines.append(text.rstrip())
            progress.line(text.rstrip())
        code = process.wait()
    if code != 0:
        raise StepError(step, f"{step} 실패 (exit {code}). 로그: {log}", log)
    return lines


def base_env(bundle: Bundle) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VIRTUAL_ENV", "PYTHON", "UV_PROJECT"))}
    env["UV_CACHE_DIR"] = str(bundle.tools / "uv-cache")
    env["UV_PYTHON_INSTALL_DIR"] = str(bundle.tools / "python")
    env["UV_NO_CONFIG"] = "1"
    env["PYTHONUNBUFFERED"] = "1"  # 수집·인덱싱 진행 줄을 바로 화면·로그에 보낸다
    return env


def install(bundle: Bundle, layout: Layout, progress: Progress) -> None:
    """서비스별 가상환경을 묶음 폴더 안에 만든다. 잠금 파일(uv.lock) 그대로만 설치한다(--frozen)."""
    uv = os.environ.get("POC_UV")
    if not uv:
        raise StepError("설치", "POC_UV가 없습니다. ./poc 스크립트로 실행하세요.")
    for service in SERVICES:
        env = {**base_env(bundle), "UV_PROJECT_ENVIRONMENT": str(bundle.venv(service))}
        command = [uv, "sync", "--frozen", "--no-dev", "--managed-python", "--python", "3.12",
                   "--project", str(bundle.root / "services" / service)]  # fmt: skip
        if service == "sentrysearch-service":
            command += ["--extra", bundle.python_extra]
        run_logged("설치", command, env=env, log=layout.logs / "install.log", progress=progress)


def ffmpeg_path(bundle: Bundle) -> str:
    out = subprocess.run(  # noqa: S603
        [str(bundle.python("sentrysearch-service")), "-I", "-c",
         "from imageio_ffmpeg import get_ffmpeg_exe; print(get_ffmpeg_exe())"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return out.stdout.strip()


def ingest_and_index(config: Config, bundle: Bundle, layout: Layout, env: dict[str, str], progress: Progress,
                     *, rebuild: bool) -> None:
    py = str(bundle.python("sentrysearch-service"))
    progress.set("수집", "running")
    ingest = [py, "-m", "sentrysearch_service.ingest_media", "--config", str(bundle.media_config),
              "--source-root", config["paths"]["video_root"], "--work-root", str(layout.work),
              "--manifest", str(layout.manifest), "--allow-partial"]  # fmt: skip
    output = run_logged("수집", ingest, env={**base_env(bundle), **env}, log=layout.logs / "ingest.log",
                        progress=progress)  # fmt: skip
    # 읽을 수 없는 파일은 수집이 FAIL로 남기고 제외한다. 읽을 수 있는 영상이 하나도 없으면 수집이 실패한다.
    for skipped in skipped_files(output):
        progress.warn(f"읽을 수 없어 제외한 파일: {skipped}")
    write_titles(layout)
    progress.set("수집", "done")
    progress.set("인덱싱", "running")
    command = [py, "-m", "sentrysearch_service.index_media", *(["--rebuild"] if rebuild else [])]
    run_logged("인덱싱", command, env={**base_env(bundle), **env}, log=layout.logs / "index.log", progress=progress)
    progress.set("인덱싱", "done")


def skipped_files(output: list[str]) -> list[str]:
    """수집 출력의 'FAIL <파일>: <이유>' 줄."""
    return [line.removeprefix("FAIL ") for line in output if line.startswith("FAIL ")]


class Stack:
    """이 실행기가 띄운 프로세스만 관리한다."""

    def __init__(self) -> None:
        self.processes: list[tuple[str, subprocess.Popen[bytes]]] = []

    def spawn(self, name: str, command: list[str], env: dict[str, str], log: Path, cwd: Path | None = None) -> None:
        handle = log.open("ab")
        process = subprocess.Popen(  # noqa: S603 (묶음 안의 고정 명령만 실행)
            command, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.processes.append((name, process))

    def wait_http(self, name: str, url: str, timeout: float, log: Path) -> None:
        process = dict(self.processes)[name]
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:])
                raise StepError(name, f"{name} 기동 실패 (exit {process.returncode}). 로그 {log}:\n{tail}", log)
            with contextlib.suppress(OSError), urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310
                if response.status == 200:
                    return
            time.sleep(0.5)
        raise StepError(name, f"{name} 준비 시간 초과 ({url}). 로그: {log}", log)

    def stop(self) -> None:
        for _name, p in reversed(self.processes):
            if p.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGTERM)
        for _name, p in reversed(self.processes):
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGKILL)
        self.processes = []

    def alive(self) -> bool:
        return all(p.poll() is None for _n, p in self.processes)


def start_services(config: Config, bundle: Bundle, layout: Layout, env: dict[str, str], stack: Stack,
                   progress: Progress) -> None:
    server = config["server"]
    # 모델 로딩(임베딩 워밍업, managed vLLM)이 오래 걸릴 수 있다.
    llm_wait = config["llm"]["startup_timeout_sec"] + 120 if config["llm"]["mode"] == "managed" else 300
    for service, port, wait in (("sentrysearch-service", server["search_service_port"], 900),
                                ("a2ui-service", server["ui_service_port"], llm_wait)):  # fmt: skip
        progress.set(service, "running")
        package = service.replace("-", "_")
        log = layout.logs / f"{service}.log"
        service_env = {**base_env(bundle), **env}
        if service == "a2ui-service" and config["llm"]["mode"] == "managed":
            exe_dir = str(Path(config["llm"]["vllm_executable"]).parent)
            service_env["PATH"] = f"{exe_dir}{os.pathsep}{service_env.get('PATH', '')}"
        command = [str(bundle.python(service)), "-m", "uvicorn", "--factory", f"{package}.main:create_app",
                   "--host", "127.0.0.1", "--port", str(port), "--workers", "1"]  # fmt: skip
        stack.spawn(service, command, service_env, log)
        stack.wait_http(service, f"http://127.0.0.1:{port}/health/ready", wait, log)
        progress.set(service, "done")


def start_harness(config: Config, bundle: Bundle, layout: Layout, env: dict[str, str], stack: Stack) -> str:
    server, llm = config["server"], config["llm"]
    harness_env = {
        **base_env(bundle),
        "ASPNETCORE_URLS": f"http://{server['host']}:{server['port']}",
        "ASPNETCORE_ENVIRONMENT": "Production",
        "Harness__Profile": bundle.harness_profile,
        "Harness__EgressPolicy": env["AI_EGRESS_POLICY"],
        "Harness__EnableDebugEndpoints": "false",
        "VideoWorkflow__ComposeStrategy": config["ui"]["compose_strategy"],
        "Services__SentrySearchService": f"http://127.0.0.1:{server['search_service_port']}/",
        "Services__A2uiService": f"http://127.0.0.1:{server['ui_service_port']}/",
        # 결과 화면 생성은 LLM 요청을 최대 2회(MaxComposeAttempts) 한다. Harness가 먼저 끊지 않게 여유를 둔다.
        "Services__A2uiTimeout": time.strftime("%H:%M:%S", time.gmtime(llm["request_timeout_sec"] * 2 + 60)),
        "Storage__DatabasePath": str(layout.data_dir / "harness.db"),
        "Media__VideoRoot": config["paths"]["video_root"],
        "Media__WorkRoot": str(layout.work),
        "Media__ManifestPath": str(layout.manifest),
        "Media__TitlesFile": str(layout.titles),
        "Media__FfmpegPath": ffmpeg_path(bundle),
        "Frontend__StaticRoot": str(bundle.root / "web"),
    }
    log = layout.logs / "harness.log"
    stack.spawn("harness", [str(bundle.harness_executable)], harness_env, log, cwd=bundle.harness_executable.parent)
    local_host = "127.0.0.1" if server["host"] in ("0.0.0.0", "::") else server["host"]  # noqa: S104
    stack.wait_http("harness", f"http://{local_host}:{server['port']}/health/ready", 180, log)
    return f"http://{local_host}:{server['port']}/"


STEPS = ["설치", "수집", "인덱싱", "sentrysearch-service", "a2ui-service", "화면 서버"]


def prepare(config: Config, bundle: Bundle, stack: Stack, progress: Progress, *, rebuild: bool,
            skip_index: bool) -> tuple[Layout, dict[str, str]]:
    """설치 → 수집 → 인덱싱 → 내부 서비스 기동. 화면 서버(Harness)는 호출한 쪽이 띄운다."""
    progress.begin(STEPS)
    layout, env = write_generated(config, bundle)
    progress.set("설치", "running")
    install(bundle, layout, progress)
    progress.set("설치", "done")
    if skip_index and layout.manifest.is_file():
        write_titles(layout)
        progress.set("수집", "skipped")
        progress.set("인덱싱", "skipped")
    else:
        ingest_and_index(config, bundle, layout, env, progress, rebuild=rebuild)
    start_services(config, bundle, layout, env, stack, progress)
    return layout, env


# --- 설정 화면 ----------------------------------------------------------------


class SetupServer:
    """설정 화면. 서비스가 뜨기 전에만 존재하는 관리자 화면이다: 앱이 기동하면 같은 포트를 Harness에 넘긴다.

    입력한 경로를 서버가 검사하므로, 접속 주소에 붙은 일회용 토큰이 있어야 API를 쓸 수 있다.
    """

    def __init__(self, bundle: Bundle, host: str, port: int, rebuild: bool, skip_index: bool) -> None:
        self.bundle = bundle
        self.token = secrets.token_urlsafe(16)
        self.progress = Progress()
        self.stack = Stack()
        self.ready = threading.Event()  # 내부 서비스까지 준비됨 → Harness로 넘긴다
        self.config: Config | None = None
        self.layout_env: tuple[Layout, dict[str, str]] | None = None
        self.rebuild = rebuild
        self.skip_index = skip_index
        self.port = port
        try:
            self.httpd = ThreadingHTTPServer((host, port), self._handler())
        except OSError as exc:
            raise ConfigError(
                f"{host}:{port}를 열 수 없습니다 ({exc.strerror}). "
                "이전에 띄운 ./poc가 남아 있으면 그 터미널에서 Ctrl-C로 종료하고, "
                f"다른 프로그램이 쓰는 포트면 --port로 바꾸세요. 확인: ss -ltnp | grep ':{port} '"
            ) from exc
        self.worker: threading.Thread | None = None

    def current_values(self) -> Config:
        text = CONFIG_FILE.read_text(encoding="utf-8") if CONFIG_FILE.exists() else EXAMPLE_FILE.read_text("utf-8")
        try:
            return parse_config(text)
        except ConfigError:
            return parse_config(EXAMPLE_FILE.read_text(encoding="utf-8"))

    def _run(self, config: Config) -> None:
        try:
            self.layout_env = prepare(config, self.bundle, self.stack, self.progress, rebuild=self.rebuild,
                                      skip_index=self.skip_index)  # fmt: skip
            self.config = config
            with self.progress.lock:
                self.progress.phase = "handoff"
            self.ready.set()
        except (StepError, ConfigError, OSError, subprocess.CalledProcessError) as exc:
            self.stack.stop()
            with self.progress.lock:
                self.progress.phase, self.progress.error = "failed", str(exc)
            print(f"[poc] 실패: {exc}", file=sys.stderr, flush=True)

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        server = self
        page = (Path(__file__).parent / "setup.html").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return None

            def _json(self, status: int, body: Any) -> None:
                raw = json.dumps(body, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)

            def _authorized(self) -> bool:
                if secrets.compare_digest(self.headers.get("X-Setup-Token", ""), server.token):
                    return True
                self._json(403, {"error": "접속 주소의 토큰이 맞지 않습니다. 터미널에 표시된 주소로 여세요."})
                return False

            def _body(self) -> Any:
                length = int(self.headers.get("Content-Length", "0"))
                return json.loads(self.rfile.read(min(length, 1_000_000)) or b"{}")

            def do_GET(self) -> None:
                path = urlsplit(self.path).path
                if path in ("/", "/index.html"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(page)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(page)
                elif path == "/__setup/state" and self._authorized():
                    self._json(200, {
                        "values": server.current_values(), "choices": {f"{s}.{k}": v for (s, k), v in CHOICES.items()},
                        "bundle": {"target": server.bundle.target, "version": server.bundle.version,
                                   "embeddingBackend": server.bundle.embedding_backend},
                        "configFile": str(CONFIG_FILE),
                    })  # fmt: skip
                elif path == "/__setup/progress" and self._authorized():
                    self._json(200, server.progress.snapshot())
                elif path.startswith("/__setup/"):
                    pass  # _authorized가 응답했다
                else:
                    self._json(404, {"error": "설정 중입니다."})

            def do_POST(self) -> None:
                path = urlsplit(self.path).path
                if not path.startswith("/__setup/") or not self._authorized():
                    if not path.startswith("/__setup/"):
                        self._json(404, {})
                    return
                try:
                    body = self._body()
                    if path == "/__setup/llm-models":
                        models = list_llm_models(str(body.get("base_url", "")), str(body.get("api_key_env", "")))
                        self._json(200, {"models": models})
                        return
                    text = render_config(body["values"], EXAMPLE_FILE.read_text(encoding="utf-8"))
                    config = parse_config(text)
                except ConfigError as exc:
                    self._json(400, {"error": str(exc)})
                    return
                except (KeyError, TypeError, ValueError) as exc:
                    self._json(400, {"error": f"요청 형식 오류: {exc}"})
                    return
                report = validate(config, server.bundle, own_port=server.port)
                result = {"ok": report.ok, "errors": report.errors, "info": report.info, "warnings": report.warnings}
                if path == "/__setup/validate" or not report.ok:
                    self._json(200, result)
                    return
                if path == "/__setup/save":
                    if server.worker is not None and server.worker.is_alive():
                        self._json(409, {"error": "이미 진행 중입니다."})
                        return
                    server.rebuild = bool(body.get("rebuild", server.rebuild))
                    CONFIG_FILE.write_text(text, encoding="utf-8")
                    server.worker = threading.Thread(target=server._run, args=(config,), daemon=True)
                    server.worker.start()
                    self._json(200, {**result, "saved": str(CONFIG_FILE)})
                    return
                self._json(404, {})

        return Handler

    def serve_until_ready(self) -> tuple[Config, Layout, dict[str, str]]:
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        try:
            self.ready.wait()
            time.sleep(1.5)  # 화면이 handoff 상태를 받아 갈 시간
        finally:
            self.httpd.shutdown()
            self.httpd.server_close()
        assert self.config is not None
        assert self.layout_env is not None
        return self.config, *self.layout_env


# --- 명령 ---------------------------------------------------------------------


def load_config_file() -> Config:
    if not CONFIG_FILE.exists():
        raise ConfigError(f"{CONFIG_FILE}이 없습니다. ./poc setup으로 만드세요.")
    return parse_config(CONFIG_FILE.read_text(encoding="utf-8"))


def print_report(report: Report) -> None:
    for key, message in report.errors.items():
        print(f"  오류  {key}: {message}")
    for message in report.warnings:
        print(f"  주의  {message}")
    for key, value in report.info.items():
        print(f"  정보  {key}: {value}")


@contextlib.contextmanager
def signals_stop(stack: Stack) -> Iterator[None]:
    def handler(signum: int, _frame: object) -> None:
        raise KeyboardInterrupt

    # SIGHUP: 터미널을 닫았을 때. 처리하지 않으면 실행기만 죽고 하위 서비스(별도 세션)가 포트를 잡은 채 남는다.
    signals = (signal.SIGTERM, signal.SIGHUP)
    previous = {s: signal.signal(s, handler) for s in signals}
    try:
        yield
    except KeyboardInterrupt:
        print("\n[poc] 종료합니다.", flush=True)
    finally:
        stack.stop()
        for s, h in previous.items():
            signal.signal(s, h)


def serve_forever(stack: Stack, url: str, host: str) -> None:
    print(f"\n[poc] 준비됨: {url}", flush=True)
    if host in ("0.0.0.0", "::"):  # noqa: S104
        print("[poc] 다른 PC에서는 http://<이 서버 주소>:<포트>/ 로 접속합니다.", flush=True)
    print("[poc] 종료: Ctrl-C", flush=True)
    while stack.alive():
        time.sleep(1)
    dead = [n for n, p in stack.processes if p.poll() is not None]
    raise StepError("실행", f"프로세스가 종료되었습니다: {', '.join(dead)} (데이터 폴더 logs/ 확인)")


def cmd_setup(bundle: Bundle, args: argparse.Namespace) -> int:
    values = None
    with contextlib.suppress(ConfigError):
        values = load_config_file()
    host = args.host or (values["server"]["host"] if values else "127.0.0.1")
    port = args.port or (values["server"]["port"] if values else 8080)
    setup = SetupServer(bundle, host, port, args.rebuild, args.skip_index)
    local_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host  # noqa: S104
    print(f"[poc] 설정 화면: http://{local_host}:{port}/?token={setup.token}", flush=True)
    print("[poc] 종료: Ctrl-C (이 실행기가 띄운 프로세스를 모두 정리한다)", flush=True)
    if host in ("0.0.0.0", "::"):  # noqa: S104
        print("[poc] 다른 PC에서는 위 주소의 호스트를 이 서버 주소로 바꿔 여세요.", flush=True)
    with signals_stop(setup.stack):
        config, layout, env = setup.serve_until_ready()
        if (config["server"]["host"], config["server"]["port"]) != (host, port):
            print(f"[poc] 화면 주소가 {config['server']['host']}:{config['server']['port']}로 바뀝니다.", flush=True)
        url = start_harness(config, bundle, layout, env, setup.stack)
        serve_forever(setup.stack, url, config["server"]["host"])
    return 0


def cmd_start(bundle: Bundle, args: argparse.Namespace) -> int:
    try:
        config = load_config_file()
        report = validate(config, bundle)
    except ConfigError as exc:
        print(f"[poc] {exc}\n[poc] 설정 화면을 띄웁니다.", flush=True)
        return cmd_setup(bundle, args)
    if not report.ok:
        print("[poc] 설정에 문제가 있어 설정 화면을 띄웁니다:", flush=True)
        print_report(report)
        return cmd_setup(bundle, args)
    print_report(report)
    stack, progress = Stack(), Progress()
    with signals_stop(stack):
        layout, env = prepare(config, bundle, stack, progress, rebuild=args.rebuild, skip_index=args.skip_index)
        url = start_harness(config, bundle, layout, env, stack)
        serve_forever(stack, url, config["server"]["host"])
    return 0


def cmd_check(bundle: Bundle, _args: argparse.Namespace) -> int:
    config = load_config_file()
    report = validate(config, bundle)
    print_report(report)
    print("[poc] 설정 정상" if report.ok else "[poc] 설정 오류")
    return 0 if report.ok else 1


# 이 묶음이 띄우는 프로세스의 명령줄 표지. 묶음 경로와 함께 나타나야 정리 대상이다.
_OWN_MARKERS = ("poc_launcher.py", "Harness.Api", "sentrysearch_service", "a2ui_service", "uvicorn")


def own_processes(ps_lines: list[str], root: str, vllm_model_dir: str | None, self_pid: int) -> list[tuple[int, str]]:
    """`ps -eo pid=,ppid=,args=` 출력에서 이 묶음이 띄운 프로세스만 고른다.

    다른 프로그램과, 이 stop 명령 자신·그 부모(./poc → uv → python)는 건드리지 않는다.
    """
    rows: dict[int, tuple[int, str]] = {}
    for line in ps_lines:
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows[int(parts[0])] = (int(parts[1]), parts[2])
    lineage: set[int] = set()
    pid = self_pid
    while pid not in lineage and pid > 1:
        lineage.add(pid)
        pid = rows.get(pid, (0, ""))[0]
    found: list[tuple[int, str]] = []
    for pid, (_, args) in rows.items():
        if pid in lineage:
            continue
        ours = root in args and any(m in args for m in _OWN_MARKERS)
        managed_llm = vllm_model_dir is not None and "vllm" in args and vllm_model_dir in args
        if ours or managed_llm:
            found.append((pid, args.strip()))
    return found


def port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def cmd_stop(bundle: Bundle, _args: argparse.Namespace) -> int:
    config = load_config_file() if CONFIG_FILE.exists() else None
    llm = config["llm"] if config else {}
    model_dir = llm.get("model_dir") if llm.get("mode") == "managed" else None
    ps = subprocess.run(["ps", "-eo", "pid=,ppid=,args="], capture_output=True, text=True, check=True)  # noqa: S607
    targets = own_processes(ps.stdout.splitlines(), str(bundle.root), model_dir or None, os.getpid())
    for pid, args in targets:
        print(f"[poc] 종료: {pid} {args[:120]}")
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 15
    alive = [pid for pid, _ in targets]
    while alive and time.monotonic() < deadline:
        time.sleep(0.5)
        alive = [pid for pid in alive if _alive(pid)]
    for pid in alive:
        print(f"[poc] 강제 종료: {pid}")
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    if not targets:
        print("[poc] 실행 중인 이 앱의 프로세스가 없다.")
    if config:
        server = config["server"]
        ports = [server["port"], server["search_service_port"], server["ui_service_port"]]
        busy = [p for p in ports if port_in_use(p)]
        if busy:
            print(f"[poc] 아직 사용 중인 포트: {busy}. 이 앱이 아닌 다른 프로그램이다. 확인: ss -ltnp")
            return 1
        print(f"[poc] 포트 {ports} 비어 있음")
    return 0


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def cmd_index(bundle: Bundle, args: argparse.Namespace) -> int:
    config = load_config_file()
    report = validate(config, bundle, check_ports=False)
    print_report(report)
    if not report.ok:
        return 1
    progress = Progress()
    progress.begin(["설치", "수집", "인덱싱"])
    layout, env = write_generated(config, bundle)
    install(bundle, layout, progress)
    ingest_and_index(config, bundle, layout, env, progress, rebuild=args.rebuild)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poc", description="SentrySearch PoC 실행기")
    sub = parser.add_subparsers(dest="command", required=True)
    commands: dict[str, Callable[[Bundle, argparse.Namespace], int]] = {
        "setup": cmd_setup, "start": cmd_start, "check": cmd_check, "index": cmd_index, "stop": cmd_stop,
    }  # fmt: skip
    for name in commands:
        p = sub.add_parser(name)
        if name in ("setup", "start"):
            p.add_argument("--host", help="설정 화면 주소 (기본: poc.toml 값)")
            p.add_argument("--port", type=int, help="설정 화면 포트 (기본: poc.toml 값)")
            p.add_argument("--skip-index", action="store_true", help="이미 수집·인덱싱했다면 건너뛴다")
        if name in ("setup", "start", "index"):
            p.add_argument("--rebuild", action="store_true", help="조건이 바뀐 인덱스를 지우고 다시 만든다")
    args = parser.parse_args(argv)
    bundle = Bundle.load()
    try:
        return commands[args.command](bundle, args)
    except (ConfigError, StepError) as exc:
        print(f"[poc] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
