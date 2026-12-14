from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from poc_common.egress import EgressPolicy, EgressPolicyError

from conftest import REPO, loader_for
from sentrysearch_service.adapters.config_loader import (
    ConfigError,
    config_path_from_env,
    load_embedding_config,
)
from sentrysearch_service.adapters.provider_factory import StartupError, build_provider
from sentrysearch_service.domain.config import SentrySearchEmbeddingConfig
from sentrysearch_service.main import create_app

CONFIG_DIR = REPO / "config" / "embedding"


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "embedding.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def real_config(backend: str, extra: str = "litellm: null") -> str:
    return f"""
provider: sentrysearch
backend: {backend}
model: qwen2b
dimensions: null
quantize: "false"
expectedDevice: any
cudaVisibleDevices: null
offline: true
dbPath: /tmp/idx
videoRoot: /tmp/videos
{extra}
queue: {{limit: 1, timeoutMs: 1000}}
"""


def test_config_path_has_no_default() -> None:
    with pytest.raises(ConfigError, match="EMBEDDING_CONFIG"):
        config_path_from_env({})


def test_missing_config_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="없다"):
        load_embedding_config(tmp_path / "none.yaml")


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    path = write(
        tmp_path, "provider: mock\nmock: {fixturesPath: x.yaml}\nqueue: {limit: 1, timeoutMs: 1}\nextra: 1\n"
    )
    with pytest.raises(ConfigError, match="extra"):
        load_embedding_config(path)


def test_missing_required_key_is_rejected(tmp_path: Path) -> None:
    path = write(tmp_path, real_config("local").replace("expectedDevice: any\n", ""))
    with pytest.raises(ConfigError, match="expectedDevice"):
        load_embedding_config(path)


@pytest.mark.parametrize("name", sorted(p.name for p in CONFIG_DIR.glob("*.yaml")))
def test_committed_config_files_are_valid(name: str) -> None:
    load_embedding_config(CONFIG_DIR / name)


@pytest.mark.parametrize("backend", ["gemini", "qwen-cloud"])
def test_sdk_hosted_backends_require_public_policy(tmp_path: Path, backend: str) -> None:
    config = load_embedding_config(write(tmp_path, real_config(backend)))
    with pytest.raises(StartupError, match="public"):
        build_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_litellm_external_host_is_rejected(tmp_path: Path) -> None:
    extra = 'litellm: {apiBase: "https://api.example.com", apiKeyEnv: null}'
    config = load_embedding_config(write(tmp_path, real_config("litellm", extra)))
    with pytest.raises(EgressPolicyError, match=r"api\.example\.com"):
        build_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_sentrysearch_provider_is_refused_until_adapter_exists(tmp_path: Path) -> None:
    config = load_embedding_config(write(tmp_path, real_config("local")))
    assert isinstance(config, SentrySearchEmbeddingConfig)
    with pytest.raises(StartupError, match="단계 3"):
        build_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_app_startup_fails_instead_of_falling_back(tmp_path: Path) -> None:
    app = create_app(loader_for(write(tmp_path, real_config("gemini"))))
    with pytest.raises(StartupError), TestClient(app):
        pass


def test_relative_fixture_path_is_resolved_from_config_file() -> None:
    config = load_embedding_config(CONFIG_DIR / "mock.yaml")
    assert config.provider == "mock"
    assert config.mock.fixtures_path.is_file()
