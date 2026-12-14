#!/usr/bin/env bash
# 공개 테스트 영상 다운로드·검증 (DEPLOYMENT §7). 인자는 fetch_public_videos.py로 그대로 전달한다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"
exec uv run --frozen --project "$ROOT/services/sentrysearch-service" python "$ROOT/scripts/fetch_public_videos.py" "$@"
