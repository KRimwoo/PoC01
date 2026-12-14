#!/usr/bin/env bash
# 포맷이 섞인 테스트 영상 라이브러리 생성 (datasets/public/library.yaml). 인자는 build_video_library.py로 전달한다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"
exec uv run --frozen --project "$ROOT/services/sentrysearch-service" python "$ROOT/scripts/build_video_library.py" "$@"
