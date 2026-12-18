"""미디어 수집(ingest) 설정, 수집 결과 manifest, 판정 규칙 (ADR-009).

영상 파일을 직접 다루지 않는다. 검사 결과(ProbeInfo)를 받아 무엇을 만들지 결정하는 순수 규칙만 둔다.
manifest 형식은 contracts/media-manifest.schema.json이 단일 원천이며 Harness도 읽는다.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MANIFEST_VERSION = 1

# 하드웨어 인코더를 쓰지 않는다(ADR-009). 설정에 올 수 있는 인코더는 패키지 엔진의 소프트웨어 인코더뿐이다.
SOFTWARE_VIDEO_ENCODERS = frozenset(
    {"libvpx-vp9", "libvpx", "libx264", "libx265", "libsvtav1", "mpeg4", "mpeg2video"}
)
SOFTWARE_AUDIO_ENCODERS = frozenset({"libopus", "aac", "mp2"})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


def _check_encoder(name: str, allowed: frozenset[str]) -> str:
    if name not in allowed:
        raise ValueError(f"허용되지 않은 인코더: {name} (소프트웨어 인코더만 허용: {sorted(allowed)})")
    return name


class ProxyVideo(_Strict):
    encoder: str
    crf: Annotated[int, Field(ge=0, le=63)]
    deadline: Literal["realtime", "good", "best"]
    cpu_used: int = Field(ge=0, le=8, alias="cpuUsed")

    @field_validator("encoder")
    @classmethod
    def _software(cls, v: str) -> str:
        return _check_encoder(v, SOFTWARE_VIDEO_ENCODERS)


class ProxyAudio(_Strict):
    encoder: str
    bitrate_kbps: int = Field(ge=16, le=512, alias="bitrateKbps")
    sample_rate: int = Field(alias="sampleRate")
    channels: Annotated[int, Field(ge=1, le=8)]

    @field_validator("encoder")
    @classmethod
    def _software(cls, v: str) -> str:
        return _check_encoder(v, SOFTWARE_AUDIO_ENCODERS)


class ProxyConfig(_Strict):
    container: str
    extension: str
    mime_type: str = Field(alias="mimeType", min_length=1)
    max_height: int = Field(ge=144, le=4320, alias="maxHeight")
    video: ProxyVideo
    audio: ProxyAudio


class DirectPlayRule(_Strict):
    container: str
    video_codec: str = Field(alias="videoCodec")
    audio_codecs: list[str] = Field(alias="audioCodecs", min_length=1)  # "none" = 오디오 없음
    mime_type: str = Field(alias="mimeType", min_length=1)


class IndexVideo(_Strict):
    encoder: str
    crf: Annotated[int, Field(ge=0, le=51)]
    preset: str

    @field_validator("encoder")
    @classmethod
    def _software(cls, v: str) -> str:
        return _check_encoder(v, SOFTWARE_VIDEO_ENCODERS)


class IndexCopyConfig(_Strict):
    container: str
    extension: str
    indexable_extensions: list[str] = Field(alias="indexableExtensions", min_length=1)
    remux_video_codecs: list[str] = Field(alias="remuxVideoCodecs")
    video: IndexVideo


class MediaConfig(_Strict):
    source_extensions: list[str] = Field(alias="sourceExtensions", min_length=1)
    timeline_tolerance_sec: float = Field(ge=0, le=1, alias="timelineToleranceSec")
    proxy: ProxyConfig
    direct_play: list[DirectPlayRule] = Field(alias="directPlay")
    index_copy: IndexCopyConfig = Field(alias="indexCopy")

    @field_validator("source_extensions")
    @classmethod
    def _lower_dotted(cls, v: list[str]) -> list[str]:
        for ext in v:
            if not ext.startswith(".") or ext != ext.lower():
                raise ValueError(f"확장자는 소문자 '.ext' 형식이어야 한다: {ext}")
        return v

    def sha256(self) -> str:
        """설정 지문. 바뀌면 이전 수집 결과를 재사용하지 않는다."""
        canonical = json.dumps(self.model_dump(by_alias=True), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# --- 검사 결과 ---


class ProbeInfo(_Strict):
    container: str  # mp4 | mov | matroska | webm | avi | mpegts | ... (확장자로 구분한 정규화 이름)
    video_codec: str = Field(alias="videoCodec")
    audio_codec: str | None = Field(alias="audioCodec")
    width: Annotated[int, Field(gt=0)]
    height: Annotated[int, Field(gt=0)]
    duration_sec: float = Field(gt=0, alias="durationSec")
    start_offset_sec: float = Field(alias="startOffsetSec")


def normalize_container(format_names: str, extension: str) -> str:
    """PyAV(FFmpeg) 형식 이름("mov,mp4,m4a,..." 등)을 확장자로 구분해 하나로 정한다."""
    names = {n.strip() for n in format_names.split(",")}
    ext = extension.lower()
    if "mp4" in names or "mov" in names:
        return "mov" if ext == ".mov" else "mp4"
    if "matroska" in names or "webm" in names:
        return "webm" if ext == ".webm" else "matroska"
    return sorted(names)[0]


# --- 수집 계획 ---

Root = Literal["source", "work"]


class FileRef(_Strict):
    root: Root
    ref: str  # root 기준 POSIX 상대 경로

    @field_validator("ref")
    @classmethod
    def _safe(cls, v: str) -> str:
        if not is_safe_relative_path(v):
            raise ValueError(f"안전하지 않은 상대 경로: {v}")
        return v


class PlaybackVariant(FileRef):
    mime_type: str = Field(alias="mimeType", min_length=1)
    role: Literal["original", "proxy"]


class TranscodeJob(_Strict):
    kind: Literal["proxy", "index_remux", "index_transcode"]
    output: FileRef


class MediaPlan(_Strict):
    index: FileRef
    playback: list[PlaybackVariant] = Field(min_length=1)
    jobs: list[TranscodeJob]


def is_safe_relative_path(value: str) -> bool:
    if not value or "\\" in value or value.startswith("/") or "//" in value:
        return False
    parts = PurePosixPath(value).parts
    return all(p not in ("", ".", "..") for p in parts) and ":" not in parts[0]


def plan_media(source_ref: str, probe: ProbeInfo, config: MediaConfig) -> MediaPlan:
    """원본 하나에 대해 재생본·인덱스용 사본을 결정한다."""
    extension = PurePosixPath(source_ref).suffix.lower()
    jobs: list[TranscodeJob] = []

    aligned = abs(probe.start_offset_sec) <= config.timeline_tolerance_sec
    audio_key = probe.audio_codec or "none"
    direct = next(
        (
            rule
            for rule in config.direct_play
            if aligned
            and rule.container == probe.container
            and rule.video_codec == probe.video_codec
            and audio_key in rule.audio_codecs
        ),
        None,
    )
    if direct is not None:
        playback = [
            PlaybackVariant(root="source", ref=source_ref, mimeType=direct.mime_type, role="original")
        ]
    else:
        proxy = FileRef(root="work", ref=f"proxy/{source_ref}{config.proxy.extension}")
        jobs.append(TranscodeJob(kind="proxy", output=proxy))
        playback = [
            PlaybackVariant(root="work", ref=proxy.ref, mimeType=config.proxy.mime_type, role="proxy")
        ]

    index_cfg = config.index_copy
    # 확장자만 mp4인 MPEG-TS(".ts.mp4" 녹화본)는 원본을 그대로 인덱싱하지 않는다.
    # 실제 형식이 mp4/mov여야 한다.
    real_mp4 = probe.container in ("mp4", "mov")
    if extension in index_cfg.indexable_extensions and aligned and real_mp4:
        index = FileRef(root="source", ref=source_ref)
    else:
        index = FileRef(root="work", ref=f"index/{source_ref}{index_cfg.extension}")
        kind: Literal["index_remux", "index_transcode"] = (
            # MPEG-TS는 키프레임·파라미터 셋(SPS/PPS) 없이 시작할 수 있어 복사하면 앞부분이 깨진다.
            # 다시 인코딩한다.
            "index_remux"
            if probe.video_codec in index_cfg.remux_video_codecs and probe.container != "mpegts"
            else "index_transcode"
        )
        jobs.append(TranscodeJob(kind=kind, output=index))
    return MediaPlan(index=index, playback=playback, jobs=jobs)


# --- manifest (contracts/media-manifest.schema.json) ---


class EngineInfo(_Strict):
    probe: str  # 예: "pyav 19.1.0"
    transcoder: str  # 예: "imageio-ffmpeg 0.8.2 (ffmpeg 9.0)"


class MediaItem(_Strict):
    source_ref: str = Field(alias="sourceRef")
    size_bytes: int = Field(ge=0, alias="sizeBytes")
    mtime_ns: int = Field(ge=0, alias="mtimeNs")
    probe: ProbeInfo
    index: FileRef
    playback: list[PlaybackVariant] = Field(min_length=1)

    @field_validator("source_ref")
    @classmethod
    def _safe(cls, v: str) -> str:
        if not is_safe_relative_path(v):
            raise ValueError(f"안전하지 않은 상대 경로: {v}")
        return v


class MediaManifest(_Strict):
    version: Literal[1]
    generated_at: str = Field(alias="generatedAt")
    config_sha256: str = Field(alias="configSha256", pattern=r"^[0-9a-f]{64}$")
    engine: EngineInfo
    items: list[MediaItem]

    @model_validator(mode="after")
    def _unique(self) -> MediaManifest:
        refs = [i.source_ref for i in self.items]
        if len(refs) != len(set(refs)):
            raise ValueError("sourceRef가 중복된다.")
        return self
