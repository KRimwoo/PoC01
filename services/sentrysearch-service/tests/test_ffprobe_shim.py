"""시스템 ffprobe가 있어도 SentrySearch가 패키지 PyAV로 길이를 읽는지.

Linux 인덱싱 KeyError 'duration' 회귀 테스트.
"""

import importlib
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from sentrysearch_service.adapters import media_tools
from sentrysearch_service.adapters.config_loader import load_embedding_config
from sentrysearch_service.adapters.sentrysearch_adapter import prepare_environment
from sentrysearch_service.domain.config import SentrySearchEmbeddingConfig
from test_startup_validation import real_config, write

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("sentrysearch") is None, reason="sentrysearch 미설치"
)

_ENV = ("PATH", "ANONYMIZED_TELEMETRY", "HF_HUB_DISABLE_TELEMETRY", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")


@pytest.fixture
def video(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    args = [media_tools.ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", "testsrc2=size=160x120:rate=10:duration=3", "-c:v", "libx264", str(path)]  # fmt: skip
    subprocess.run(args, check=True)
    return path


def test_system_ffprobe_is_shadowed(tmp_path: Path, video: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in _ENV:
        monkeypatch.setenv(key, os.environ.get(key, ""))
    # 형식 정보에 duration이 없는 시스템 ffprobe를 흉내 낸다.
    system = tmp_path / "system-bin"
    system.mkdir()
    fake = system / "ffprobe"
    fake.write_text("#!/bin/sh\necho '{\"format\": {}}'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{system}{os.pathsep}{os.environ['PATH']}")

    config = load_embedding_config(write(tmp_path, real_config("mlx")))
    assert isinstance(config, SentrySearchEmbeddingConfig)
    prepare_environment(config)

    probe = shutil.which("ffprobe")
    assert probe is not None
    assert probe != str(fake)
    out = subprocess.run([probe, "-v", "quiet", "-print_format", "json", "-show_format", str(video)],
                         capture_output=True, text=True, check=True)  # fmt: skip
    assert float(json.loads(out.stdout)["format"]["duration"]) == pytest.approx(3.0, abs=0.2)

    chunker: Any = importlib.import_module("sentrysearch.chunker")
    chunks = chunker.chunk_video(str(video), chunk_duration=30, overlap=5)
    assert len(chunks) == 1


def test_shim_fails_on_unreadable_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in _ENV:
        monkeypatch.setenv(key, os.environ.get(key, ""))
    config = load_embedding_config(write(tmp_path, real_config("mlx")))
    assert isinstance(config, SentrySearchEmbeddingConfig)
    prepare_environment(config)
    probe = shutil.which("ffprobe")
    assert probe is not None
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    result = subprocess.run(
        [probe, "-v", "error", "-show_format", str(broken)], capture_output=True, text=True
    )
    assert result.returncode != 0


def test_shim_reads_recording_cut_mid_stream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in _ENV:
        monkeypatch.setenv(key, os.environ.get(key, ""))
    whole = tmp_path / "whole.ts"
    args = [media_tools.ffmpeg_executable(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", "testsrc2=size=160x120:rate=15:duration=6", "-c:v", "libx264", "-g", "30", "-f", "mpegts",
            str(whole)]  # fmt: skip
    subprocess.run(args, check=True)
    data = whole.read_bytes()
    cut = tmp_path / "cam.ts.mp4"
    cut.write_bytes(data[(len(data) // 3) // 188 * 188 :])
    config = load_embedding_config(write(tmp_path, real_config("mlx")))
    assert isinstance(config, SentrySearchEmbeddingConfig)
    prepare_environment(config)
    probe = shutil.which("ffprobe")
    assert probe is not None
    out = subprocess.run([probe, "-v", "quiet", "-print_format", "json", "-show_format", str(cut)],
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert out.returncode == 0, out.stderr
    assert float(json.loads(out.stdout)["format"]["duration"]) > 2
