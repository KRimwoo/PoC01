"""목록용 JPEG를 원본에서 한 번 추출한다. 파일 이름 규약은 ADR-011 참조."""

import hashlib
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from sentrysearch_service.adapters.packaged_ffmpeg import ffmpeg_executable
from sentrysearch_service.domain.config import MediaLocation
from sentrysearch_service.domain.media import MediaItem, MediaManifest


def preview_name(item: MediaItem) -> str:
    identity = f"{item.source_ref}\n{item.size_bytes}\n{item.mtime_ns}"
    return "preview-v1-" + hashlib.sha256(identity.encode()).hexdigest() + ".jpg"


def write_previews(media: MediaLocation) -> int:
    manifest = MediaManifest.model_validate_json(media.manifest.read_bytes())
    root = media.source_root.resolve(strict=True)
    work = media.work_root.resolve()
    work.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in manifest.items:
        source = (root / item.source_ref).resolve(strict=True)
        if not source.is_relative_to(root) or not source.is_file():
            raise ValueError(f"잘못된 원본 경로: {item.source_ref}")
        stat = source.stat()
        if (stat.st_size, stat.st_mtime_ns) != (item.size_bytes, item.mtime_ns):
            raise ValueError(f"원본 변경. 먼저 ingest-media를 실행하세요: {item.source_ref}")
        target = work / preview_name(item)
        if not target.is_symlink() and target.is_file() and target.stat().st_size > 0:
            continue
        command = [
            ffmpeg_executable(),
            "-nostdin",
            "-loglevel",
            "error",
            "-threads",
            "2",
            "-ss",
            str(item.probe.duration_sec * 0.25),
            "-protocol_whitelist",
            "file",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale=400:224:force_original_aspect_ratio=decrease",
            "-threads",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "pipe:1",
        ]
        result = subprocess.run(command, capture_output=True, timeout=60, check=False)  # noqa: S603
        if (
            result.returncode
            or not result.stdout.startswith(b"\xff\xd8")
            or not result.stdout.endswith(b"\xff\xd9")
        ):
            raise RuntimeError(f"미리보기 생성 실패: {item.source_ref} {result.stderr[-300:]!r}")
        with NamedTemporaryFile(dir=work, delete=False) as tmp:
            path = Path(tmp.name)
            try:
                tmp.write(result.stdout)
                tmp.close()
                path.replace(target)
            finally:
                path.unlink(missing_ok=True)
        count += 1
    return count
