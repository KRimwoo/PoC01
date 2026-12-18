import importlib.util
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


def real_config(
    backend: str, extra: str = "litellm: null", model: str = "qwen2b", db: str = "/tmp/idx"
) -> str:
    return f"""
provider: sentrysearch
backend: {backend}
model: {model}
dimensions: 768
quantize: "false"
expectedDevice: any
cudaVisibleDevices: null
offline: true
dbPath: {db}
media: {{manifest: /tmp/m/media-manifest.json, sourceRoot: /tmp/videos, workRoot: /tmp/m}}
chunking: {{chunkDurationSec: 30, overlapSec: 5, preprocess: true,
  targetHeight: 480, targetFps: 5, skipStill: true}}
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


def test_unverified_backend_is_refused(tmp_path: Path) -> None:
    from sentrysearch_service.adapters.sentrysearch_adapter import EngineSetupError, prepare_environment

    config = load_embedding_config(write(tmp_path, real_config("qwen-cloud")))
    assert isinstance(config, SentrySearchEmbeddingConfig)
    with pytest.raises(EngineSetupError, match="검증하지 않았다"):
        prepare_environment(config)


@pytest.mark.parametrize(
    ("expected", "actual", "ok"),
    [("cuda", "cuda", True), ("any", "cpu", True), ("cuda", "cpu", False), ("cpu", "cuda", False)],
)
def test_local_backend_device_is_a_check_not_a_preference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, expected: str, actual: str, ok: bool
) -> None:
    from sentrysearch_service.adapters import sentrysearch_adapter as adapter

    raw = real_config("local").replace("expectedDevice: any", f"expectedDevice: {expected}")
    config = load_embedding_config(write(tmp_path, raw))
    assert isinstance(config, SentrySearchEmbeddingConfig)

    def fake_device(backend: str) -> str:
        return actual

    monkeypatch.setattr(adapter, "actual_device", fake_device)
    if ok:
        assert adapter.check_device(config) == actual
    else:
        with pytest.raises(adapter.EngineSetupError, match="expectedDevice"):
            adapter.check_device(config)


requires_sentrysearch = pytest.mark.skipif(
    importlib.util.find_spec("sentrysearch") is None, reason="sentrysearch(mlx extra) 미설치"
)


@requires_sentrysearch
def test_model_must_be_a_local_directory(tmp_path: Path) -> None:
    config = load_embedding_config(write(tmp_path, real_config("mlx", model="qwen2b")))
    with pytest.raises(StartupError, match="로컬 모델 디렉터리"):
        build_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


@requires_sentrysearch
def test_missing_index_is_refused(tmp_path: Path) -> None:
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("{}")
    text = real_config("mlx", model=str(model), db=str(tmp_path / "idx"))
    config = load_embedding_config(write(tmp_path, text))
    with pytest.raises(StartupError, match="인덱스가 없다"):
        build_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_app_startup_fails_instead_of_falling_back(tmp_path: Path) -> None:
    app = create_app(loader_for(write(tmp_path, real_config("gemini"))))
    with pytest.raises(StartupError), TestClient(app):
        pass


def test_relative_fixture_path_is_resolved_from_config_file() -> None:
    config = load_embedding_config(CONFIG_DIR / "mock.yaml")
    assert config.provider == "mock"
    assert config.mock.fixtures_path.is_file()
