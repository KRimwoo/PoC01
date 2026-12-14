"""패키지에 포함된 ffmpeg 실행 파일 (imageio-ffmpeg, ADR-009). 시스템 PATH를 보지 않는다.

PyAV를 import하지 않는다: SentrySearch(MLX) 프로세스는 OpenCV가 FFmpeg 라이브러리를 따로 싣고 있어,
PyAV까지 불러오면 같은 이름의 Objective-C 클래스가 두 번 등록된다
(docs/references/sentrysearch-usage-2026-12-14.md).
"""

from __future__ import annotations

import importlib.metadata

import imageio_ffmpeg  # pyright: ignore[reportMissingTypeStubs]


def ffmpeg_executable() -> str:
    path: str = imageio_ffmpeg.get_ffmpeg_exe()  # pyright: ignore[reportUnknownMemberType]
    return path


def ffmpeg_description() -> str:
    version: str = imageio_ffmpeg.get_ffmpeg_version()  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return f"imageio-ffmpeg {importlib.metadata.version('imageio-ffmpeg')} (ffmpeg {version})"
