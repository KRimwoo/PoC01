"""인덱싱 CLI: 수집 manifest의 인덱스용 파일을 SentrySearch로 임베딩한다 (ADR-002, ADR-009).

사용: python -m sentrysearch_service.index_media [--rebuild]   (설정은 EMBEDDING_CONFIG)
- 같은 조건(index-manifest.json의 identity)이면 이미 있는 청크는 재사용한다.
- 조건이 다르면 실패한다. --rebuild를 주면 기존 인덱스를 지우고 다시 만든다.
종료 코드: 0 성공, 2 설정·환경 오류, 1 인덱싱 중 오류.
"""

from __future__ import annotations

import argparse
import sys
import time

from sentrysearch_service.adapters.config_loader import (
    ConfigError,
    config_path_from_env,
    load_embedding_config,
)
from sentrysearch_service.adapters.library_previews import write_previews
from sentrysearch_service.adapters.sentrysearch_adapter import EngineSetupError, build_index
from sentrysearch_service.domain.config import SentrySearchEmbeddingConfig
from sentrysearch_service.domain.index_manifest import IndexMismatchError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--previews-only", action="store_true", help="임베딩 변경 없이 목록 미리보기만 생성")
    mode.add_argument("--rebuild", action="store_true", help="조건이 바뀐 기존 인덱스를 지우고 다시 만든다")
    args = parser.parse_args(argv)
    try:
        config = load_embedding_config(config_path_from_env())
    except ConfigError as exc:
        print(f"설정 오류: {exc}", file=sys.stderr)
        return 2
    if not isinstance(config, SentrySearchEmbeddingConfig):
        print("provider=sentrysearch 설정에서만 인덱싱한다.", file=sys.stderr)
        return 2
    started = time.monotonic()
    try:
        print(f"목록 미리보기 {write_previews(config.media)}개 생성", flush=True)
        if args.previews_only:
            return 0
        report = build_index(config, rebuild=args.rebuild, log=lambda line: print(line, flush=True))
    except (EngineSetupError, IndexMismatchError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"인덱싱 실패: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(
        f"완료: 새 청크 {report.indexed_chunks}, 재사용 {report.reused_chunks}, "
        f"정지 화면 건너뜀 {report.skipped_still}, 제거한 파일 {report.removed_files}, "
        f"소요 {time.monotonic() - started:.0f}s → {config.db_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
