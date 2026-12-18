"""패키지에 포함된 영상 엔진 어댑터 (ADR-009).

- 검사: PyAV (wheel에 FFmpeg 라이브러리 포함)
- 변환: imageio-ffmpeg가 포함한 ffmpeg 실행 파일
시스템에 설치된 ffmpeg/ffprobe와 하드웨어 가속을 쓰지 않는다. 엔진 import는 이 모듈에만 둔다.
"""

from __future__ import annotations

import importlib.metadata
import subprocess
from pathlib import Path

import av
from av.container import InputContainer  # pyright: ignore[reportMissingModuleSource]
from av.error import FFmpegError  # pyright: ignore[reportMissingModuleSource] (컴파일 모듈, .pyi만 있음)
from av.rational import AVRational  # pyright: ignore[reportMissingModuleSource]
from av.video.stream import VideoStream  # pyright: ignore[reportMissingModuleSource]

from sentrysearch_service.adapters import packaged_ffmpeg
from sentrysearch_service.domain.media import (
    EngineInfo,
    IndexCopyConfig,
    ProbeInfo,
    ProxyConfig,
    normalize_container,
)


class MediaProbeError(Exception):
    """원본을 영상으로 읽을 수 없다."""


class TranscodeError(Exception):
    """ffmpeg 변환 실패."""


def ffmpeg_executable() -> str:
    """패키지에 포함된 ffmpeg 경로. 시스템 PATH를 보지 않는다."""
    return packaged_ffmpeg.ffmpeg_executable()


def engine_info() -> EngineInfo:
    return EngineInfo(
        probe=f"pyav {importlib.metadata.version('av')}",
        transcoder=packaged_ffmpeg.ffmpeg_description(),
    )


def probe(path: Path) -> ProbeInfo:
    try:
        # hwaccel=None: 소프트웨어 디코딩만 쓴다.
        # 헤더에 크기가 없는 스트림(MPEG-TS 녹화 등)은 기본 분석량(5MB)으로 크기를 못 읽는다.
        # 더 길게 분석한다.
        with av.open(path, "r", options=_PROBE_OPTIONS, hwaccel=None) as container:
            if not container.streams.video:
                raise MediaProbeError(f"영상 스트림이 없다: {path.name}")
            video = container.streams.video[0]
            audio = container.streams.audio[0] if container.streams.audio else None
            duration = _seconds(container.duration) or _stream_seconds(video.duration, video.time_base)
            if duration is None or duration <= 0:
                raise MediaProbeError(f"길이를 알 수 없다: {path.name}")
            start = _seconds(container.start_time) or 0.0
            width, height = video.codec_context.width, video.codec_context.height
            if width <= 0 or height <= 0:
                width, height = decoded_size(container, video, path)
            return ProbeInfo(
                container=normalize_container(container.format.name, path.suffix),
                # 디코더 이름(libdav1d)이 아닌 표준 코덱 이름(av1)을 쓴다.
                videoCodec=video.codec_context.codec.canonical_name,
                audioCodec=audio.codec_context.codec.canonical_name if audio is not None else None,
                width=width,
                height=height,
                durationSec=round(duration, 3),
                startOffsetSec=round(start, 3),
            )
    except FFmpegError as exc:
        raise MediaProbeError(f"영상으로 읽을 수 없다: {path.name}: {exc}") from exc


_PROBE_OPTIONS = {"probesize": str(50 * 1024 * 1024), "analyzeduration": str(30 * 1_000_000)}
_MAX_PROBE_PACKETS = 3000


def decoded_size(container: InputContainer, video: VideoStream, path: Path) -> tuple[int, int]:
    """헤더에 크기가 없으면 앞쪽 프레임을 실제로 디코딩해 크기를 얻는다.

    녹화 중간부터 시작한 스트림은 첫 키프레임 전 패킷이 디코딩 오류(PPS id out of range 등)를 낸다. 건너뛴다.
    """
    for i, packet in enumerate(container.demux(video)):
        if i >= _MAX_PROBE_PACKETS:
            break
        try:
            frames = packet.decode()
        except FFmpegError:
            continue
        for frame in frames:
            if frame.width > 0 and frame.height > 0:
                return frame.width, frame.height
    raise MediaProbeError(
        f"영상 크기를 알 수 없다(앞쪽 {_MAX_PROBE_PACKETS}패킷에서 디코딩 실패): {path.name}"
    )


def _seconds(value: int | None) -> float | None:
    """AV_TIME_BASE 단위 값을 초로."""
    return None if value is None else value / av.time_base


def _stream_seconds(value: int | None, time_base: AVRational | None) -> float | None:
    return None if value is None or time_base is None else value * time_base.num / time_base.den


_BASE = ["-hide_banner", "-nostdin", "-loglevel", "error", "-hwaccel", "none", "-y",
         # probe와 같은 분석량. 앞부분의 깨진 패킷(파라미터 셋 이전)은 버린다.
         "-probesize", "50M", "-analyzeduration", "30M", "-fflags", "+discardcorrupt"]  # fmt: skip


def proxy_args(source: Path, output: Path, cfg: ProxyConfig, has_audio: bool) -> list[str]:
    v, a = cfg.video, cfg.audio
    args = [*_BASE, "-i", str(source), "-map", "0:v:0"]
    args += ["-map", "0:a:0"] if has_audio else []
    args += [
        "-vf", f"scale=-2:'min({cfg.max_height},ih)':flags=bicubic,format=yuv420p",
        "-c:v", v.encoder, "-b:v", "0", "-crf", str(v.crf),
        "-deadline", v.deadline, "-cpu-used", str(v.cpu_used), "-row-mt", "1",
    ]  # fmt: skip
    if has_audio:
        args += [
            "-c:a",
            a.encoder,
            "-b:a",
            f"{a.bitrate_kbps}k",
            "-ar",
            str(a.sample_rate),
            "-ac",
            str(a.channels),
        ]
    args += ["-avoid_negative_ts", "make_zero", "-f", cfg.container, str(output)]
    return args


def index_args(source: Path, output: Path, cfg: IndexCopyConfig, remux: bool) -> list[str]:
    args = [*_BASE, "-i", str(source), "-map", "0:v:0", "-an"]
    if remux:
        args += ["-c:v", "copy"]
    else:
        v = cfg.video
        args += ["-c:v", v.encoder, "-crf", str(v.crf), "-preset", v.preset, "-pix_fmt", "yuv420p"]
    args += ["-avoid_negative_ts", "make_zero", "-movflags", "+faststart", "-f", cfg.container, str(output)]
    return args


def run_ffmpeg(args: list[str], output: Path) -> None:
    """임시 파일에 쓰고 성공하면 교체한다. 실패하면 임시 파일을 지운다."""
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".part")
    command = [ffmpeg_executable(), *[str(tmp) if a == str(output) else a for a in args]]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603 (인자 목록, 셸 없음)
        if result.returncode != 0:
            raise TranscodeError(f"ffmpeg 실패({result.returncode}): {result.stderr.strip()[-2000:]}")
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
