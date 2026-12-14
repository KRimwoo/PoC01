"""datasets/public/library.yaml대로 포맷이 섞인 테스트 영상 라이브러리를 만든다 (DEPLOYMENT §7, ADR-009).

사용: scripts/build-video-library.sh [--downloads DIR] [--library-root DIR]
- 원재료는 scripts/fetch-public-videos.sh가 받은 파일이다.
- 변환은 sentrysearch-service에 패키지로 포함된 ffmpeg(imageio-ffmpeg)로만 한다. 하드웨어 가속을 쓰지 않는다.
- 결과 파일을 PyAV로 검사해 library.yaml의 expect(컨테이너·코덱)와 다르면 실패한다.
- 이미 있는 결과는 레시피가 같으면 건너뛴다(레시피 지문은 <library-root>/.library-state.json).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

from sentrysearch_service.adapters import media_tools


def recipe_sha(entry: dict[str, Any], source_sha256: str) -> str:
    body = json.dumps({"args": entry["ffmpegArgs"], "source": source_sha256}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def check(path: Path, expect: dict[str, Any]) -> list[str]:
    info = media_tools.probe(path)
    actual = {"container": info.container, "videoCodec": info.video_codec, "audioCodec": info.audio_codec}
    return [f"{k}: {actual[k]} != {v}" for k, v in expect.items() if actual[k] != v]


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    home = Path.home() / ".sentrysearchpoc"
    parser = argparse.ArgumentParser()
    parser.add_argument("--downloads", type=Path, default=home / "downloads")
    parser.add_argument("--library-root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=root / "datasets" / "public" / "manifest.yaml")
    parser.add_argument("--library", type=Path, default=root / "datasets" / "public" / "library.yaml")
    args = parser.parse_args()

    downloads = {v["id"]: v for v in yaml.safe_load(args.manifest.read_text(encoding="utf-8"))["videos"]}
    library = yaml.safe_load(args.library.read_text(encoding="utf-8"))["videos"]
    lib_root: Path = args.library_root.resolve()
    lib_root.mkdir(parents=True, exist_ok=True)
    state_path = lib_root / ".library-state.json"
    state: dict[str, str] = json.loads(state_path.read_text()) if state_path.exists() else {}

    failed = False
    for entry in library:
        source_meta = downloads[entry["from"]]
        source = (args.downloads / source_meta["file"]).resolve()
        target = (lib_root / entry["file"]).resolve()
        if not target.is_relative_to(lib_root) or not source.is_file():
            print(f"FAIL {entry['id']}: 원재료 없음 또는 잘못된 경로 ({source.name})", file=sys.stderr)
            failed = True
            continue
        sha = recipe_sha(entry, source_meta["sha256"])
        if target.is_file() and state.get(entry["file"]) == sha:
            print(f"OK   {entry['id']} (cached)")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            if entry["ffmpegArgs"] is None:
                print(f"COPY {entry['id']} -> {entry['file']}")
                shutil.copyfile(source, target)
            else:
                print(f"CONV {entry['id']} -> {entry['file']}")
                command = ["-hide_banner", "-nostdin", "-loglevel", "error", "-hwaccel", "none", "-y"]
                command += ["-i", str(source), *[str(a) for a in entry["ffmpegArgs"]], str(target)]
                try:
                    media_tools.run_ffmpeg(command, target)
                except media_tools.TranscodeError as exc:
                    print(f"FAIL {entry['id']}: {exc}", file=sys.stderr)
                    failed = True
                    continue
            state[entry["file"]] = sha
        errors = check(target, entry["expect"])
        if errors:
            print(f"FAIL {entry['id']}: {', '.join(errors)}", file=sys.stderr)
            failed = True
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    print(f"library: {lib_root}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
