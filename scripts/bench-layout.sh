#!/usr/bin/env bash
# dynamic 전략 배치 정확도 측정: scripts/bench-layout.sh <profile> [--repeat N]
# a2ui-service를 프로세스 안에서 띄운다(managed Ollama 포함). 실행 중인 스택과 함께 쓰지 않는다.
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -ge 1 ]] || { echo "사용법: $0 <profile> [--repeat N]" >&2; exit 2; }
profile="$1"; shift
stack_load_profile "$profile"
cd "$POC_ROOT/services/a2ui-service"
exec .venv/bin/python "$POC_ROOT/scripts/bench_layout.py" "$@"
