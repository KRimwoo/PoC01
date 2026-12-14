from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from sentrysearch_service.domain.media import (
    MediaConfig,
    ProbeInfo,
    is_safe_relative_path,
    normalize_container,
    plan_media,
)

CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "media" / "default.yaml"


@pytest.fixture(scope="module")
def config() -> MediaConfig:
    return MediaConfig.model_validate(yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")))


def probe(container: str, video: str, audio: str | None = "aac", offset: float = 0.0) -> ProbeInfo:
    return ProbeInfo(
        container=container,
        videoCodec=video,
        audioCodec=audio,
        width=1280,
        height=720,
        durationSec=10.0,
        startOffsetSec=offset,
    )


def test_vp9_webm_plays_directly_and_gets_index_copy(config: MediaConfig) -> None:
    plan = plan_media("a/b.webm", probe("webm", "vp9", "opus"), config)
    assert [(p.root, p.role, p.mime_type) for p in plan.playback] == [
        ("source", "original", 'video/webm; codecs="vp9"')
    ]
    assert [j.kind for j in plan.jobs] == ["index_transcode"]
    assert plan.index.ref == "index/a/b.webm.mp4"


def test_h264_mp4_needs_browser_proxy_but_is_indexed_in_place(config: MediaConfig) -> None:
    plan = plan_media("x.mp4", probe("mp4", "h264"), config)
    assert [(p.root, p.ref, p.role) for p in plan.playback] == [("work", "proxy/x.mp4.webm", "proxy")]
    assert plan.index.root == "source"
    assert [j.kind for j in plan.jobs] == ["proxy"]


def test_hevc_mkv_is_remuxed_for_index(config: MediaConfig) -> None:
    plan = plan_media("x.mkv", probe("matroska", "hevc"), config)
    assert [j.kind for j in plan.jobs] == ["proxy", "index_remux"]


def test_shifted_timeline_never_uses_source_directly(config: MediaConfig) -> None:
    plan = plan_media("x.mp4", probe("mp4", "h264", offset=1.4), config)
    assert plan.index.root == "work"
    shifted_webm = plan_media("y.webm", probe("webm", "vp9", "opus", offset=1.4), config)
    assert shifted_webm.playback[0].role == "proxy"


def test_unknown_audio_codec_disables_direct_play(config: MediaConfig) -> None:
    plan = plan_media("x.webm", probe("webm", "vp8", "flac"), config)
    assert plan.playback[0].role == "proxy"


@pytest.mark.parametrize("encoder", ["h264_videotoolbox", "hevc_nvenc", "h264_vaapi", "h264_qsv"])
def test_hardware_encoders_are_rejected(config: MediaConfig, encoder: str) -> None:
    raw = config.model_dump(by_alias=True)
    raw["proxy"]["video"]["encoder"] = encoder
    with pytest.raises(ValidationError, match="허용되지 않은 인코더"):
        MediaConfig.model_validate(raw)


def test_missing_config_value_is_an_error(config: MediaConfig) -> None:
    raw = config.model_dump(by_alias=True)
    del raw["proxy"]["maxHeight"]
    with pytest.raises(ValidationError):
        MediaConfig.model_validate(raw)


def test_config_fingerprint_changes_with_settings(config: MediaConfig) -> None:
    raw = config.model_dump(by_alias=True)
    raw["proxy"]["video"]["crf"] = 20
    assert MediaConfig.model_validate(raw).sha256() != config.sha256()


@pytest.mark.parametrize(
    ("names", "ext", "expected"),
    [
        ("mov,mp4,m4a,3gp,3g2,mj2", ".mp4", "mp4"),
        ("mov,mp4,m4a,3gp,3g2,mj2", ".MOV", "mov"),
        ("matroska,webm", ".webm", "webm"),
        ("matroska,webm", ".mkv", "matroska"),
        ("mpegts", ".ts", "mpegts"),
    ],
)
def test_container_normalization(names: str, ext: str, expected: str) -> None:
    assert normalize_container(names, ext) == expected


@pytest.mark.parametrize(
    ("ref", "ok"),
    [
        ("a/b.mp4", True),
        ("../a.mp4", False),
        ("/a.mp4", False),
        ("a//b", False),
        ("a\\b", False),
        ("C:/x", False),
    ],
)
def test_safe_relative_path(ref: str, ok: bool) -> None:
    assert is_safe_relative_path(ref) is ok
