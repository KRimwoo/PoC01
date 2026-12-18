#!/usr/bin/env bash
# 인덱싱: scripts/index-media.sh <profile> [--rebuild|--previews-only]
# 프로파일의 EMBEDDING_CONFIG(provider=sentrysearch)로 수집 결과(media-manifest.json)의 인덱스용 파일을 임베딩한다.
# 먼저 scripts/ingest-media.sh <profile>를 실행해야 한다 (ADR-009).
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -ge 1 ]] || { echo "사용법: $0 <local-ai|gpu> [--rebuild|--previews-only]" >&2; exit 2; }
profile="$1"; shift
stack_load_profile "$profile"
cd "$POC_ROOT/services/sentrysearch-service"
exec .venv/bin/python -m sentrysearch_service.index_media "$@"
