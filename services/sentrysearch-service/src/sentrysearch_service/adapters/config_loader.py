"""설정 파일 로더. 경로는 환경변수 EMBEDDING_CONFIG로만 받는다 (기본 경로 없음)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import yaml
from pydantic import TypeAdapter, ValidationError

from sentrysearch_service.domain.config import EmbeddingConfig


class ConfigError(ValueError):
    pass


_ADAPTER: TypeAdapter[EmbeddingConfig] = TypeAdapter(EmbeddingConfig)
_PATH_KEYS = (
    ("mock", "fixturesPath"),
    ("dbPath",),
    ("media", "manifest"),
    ("media", "sourceRoot"),
    ("media", "workRoot"),
)


def config_path_from_env(env: Mapping[str, str] | None = None) -> Path:
    source = os.environ if env is None else env
    raw = source.get("EMBEDDING_CONFIG", "").strip()
    if not raw:
        raise ConfigError("EMBEDDING_CONFIG가 설정되지 않았다 (config/embedding/*.yaml 경로).")
    return Path(raw).expanduser()


def load_embedding_config(path: Path) -> EmbeddingConfig:
    if not path.is_file():
        raise ConfigError(f"임베딩 설정 파일이 없다: {path}")
    data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"임베딩 설정은 YAML 매핑이어야 한다: {path}")
    _resolve_paths(cast(dict[str, Any], data), base=path.parent)
    try:
        return _ADAPTER.validate_python(data)
    except ValidationError as exc:
        raise ConfigError(f"임베딩 설정 검증 실패 ({path}):\n{exc}") from exc


def _resolve_paths(data: dict[str, Any], *, base: Path) -> None:
    """상대 경로는 설정 파일 위치 기준, ~는 홈 디렉터리로 해석한다."""
    for keys in _PATH_KEYS:
        node: dict[str, Any] | None = data
        for key in keys[:-1]:
            child: object = node.get(key) if node is not None else None
            node = cast(dict[str, Any], child) if isinstance(child, dict) else None
        raw: object = node.get(keys[-1]) if node is not None else None
        if node is not None and isinstance(raw, str):
            value = Path(raw).expanduser()
            node[keys[-1]] = str(value if value.is_absolute() else (base / value).resolve())
