"""실행기 설정 처리: 엄격한 스키마, 템플릿 보존 저장, 경로 검사, 생성 설정 (ADR-021)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import poc_launcher as launcher

DEPLOY = Path(__file__).resolve().parents[2]
TEMPLATE = (DEPLOY / "poc.example.toml").read_text(encoding="utf-8").replace(
    "@EMBEDDING_DEVICE@", "cuda").replace("@CUDA_VISIBLE_DEVICES@", "0")


@pytest.fixture
def bundle(tmp_path: Path) -> launcher.Bundle:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "media.json").write_text(json.dumps({"sourceExtensions": [".mp4", ".MOV"]}))
    return launcher.Bundle(root=tmp_path, target="linux-x86_64", version="t", embedding_backend="local",
                    python_extra="cuda", harness_profile="gpu")


@pytest.fixture
def config(tmp_path: Path) -> launcher.Config:
    videos = tmp_path / "videos" / "a"
    videos.mkdir(parents=True)
    (videos / "x.mp4").write_bytes(b"0")
    (videos / "y.mov").write_bytes(b"0")
    (videos / "notes.txt").write_text("-")
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text(json.dumps({"model_type": "qwen3_vl"}))
    cfg = launcher.parse_config(TEMPLATE)
    cfg["paths"].update(video_root=str(tmp_path / "videos"), data_dir=str(tmp_path / "data"))
    cfg["embedding"]["model_dir"] = str(model)
    cfg["llm"]["model"] = "qwen3-4b"
    return cfg


def offline_llm(monkeypatch: pytest.MonkeyPatch, models: list[str]) -> None:
    def fake(base_url: str, api_key_env: str, timeout: float = 5) -> list[str]:
        return models

    monkeypatch.setattr(launcher, "list_llm_models", fake)


def test_template_is_complete_and_round_trips_with_comments(config: launcher.Config) -> None:
    text = launcher.render_config(config, TEMPLATE)
    assert launcher.parse_config(text) == config
    assert "# 원본 영상 폴더" in text
    assert len(text.splitlines()) == len(TEMPLATE.splitlines())


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda t: t.replace('mode = "external"', 'mode = "cloud"'), "llm.mode"),
        (lambda t: t.replace("port = 8080\n", ""), "server.port 값이 없다"),
        (lambda t: t + "\n[extra]\nx = 1\n", "알 수 없는 섹션"),
        (lambda t: t.replace("seed = 42", 'seed = "42"'), "llm.seed 타입 오류"),
        (lambda t: t.replace("skip_still = true", "skip_still = 1"), "skip_still 타입 오류"),
        (lambda t: t.replace("dimensions = 768", "dimensions = true"), "dimensions 타입 오류"),
        (lambda t: t.replace("[server]", "[server]\nunknown = 1"), "알 수 없는 키 server.unknown"),
    ],
)
def test_config_has_no_implicit_defaults(edit: Any, message: str) -> None:
    with pytest.raises(launcher.ConfigError, match=message):
        launcher.parse_config(edit(TEMPLATE))


def test_valid_config_reports_videos_and_model(
    config: launcher.Config, bundle: launcher.Bundle, monkeypatch: pytest.MonkeyPatch
) -> None:
    offline_llm(monkeypatch, ["qwen3-4b"])
    report = launcher.validate(config, bundle, check_ports=False)
    assert report.errors == {}
    assert report.info["videoCount"] == 2
    assert report.info["embeddingModel"]["modelType"] == "qwen3_vl"


def test_path_errors_are_reported_per_field(
    config: launcher.Config, bundle: launcher.Bundle, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    offline_llm(monkeypatch, ["other"])
    config["paths"]["data_dir"] = str(tmp_path / "videos" / "data")
    config["embedding"]["model_dir"] = "relative/model"
    report = launcher.validate(config, bundle, check_ports=False)
    assert set(report.errors) == {"paths.data_dir", "embedding.model_dir", "llm.model"}
    assert "other" in report.errors["llm.model"]


def test_empty_video_folder_is_an_error(
    config: launcher.Config, bundle: launcher.Bundle, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    offline_llm(monkeypatch, ["qwen3-4b"])
    empty = tmp_path / "empty"
    empty.mkdir()
    config["paths"]["video_root"] = str(empty)
    assert "영상 파일이 없습니다" in launcher.validate(config, bundle, check_ports=False).errors["paths.video_root"]


def test_unreachable_llm_is_an_error(config: launcher.Config, bundle: launcher.Bundle) -> None:
    config["llm"]["base_url"] = "http://127.0.0.1:9/v1"
    assert "연결할 수 없다" in launcher.validate(config, bundle, check_ports=False).errors["llm.base_url"]


def test_managed_llm_requires_model_dir_executable_and_loopback(
    config: launcher.Config, bundle: launcher.Bundle
) -> None:
    config["llm"].update(mode="managed", base_url="http://10.0.0.5:8000/v1", model_dir="", vllm_executable="")
    errors = launcher.validate(config, bundle, check_ports=False).errors
    assert {"llm.model_dir", "llm.vllm_executable", "llm.base_url"} <= set(errors)


def test_generated_service_configs(config: launcher.Config, bundle: launcher.Bundle) -> None:
    layout, env = launcher.write_generated(config, bundle)
    emb = json.loads((layout.generated / "embedding.yaml").read_text())
    llm = json.loads((layout.generated / "llm.yaml").read_text())
    assert (emb["backend"], emb["expectedDevice"], emb["cudaVisibleDevices"]) == ("local", "cuda", "0")
    assert emb["media"]["sourceRoot"] == config["paths"]["video_root"]
    assert emb["dbPath"].startswith(config["paths"]["data_dir"])
    assert llm["provider"] == "openai_compatible"
    assert llm["chatTemplateKwargs"] == {"enable_thinking": False}
    assert llm["managed"] is None
    assert llm["startupTimeoutSec"] is None
    assert env["AI_EGRESS_POLICY"] == "local-only"
    assert env["AI_ALLOWED_HOSTS"] == ""


def test_internal_llm_hostname_is_allowlisted_explicitly(config: launcher.Config) -> None:
    config["llm"]["base_url"] = "http://llm.internal:8000/v1"
    assert launcher.egress_env(config) == {"AI_EGRESS_POLICY": "local-only", "AI_ALLOWED_HOSTS": "llm.internal"}


def test_titles_use_file_names(config: launcher.Config, bundle: launcher.Bundle) -> None:
    layout, _ = launcher.write_generated(config, bundle)
    layout.manifest.write_text(json.dumps({"items": [{"sourceRef": "a/x.mp4"}]}))
    launcher.write_titles(layout)
    assert json.loads(layout.titles.read_text()) == {"a/x.mp4": "x"}


def test_skipped_files_come_from_ingest_fail_lines() -> None:
    output = ["PROC a.mp4: mp4/h264/aac 1920x1080", "FAIL bad.mp4: 영상으로 읽을 수 없다", "완료: 전체 1, 실패 1"]
    assert launcher.skipped_files(output) == ["bad.mp4: 영상으로 읽을 수 없다"]
    assert launcher.skipped_files(["PROC a.mp4: ok"]) == []


def test_progress_warnings_reset_on_new_run() -> None:
    progress = launcher.Progress()
    progress.begin(["수집"])
    progress.warn("읽을 수 없어 제외한 파일: bad.mp4")
    assert progress.snapshot()["warnings"] == ["읽을 수 없어 제외한 파일: bad.mp4"]
    progress.begin(["수집"])
    assert progress.snapshot()["warnings"] == []


def test_stop_targets_only_this_apps_processes() -> None:
    root = "/home/u/PoC01/.tools/app"
    ps = [
        f"  101     1 /home/u/PoC01/.tools/bin/uv run --no-project {root}/launcher/poc_launcher.py start",
        f"  102   101 {root}/harness/Harness.Api",
        f"  103   101 {root}/services/sentrysearch-service/.venv/bin/python -m uvicorn sentrysearch_service.main:app",
        "  104     1 /usr/bin/python3 -m uvicorn other_app.main:app --port 8080",  # 다른 앱: 건드리지 않음
        f"  105     1 vim {root}/README.md",  # 묶음 경로지만 이 앱의 서비스가 아님
        "  106   103 /opt/venv/bin/vllm serve /models/Qwen3-4B --port 8000",
        f"  200     1 /home/u/PoC01/.tools/bin/uv run --no-project {root}/launcher/poc_launcher.py stop",
        f"  201   200 /home/u/PoC01/.tools/python/bin/python3 {root}/launcher/poc_launcher.py stop",  # 자기 자신
    ]
    assert [p for p, _ in launcher.own_processes(ps, root, None, self_pid=201)] == [101, 102, 103]
    assert [p for p, _ in launcher.own_processes(ps, root, "/models/Qwen3-4B", self_pid=201)] == [101, 102, 103, 106]
