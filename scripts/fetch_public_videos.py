"""datasets/public/manifest.yaml의 공개 영상을 내려받고 해시를 검증한다 (DEPLOYMENT §7).

사용: scripts/fetch-public-videos.sh [--dest DIR] [--record-sha256]
- 이미 있는 파일은 크기·해시가 맞으면 건너뛴다.
- 크기와 sha256이 일치해야 성공이다. sha1은 출처가 공개한 경우(Wikimedia Commons)에만 추가로 검증한다.
- --record-sha256: manifest의 sha256이 null인 항목에 계산값을 기록한다(최초 1회). 그 외에는 sha256이 필수다.
- 다운로드는 ALLOWED_SOURCES의 https 출처만 허용한다.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path
from typing import Any

import yaml

USER_AGENT = "research-prototype-fetch/0.1 (generic client)"
ALLOWED_SOURCES = ("https://upload.wikimedia.org/", "https://images-assets.nasa.gov/")


def digest(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path, entry: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if path.stat().st_size != entry["sizeBytes"]:
        errors.append(f"size {path.stat().st_size} != {entry['sizeBytes']}")
    if entry.get("sha1") and digest(path, "sha1") != entry["sha1"]:
        errors.append("sha1 mismatch")
    if entry.get("sha256") and digest(path, "sha256") != entry["sha256"]:
        errors.append("sha256 mismatch")
    return errors


def download(url: str, target: Path) -> None:
    if not url.startswith(ALLOWED_SOURCES):
        raise ValueError(f"허용되지 않은 출처: {url}")
    tmp = target.with_suffix(target.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 (https 출처만 허용)
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:  # noqa: S310
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    tmp.replace(target)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", type=Path, default=Path.home() / ".sentrysearchpoc" / "downloads")
    parser.add_argument("--manifest", type=Path, default=root / "datasets" / "public" / "manifest.yaml")
    parser.add_argument("--record-sha256", action="store_true")
    args = parser.parse_args()

    manifest_text = args.manifest.read_text(encoding="utf-8")
    manifest = yaml.safe_load(manifest_text)
    failed = False
    for entry in manifest["videos"]:
        target = (args.dest / entry["file"]).resolve()
        if not target.is_relative_to(args.dest.resolve()):
            print(f"FAIL {entry['id']}: 저장 경로가 대상 디렉터리 밖이다", file=sys.stderr)
            failed = True
            continue
        if not entry.get("sha256") and not args.record_sha256:
            print(f"FAIL {entry['id']}: sha256이 없다 (최초 1회 --record-sha256)", file=sys.stderr)
            failed = True
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not verify(target, entry):
            print(f"OK   {entry['id']} (cached)")
        else:
            print(f"GET  {entry['id']} <- {entry['source']}")
            download(entry["source"], target)
        errors = verify(target, entry)
        if errors:
            print(f"FAIL {entry['id']}: {', '.join(errors)}", file=sys.stderr)
            failed = True
            continue
        if args.record_sha256 and not entry.get("sha256"):
            value = digest(target, "sha256")
            block_start = manifest_text.index(f"  - id: {entry['id']}\n")
            null_line = "    sha256: null\n"
            at = manifest_text.index(null_line, block_start)
            after = manifest_text[at + len(null_line) :]
            manifest_text = manifest_text[:at] + f"    sha256: {value}\n" + after
            print(f"     sha256 recorded: {value}")
    if args.record_sha256:
        args.manifest.write_text(manifest_text, encoding="utf-8")
    print(f"dest: {args.dest}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
