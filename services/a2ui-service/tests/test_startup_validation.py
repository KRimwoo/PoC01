from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from poc_common.egress import EgressPolicy, EgressPolicyError

from a2ui_service.adapters.config_loader import (
    ConfigError,
    catalog_files_from_env,
    llm_config_path_from_env,
    load_llm_config,
)
from a2ui_service.adapters.llm.factory import StartupError, build_llm_provider
from a2ui_service.main import create_app
from conftest import LLM_CONFIG_DIR, settings_for


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "llm.yaml"
    path.write_text(text, encoding="utf-8")
    return path


SERVER = """
provider: openai_compatible
serverMode: external
baseUrl: {url}
model: m
apiKeyEnv: null
structuredOutput: {{mode: json_schema}}
chatTemplateKwargs: null
startupTimeoutSec: null
sampling: {{temperature: 0.2, topP: 0.9, maxTokens: 100, seed: 1}}
timeouts: {{connectMs: 1, requestMs: 1}}
managed: null
"""


def test_paths_have_no_default() -> None:
    with pytest.raises(ConfigError, match="LLM_CONFIG"):
        llm_config_path_from_env({})
    with pytest.raises(ConfigError, match="A2UI_CATALOGS"):
        catalog_files_from_env({})


@pytest.mark.parametrize("name", sorted(p.name for p in LLM_CONFIG_DIR.glob("*.yaml")))
def test_committed_llm_configs_are_valid(name: str) -> None:
    load_llm_config(LLM_CONFIG_DIR / name)


def test_sampling_must_be_fully_specified(tmp_path: Path) -> None:
    text = SERVER.format(url="http://127.0.0.1:8000/v1").replace(", seed: 1", "")
    with pytest.raises(ConfigError, match="seed"):
        load_llm_config(write(tmp_path, text))


def test_managed_block_must_match_server_mode(tmp_path: Path) -> None:
    text = SERVER.format(url="http://127.0.0.1:8000/v1").replace(
        "serverMode: external", "serverMode: managed"
    )
    with pytest.raises(ConfigError, match="managed"):
        load_llm_config(write(tmp_path, text))


def test_external_llm_host_is_rejected_under_local_only(tmp_path: Path) -> None:
    config = load_llm_config(write(tmp_path, SERVER.format(url="https://api.example.com/v1")))
    with pytest.raises(EgressPolicyError):
        build_llm_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_openai_compatible_provider_fails_startup_when_server_is_absent(tmp_path: Path) -> None:
    config = load_llm_config(write(tmp_path, SERVER.format(url="http://127.0.0.1:9/v1")))
    with pytest.raises(StartupError, match="OpenAI 호환"):
        build_llm_provider(config, EgressPolicy.from_env({"AI_EGRESS_POLICY": "local-only"}))


def test_app_startup_fails_instead_of_falling_back_to_mock(tmp_path: Path) -> None:
    app = create_app(settings_for(write(tmp_path, SERVER.format(url="https://api.example.com/v1"))))
    with pytest.raises(EgressPolicyError), TestClient(app):
        pass


def test_mock_scenario_header_rejected_for_non_mock_runtime() -> None:
    from a2ui_service.api.errors import ProblemError
    from a2ui_service.api.runtime import Runtime

    runtime = Runtime.__new__(Runtime)
    runtime.mock_mode = False
    with pytest.raises(ProblemError):
        runtime.scenario("normal")
