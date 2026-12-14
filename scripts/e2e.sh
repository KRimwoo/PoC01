#!/usr/bin/env bash
# End-to-End 검증: scripts/e2e.sh mock
# 전체 스택을 띄우고 Playwright로 UC01 수용 기준(frontend/e2e)을 실행한 뒤 띄운 프로세스를 정리한다.
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -ge 1 ]] || { echo "사용법: $0 <mock|local-ai> [playwright 인자...]" >&2; exit 2; }
profile="$1"; shift

stack_load_profile "$profile"
# E2E 실행마다 저장소를 비운다 (이전 실행의 세션·matchRef가 섞이지 않도록).
rm -f "$Storage__DatabasePath" "$Storage__DatabasePath-wal" "$Storage__DatabasePath-shm"

# 공개 영상 내려받기 → 포맷이 섞인 테스트 라이브러리(VIDEO_ROOT) → 수집(재생본·manifest). 모두 결과가 있으면 재사용한다.
"$POC_ROOT/scripts/fetch-public-videos.sh" --dest "$VIDEO_DOWNLOADS"
"$POC_ROOT/scripts/build-video-library.sh" --downloads "$VIDEO_DOWNLOADS" --library-root "$VIDEO_ROOT"
"$POC_ROOT/scripts/ingest-media.sh" "$profile"
if [[ "$profile" != "mock" ]]; then
  # 실제 검색 프로파일: 인덱스가 수집 결과와 같은 조건인지 확인하고, 빠진 청크만 임베딩한다(이미 있으면 즉시 끝남).
  "$POC_ROOT/scripts/index-media.sh" "$profile"
fi

trap stack_stop EXIT
trap 'exit 130' INT TERM
stack_start

cd "$POC_ROOT/frontend"
E2E_BASE_URL="$STACK_URL" E2E_PROFILE="$profile" node_modules/.bin/playwright test "$@"
