#!/usr/bin/env bash
# 모델 내려받기: scripts/fetch-models.sh <profile>   (config/models/<profile>.yaml)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"
cd "$ROOT/services/sentrysearch-service"
exec .venv/bin/python "$ROOT/scripts/fetch_models.py" "$@"
