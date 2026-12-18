#!/usr/bin/env bash
# 영상 수집: scripts/ingest-media.sh <profile>
# 프로파일 설정(config/profiles/<profile>.env)의 VIDEO_ROOT를 검사해 재생본·인덱스용 사본과 manifest를 만든다 (ADR-009).
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -eq 1 ]] || { echo "사용법: $0 <mock|local-ai|gpu>" >&2; exit 2; }
stack_load_profile "$1"
if [[ "$1" == mock ]]; then
  set -- --with-previews
else
  set --
fi
cd "$POC_ROOT/services/sentrysearch-service"
exec uv run --frozen python -m sentrysearch_service.ingest_media \
  --config "$MEDIA_CONFIG" --source-root "$VIDEO_ROOT" --work-root "$MEDIA_WORK_DIR" --manifest "$MEDIA_MANIFEST" "$@"
