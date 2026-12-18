"""영상 라이브러리 수집: 탐색 → 검사 → 재생본·인덱스용 사본 생성 → manifest 기록 (ADR-009).

원본 디렉터리는 읽기만 한다. 생성물은 작업 디렉터리에만 쓴다.
이전 manifest와 설정(configSha256)·원본 크기·수정 시각이 같고 생성물이 있으면 재사용한다.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from sentrysearch_service.adapters import media_tools
from sentrysearch_service.domain.media import (
    MANIFEST_VERSION,
    FileRef,
    MediaConfig,
    MediaItem,
    MediaManifest,
    plan_media,
)


class IngestSetupError(Exception):
    """경로 설정 오류 (수집을 시작하지 않는다)."""


@dataclass
class IngestReport:
    manifest: MediaManifest
    reused: list[str] = field(default_factory=list[str])
    processed: list[str] = field(default_factory=list[str])
    failed: dict[str, str] = field(default_factory=dict[str, str])


Log = Callable[[str], None]


def ingest(
    source_root: Path, work_root: Path, manifest_path: Path, config: MediaConfig, log: Log
) -> IngestReport:
    source_root = source_root.resolve(strict=True)
    work_root = work_root.resolve()
    if work_root == source_root or work_root.is_relative_to(source_root):
        raise IngestSetupError("작업 디렉터리는 원본 디렉터리 밖에 있어야 한다.")
    if source_root.is_relative_to(work_root):
        raise IngestSetupError("원본 디렉터리가 작업 디렉터리 안에 있다.")

    config_sha = config.sha256()
    previous = _load_previous(manifest_path, config_sha, log)
    roots = {"source": source_root, "work": work_root}

    items: list[MediaItem] = []
    reused: list[str] = []
    processed: list[str] = []
    failed: dict[str, str] = {}
    for path in scan(source_root, config):
        ref = path.relative_to(source_root).as_posix()
        stat = path.stat()
        old = previous.get(ref)
        if (
            old
            and old.size_bytes == stat.st_size
            and old.mtime_ns == stat.st_mtime_ns
            and _outputs_exist(old, roots)
            and _same_plan(old, config)
        ):
            items.append(old)
            reused.append(ref)
            continue
        try:
            items.append(_process(path, ref, stat, roots, config, log))
            processed.append(ref)
        except (media_tools.MediaProbeError, media_tools.TranscodeError, ValidationError) as exc:
            failed[ref] = str(exc)
            log(f"FAIL {ref}: {exc}")

    manifest = MediaManifest(
        version=MANIFEST_VERSION,
        generatedAt=datetime.now(UTC).isoformat(timespec="seconds"),
        configSha256=config_sha,
        engine=media_tools.engine_info(),
        items=items,
    )
    write_manifest(manifest, manifest_path)
    return IngestReport(manifest=manifest, reused=reused, processed=processed, failed=failed)


def scan(source_root: Path, config: MediaConfig) -> list[Path]:
    """원본 후보를 정렬된 순서로 찾는다. 숨김 파일, 루트 밖을 가리키는 링크는 건너뛴다."""
    found: list[Path] = []
    extensions = set(config.source_extensions)
    for dirpath, dirnames, filenames in os.walk(source_root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if name.startswith(".") or path.suffix.lower() not in extensions:
                continue
            if not path.resolve().is_relative_to(source_root):
                continue
            found.append(path)
    return found


def _process(
    path: Path, ref: str, stat: os.stat_result, roots: dict[str, Path], config: MediaConfig, log: Log
) -> MediaItem:
    info = media_tools.probe(path)
    plan = plan_media(ref, info, config)
    codecs = f"{info.container}/{info.video_codec}/{info.audio_codec or '-'}"
    log(f"PROC {ref}: {codecs} {info.width}x{info.height}")
    for job in plan.jobs:
        output = _resolve(job.output, roots)
        if job.kind == "proxy":
            args = media_tools.proxy_args(path, output, config.proxy, has_audio=info.audio_codec is not None)
        else:
            args = media_tools.index_args(path, output, config.index_copy, remux=job.kind == "index_remux")
        log(f"     {job.kind} -> {job.output.ref}")
        media_tools.run_ffmpeg(args, output)
    return MediaItem(
        sourceRef=ref,
        sizeBytes=stat.st_size,
        mtimeNs=stat.st_mtime_ns,
        probe=info,
        index=plan.index,
        playback=plan.playback,
    )


def _resolve(ref: FileRef, roots: dict[str, Path]) -> Path:
    return roots[ref.root] / ref.ref


def _same_plan(item: MediaItem, config: MediaConfig) -> bool:
    """이전 결과가 지금 규칙으로 만들 결과와 같은지.

    규칙이 바뀌면(예: TS 원본 직접 인덱싱 금지) 다시 처리한다.
    """
    plan = plan_media(item.source_ref, item.probe, config)
    return plan.index == item.index and plan.playback == item.playback


def _outputs_exist(item: MediaItem, roots: dict[str, Path]) -> bool:
    refs: list[FileRef] = [item.index, *item.playback]
    return all(_resolve(r, roots).is_file() for r in refs)


def _load_previous(manifest_path: Path, config_sha: str, log: Log) -> dict[str, MediaItem]:
    if not manifest_path.exists():
        return {}
    try:
        old = MediaManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        log(f"이전 manifest를 읽을 수 없어 모두 다시 처리한다: {exc.error_count()}개 오류")
        return {}
    if old.config_sha256 != config_sha:
        log("설정이 바뀌어 모두 다시 처리한다.")
        return {}
    return {item.source_ref: item for item in old.items}


def write_manifest(manifest: MediaManifest, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(
        json.dumps(manifest.model_dump(by_alias=True), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(path)
