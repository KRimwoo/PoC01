"""설정 로더. 경로는 환경변수로만 받는다 (기본 경로 없음)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import TypeAdapter, ValidationError

from a2ui_service.domain.config import LlmConfig


class ConfigError(ValueError):
    pass


_ADAPTER: TypeAdapter[LlmConfig] = TypeAdapter(LlmConfig)


def _env(env: Mapping[str, str] | None, key: str, hint: str) -> str:
    source = os.environ if env is None else env
    raw = source.get(key, "").strip()
    if not raw:
        raise ConfigError(f"{key}가 설정되지 않았다 ({hint}).")
    return raw


def llm_config_path_from_env(env: Mapping[str, str] | None = None) -> Path:
    return Path(_env(env, "LLM_CONFIG", "config/llm/*.yaml 경로")).expanduser()


def catalog_files_from_env(env: Mapping[str, str] | None = None) -> list[Path]:
    raw = _env(env, "A2UI_CATALOGS", "쉼표로 구분한 custom catalog.json 경로")
    paths = [Path(p.strip()).expanduser() for p in raw.split(",") if p.strip()]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise ConfigError(f"catalog 파일이 없다: {missing}")
    return paths


def load_llm_config(path: Path) -> LlmConfig:
    if not path.is_file():
        raise ConfigError(f"LLM 설정 파일이 없다: {path}")
    data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"LLM 설정은 YAML 매핑이어야 한다: {path}")
    try:
        return _ADAPTER.validate_python(data)
    except ValidationError as exc:
        raise ConfigError(f"LLM 설정 검증 실패 ({path}):\n{exc}") from exc
