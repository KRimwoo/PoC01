"""영상 라이브러리 수집 CLI (ADR-009). scripts/ingest-media.sh가 호출한다.

사용:
  python -m sentrysearch_service.ingest_media --config C --source-root S --work-root W --manifest M
  python -m sentrysearch_service.ingest_media --print-schema    # contracts/media-manifest.schema.json
종료 코드: 0 성공, 1 일부 원본 처리 실패(manifest는 성공분으로 기록), 2 설정·경로 오류.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from sentrysearch_service.adapters.library_previews import write_previews
from sentrysearch_service.adapters.media_ingest import IngestSetupError, ingest
from sentrysearch_service.domain.config import MediaLocation
from sentrysearch_service.domain.media import MediaConfig, MediaManifest


def load_config(path: Path) -> MediaConfig:
    raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    return MediaConfig.model_validate(raw)


def manifest_schema() -> dict[str, Any]:
    schema = MediaManifest.model_json_schema(by_alias=True)
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "MediaManifest"
    return schema


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingest_media")
    parser.add_argument("--with-previews", action="store_true")
    parser.add_argument("--print-schema", action="store_true")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--work-root", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)

    if args.print_schema:
        print(json.dumps(manifest_schema(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    missing = [n for n in ("config", "source_root", "work_root", "manifest") if getattr(args, n) is None]
    if missing:
        print(f"필수 인자 누락: {', '.join('--' + m.replace('_', '-') for m in missing)}", file=sys.stderr)
        return 2
    try:
        config = load_config(args.config)
        report = ingest(args.source_root, args.work_root, args.manifest, config, log=print)
    except (OSError, ValidationError, IngestSetupError, yaml.YAMLError) as exc:
        print(f"수집을 시작할 수 없다: {exc}", file=sys.stderr)
        return 2
    print(
        f"완료: 전체 {len(report.manifest.items)}, 새로 처리 {len(report.processed)}, "
        f"재사용 {len(report.reused)}, 실패 {len(report.failed)} → {args.manifest}"
    )
    if args.with_previews:
        try:
            media = MediaLocation.model_validate(
                {"manifest": args.manifest, "sourceRoot": args.source_root, "workRoot": args.work_root}
            )
            print(f"목록 미리보기 {write_previews(media)}개 생성")
        except Exception as exc:
            print(f"미리보기 생성 실패: {exc}", file=sys.stderr)
            return 1
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
