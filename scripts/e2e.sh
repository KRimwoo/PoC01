#!/usr/bin/env bash
# End-to-End 검증: scripts/e2e.sh mock
# 전체 스택을 띄우고 Playwright로 UC01 수용 기준(frontend/e2e)을 실행한 뒤 띄운 프로세스를 정리한다.
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -ge 1 ]] || { echo "사용법: $0 <mock> [playwright 인자...]" >&2; exit 2; }
profile="$1"; shift
[[ "$profile" == "mock" ]] || { echo "[e2e] 단계 2에서는 mock 프로파일만 지원한다." >&2; exit 2; }

stack_load_profile "$profile"
# E2E 실행마다 저장소를 비운다 (이전 실행의 세션·matchRef가 섞이지 않도록).
rm -f "$Storage__DatabasePath" "$Storage__DatabasePath-wal" "$Storage__DatabasePath-shm"

"$POC_ROOT/scripts/fetch-public-videos.sh" --dest "$VIDEO_ROOT"

trap stack_stop EXIT
trap 'exit 130' INT TERM
stack_start

cd "$POC_ROOT/frontend"
E2E_BASE_URL="$STACK_URL" node_modules/.bin/playwright test "$@"
